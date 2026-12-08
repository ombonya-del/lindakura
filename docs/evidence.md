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

1. In Supabase → Table Editor → `evidence_items`, find the row (filter `ref` by X post id, or
   `url`). Note `seq`, `captured_at`, `content_sha256`, `row_hash` and `storage_path`.
2. Run `select * from evidence_verify();` and save the result.
3. Download the file from Storage → `evidence` → `storage_path`. Check its fingerprint:
   `shasum -a 256 <file>` must equal `content_sha256`.
4. Find its Wayback link in `evidence_mirrors` (`evidence_seq` = `seq`).
5. Find the first `data/evidence_head.json` commit dated after `captured_at` whose `last_seq` is
   at least `seq`.
6. Log the export: date, item `seq`, recipient, purpose, who sent it.
7. Attach a certificate under section 106B(4) of the Evidence Act (Cap. 80), signed by the
   person responsible for the archive. Use the template below. Have an advocate check it for
   the specific case.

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
>    interruption and why it does not affect the record.] On [date] I re-ran the archive's
>    integrity check, which confirmed the entry and the chain were unaltered, and I re-computed
>    the file's SHA-256 fingerprint, which matched.
> 5. An independent copy is held by the Internet Archive at [Wayback link].
> 6. The attached printout or file is a true reproduction of the record.
>
> To the best of my knowledge and belief, the above is true.
>
> Signed: ______________  Date: ______________

## Files

- `supabase/migrations/20261130000000_evidence_archive.sql`: tables, triggers, chain
  check, private bucket and policies.
- `scripts/archive_evidence.py`: the capture script.
- `.github/workflows/evidence-archive.yml`: schedule, manual runs, daily anchor.
- `tests/test_evidence.py`: tests.
