# Evidence archive

Posts, articles and notices that the Electoral Watch flags are often deleted once they draw
attention. The evidence archive keeps a copy of each one, taken as soon as it is flagged, in a
form that can be produced later: to NCIC, the police, IEBC, a platform, or a court hearing an
election petition.

## What is captured

| Kind | What | When | How |
| --- | --- | --- | --- |
| `x` | Every post in `x_watch_items` (the ElectionWatch folder) | Within 30 minutes of being added | X's public oEmbed record (text, author, date) and syndication record (counts, media links), stored as received |
| `radar` | Every radar news item, all categories, last 30 days | Every 30 minutes | The article page itself (Google News links are followed to the publisher) |
| `gazette` | Notices found by the gazette watch | Every 30 minutes | The PDF |
| `source` | Reports and articles behind the baseline indices (`data/baseline.json`) and the resource library | First run, then re-checked monthly | The page or PDF; a changed page is stored as a new version, so edits and takedowns show |
| `manual` | Any link someone reports (TikTok, Facebook, WhatsApp channel, a website) | On demand | The page as served |

If a site blocks our download (some news sites refuse automated requests) or a post is already
gone, the archive takes the Wayback Machine's copy instead, stored with method `wayback-copy` and
the snapshot link in `meta`. If no snapshot exists yet, it asks for one and tries again on the
next run.

Every URL is also submitted to the Internet Archive's Wayback Machine, so an independent copy
exists outside our control. Its link is recorded in `evidence_mirrors`.

## Why it holds up

- **Byte-for-byte copies.** Each capture is stored unchanged in the private storage bucket
  `evidence`, with its SHA-256 fingerprint in `evidence_items`. Re-hashing the file later proves
  it hasn't changed.
- **Server time.** The capture time is set by the database clock, never by whoever submits it.
- **Append-only.** The database refuses any update, delete or truncate on the archive tables,
  and the bucket allows no overwrite or delete through the API.
- **Hash chain.** Each row's `row_hash` covers the row before it. Editing or removing any row
  breaks the chain from that point. Run `select * from evidence_verify();` in the SQL editor:
  every row should say `ok = true`.
- **Public anchor.** Once a day the chain head (item count and latest hash, no content) is
  committed to `data/evidence_head.json` in the public repository. Git and GitHub date that
  commit, so anyone can later confirm the archive held at least those items on that day.
- **Independent copy.** The Wayback Machine snapshot is held by a third party.

Remaining risk: someone with the Supabase database owner password could switch off the
triggers. The daily anchor and the Wayback copies would still expose that. Keep the owner
password with two people at most, and turn on Supabase's daily backups.

- **Older files moved to Backblaze only (30 December 2026).** To stay within Supabase's free storage, files captured
  before 8 December (radar, Gazette, source and X captures) are kept only in their locked Backblaze copy: Actions →
  **Evidence move** (`scripts/evidence_move.py`) checks each copy's fingerprint and its lock (until 31 December 2028),
  records the move in `evidence_moved` (append-only) and only then removes the Supabase copy. The archive's records and
  hash chain are unchanged. The admin app and the certificate signer read those files from Backblaze, and certificates
  for them say where the file was kept and from when. Reports and certificates stay in Supabase.
- **Locked files.** Since 8 December 2026 new files are saved straight to a private Backblaze B2 bucket
  (`meta.stored = backblaze`), downloaded back and checked against their fingerprint, then locked (Object Lock, governance mode)
  until 31 December 2028 (`scripts/offsite_copy.py`). If Backblaze is unavailable the file goes to Supabase and is copied on
  the next run. Files captured earlier are in both places. The bucket's `_manifest/verified.json` lists every
  proven copy.

## Privacy and access

The archive holds full post text and handles, including small accounts that the public
dashboards withhold. So it is private:

