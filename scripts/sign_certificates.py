#!/usr/bin/env python3
"""Evidence Act s.106B certificates for the evidence archive, signed electronically.

Each run does what is due, in this order:
  1. sign   - a batch the signer approved in the admin app: build one PDF certificate per item that
              passed the check, sign it with the signer's certificate (PAdES, certification signature,
              trusted timestamp), store it in the private bucket (and a locked Backblaze copy) and
              record it in evidence_certificates.
  2. check  - a requested batch: re-run the chain check and re-hash every item's file. The result
              waits in the admin app for the signer's approval.
  3. prepare - when nothing is in progress and items have no certificate, open the next batch
              (only on the daily run, and never with a test certificate: test batches are asked for).

Certificates are dated the day they are signed and say when the check ran. Nothing is backdated.
The workflow log is public: only counts, batch and item numbers are printed.

Env: SUPABASE_URL, SUPABASE_SERVICE_KEY
     SIGNING_P12_B64, SIGNING_P12_PASSWORD  the signer's certificate and key (PKCS#12, base64)
     SIGNER_EMAIL                           the only approver whose batches this key may sign
     TSA_URL                                RFC 3161 timestamp service (default DigiCert's)
     B2_*                                   optional, for files stored in Backblaze and locked copies

    python3 scripts/sign_certificates.py                 # a normal run
    python3 scripts/sign_certificates.py --no-prepare    # don't open a new batch by itself
    python3 scripts/sign_certificates.py --make-test-key test.p12 --name "Test Signer"
"""
import argparse, base64, hashlib, html, io, json, os, sys, tempfile, urllib.parse
from datetime import datetime, timedelta, timezone

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import archive_evidence as A  # noqa: E402  (http, Supa)

BATCH_MAX = int(os.environ.get("CERT_BATCH_MAX") or 300)
TEST_BATCH_MAX = 5           # a test certificate only ever signs a handful, so trying it out is cheap
NAIROBI = timezone(timedelta(hours=3))
OPEN = ("requested", "checking", "ready", "approved", "signing")
DEFAULT_TSA = "http://timestamp.digicert.com"
KIND_WORDS = {"x": "X post", "radar": "news item", "gazette": "IEBC notice", "source": "source document", "manual": "reported link"}


def sha256(b):
    return hashlib.sha256(b).hexdigest()


def now():
    return datetime.now(timezone.utc)


# ---------- database ----------
class DB(A.Supa):
    def patch(self, path, obj):
        st, _, _, body = A.http(f"{self.base}/rest/v1/{path}", "PATCH", self._h({"Prefer": "return=representation"}), json.dumps(obj).encode())
        if st not in (200, 204):
            raise RuntimeError(f"PATCH {path[:60]}: {st} {body[:200]!r}")
        return json.loads(body) if body else []

    def verify_chain(self):
        """evidence_verify(), paged so the API's row limit can't hide a failing item."""
        out, page = [], 1000
        while True:
            got = self.post(f"rpc/evidence_verify?order=seq&limit={page}&offset={len(out)}", {})
            out += got
            if len(got) < page:
                return {r["seq"]: r for r in out}

    def file(self, item):
        """The stored bytes of an archive item: from Backblaze when that is where it lives, else Supabase."""
        path = item["storage_path"]
        if (item.get("meta") or {}).get("stored") == "backblaze" and os.environ.get("B2_KEY_ID"):
            import offsite_copy as off
            return off.b2().get_object(Bucket=os.environ["B2_BUCKET"].strip(), Key=path)["Body"].read()
        st, _, _, body = A.http(f"{self.base}/storage/v1/object/evidence/{urllib.parse.quote(path)}",
                                headers={"apikey": self.key, "Authorization": f"Bearer {self.key}"}, timeout=120, limit=200 * 1024 * 1024)
        if st != 200:
            if (item.get("meta") or {}).get("stored") == "backblaze" or item.get("_moved"):
                if os.environ.get("B2_KEY_ID") and item.get("_moved"):   # older files now kept only in the locked Backblaze copy
                    import offsite_copy as off
                    return off.b2().get_object(Bucket=os.environ["B2_BUCKET"].strip(), Key=path)["Body"].read()
                raise RuntimeError("stored in Backblaze, and the Backblaze key is missing")
            raise RuntimeError(f"download refused ({st})")
        return body

    def with_moved(self, items):
        """Mark items whose Supabase file was moved to the locked Backblaze copy (evidence_moved)."""
        seqs = [str(s) for s in items]
        if seqs:
            try:
                moved = {r["seq"]: r for r in self.get(f"evidence_moved?select=seq,moved_at&seq=in.({','.join(seqs)})")}
            except Exception:  # noqa: BLE001  (before the table exists)
                moved = {}
            for s, it in items.items():
                if s in moved:
                    it["_moved"] = moved[s]["moved_at"]
        return items


