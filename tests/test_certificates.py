"""The certificate pipeline end to end, against an in-memory stand-in for Supabase:
request -> check -> approve -> sign, then the signed PDF is validated."""
import hashlib, io, re, sys, pathlib
from datetime import datetime, timezone

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / "scripts"))
pytest.importorskip("pyhanko")
pytest.importorskip("reportlab")
import sign_certificates as S  # noqa: E402

FILES = {"x/1.json": b'{"post": 1}', "radar/2.html": b"<html>story</html>", "x/3.json": b'{"post": 3}'}


def item(seq, kind, path, sha=None, **meta):
    return {"seq": seq, "kind": kind, "ref": str(seq), "url": f"https://example.org/{seq}", "method": "http-fetch",
            "content_sha256": sha or hashlib.sha256(FILES[path]).hexdigest(), "bytes": 10, "storage_path": path,
            "meta": meta, "captured_at": "2026-12-01T09:30:00.123456+00:00", "row_hash": "ab" * 32}


class FakeDB:
    def __init__(self):
        self.items = [item(1, "x", "x/1.json"), item(2, "radar", "radar/2.html", title="A story", stored="backblaze"),
                      item(3, "x", "x/3.json", sha="0" * 64)]          # item 3's file no longer matches
        self.batches, self.certs, self.uploads = [], [], {}
        self.profiles = [{"email": "signer@cmt.org", "full_name": "Asha Wanjiru", "position": "Director", "address": "P.O. Box 1, Nairobi", "can_sign": True}]

    def _q(self, path):
        return dict(re.findall(r"([a-z_]+)=([^&]+)", path.split("?", 1)[1]))

    def get(self, path):
        q, t = self._q(path), path.split("?")[0]
        if t == "cert_batches":
            return sorted(self.batches, key=lambda b: -b["id"])[:1]
        if t == "evidence_certificates":
            rows = [c for c in self.certs if c["id"] > int(q["id"][3:])]
            return [c for c in rows if not c["test"]] if "test" in q else rows
        if t == "evidence_items" and "seq" in q and q["seq"].startswith("gt."):
            return [{"seq": i["seq"]} for i in self.items if i["seq"] > int(q["seq"][3:])]
        if t == "evidence_items":
            want = {int(s) for s in q["seq"][4:-1].split(",")}
            return [i for i in self.items if i["seq"] in want]
        if t == "evidence_mirrors":
            return [{"evidence_seq": 1, "mirror_url": "https://web.archive.org/web/2026/https://example.org/1"}]
        if t == "signer_profiles":
            return [p for p in self.profiles if p["email"] == q["email"][3:].replace("%40", "@")]
        raise AssertionError(path)

    def post(self, path, obj, prefer=None):
        t = path.split("?")[0]
        if t == "cert_batches":
            b = {"id": len(self.batches) + 1, "status": "requested", "report": None, "checked_at": None, "approved_by": None, **obj}
            self.batches.append(b)
            return [b]
        if t == "evidence_certificates":
            self.certs.append({"id": len(self.certs) + 1, **obj})
            return None
        raise AssertionError(path)

    def patch(self, path, obj):
        q = self._q(path)
        for b in self.batches:
            if b["id"] == int(q["id"][3:]) and ("status" not in q or b["status"] == q["status"][3:]):
                b.update(obj)

    def verify_chain(self):
        return {i["seq"]: {"seq": i["seq"], "ok": True, "reason": None} for i in self.items}

    def file(self, it):
        return FILES[it["storage_path"]]

    def upload(self, path, data, ctype):
        self.uploads[path] = data


def load_key(tmp_path, capsys):
    p = tmp_path / "t.p12"
    S.make_test_key(str(p), "Asha Wanjiru")
    pw = capsys.readouterr().out.strip().split("= ")[-1]
    return S.Key(p.read_bytes(), pw)


