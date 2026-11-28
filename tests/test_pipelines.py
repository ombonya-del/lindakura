"""Quick checks for the gazette parser and the results checks. Run: python3 tests/test_pipelines.py"""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "scripts"))
from gazette_parse import parse_text, classify  # noqa: E402
from ingest_results import check  # noqa: E402

# Gazette rows: 2-digit stream number and full 15-digit code
rows = parse_text("001 Mombasa 001 Changamwe 0001 Port Reitz 001 Bomu Primary School 01 Bomu Primary School - Stream 1 673\n"
                  "047 Nairobi City 274 Westlands 1367 Parklands/Highridge 012 Highridge Primary School 047274136701205 Highridge Primary School - Stream 5 691")
assert [r["code"] for r in rows] == ["001001000100101", "047274136701205"], rows
assert rows[0]["voters"] == 673 and rows[1]["centre_code"] == "0472741367012"
assert classify("GAZETTE NOTICE ... POLLING STATIONS FOR THE 10TH AUGUST, 2027 GENERAL ELECTION") == "polling_stations"

# Results checks
ref = {"001001000100101": 673, "001001000100102": 673}
mk = lambda code, src, cast, votes, rej=0, img="x": dict(station_code=code, source=src, registered=None, rejected=rej,
                                                        total_cast=cast, votes=votes, image_url=img, received_at=None)
_, flags, unknown = check([
    mk("001001000100101", "iebc_stream", 400, {"A": 250, "B": 150}),
    mk("001001000100101", "peoples_iebc", 400, {"A": 240, "B": 160}),
    mk("001001000100102", "iebc_stream", 700, {"A": 600, "B": 90}, img=None),
    mk("999999999999999", "iebc_stream", 10, {"A": 10}),
], ref)
reasons = sorted(f["reason"] for f in flags)
assert reasons == ["missing_image", "over_registered", "source_mismatch", "sum_mismatch", "unknown_station"], reasons
assert unknown == 1
print("all checks passed")