ITEM_COLS = "seq,kind,ref,url,method,content_sha256,bytes,storage_path,meta,captured_at,row_hash"


def pending(db, test, limit):
    """Archive items still needing a certificate, oldest first. With a test key: items with no
    certificate at all. With a real key: items with no real certificate (test ones don't count)."""
    have, last_id = set(), 0
    while True:   # paged: the API returns at most 1,000 rows at a time
        rows = db.get(f"evidence_certificates?select=id,evidence_seq{'' if test else '&test=is.false'}&id=gt.{last_id}&order=id&limit=1000")
        have |= {c["evidence_seq"] for c in rows}
        if len(rows) < 1000:
            break
        last_id = rows[-1]["id"]
    out, page, last = [], 1000, 0
    while len(out) < limit:
        rows = db.get(f"evidence_items?select=seq&seq=gt.{last}&order=seq&limit={page}")
        if not rows:
            break
        out += [r["seq"] for r in rows if r["seq"] not in have]
        last = rows[-1]["seq"]
    return out[:limit]


# ---------- signing key ----------
class KeyProblem(Exception):
    pass


def check_key(path):
    """Try a certificate file and its password on this computer before saving them as secrets."""
    import getpass
    pw = getpass.getpass("Password (nothing shows as you paste): ").strip()
    try:
        k = Key(open(path, "rb").read(), pw)
    except ValueError:
        raise SystemExit("That password doesn't open this file. Copy only the password itself, with nothing before or after it.")
    print(f"OK: {k.name}, issued by {k.issuer_name}, valid until {k.not_after:%Y-%m-%d}{' (TEST certificate)' if k.test else ''}.")
    print("Now save exactly the same password with: gh secret set SIGNING_P12_PASSWORD -R ombonya-del/lindakura")


class Key:
    def __init__(self, p12, password):
        from cryptography.hazmat.primitives.serialization import pkcs12
        from cryptography.hazmat.primitives import serialization
        from cryptography.x509.oid import NameOID
        _, cert, _ = pkcs12.load_key_and_certificates(p12, password.encode() if password else None)
        if cert is None:
            raise SystemExit("The signing file holds no certificate.")
        self.p12, self.password = p12, password
        self.subject = cert.subject.rfc4514_string()
        self.issuer = cert.issuer.rfc4514_string()
        self.sha256 = sha256(cert.public_bytes(serialization.Encoding.DER))
        self.not_after = cert.not_valid_after_utc
        cn = cert.subject.get_attributes_for_oid(NameOID.COMMON_NAME)
        self.name = cn[0].value if cn else self.subject
        icn = cert.issuer.get_attributes_for_oid(NameOID.COMMON_NAME)
        self.issuer_name = icn[0].value if icn else self.issuer
        self.test = cert.subject == cert.issuer   # self-issued: fine for trying the pipeline, not for court

    @classmethod
    def from_env(cls):
        b64 = (os.environ.get("SIGNING_P12_B64") or "").strip()
        if not b64:
            return None
        try:
            return cls(base64.b64decode(b64), (os.environ.get("SIGNING_P12_PASSWORD") or "").strip())
        except ValueError as e:
            raise KeyProblem("GitHub couldn't open the signing certificate: the password secret (SIGNING_P12_PASSWORD) or the "
                             "certificate secret (SIGNING_P12_B64) is wrong. Set them again, checking the password first.") from e

    def signer(self):
        from pyhanko.sign import signers
        with tempfile.NamedTemporaryFile(suffix=".p12") as f:
            f.write(self.p12)
            f.flush()
            return signers.SimpleSigner.load_pkcs12(f.name, passphrase=self.password.encode() if self.password else None)


