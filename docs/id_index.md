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
- **ID applications 2025** per young person (census) and per 1,000 registered voters (no census). They point in
  opposite directions against registration, so the hub makes no causal claim about IDs and registration.

2025 is the first full year after the presidential proclamation of 5 February 2025 ended extra vetting in border
counties. Applications there rose (the government reports 600,000+ since), but registration lags at every age in
the north.

## The selective-issuance claim

Opposition leaders allege that IDs are delayed in Mt Kenya, Western, Kisii, Ukambani and Nairobi and fast-tracked in
the Rift Valley; the government denies it. `scripts/id_index.py` tests what public data allows, with groups that
follow the regions the claim names (`NAMED`, `RIFT_CORE`, `NYANZA`):

- 2025 ID applications per young person: no shortfall in the named counties (median 0.99 against 0.92).
- Take-up since 2022 (new voters ÷ adults unregistered in 2022): 28% named against 42% Rift core, but Nyanza 39–51%
  and several named counties close to the Rift. Registration at rural homes flatters home counties.
- Not testable with public data: waiting times and cards produced or collected by county. The ATI request asks for
  both (items 2, 3 and 5). Until it is answered, present the claim and the denial side by side, with no verdict.

## Sources

- KNBS Economic Survey 2026, via The Star (6 May 2026): 2025 ID applications for 38 counties.
- KNBS Facts and Figures, Table 55: national applications, cards produced and collected, 2021–2025 (2025 provisional).
- IEBC register, December 2026; KNBS 2019 Census (rKenyaCensus).

## Limits (say these on air and in print)

- The 38 published counties add up to about 77% of the national total, so county figures are a relative index.
- Nine counties have no published 2025 figure: Mandera, Narok, Kajiado, Kericho, Bomet, Vihiga, Busia, Siaya, Migori.
- One year of data; applications are not cards issued; migration since 2019 shifts the base.
- Correlations across counties are links, not proof of cause; the ID-application link flips sign with the denominator.

## To complete

- KNBS Economic Survey Chapter 17 (xlsx): produced and collected by county, and the nine missing counties.
- The Access to Information request to the State Department for Immigration and Citizen Services: monthly figures by
  age, sex and county. Once sent, change "is requesting" to "has requested" in index.html; once answered, add the data.
- The Chanzo desk carries a suggested debate segment on these findings (migration 20261222140000).