- Only emails in `x_watch_editors` can read it; nothing in it is shown on theluthi.org.
- It is kept for evidence only: incident referrals, platform reports, NCIC and police
  complaints, and election petitions. Lawful basis: establishing and defending legal claims
  and the public interest in free and fair elections (Data Protection Act, 2019). Record
  this in the DPIA.
- Retention: until petitions from the 2027 election are finally determined, then reviewed.
  Don't delete earlier. Deleting means a documented decision and a database-owner action.
- Share copies only with a named recipient for a named purpose, and log it (see below).

## Day to day

- **Nothing to do for normal runs.** The workflow `.github/workflows/evidence-archive.yml` runs
  every 30 minutes.
- **Capture a reported link:** GitHub → Actions → Evidence archive → Run workflow, paste the URL
  and a short label. Or run locally:
  `SUPABASE_URL=… SUPABASE_SERVICE_KEY=… python3 scripts/archive_evidence.py --url <link> --label "<label>"`
- **Failed captures** are listed in the run log ("could not be fetched"). Most are retried through
  the Wayback Machine on the next run. A post that was deleted before we reached it and never
  archived by anyone has only the ElectionWatch summary as its record.
- **Items stored as `wayback-copy`**: in the certificate, describe the record as retrieved from
  the Internet Archive's snapshot (give its link and date) rather than from the original site.
- **Faster Wayback saves:** create a free archive.org account, get its S3 keys
  (archive.org/account/s3.php) and add them as repository secrets `ARCHIVE_ORG_ACCESS` and
  `ARCHIVE_ORG_SECRET`.

## Producing an item as evidence

1. In the admin app, open **Archive** and find the item.
2. Select **Signed certificate** to download its signed PDF (the app checks the file against its
   recorded fingerprint first). If it has none yet, see "Signed certificates" below, or use
   **Draft certificate** and sign by hand.
3. Select **Download** for the captured file, and **Check file** to confirm its fingerprint.
4. Select **Log a copy sent** and record who it went to and why. The log is server-dated and can't be
   changed afterwards (table `evidence_exports`).
5. For a court, also find the first `data/evidence_head.json` commit dated after `captured_at` whose
   `last_seq` is at least `seq`, and have an advocate check the certificate for the specific case.

## Signed certificates

Every archive item gets its own certificate under section 106B(4) of the Evidence Act, signed
electronically by the person responsible for the archive. The text is the template below.

**How a batch is signed**

1. Every morning at 07:29 the workflow `.github/workflows/evidence-certificates.yml`
   (`scripts/sign_certificates.py`) takes up to 300 items that have no signed certificate, oldest
   first. It re-runs the chain check over the whole archive and re-hashes each item's file.
   An editor can also select **Check the next items** in the Archive tab.
2. The result waits in the Archive tab: how many passed, and which didn't and why.
3. The signer reads it, ticks the confirmation and selects **Sign**. That one approval signs the
   whole batch. Only the signer can approve, only while the check is under a day old, and never
   when the chain check found a problem.
