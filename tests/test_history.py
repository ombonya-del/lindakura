import sys, pathlib, csv
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
import build_history as B

def test_build_aggregates_and_hides_text(tmp_path):
    f = tmp_path / "events.csv"
    f.write_text("Date,Category,Source_Type,County,Count,Title\n"
                 "2022-07-01,Hate speech,Police,Kisumu County,2,Name of a person\n"
                 "02/07/2022,fake news,Twitter,nairobi city,,x\n"
                 "2022-07-02,violence,news,Murang'a,1,\n"
                 "2019-01-01,violence,news,Kisumu,1,\n"
                 "2025-03-04,violence,social,Kisumu,4,\n"
                 "2022-07-03,weather,news,Kisumu,1,\n")
    out = B.build([str(f)])
    assert out["events"] == 8
    assert out["days"]["violence"] == {"2022-07-01": 2, "2022-07-02": 1, "2025-03-04": 4}
    assert out["days"]["disinfo"] == {"2022-07-02": 1}
    assert out["counties"]["violence"] == {"Kisumu": 6, "Murang'a": 1}
    assert out["counties"]["disinfo"] == {"Nairobi": 1}
    assert out["sources"]["disinfo"] == {"social": 1}
    assert out["skipped"] == {"before June 2021 or in the future": 1, "unknown category": 1}
    assert "Name of a person" not in str(out)

def test_county_names():
    assert B.norm_county("Tharaka Nithi") == "Tharaka-Nithi"
    assert B.norm_county("ELGEYO MARAKWET COUNTY") == "Elgeyo-Marakwet"
    assert B.norm_county("Nowhere") == ""
