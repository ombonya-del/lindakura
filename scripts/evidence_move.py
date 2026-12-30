#!/usr/bin/env python3
"""Free Supabase storage: keep older evidence files only in their locked Backblaze copy.

    python3 scripts/evidence_move.py              # dry run: checks every file and says what it would free
    python3 scripts/evidence_move.py --confirm    # removes the Supabase copy of each file whose Backblaze copy passed
    Uses SUPABASE_URL, SUPABASE_SERVICE_KEY, B2_KEY_ID, B2_APP_KEY, B2_BUCKET, B2_ENDPOINT.

Files captured before 8 December 2026 sit in Supabase and, since the offsite copy of 7 December, also in Backblaze,
locked until 31 December 2028. For each such file (radar, gazette, source and x captures; reports and certificates stay):
  1. download the Backblaze copy and check its SHA-256 against the archive record;
  2. check that its lock is in place (governance mode, until at least 31 December 2028);
  3. only then record the move in evidence_moved and delete the Supabase copy.
Anything that fails a check stays in Supabase and is listed. The archive's records (evidence_items, the hash chain) are
never changed. The certificate signer and the admin app read moved files from Backblaze. Counts and item numbers only.
"""
import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

KINDS = ("radar", "gazette", "source", "x")
LOCK_MIN = datetime(2028, 12, 31, tzinfo=timezone.utc)


def sha256(b):
    import hashlib
    return hashlib.sha256(b).hexdigest()


class Store:
    def __init__(self, env):
        self.base, self.key = env["SUPABASE_URL"].rstrip("/"), env["SUPABASE_SERVICE_KEY"]

    def req(self, method, path, data=None, headers=None):
        h = {"apikey": self.key, "Authorization": "Bearer " + self.key}
        h.update(headers or {})
        r = urllib.request.Request(self.base + path, data=data, method=method, headers=h)
        with urllib.request.urlopen(r, timeout=120) as resp:
            return resp.read()

    def items(self):
        rows, page = [], 1000
        kinds = ",".join(KINDS)
        while True:
            got = json.loads(self.req("GET", f"/rest/v1/evidence_items?select=seq,kind,storage_path,content_sha256,bytes,meta"
                                             f"&storage_path=not.is.null&kind=in.({kinds})&order=seq&limit={page}&offset={len(rows)}"))
            rows += got
            if len(got) < page:
                break
        moved = set()
        for k in range(0, len(rows), 200):
            seqs = ",".join(str(r["seq"]) for r in rows[k:k + 200])
            if seqs:
                moved |= {r["seq"] for r in json.loads(self.req("GET", f"/rest/v1/evidence_moved?select=seq&seq=in.({seqs})"))}
        return [r for r in rows if (r.get("meta") or {}).get("stored") != "backblaze" and r["seq"] not in moved]

    def record(self, row, retain_until):
        self.req("POST", "/rest/v1/evidence_moved", json.dumps([{"seq": row["seq"], "storage_path": row["storage_path"],
                                                                "b2_sha256": row["content_sha256"], "retain_until": retain_until}]).encode(),
                 {"Content-Type": "application/json", "Prefer": "resolution=ignore-duplicates,return=minimal"})

    def delete(self, path):
        try:
            self.req("DELETE", "/storage/v1/object/evidence/" + urllib.parse.quote(path))
            return True
        except urllib.error.HTTPError as e:
            return e.code in (400, 404)     # already gone


def check_b2(s3, bucket, row):
    """None when the locked copy matches, else a short reason. Also returns the lock date."""
    from botocore.exceptions import ClientError
    path = row["storage_path"]
    try:
        body = s3.get_object(Bucket=bucket, Key=path)["Body"].read()
    except ClientError as e:
        return f"no Backblaze copy ({e.response['Error']['Code']})", None
    except Exception as e:  # noqa: BLE001
        return f"Backblaze error ({type(e).__name__})", None
    if sha256(body) != row["content_sha256"]:
        return "the Backblaze copy does not match its fingerprint", None
    try:
        got = s3.get_object_retention(Bucket=bucket, Key=path)["Retention"]
    except Exception as e:  # noqa: BLE001
        return f"could not read the lock ({type(e).__name__})", None
    until = got.get("RetainUntilDate")
    if got.get("Mode") not in ("GOVERNANCE", "COMPLIANCE") or not until or until < LOCK_MIN:
        return "the Backblaze copy is not locked until 2028", None
    return None, until.isoformat()


def main(argv):
    need = ("SUPABASE_URL", "SUPABASE_SERVICE_KEY", "B2_KEY_ID", "B2_APP_KEY", "B2_BUCKET", "B2_ENDPOINT")
    missing = [k for k in need if not os.environ.get(k)]
    if missing:
        sys.exit("Not set: " + ", ".join(missing))
    confirm = "--confirm" in argv
    import offsite_copy as off
    s3, bucket, db = off.b2(), os.environ["B2_BUCKET"].strip(), Store(os.environ)
    rows = db.items()
    passed, failed, freed = 0, [], 0
    for r in rows:
        why, until = check_b2(s3, bucket, r)
        if why:
            failed.append((r["seq"], why))
            continue
        passed += 1
        freed += int(r.get("bytes") or 0)
        if confirm:
            db.record(r, until)          # the move is recorded before the Supabase copy goes
            if not db.delete(r["storage_path"]):
                failed.append((r["seq"], "could not delete the Supabase copy"))
    mb = round(freed / 1048576)
    print(f"{len(rows)} files checked: {passed} have a matching, locked Backblaze copy ({mb} MB); {len(failed)} stay in Supabase.")
    for seq, why in failed[:40]:
        print(f"  item {seq}: {why}")
    print(("Removed their Supabase copies." if confirm else "Dry run: nothing removed. Run with --confirm to free the space.")
          if passed else "Nothing to remove.")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