4. The workflow builds one PDF per item that passed, signs it (PAdES certification signature, which
   locks the document, with an RFC 3161 timestamp from DigiCert's timestamp service, or `TSA_URL`)
   and stores it in the private bucket under `certificates/<seq>/`, with a locked Backblaze copy.
   Each one is recorded in `evidence_certificates`, which can't be changed or deleted. It then checks
   the next batch straight away, so the archive's backlog is cleared one approval at a time.

**Older items.** Items captured before signing started go through the same batches, oldest first.
Their certificates are dated the day they are signed and say when the check ran. They are never
backdated to the capture date, which would make them false.

**A failed item** is not signed. A file that no longer matches its fingerprint, or a broken chain,
means something is wrong: don't sign, and ask Claude to look.

**Test certificates.** A self-issued certificate lets you try everything before the real one arrives:
`python3 scripts/sign_certificates.py --make-test-key test.p12 --name "Your Name"`. Its batches hold at
most 5 items, are only made when someone asks, and every PDF says TEST. When the real certificate is
added, every item is signed again for real; test certificates don't count.

### Setting up the signer (once)

1. **Get a signing certificate.** Ask one of the e-certification service providers licensed by the
   Communications Authority of Kenya (the current list is at
   https://ke-cirt.go.ke/licensed-accredited-e-csps/) for a personal document-signing certificate in
   the signer's name, delivered as a **PKCS#12 file (.p12 or .pfx) with its password**, not only on a
   USB token, because it has to work on GitHub's servers. Ask them to confirm it counts as an advanced
   electronic signature under the Kenya Information and Communications Act.
2. **Name the signer** in Supabase → SQL editor:
   `insert into signer_profiles (email, can_sign) values ('signer@…', true) on conflict (email) do update set can_sign = true;`
   The signer then opens the Archive tab and fills in their full name, position and address.
3. **Add the repository secrets** (GitHub → Settings → Secrets and variables → Actions):
   `SIGNING_P12_B64` (the output of `base64 -i certificate.p12`), `SIGNING_P12_PASSWORD`, and
   `SIGNER_EMAIL` (the same address as in step 2). The workflow signs only batches approved by
   `SIGNER_EMAIL`.
4. Apply `supabase/migrations/20261214120000_evidence_certificates.sql` (`supabase db push`).

The key lives in GitHub's encrypted secrets and is only read by this workflow, whose log prints
counts and item numbers only. Anyone who can change the repository's workflows could misuse it, so
keep write access to the repository to as few people as possible. When the certificate is renewed,
replace the two secrets. An expired certificate stops signing.

### Certificate template (Evidence Act, section 106B(4))

> I, [full name], [position] of Community Media Trust, [address], certify as follows.
>
> 1. I am responsible for the operation of the theluthi evidence archive, the system that
>    produced the electronic record described below.
> 2. The record is [description, e.g. "the publicly available record of X post 2126…, retrieved
>    from X's oEmbed and syndication services"], originally located at [URL]. It was captured
>    automatically on [captured_at, UTC] and stored as file [storage_path], whose SHA-256
>    fingerprint is [content_sha256]. It is entry [seq] in the archive, with chain hash
>    [row_hash].
> 3. The record was produced by an automated process run on GitHub Actions servers, which
>    retrieved the content over the internet and stored it unaltered in a Supabase database and
>    storage bucket (hosted by Supabase Inc.). The database rejects any change or deletion of
>    archived entries, and links each entry to the one before it by a cryptographic hash.
> 4. Throughout the material period the system was operating properly. [Or describe any
>    interruption and why it does not affect the record.] On [date] the archive's integrity check
>    was re-run over the whole archive and confirmed that this entry and the chain were unaltered,
>    and the file's SHA-256 fingerprint was re-computed and matched. I reviewed the results of
>    those checks before signing this certificate.
> 5. An independent copy is held by the Internet Archive at [Wayback link].
> 6. The attached printout or file is a true reproduction of the record.
>
> To the best of my knowledge and belief, the above is true.
>
> Signed: ______________  Date: ______________
>
> (Signed certificates replace the last line with a statement that the PDF is signed
> electronically, with the signing certificate and a trusted timestamp embedded.)

## Files

- `supabase/migrations/20261130000000_evidence_archive.sql`: tables, triggers, chain
  check, private bucket and policies.
- `scripts/archive_evidence.py`: the capture script.
- `.github/workflows/evidence-archive.yml`: schedule, manual runs, daily anchor.
- `tests/test_evidence.py`: tests.
- `supabase/migrations/20261214120000_evidence_certificates.sql`: signer, batches, signed
  certificates and the export log.
- `scripts/sign_certificates.py`, `.github/workflows/evidence-certificates.yml`: checking and signing.
- `tests/test_certificates.py`: the whole cycle, including validating a signed PDF.