def make_test_key(path, name):
    """A self-issued certificate for trying the pipeline. Certificates signed with it say TEST."""
    from cryptography import x509
    from cryptography.hazmat.primitives import hashes, serialization
    from cryptography.hazmat.primitives.asymmetric import rsa
    from cryptography.hazmat.primitives.serialization import pkcs12
    from cryptography.x509.oid import NameOID, ExtendedKeyUsageOID
    import secrets
    k = rsa.generate_private_key(public_exponent=65537, key_size=3072)
    who = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, name + " (TEST)"), x509.NameAttribute(NameOID.ORGANIZATION_NAME, "Community Media Trust")])
    t = now()
    cert = (x509.CertificateBuilder().subject_name(who).issuer_name(who).public_key(k.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(t - timedelta(minutes=5)).not_valid_after(t + timedelta(days=365))
            .add_extension(x509.KeyUsage(True, True, False, False, False, False, False, False, False), critical=True)
            .add_extension(x509.ExtendedKeyUsage([ExtendedKeyUsageOID.EMAIL_PROTECTION]), critical=False)
            .sign(k, hashes.SHA256()))
    pw = secrets.token_urlsafe(18)
    data = pkcs12.serialize_key_and_certificates(b"test", k, cert, None, serialization.BestAvailableEncryption(pw.encode()))
    with open(path, "wb") as f:
        f.write(data)
    print(f"Wrote {path}. Add these as repository secrets to try the pipeline:")
    print("  SIGNING_P12_B64      = the output of: base64 -i " + path)
    print("  SIGNING_P12_PASSWORD = " + pw)


# ---------- the certificate ----------
def describe(item):
    m = item.get("meta") or {}
    if item["kind"] == "x":
        d = f"the publicly available record of X post {item['ref']}, retrieved from X's oEmbed and syndication services"
    elif item["method"] == "wayback-copy":
        d = f"the Internet Archive's snapshot of {item['url']}" + (f" ({m['wayback']})" if m.get("wayback") else "")
    else:
        d = f"the page or document published at {item['url']}"
    if m.get("title"):
        d += f' ("{m["title"]}")'
    return d


def stored_where(item):
    if item.get("_moved"):
        return ("stored it unaltered in a Supabase database and storage bucket (hosted by Supabase Inc.), copied it to a private, "
                "locked storage bucket (hosted by Backblaze, Inc.) where the copy was checked against the fingerprint, and from "
                f"{str(item['_moved'])[:10]} kept the file only in that locked bucket, with its record in the Supabase database")
    if (item.get("meta") or {}).get("stored") == "backblaze":
        return ("stored it unaltered in a private, locked storage bucket (hosted by Backblaze, Inc.) and recorded it in a "
                "Supabase database (hosted by Supabase Inc.)")
    return "stored it unaltered in a Supabase database and storage bucket (hosted by Supabase Inc.)"


def paragraphs(item, mirror, signer, checked_at, signed_at, key):
    """The certificate text: the template in docs/evidence.md, filled in. Returns (opening, [points], closing)."""
    cap = datetime.fromisoformat(item["captured_at"].replace("Z", "+00:00")).astimezone(timezone.utc)
    checked = checked_at.astimezone(NAIROBI).strftime("%-d %B %Y")
    opening = f"I, {signer['full_name']}, {signer['position']} of Community Media Trust, {signer['address']}, certify as follows."
    pts = [
        "I am responsible for the operation of the theluthi evidence archive, the system that produced the electronic record described below.",
        f"The record is {describe(item)}. It was captured automatically on {cap.strftime('%Y-%m-%d %H:%M:%S')} UTC and stored as file "
        f"[[{item['storage_path']}]], whose SHA-256 fingerprint is [[{item['content_sha256']}]]. It is entry {item['seq']} in the archive, "
        f"with chain hash [[{item['row_hash']}]].",
        "The record was produced by an automated process run on GitHub Actions servers, which retrieved the content over the internet and "
        f"{stored_where(item)}. The database rejects any change or deletion of archived entries, and links each entry to the one before it "
        "by a cryptographic hash.",
        f"Throughout the material period the system was operating properly. On {checked} the archive's integrity check was re-run over the "
        "whole archive and confirmed that this entry and the chain were unaltered, and the file's SHA-256 fingerprint was re-computed and "
        "matched. I reviewed the results of those checks before signing this certificate.",
    ]
    if mirror:
        pts.append(f"An independent copy is held by the Internet Archive at [[{mirror}]].")
    pts.append("The attached printout or file is a true reproduction of the record.")
    sig = (f"Signed electronically by {signer['full_name']} on {signed_at.astimezone(NAIROBI).strftime('%-d %B %Y')}. The signature, the "
           f"signing certificate (issued by {key.issuer_name}) and a trusted timestamp are embedded in this PDF; any change to the document "
           "after signing invalidates the signature.")
    return opening, pts, sig


def build_pdf(item, mirror, signer, checked_at, signed_at, key):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, ListFlowable, ListItem
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    serif, mono = "Times-Roman", "Courier"
    for name, f in (("DejaVuSerif", "/usr/share/fonts/truetype/dejavu/DejaVuSerif.ttf"), ("DejaVuSansMono", "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf")):
        if os.path.exists(f):
            try:
                pdfmetrics.registerFont(TTFont(name, f))
                serif, mono = (name, mono) if name == "DejaVuSerif" else (serif, name)
            except Exception:  # noqa: BLE001
                pass
    body = ParagraphStyle("b", fontName=serif, fontSize=11, leading=15.5)
    head = ParagraphStyle("h", parent=body, fontSize=14, leading=18, spaceAfter=10)
    small = ParagraphStyle("s", parent=body, fontSize=8.5, leading=11.5, textColor="#444444")
    warn = ParagraphStyle("w", parent=body, fontSize=11, textColor="#B00020", spaceAfter=8)

    def fmt(t):  # escape, then show [[...]] values in monospace so long hashes wrap
        out = html.escape(t, quote=False)
        while "[[" in out:
            a, rest = out.split("[[", 1)
            v, out2 = rest.split("]]", 1)
            out = a + f'<font name="{mono}" size="8.5">{v}</font>' + out2
        return out

    opening, pts, sig = paragraphs(item, mirror, signer, checked_at, signed_at, key)
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=22 * mm, rightMargin=22 * mm, topMargin=20 * mm, bottomMargin=48 * mm,
                            title=f"Certificate, archive item {item['seq']}", author=signer["full_name"],
                            subject="Certificate under section 106B(4) of the Evidence Act (Cap. 80)")
    flow = []
    if key.test:
        flow.append(Paragraph("TEST SIGNATURE. Signed with a test certificate to try the system. Not for use as evidence.", warn))
    flow += [Paragraph("Certificate under section 106B(4) of the Evidence Act (Cap. 80)", head), Paragraph(fmt(opening), body), Spacer(1, 6),
             ListFlowable([ListItem(Paragraph(fmt(p), ParagraphStyle("li", parent=body, spaceAfter=5)), leftIndent=18) for p in pts],
                         bulletType="1", bulletFormat="%s.", bulletFontName=serif, leftIndent=18),
             Spacer(1, 8), Paragraph("To the best of my knowledge and belief, the above is true.", body), Spacer(1, 8),
             Paragraph(fmt(sig), small), Spacer(1, 4),
             Paragraph(fmt(f"Archive item {item['seq']}. Prepared by the theluthi evidence archive. Have an advocate review it for the specific case before relying on it."), small)]
    doc.build(flow)
    return buf.getvalue()


