#!/usr/bin/env python3
"""Record a workflow's result for the admin app's Health screen.

    python3 scripts/heartbeat.py radar success      # uses SUPABASE_URL and SUPABASE_SERVICE_KEY
"""
import json, os, sys, urllib.request


def main(argv):
    job, ok = argv[1], argv[2] == "success"
    key = os.environ["SUPABASE_SERVICE_KEY"]
    run = os.environ.get("GITHUB_RUN_ID")
    body = {"p_job": job, "p_ok": ok, "p_detail": None if ok else f"GitHub run {run}"}
    req = urllib.request.Request(os.environ["SUPABASE_URL"].rstrip("/") + "/rest/v1/rpc/job_heartbeat",
                                 data=json.dumps(body).encode(), method="POST",
                                 headers={"apikey": key, "Authorization": f"Bearer {key}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=20) as r:
        print("Recorded", job, argv[2], r.status)


if __name__ == "__main__":
    main(sys.argv)
