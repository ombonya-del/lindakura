# Credits and sources

`data/credits.json` lists every organisation, institution, show and newsroom whose work the·lu·thi, LindaKura
Electoral Watch, KuraMaisha and Chanzo? rely on: what we use from each, the web addresses we link to, and our policy
on using other people's work. The page opens from "Credits and sources" in the footer (every view), from the Chanzo?
tab in KuraMaisha, and at theluthi.org/#credits. English and Kiswahili headings and policy; entries in English.

## Keeping it complete

`tests/test_credits.py` fails when a source cited in hand-written content (index.html, data/baseline.json,
data/narratives.json, the Chanzo desk sources, supabase/seed/*.sql) or a fact-check feed or desk source is not
credited. Add the organisation (or its web address to an existing entry) and update `updated`.

## Chanzo?

Every drafted episode opens its OUTRO with "Today's sources: …", built from the claims' evidence links and the debate
point's source (`source_names` and `add_credits` in scripts/chanzo_episode.py). Editors can edit the line like any
other. Episode 1 carries its own, written by hand.
