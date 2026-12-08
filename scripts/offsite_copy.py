#!/usr/bin/env python3
"""Copy the evidence archive's files to Backblaze B2, prove every copy is exact, and lock it.

For each item: download from Supabase and check its SHA-256 against the archive record, upload to
B2 under the same path, download it back and check the fingerprint again. Results are kept in the
bucket as _manifest/verified.json, so a later run only handles what is new. Nothing is ever deleted
or overwritten in Supabase. Each copy is locked (Object Lock, governance mode) until LOCK_UNTIL. The workflow log is public: only counts and item numbers are printed.

Env: SUPABASE_URL, SUPABASE_SERVICE_KEY, B2_KEY_ID, B2_APP_KEY, B2_BUCKET, B2_ENDPOINT
"""
import base64, hashlib, json, os, sys, time, urllib.error, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

MANIFEST = "_manifest/verified.json"
LOCK_UNTIL = datetime(2028, 12, 31, 20, 59, 59, tzinfo=timezone.utc)  # end of 31 Dec 2028 in Nairobi; may be extended


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def supabase(path):
    key = os.environ["SUPABASE_SERVICE_KEY"]
    req = urllib.request.Request(os.environ["SUPABASE_URL"].rstrip("/") + path,
                                 headers={"apikey": key, "Authorization": f"Bearer {key}"})
    for attempt in range(4):
        try:
            with urllib.request.urlopen(req, timeout=90) as r:
                return r.read()
        except Exception:  # noqa: BLE001
            if attempt == 3:
                raise
            time.sleep(3 * (attempt + 1))


def b2():
    host = os.environ["B2_ENDPOINT"].strip().removeprefix("https://").strip("/")
    region = host.split(".")[1]
    return boto3.client("s3", endpoint_url="https://" + host, region_name=region,
                        aws_access_key_id=os.environ["B2_KEY_ID"].strip(), aws_secret_access_key=os.environ["B2_APP_KEY"].strip(),
                        config=Config(signature_version="s3v4", retries={"max_attempts": 6, "mode": "standard"}, max_pool_connections=16,
                                      request_checksum_calculation="when_required", response_checksum_validation="when_required"))


def capabilities():
    """What the B2 key may do (names only)."""
    tok = base64.b64encode(f"{os.environ['B2_KEY_ID'].strip()}:{os.environ['B2_APP_KEY'].strip()}".encode()).decode()
    req = urllib.request.Request("https://api.backblazeb2.com/b2api/v4/b2_authorize_account", headers={"Authorization": "Basic " + tok})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            api = json.load(r)["apiInfo"]["storageApi"]
    except urllib.error.HTTPError as e:
        raise SystemExit(f"Backblaze refused the key: {e.code} {json.loads(e.read() or b'{}').get('code')}")
    return set((api.get("allowed") or api)["capabilities"])


def lock_one(s3, bucket, path):
    """Lock the current version and read the lock back. Returns None when it is in place."""
    try:
        s3.put_object_retention(Bucket=bucket, Key=path, Retention={"Mode": "GOVERNANCE", "RetainUntilDate": LOCK_UNTIL})
        got = s3.get_object_retention(Bucket=bucket, Key=path)["Retention"]
        return None if got["Mode"] == "GOVERNANCE" and got["RetainUntilDate"] >= LOCK_UNTIL else "the lock did not take"
    except Exception as e:  # noqa: BLE001
        return f"lock refused ({e.response['Error']['Code'] if isinstance(e, ClientError) else type(e).__name__})"


def test_key(s3, bucket):
    """Prove the key can add and lock files but cannot delete them or override a lock."""
    # Shape only, never the values: an ID is 25 characters starting 00, a key is 31 starting K00.
    i, k = os.environ["B2_KEY_ID"].strip(), os.environ["B2_APP_KEY"].strip()
    shape = lambda v: "an ID" if len(v) == 25 and v.startswith("00") else "a key" if len(v) == 31 and v.startswith("K00") else "both codes together" if len(v.split()) == 2 else f"not recognised ({len(v)} characters)"  # noqa: E731
    print(f"B2_KEY_ID holds {shape(i)}; B2_APP_KEY holds {shape(k)}", flush=True)
    can = capabilities()
    print("Key can lock:", "writeFileRetentions" in can, "| override a lock:", "bypassGovernance" in can, "| delete:", "deleteFiles" in can, "| master-level (can create keys):", "writeKeys" in can)
    v = s3.put_object(Bucket=bucket, Key="_manifest/key-test.txt", Body=b"key test")["VersionId"]
    s3.put_object_retention(Bucket=bucket, Key="_manifest/key-test.txt", VersionId=v,
                            Retention={"Mode": "GOVERNANCE", "RetainUntilDate": datetime.fromtimestamp(time.time() + 86400, timezone.utc)})
    print("Upload and lock: worked")
    safe = True
    for label, extra in (("Delete", {}), ("Delete with override", {"BypassGovernanceRetention": True})):
        try:
            s3.delete_object(Bucket=bucket, Key="_manifest/key-test.txt", VersionId=v, **extra)
            safe = False
            print(f"{label}: WORKED (this key is not safe)")
        except ClientError as e:
            print(f"{label}: refused ({e.response['Error']['Code']})")
    return 0 if safe and "bypassGovernance" not in can and "deleteFiles" not in can else 1


def items():
    rows, page = [], 1000
    while True:
        got = json.loads(supabase(f"/rest/v1/evidence_items?select=seq,storage_path,content_sha256,bytes&storage_path=not.is.null&order=seq&limit={page}&offset={len(rows)}"))
        rows += got
        if len(got) < page:
            return rows