def test_request_check_approve_sign(tmp_path, capsys, monkeypatch):
    from pyhanko.sign.timestamps.dummy_client import DummyTimeStamper
    from pyhanko.pdf_utils.reader import PdfFileReader
    from pyhanko.sign.validation import validate_pdf_signature
    from pyhanko_certvalidator import ValidationContext
    from asn1crypto import x509 as ax
    from cryptography.hazmat.primitives.serialization import pkcs12, Encoding

    k = load_key(tmp_path, capsys)
    assert k.test
    monkeypatch.setenv("SIGNER_EMAIL", "signer@cmt.org")
    db = FakeDB()

    # A test key never opens batches by itself.
    assert S.run(db, k, None) == "idle" and not db.batches

    # Someone asks for a check: a test batch takes at most 5 items; item 3 fails.
    db.post("cert_batches", {"requested_by": "editor@cmt.org"})
    assert S.run(db, k, None) == "checked"
    b = db.batches[0]
    assert b["status"] == "ready" and b["test"] and b["report"]["ok"] == 2 and b["report"]["bad"] == 1
    assert [r for r in b["report"]["items"] if not r["ok"]][0]["seq"] == 3
    assert S.run(db, k, None) == "waiting for approval"

    # Approval by anyone but the key's owner is refused.
    b.update(status="approved", approved_by="someone@cmt.org")
    S.run(db, k, None)
    assert b["status"] == "failed" and not db.certs

    # The owner's approval signs the two that passed.
    db.post("cert_batches", {"requested_by": "editor@cmt.org"})
    S.run(db, k, None)
    b2 = db.batches[1]
    b2.update(status="approved", approved_by="signer@cmt.org")
    from asn1crypto import keys as ak
    from cryptography.hazmat.primitives.serialization import PrivateFormat, NoEncryption
    pk, pc, _ = pkcs12.load_key_and_certificates(k.p12, k.password.encode())
    ts = DummyTimeStamper(tsa_cert=ax.Certificate.load(pc.public_bytes(Encoding.DER)),
                          tsa_key=ak.PrivateKeyInfo.load(pk.private_bytes(Encoding.DER, PrivateFormat.PKCS8, NoEncryption())))
    assert S.run(db, k, ts) == "signed (test)"
    assert b2["status"] == "signed" and b2["signed_count"] == 2
    assert sorted(c["evidence_seq"] for c in db.certs) == [1, 2] and all(c["test"] for c in db.certs)

    # The stored PDF is the recorded one, and its signature validates against the signing certificate.
    c = db.certs[0]
    pdf = db.uploads[c["pdf_path"]]
    assert hashlib.sha256(pdf).hexdigest() == c["pdf_sha256"]
    der = pkcs12.load_key_and_certificates(k.p12, k.password.encode())[1].public_bytes(Encoding.DER)
    vc = ValidationContext(trust_roots=[ax.Certificate.load(der)])
    st = validate_pdf_signature(PdfFileReader(io.BytesIO(pdf)).embedded_signatures[0], vc)
    assert st.intact and st.valid and st.trusted and st.docmdp_ok is not False
    assert st.timestamp_validity is not None and c["timestamped"]

    # Each item is now certified, so nothing more is pending with this key.
    assert S.pending(db, True, 10) == [3]


def test_certificate_text_is_dated_by_the_check_and_never_backdated(tmp_path, capsys):
    k = load_key(tmp_path, capsys)
    it = item(2, "radar", "radar/2.html", title="A story", stored="backblaze")
    signer = {"full_name": "Asha Wanjiru", "position": "Director", "address": "P.O. Box 1, Nairobi"}
    checked = datetime(2026, 12, 14, 6, 0, tzinfo=timezone.utc)
    signed = datetime(2026, 12, 14, 12, 0, tzinfo=timezone.utc)
    opening, pts, sig = S.paragraphs(it, None, signer, checked, signed, k)
    text = " ".join([opening, *pts, sig])
    assert "Asha Wanjiru, Director of Community Media Trust, P.O. Box 1, Nairobi" in opening
    assert "captured automatically on 2026-12-01 09:30:00 UTC" in text
    assert "On 14 December 2026 the archive's integrity check was re-run" in text
    assert "Backblaze" in text and '("A story")' in text
    assert "Signed electronically by Asha Wanjiru on 14 December 2026" in sig
    assert not any("Internet Archive at" in p for p in pts)   # no mirror, no claim of one


def test_wrong_password_is_reported_not_left_waiting(tmp_path, capsys, monkeypatch):
    import base64
    k = load_key(tmp_path, capsys)
    monkeypatch.setenv("SIGNING_P12_B64", base64.b64encode(k.p12).decode())
    monkeypatch.setenv("SIGNING_P12_PASSWORD", "SIGNING_P12_PASSWORD = " + k.password)   # the whole printed line pasted
    with pytest.raises(S.KeyProblem):
        S.Key.from_env()
    monkeypatch.setenv("SIGNING_P12_PASSWORD", "  " + k.password + "\n")                   # stray spaces are fine
    assert S.Key.from_env().test