def sign_pdf(pdf, key, signer_name, timestamper):
    from pyhanko.pdf_utils.incremental_writer import IncrementalPdfFileWriter
    from pyhanko.sign import signers, fields
    from pyhanko.stamp import TextStampStyle
    meta = signers.PdfSignatureMetadata(
        field_name="Signature", md_algorithm="sha256", subfilter=fields.SigSeedSubFilter.PADES,
        reason="Certificate under section 106B(4) of the Evidence Act (Cap. 80)", location="Nairobi, Kenya", name=signer_name,
        certify=True, docmdp_permissions=fields.MDPPerm.NO_CHANGES)
    w = IncrementalPdfFileWriter(io.BytesIO(pdf))
    last = int(w.root["/Pages"]["/Count"]) - 1
    style = TextStampStyle(stamp_text="Signed electronically by\n%(signer)s\n%(ts)s", border_width=1)
    out = signers.PdfSigner(meta, key.signer(), timestamper=timestamper, stamp_style=style,
                            new_field_spec=fields.SigFieldSpec("Signature", on_page=last, box=(62, 40, 330, 112))).sign_pdf(w)
    return out.getvalue()


def timestamper_from_env():
    from pyhanko.sign.timestamps import HTTPTimeStamper
    return HTTPTimeStamper(os.environ.get("TSA_URL") or DEFAULT_TSA, timeout=30)


