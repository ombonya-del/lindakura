# ID gate (pipeline stage 1)

The ID gate sits alongside the **ID cards integrity index** (data/baseline.json, area `id`, value 28), which measures the
national gap: about 25.0 million registered against 34.9 million ID holders. The ID gate breaks the problem down by
county and age. Keep the uncollected-ID figure the same in both places (`ID_UNCOLLECTED` in index.html and the
latest "Uncollected IDs" entry in baseline.json; 557,930 in November 2026).

The hub's pipeline now starts at stage 1, **Eligible → holding an ID**. You need a national ID to register, so the
panel `#idgate` on theluthi.org compares ID applications with youth voter registration, county by county.

## Rebuilding the numbers

```
git clone https://github.com/Shelmith-Kariuki/rKenyaCensus /tmp/kc     # 2019 census tables (.rda)
pip install pyreadr
python3 scripts/id_index.py /tmp/kc/rKenyaCensus/data data/id_index.json
```

Then copy the county rows into the inline `IDX` constant in index.html (search `const IDX=`).

## Measures

- **Young adults registered** = IEBC registered voters aged 18–35 (December 2026) ÷ 2019 census residents aged 11–28.
- **Older adults registered** = registered 36+ ÷ census residents aged 29+.
- **Youth gap** = young rate ÷ older rate in the same county. Census errors affecting all ages cancel, so this is the
  sturdiest county measure (the 2019 count in Mandera, Wajir and Garissa is disputed in court).
- **Youth share** = registered 18–35 ÷ all registered (the figure ELOG and most infographics show). It mirrors age
  structure, not coverage: Mandera has the youngest register and one of the lowest coverage rates.
- **IDs** (KNBS 2025 Statistical Abstract, Table 17.13, all 47 counties, 2020–2024, in
  data/knbs_id_county_2020_2024.csv): applications 2024 per young person, change 2022→2024, production rate (produced ÷
  applications, 2021–24) and collection rate (collected ÷ produced, 2021–24). The two rates use KNBS figures only.
- **Take-up since 2022** = new voters since the 2022 election ÷ adults not registered in 2022.

Findings that hold up: collection tracks youth registration (0.40) and the youth gap (0.37); applications per young
person barely do (0.20); the production rate not at all. Northern applications rose sharply in 2022–2024 (Wajir +120%,
Garissa +88%, Marsabit +72%, Mandera +62%) while national applications fell 16%, before vetting ended on 5 February
2025. County press figures for 2025 (The Star, May 2026) are not used: they conflict with KNBS's 2024 series.

## The selective-issuance claim

Opposition leaders allege that IDs are delayed in Mt Kenya, Western, Kisii, Ukambani and Nairobi and fast-tracked in
the Rift Valley; the government denies it. `scripts/id_index.py` tests what public data allows, with groups that
follow the regions the claim names (`NAMED`, `RIFT_CORE`, `NYANZA`):

- KNBS 2021–2024: no shortfall in the named counties. Applications per young person 0.87 against 0.77 (2024);
  production rate 100% against 98%; collection rate 93% against 89%. The allegations concern 2026, after this data.
- Take-up since 2022 (new voters ÷ adults unregistered in 2022): 28% named against 42% Rift core, but Nyanza 39–51%
  and several named counties close to the Rift. Registration at rural homes flatters home counties.
- Not testable with public data: 2025–2026 county figures and waiting times. The ATI request asks for
  both (items 2, 3 and 5). Until it is answered, present the claim and the denial side by side, with no verdict.

## Sources

- IEBC register by county and age, 8 December 2026 (iebc.or.ke), also published in ELOG's Voter Registration
  Observatory (elog.or.ke/iebc-2026-ecvr-data), the usual source of youth-share graphics. Linked from the panel.

- KNBS 2025 Statistical Abstract, Table 17.13 (National Registration Bureau): IDs by county, 2020–2024.
- KNBS Facts and Figures 2026, Table 55: national applications, produced and collected, 2021–2025 (2025 provisional).
- IEBC register, December 2026, and 2022 register by constituency; KNBS 2019 Census (rKenyaCensus).

## Limits (say these on air and in print)

- County ID figures end in 2024 (2024 provisional); one card can be applied for, produced and collected in different years.
- Registration rates use the 2019 census as a base; migration since 2019 and registering at a rural home shift them.
- Correlations across counties are links, not proof of cause.

## To complete

- KNBS county ID figures for 2025, when the next Statistical Abstract is published.
- The Access to Information request to the State Department for Immigration and Citizen Services: monthly figures by
  age, sex and county. Once sent, change "is requesting" to "has requested" in index.html; once answered, add the data.
- The Chanzo desk carries a suggested debate segment on these findings (migration 20261222140000).

## Fact-check: the youth-share graphic

A graphic shared on X on 22 December 2026 ("Kenya's youth voter registration by county") credits IEBC, KNBS and ELOG.
Rated MISLEADING (supabase/seed/fact_check_youth_share_graphic.sql): most youth shares match IEBC's register, but some
figures don't (Garissa, the five lowest, the 2026 drive figures), and youth share is not registration coverage.
The account is not named in the fact-check.