def copy_one(s3, bucket, row):
    """Returns None when the copy is proven, else a short reason."""
    path, want = row["storage_path"], row["content_sha256"]
    try:  # new captures are saved to B2 first, so the copy may already be there
        if sha256(s3.get_object(Bucket=bucket, Key=path)["Body"].read()) == want:
            return None
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("NoSuchKey", "404"):
            return f"Backblaze error ({e.response['Error']['Code']})"
    except Exception as e:  # noqa: BLE001
        return f"Backblaze error ({type(e).__name__})"
    try:
        data = supabase("/storage/v1/object/evidence/" + urllib.parse.quote(path))
    except Exception as e:  # noqa: BLE001
        return f"could not read it from Supabase ({type(e).__name__})"
    if sha256(data) != want:
        return "the Supabase file does not match its fingerprint"
    try:
        s3.put_object(Bucket=bucket, Key=path, Body=data, Metadata={"sha256": want, "seq": str(row["seq"])})
        back = s3.get_object(Bucket=bucket, Key=path)["Body"].read()
    except Exception as e:  # noqa: BLE001
        code = e.response["Error"]["Code"] if isinstance(e, ClientError) else type(e).__name__
        return f"Backblaze error ({code})"
    return None if sha256(back) == want else "the Backblaze copy does not match"


def main():
    s3, bucket = b2(), os.environ["B2_BUCKET"].strip()
    if "--test-key" in sys.argv:
        return test_key(s3, bucket)
    try:
        done = json.loads(s3.get_object(Bucket=bucket, Key=MANIFEST)["Body"].read())
    except ClientError as e:
        if e.response["Error"]["Code"] not in ("NoSuchKey", "404"):
            print("Cannot open the bucket:", e.response["Error"]["Code"])
            return 2
        done = {}
    for label, call in (("Object Lock", lambda: s3.get_object_lock_configuration(Bucket=bucket)["ObjectLockConfiguration"]["ObjectLockEnabled"]),
                        ("Public access", lambda: "PUBLIC" if any("AllUsers" in g["Grantee"].get("URI", "") for g in s3.get_bucket_acl(Bucket=bucket)["Grants"]) else "private")):
        try:
            print(f"{label}: {call()}")
        except ClientError as e:
            print(f"{label}: not readable with this key ({e.response['Error']['Code']})")
    # Let the admin app read files through its 10-minute links.
    cors = {"AllowedOrigins": ["https://admin.theluthi.org"], "AllowedMethods": ["GET"], "AllowedHeaders": ["*"], "MaxAgeSeconds": 3600}
    try:
        try:
            have = [o for r in s3.get_bucket_cors(Bucket=bucket)["CORSRules"] for o in r["AllowedOrigins"]]
        except ClientError:
            have = []
        if "https://admin.theluthi.org" not in have:
            s3.put_bucket_cors(Bucket=bucket, CORSConfiguration={"CORSRules": [cors]})
            print("Admin app allowed to read the bucket through signed links")
    except ClientError as e:
        print("Could not set the admin app's read rule:", e.response["Error"]["Code"])
    rows = items()
    todo = [r for r in rows if done.get(str(r["seq"]), {}).get("sha256") != r["content_sha256"]]
    print(f"{len(rows)} files in the archive, {len(todo)} to copy", flush=True)
    failed, size = {}, 0

    def save():
        s3.put_object(Bucket=bucket, Key=MANIFEST, Body=json.dumps(done).encode(), ContentType="application/json")

    with ThreadPoolExecutor(6) as ex:
        for n, (row, why) in enumerate(zip(todo, ex.map(lambda r: copy_one(s3, bucket, r), todo)), 1):
            if why:
                failed[row["seq"]] = why
            else:
                size += row["bytes"] or 0
                done[str(row["seq"])] = {"sha256": row["content_sha256"], "path": row["storage_path"], "bytes": row["bytes"],
                                         "verified_at": datetime.now(timezone.utc).isoformat(timespec="seconds")}
            if n % 200 == 0:
                print(f"  {n} of {len(todo)}", flush=True)
            if len(failed) > 25:
                print("Too many failures, stopping.")
                ex.shutdown(cancel_futures=True)
                break
    if todo:
        save()
    # Lock every proven copy that is not locked to the current date.
    until = LOCK_UNTIL.isoformat()
    unlocked = [d for d in done.values() if d.get("locked_until") != until]
    if unlocked:
        can = capabilities()
        print("Key can lock:", "writeFileRetentions" in can, "| can override a lock:", "bypassGovernance" in can, "| can delete:", "deleteFiles" in can, "| can set CORS:", "writeBuckets" in can, flush=True)
        errs = {}
        why = lock_one(s3, bucket, unlocked[0]["path"])  # try one before the rest
        if why:
            print(f"Locking stopped at the first file: {why}")
            return 1
        unlocked[0]["locked_until"] = until
        with ThreadPoolExecutor(6) as ex:
            for d, why in zip(unlocked[1:], ex.map(lambda d: lock_one(s3, bucket, d["path"]), unlocked[1:])):
                if why:
                    errs[why] = errs.get(why, 0) + 1
                else:
                    d["locked_until"] = until
        save()
        print(f"Locked until {LOCK_UNTIL:%d %b %Y}: {sum(d.get('locked_until') == until for d in done.values())} of {len(done)} files", errs or "")
        if errs:
            return 1
    good = sum(1 for r in rows if done.get(str(r["seq"]), {}).get("sha256") == r["content_sha256"])
    print(f"Copied and proven this run: {len(todo) - len(failed) if len(failed) <= 25 else 'stopped early'} ({size / 1048576:.0f} MB)")
    print(f"In total: {good} of {len(rows)} files have an exact copy on Backblaze")
    for seq, why in list(failed.items())[:30]:
        print(f"  ! item {seq}: {why}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
