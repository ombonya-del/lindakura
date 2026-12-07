#!/usr/bin/env python3
"""Copy the evidence archive's files to Backblaze B2 and prove every copy is exact.

For each item: download from Supabase and check its SHA-256 against the archive record, upload to
B2 under the same path, download it back and check the fingerprint again. Results are kept in the
bucket as _manifest/verified.json, so a later run only handles what is new. Nothing is ever deleted
or overwritten in Supabase. The workflow log is public: only counts and item numbers are printed.

Env: SUPABASE_URL, SUPABASE_SERVICE_KEY, B2_KEY_ID, B2_APP_KEY, B2_BUCKET, B2_ENDPOINT
"""
import hashlib, json, os, sys, time, urllib.parse, urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError

MANIFEST = "_manifest/verified.json"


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
    good = sum(1 for r in rows if done.get(str(r["seq"]), {}).get("sha256") == r["content_sha256"])
    print(f"Copied and proven this run: {len(todo) - len(failed) if len(failed) <= 25 else 'stopped early'} ({size / 1048576:.0f} MB)")
    print(f"In total: {good} of {len(rows)} files have an exact copy on Backblaze")
    for seq, why in list(failed.items())[:30]:
        print(f"  ! item {seq}: {why}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
