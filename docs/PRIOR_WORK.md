# Prior work

Related studies, tools and City reports. Add to this when new ones turn up.

## City of Edmonton

- **Growth monitoring / net new dwellings reports.** Yearly share of new units in the redeveloping area vs developing area, tracked against the City Plan's 50% infill target (interim 32% at 1.25M people). The 2025 report puts infill at 43% of that year's growth and says nodes and corridors need a bigger share. Gap this project fills: station areas specifically, parcel-level, yearly series, public map.
  - https://www.edmonton.ca/city_government/urban_planning_and_design/growth-analysis
  - https://www.edmonton.ca/sites/default/files/public-files/documents/2025-approved-net-new-dwellings-report.pdf
- **Property assessment map** (total assessed value, not per hectare), covered by CTV: https://edmonton.ctvnews.ca/how-much-is-your-place-worth-heat-map-shows-edmonton-property-value-assessments-1.6962124
- **Tax rates:** https://www.edmonton.ca/sites/default/files/public-files/COE_Historical_Tax_Rates.pdf (2022–2026); archived versions and the 2020/2021 bylaws cover 2012–2021 (sources per row in `data/reference/tax_rates.csv`).

## Property tax exemptions (why "tax at full rates" overstates)

Checked against the source text on 2026-12-08:

- **Municipal Government Act, RSA 2000 c M-26** (King's Printer consolidation, https://kings-printer.alberta.ca/documents/Acts/m26.pdf):
  - s.362(1)(a): Crown (Alberta or Canada) property is exempt.
  - s.362(1)(d): property "used in connection with educational purposes" held by a university's board of governors under the Post-secondary Learning Act is exempt, **other than student dormitories**.
  - s.362(1)(e): property used for hospital purposes by a Crown-funded hospital operator is exempt.
  - s.363(1)(d) and (3): student dormitories are exempt by default, but council may make them taxable by bylaw.
- **City of Edmonton, *Property Tax Exemption and Relief* discussion paper** (https://www.edmonton.ca/sites/default/files/public-files/documents/TaxExemptionAndRelief_DiscussionPaper.pdf):
  - About **$20B of tax-exempt assessment in 2017**, worth over $300M in municipal tax at 2017 rates.
  - Bylaw 11644 (1997) keeps student dormitories taxable.
  - Before 2005, commercial and retail space on the U of A campus was taxable; a cafeteria exemption case followed.
- How this fits the atlas: in 2020–2021 the open data's assessed value is about $13B above the City's taxable total, and computed tax at full rates is 12–13% above the actual levy. So the open data includes much of the exempt property, but probably not all of the ~$20B.
- **City of Edmonton, *Tax Exemptions and Relief*** (https://www.edmonton.ca/residential_neighbourhoods/property_tax_assessment/tax-exemptions-relief, read 2026-12-08):
  - Exemptions may cover property held by charitable non-profits, religious bodies, schools/colleges/universities, hospitals and health-region facilities, and community associations.
  - Property owned by other orders of government is exempt and handled through grants in lieu of taxes. So federal and provincial land shows up in the assessment data but pays no City tax; the City gets a grant instead, which this atlas doesn't count.
  - "Held" includes owning the property or holding it under a lease, licence or permit.
- ***Governors of the University of Alberta v Edmonton (City)*, 2022 ABKB 725** (read via the QUT case summary, December 2022; full text on CanLII):
  - A closed U of A residence licensed to the Edmonton Police Service for tactical training was ruled **taxable**.
  - The court held that the "educational purposes" in s.362(1)(d) must be the university's own. A third party's use of university land doesn't qualify.
  - For the atlas: not all land the U of A owns is exempt, so zoning-based flags like `likely_exempt_share_2023` are approximate.
- **Alberta Municipal Affairs, *A Guide to Property Tax Exemptions in Alberta* (2005)** (open.alberta.ca, read 2026-12-08):
  - Post-secondary property is exempt when owned or leased by the institution, except student dormitories.
  - Crown hospitals and non-profit hospitals are exempt; private hospitals are taxable.
  - The Province pays grants in place of tax for its property, and the federal government under the *Payment in Lieu of Taxes Act*.
  - It is from 2005, so the MGA text above takes precedence where they differ.
- **Community Organization Property Tax Exemption Regulation, Alta Reg 281/1998** (King's Printer consolidation current to 2026-01-01, read 2026-12-08):
  - Sets the tests for non-profit exemptions under MGA s.362(1)(n): who holds the property, whether its use is restricted, and liquor or gaming licences.
  - s.18: retail space inside an exempt non-profit facility is exempt only if the non-profit runs it and uses the income for the facility.
  - For the atlas: non-profit exemptions are scattered and can't be flagged from zoning, which is another reason the computed tax runs above the City's actual levy.

## Value per acre / tax per hectare

- "Value per acre" analysis popularised by Urban3 (US and some Canadian cities). No Edmonton per-hectare study found in a first search (2026-12-08). Check again before publishing.

## To look for

- Transit-oriented development and land value studies for Calgary CTrain, Waterloo ION, Ottawa Confederation Line (for the optional causal appendix).
- Edmonton TOD guidelines and station-area plans (context for the VLW baseline).