# ---------- stages ----------
def check(db, batch):
    """Re-run the chain check and re-hash every item's file. The batch then waits for approval."""
    db.patch(f"cert_batches?id=eq.{batch['id']}&status=eq.requested", {"status": "checking"})
    seqs = batch.get("_seqs") or pending(db, batch["test"], TEST_BATCH_MAX if batch["test"] else BATCH_MAX)
    if not seqs:
        db.patch(f"cert_batches?id=eq.{batch['id']}", {"status": "cancelled", "detail": "Every item already has a certificate."})
        print(f"Batch {batch['id']}: nothing to certify.")
        return
    chain = db.verify_chain()
    chain_ok = bool(chain) and all(r["ok"] for r in chain.values())
    items = db.with_moved({r["seq"]: r for r in db.get(f"evidence_items?select={ITEM_COLS}&seq=in.({','.join(map(str, seqs))})")})
    report = []
    for s in seqs:
        it, v = items.get(s), chain.get(s)
        if not it or not v:
            report.append({"seq": s, "ok": False, "reason": "not found in the chain check"})
        elif not v["ok"]:
            report.append({"seq": s, "ok": False, "reason": "chain check failed: " + (v.get("reason") or "")})
        elif not it.get("storage_path"):
            report.append({"seq": s, "ok": False, "reason": "no stored file"})
        else:
            try:
                good = sha256(db.file(it)) == it["content_sha256"]
                report.append({"seq": s, "ok": good, **({} if good else {"reason": "file does not match its fingerprint"})})
            except Exception as e:  # noqa: BLE001
                report.append({"seq": s, "ok": False, "reason": "could not read the file: " + str(e)[:80]})
    ok = sum(r["ok"] for r in report)
    db.patch(f"cert_batches?id=eq.{batch['id']}", {
        "status": "ready", "checked_at": now().isoformat(),
        "report": {"chain_ok": chain_ok, "chain_items": len(chain), "items": report, "ok": ok, "bad": len(report) - ok}})
    print(f"Batch {batch['id']}: checked {len(report)} items, {ok} passed, {len(report) - ok} failed; whole chain ok: {chain_ok}.")


def sign(db, batch, key, timestamper, store_b2=True):
    """Sign the items that passed in an approved batch. Only the key owner's approvals are signed."""
    owner = (os.environ.get("SIGNER_EMAIL") or "").strip().lower()
    if not owner or (batch.get("approved_by") or "").lower() != owner:
        db.patch(f"cert_batches?id=eq.{batch['id']}", {"status": "failed", "detail": "Approved by someone other than the key's owner (SIGNER_EMAIL)."})
        print(f"Batch {batch['id']}: approver is not the key's owner; not signed.")
        return False
    if key.not_after < now():
        db.patch(f"cert_batches?id=eq.{batch['id']}", {"status": "failed", "detail": "The signing certificate has expired."})
        print(f"Batch {batch['id']}: signing certificate expired.")
        return False
    if key.test != batch["test"]:
        db.patch(f"cert_batches?id=eq.{batch['id']}", {"status": "failed", "detail": "The signing certificate changed after this batch was checked. Check again."})
        print(f"Batch {batch['id']}: the signing key changed since the check.")
        return False
    prof = db.get(f"signer_profiles?select=*&email=eq.{urllib.parse.quote(owner)}&can_sign=is.true")
    if not prof or len(prof[0]["full_name"]) < 3:
        db.patch(f"cert_batches?id=eq.{batch['id']}", {"status": "failed", "detail": "The signer's name, position and address are missing."})
        print(f"Batch {batch['id']}: signer details missing.")
        return False
    signer = prof[0]
    db.patch(f"cert_batches?id=eq.{batch['id']}&status=eq.approved", {"status": "signing"})
    passed = [r["seq"] for r in batch["report"]["items"] if r["ok"]]
    chain = db.verify_chain()   # one last look: never sign an item that has failed since the check
    items = db.with_moved({r["seq"]: r for r in db.get(f"evidence_items?select={ITEM_COLS}&seq=in.({','.join(map(str, passed))})")})
    mirrors = {}
    for m in db.get(f"evidence_mirrors?select=evidence_seq,mirror_url&evidence_seq=in.({','.join(map(str, passed))})&order=id"):
        mirrors.setdefault(m["evidence_seq"], m["mirror_url"])
    checked_at = datetime.fromisoformat(batch["checked_at"].replace("Z", "+00:00"))
    done, skipped = 0, 0
    for s in passed:
        if not chain.get(s, {}).get("ok") or s not in items:
            skipped += 1
            continue
        signed_at = now()
        pdf = sign_pdf(build_pdf(items[s], mirrors.get(s), signer, checked_at, signed_at, key), key, signer["full_name"], timestamper)
        digest = sha256(pdf)
        path = f"certificates/{s}/{signed_at.strftime('%Y%m%dT%H%M%S')}-{digest[:12]}.pdf"
        db.upload(path, pdf, "application/pdf")
        if store_b2:
            A.save_to_b2(path, pdf, digest, "application/pdf")   # a locked copy, when Backblaze is set up
        db.post("evidence_certificates", {
            "evidence_seq": s, "batch_id": batch["id"], "signer_email": owner, "signer_name": signer["full_name"],
            "signer_position": signer["position"], "checked_at": batch["checked_at"], "signed_at": signed_at.isoformat(),
            "pdf_path": path, "pdf_sha256": digest, "cert_subject": key.subject, "cert_issuer": key.issuer, "cert_sha256": key.sha256,
            "timestamped": timestamper is not None, "test": key.test}, prefer="return=minimal")
        done += 1
    db.patch(f"cert_batches?id=eq.{batch['id']}", {"status": "signed", "signed_at": now().isoformat(), "signed_count": done,
                                                    "detail": f"{skipped} item(s) failed the final check and were not signed." if skipped else None})
    print(f"Batch {batch['id']}: signed {done} certificates{f', skipped {skipped}' if skipped else ''}{' (TEST certificate)' if key.test else ''}.")
    return True


def run(db, key, timestamper, prepare=True):
    latest = db.get("cert_batches?select=*&order=id.desc&limit=1")
    b = latest[0] if latest else None
    if b and b["status"] in ("approved", "signing"):   # 'signing' left over from a run that stopped part way
        if b["status"] == "signing":
            print(f"Batch {b['id']} stopped part way through; marking it failed. Items already signed keep their certificates.")
            db.patch(f"cert_batches?id=eq.{b['id']}", {"status": "failed", "detail": "The signing run stopped part way. Select Check again for the rest."})
            b = None
        elif key is None:
            db.patch(f"cert_batches?id=eq.{b['id']}", {"status": "failed", "detail": "No signing certificate has been added yet."})
            print("No signing certificate configured; cannot sign.")
            return "no key"
        else:
            sign(db, b, key, timestamper)
            b = None
            if key.test:
                return "signed (test)"
            prepare = True   # carry straight on with the next batch, so the signer can approve it soon
    if b and b["status"] == "requested":
        b["test"] = bool(key and key.test)
        db.patch(f"cert_batches?id=eq.{b['id']}", {"test": b["test"]})
        check(db, b)
        return "checked"
    if b and b["status"] in ("checking", "ready"):
        stale = b["status"] == "ready" and datetime.fromisoformat(b["checked_at"].replace("Z", "+00:00")) < now() - timedelta(hours=20)
        if b["status"] == "checking" or stale:   # a check that stopped part way, or one too old to approve: run it again
            db.patch(f"cert_batches?id=eq.{b['id']}", {"status": "requested"})
            b["status"] = "requested"
            check(db, b)
        return "waiting for approval"
    if prepare and key is not None and not key.test:
        seqs = pending(db, False, BATCH_MAX)
        if seqs:
            nb = db.post("cert_batches", {"requested_by": "system", "test": False})[0]
            nb["_seqs"] = seqs
            check(db, nb)
            return "checked"
    print("Nothing to do.")
    return "idle"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-prepare", action="store_true")
    ap.add_argument("--make-test-key")
    ap.add_argument("--name", default="Test Signer")
    ap.add_argument("--check-key")
    a = ap.parse_args()
    if a.make_test_key:
        return make_test_key(a.make_test_key, a.name)
    if a.check_key:
        return check_key(a.check_key)
    base, svc = os.environ.get("SUPABASE_URL"), os.environ.get("SUPABASE_SERVICE_KEY")
    if not base or not svc:
        raise SystemExit("SUPABASE_URL and SUPABASE_SERVICE_KEY are needed")
    db = DB(base, svc)
    try:
        key = Key.from_env()
    except KeyProblem as e:
        # Say so in the admin app instead of leaving a batch waiting, then fail the run so Health shows it.
        open_ = db.get("cert_batches?select=id,status&status=in.(requested,checking,approved,signing)&order=id.desc&limit=1")
        if open_:
            db.patch(f"cert_batches?id=eq.{open_[0]['id']}", {"status": "failed", "detail": str(e)})
        raise SystemExit(str(e))
    if key:
        print(f"Signing certificate: {'TEST (self-issued)' if key.test else 'issued by a certification provider'}, valid until {key.not_after:%Y-%m-%d}.")
    else:
        print("No signing certificate added yet: checks run, nothing is signed.")
    print("Result:", run(db, key, timestamper_from_env() if key else None, prepare=not a.no_prepare))


if __name__ == "__main__":
    main()
