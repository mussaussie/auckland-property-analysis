# Metric Rules: Auckland Property Analysis

The single reference for every number the Streamlit dashboard shows and the AI agent quotes. Each metric has one canonical
column, source, geography, period, sample rule and caveat. `METHODOLOGY.md` explains how and why; this file says **what to
show and what to say**.

Last updated: 18 November 2026 (after the 17 Nov review rounds; HUD sale prices, mosque distance, playgrounds, parks and the File 8 rent forecast added). Pre-review outputs: `before_review_2026-11-17/`.

## Rules of use

For dashboard rental matches, use at least three published quarters in addition to the bond-count and price-stability checks.
The figure is an average over the available quarters, not a pooled median over the full year. Historical notebook flags may apply
only the original count and stability tests.

Bedroom-order check (12 Dec 2026, dashboard and agent, `search.flag_bed_order`): a home's rent is also withheld when it is more than 5% below
the rent of a smaller home (2 or more bedrooms) of the same type in the same area whose figure passes. Such a figure covers different
homes (e.g. Auckland Central 4-bed apartment $285 from 33 bonds in one rent area, against the 2-bed $584). One-bedroom figures are not
used as the baseline (Tenancy Services warns their bedroom counts are misrecorded). It withholds 1 Auckland suburb cell and 4 SA2 cells;
none in Christchurch or Wellington. Every rent table gives the rule each figure passed or failed. Tenancy Services' market rent tool
uses its own areas and the latest 6 months, so it can publish a figure this project withholds; never present the two as the same figure.

1. **Read numbers from the clean CSVs in `data/clean/`, never from notebooks or memory.** Join on `sa2_code`.
2. **Quote a metric with its label and caveat from this file.** For example, "gross yield (2024 CV proxy)", never just "yield".
3. **Respect the flags.** Show flagged values with their badge; do not silently drop them or present them as clean.
4. **Count rent areas, not SA2s,** when saying how many independent rent observations a result rests on (`rent_source_sa2`).
5. **If a metric is not in this file, the data does not have it.** Say so rather than estimating (see "Not in the data").
6. Auckland-wide figures come from the "Auckland headline figures" table, not from averaging SA2 columns.

## Data vintages

| Source | What | Period used | Geography |
|---|---|---|---|
| Stats NZ 2023 Census | Population, households, income, tenure, religion, ethnicity, census rent paid | Census night, 7 March 2023 (also 2013, 2018) | SA2 2023 |
| MBIE / Tenancy Services bond data | New-tenancy rent, bonds lodged, active, closed | Quarterly to Jul–Sep 2026; monthly Auckland series Feb 1993 – Oct 2026 | SA2 2019, same as 2018 here (`rent_source_sa2`), Auckland |
| Auckland Council rating valuations | Capital value (CV), land value | 1 June 2021 and 1 May 2024 | Rating unit → SA2 |
| NZ Police victimisations | Recorded victimisations by type | Oct 2025 – Sep 2026 (latest 12 months) | Meshblock → SA2 |
| Ministry of Education schools directory | School locations, type, co-ed status | Downloaded Nov 2026 | Point |
| Auckland Transport GTFS | Public transport stop locations | Downloaded Nov 2026 | Point |
| HUD archived Urban Development dataset (`TA.csv`) | Median sale price, sales count, price index | Quarterly, 1993 Q1 to 2026 Q2 non-provisional; 2026 Q3 omitted from headline under the project’s low-volume rule | Auckland-wide (the ministry's separate local-board HPI is not used) |
| OpenStreetMap (Geofabrik NZ extract, ODbL) | GP practices (`gp_clinics_auckland.csv`, 328 points; 310 kept after the reviewed `gp_clinic_corrections.csv`, 18 specialist / non-GP entries dropped with reasons), halal food places (`halal_shops_auckland.csv`, 151, 17 butchers), public playgrounds (`playgrounds_auckland.csv`, 1,470) and parks (`parks_auckland.csv`, 3,320); main-chain supermarkets (`supermarkets_auckland.csv`, 124) and shopping centres (`shopping_centres_auckland.csv`, 33), extracted 24 Nov 2026 | Extract dated 17 Nov 2026 | Point |
| University of Otago NZDep2023 (CC BY 4.0) | Index of socioeconomic deprivation from nine 2023 Census variables; SA2 population-weighted average of SA1 scores (`nzdep2023_sa2.txt`, manual download) | 2023 Census | SA2 2023 |
| Mosque register (`mosques_verified.csv` + `mosques_osm_candidates.csv`) | 33 mosques: 6 verified from the user's 14-entry list, plus 27 OpenStreetMap Muslim places of worship (9 OSM features dropped: same site as a verified mosque, duplicate point, or institutional prayer room) | Verified 18 Nov 2026; OSM list reviewed by the user 24 Nov 2026 | Point: OpenStreetMap building or point; OSM can hold closed or moved sites and misses house or shop musallahs |

MBIE counts are randomly rounded to base 3 and suppressed below 5 bonds. Census counts are randomly rounded to base 3.

## Geography and keys

| Item | Rule |
|---|---|
| `sa2_code` | Stats NZ SA2 2023. 633 in Auckland. The join key for every file. SA2s are not suburbs: names are close, boundaries differ. |
| `rent_source_sa2` | The MBIE 2018 SA2 whose bond figures an SA2 uses. 527 distinct rent areas in File 2. |
| `flag_borrowed_rent` | SA2 shares its `rent_source_sa2` with another SA2 (142 SA2s). Badge: "Shares rent figures with a neighbouring area". |
| `analysis_ready` | Not non-residential and 100+ residents: 599 SA2s, 99.3% of residents. Rankings, correlations and maps use these only. |
| `flag_crime_hotspot` | `crime_per_1000_residents` > 300 (27 SA2s: malls, town centres, CBD). Crime rate not comparable; left out of the investment screen. |

## Suburb level (dashboard and chat default)

Built by `build_suburbs.py` from the SA2 files; keyed on `suburb_id` (LINZ NZ Suburbs and Localities). The dashboard and chat read these
through `search.load_data()` (`level="suburb"`, default; `"sa2"` for the SA2 areas), under the SA2 column names.

| Item | Rule |
|---|---|
| Suburb list (`suburb_list.csv`) | 295 inhabited LINZ suburbs and localities; 289 analysis-ready, 277 with rent. Each SA2 goes to the suburb holding most of its rating units (`sa2_to_suburb.csv`, reviewed overrides, 6 water SA2s excluded). |
| Coverage (`coverage`, `coverage_note`) | `own` (188), `parent` (37: own SA2s, one also stands in for a place without an SA2) or `borrowed` (70: no SA2 of its own; `coverage_source_sa2` / `coverage_source_name` name the parent SA2, `coverage_parent_suburb` its suburb). For a borrowed row say **"Wider-area estimate—covers neighbouring places"** and name the SA2: census, valuation, crime, rent, trend, community and forecast figures are the whole SA2's; facility counts are its own. Borrowed rows are searchable but listed apart from budget matches, never ranked or used in benchmarks. `flag_shared_rural_sa2` (107) marks borrowed rows and their parents. |
| Benchmarks | Every relative figure (crime thirds, percentiles, quick lists, Overview medians, map colours, screen ranks) uses independently represented rows only (`coverage` not borrowed; parents kept), then is applied to every row, so adding or removing a borrowed place cannot move another suburb's rating or rank (`build_suburbs.rate_crime`, release check). Overview CV median: −7.55% (with borrowed rows it would be −5.00%). |
| Counts in area (`*_in_area`) | Counted **inside the LINZ suburb boundary** the map shows (`build_suburbs.linz_facilities`, same point rules as File 3, `facilities.py`). The SA2 sums are kept as `*_in_assigned_sa2s` (they differ in 251 suburbs; GPs in 38). "None mapped" wording as for SA2s, with "this suburb". |
| Census shares | Summed counts over summed totals, never an average of SA2 percentages. Community shares (`suburb_community.csv`) the same; hub rule as File 7 (LQ ≥ 2 and 300+ people). |
| Medians (`*_approx`) | Age, income, census rent: population/household-weighted mean of SA2 medians. Say "approximate"; the census publishes no suburb median here. |
| Rent | Lodgement-weighted mean of MBIE rent-area medians, each rent area split by the suburb's share of its rented households; last 4 quarters. Say "approximate: MBIE publishes no suburb median". Sample check on the **source-area bonds** (full lodgements of the MBIE area(s) behind the figure, 30+) and steady price (max ≤ 1.5 × min quarter). The apportioned count (`lodged_bonds_4q_in_suburb`, "Est. bonds apportioned (estimate)") is an estimate, shown but not tested: the threshold was not redefined around it. Say "passes sample checks on N source-area bonds (about M apportioned to the suburb)", e.g. Tōtara Park 3-bed house: 45 source-area bonds, about 7.9 apportioned. For a borrowed place the apportioned count is its source SA2's share (Tōtara Park: Ormiston South East), so say so. |
| Rent sources (`suburb_rent_sources.csv`) | suburb_id × MBIE rent area: real MBIE id (`rent_source_sa2`), name, `own_sa2`, `share` (of the area's rented households), `source_lodged_4q`, `apportioned_lodged_4q`, `weight`. The set of ids is each suburb's rent key: Arkles Bay and Wade Heads share 114900, so they count as one distinct rent area. |
| Rent that fails checks | Thin (under 30 source-area bonds) or unstable: say "fails sample checks" beside the figure, with the bond count; never green, never "cheaper than most" or a rank. Example: Cornwallis $437 on 18 bonds, unstable. Typical rent is not an available listing. |
| Rent change baselines | `rent_{1,5,10}y_ago`, `boom_pa`, `cooling_pa` (`build_suburbs.rent_trends`): each past 4-quarter window needs 3+ published quarters, like current rent; otherwise the change is blank. |
| Shared rent | Shared MBIE rent series: `flag_shared_rent_area` (28 own-SA2 suburbs fed by a rent area that also feeds another suburb). Shared SA2 coverage is `coverage` above; keep the two apart. `flag_borrowed_rent` (127) = either. |
| Crime | Summed victimisations / summed residents; thirds from analysis-ready, non-hotspot suburbs with their own SA2s, applied to all rows (7 hotspots). Taking the borrowed rows out of the thresholds changed 19 independent suburbs' ratings (and 3 borrowed). |
| Nearest place | Straight-line distance from a point inside the LINZ suburb boundary (its representative point, not the centre), with the place's name. Al-Madinah and Zayed College distances the same way. Near a school is not in its enrolment zone. |
| Analysis boundary | `auckland_suburbs_analysis_map.geojson`: union of each suburb's assigned SA2s (a borrowed row gets its parent SA2). Map lab outlines it (amber) next to the LINZ boundary (black). |
| Stops within 800 m | Population-weighted average of the SA2 parts (`pt_stops_800m_avg`). |
| Deprivation | `nzdep2023_score_approx` = population-weighted mean of the SA2 scores; `nzdep2023_approx` = that score placed in the national SA2 deciles (`living.decile_cutoffs`); a suburb with one SA2 takes Otago's decile as published (whole-number scores on a cutoff sit in two deciles). Say "approximate". Single-SA2 suburbs reproduce the SA2 figure (release check). |
| Area type | File 3 type covering most of the suburb's residents (`area_type_share_pct` gives the share). |
| Screen (`suburb_screen.csv`) | File 4 method re-scored across suburbs: 200 in the universe, 167 ranked (13 more have a rent that fails the sample checks and are listed, not ranked). New development = population more than doubled and a shared rent area. Percentiles are relative to suburbs, so ranks differ from SA2 ranks. |
| Forecast (`suburb_rent_forecast.csv`) | File 8 Auckland-trend factors and bands applied to the suburb's rent now. Say it reuses the SA2 model's factors and error ranges: no suburb-level accuracy has been measured. No scenario where the rent fails the sample checks (`flag_rent_fails`: the row keeps `rent_now`, forecast and range blank). Same caveats as File 8 (experimental); never rank by forecast growth. |
| Rent premium (`suburb_rent_premium.csv`) | File 6 gap against the approximate census median; only own-SA2 suburbs, no shared rent area, 30+ lodgements (138; median gap 12.2%). |
| Known odd rows (`special_note`) | Huntington Park: 6 census residents, figures from the Botany Central SA2 (the SA2 named Huntington Park went to East Tāmaki). Mangawhai: a wider-area estimate from Cape Rodney SA2; most of the town is in Northland. Both warnings show on every page, report and chat answer for them, and lead the `caveat` column. |
| Commercial / mixed units (badge) | `units_per_dwelling` > 1.4 (council rating units per census dwelling): shops, offices or other non-home units are a large share of the area, so CV, yield and crime per resident describe a mixed area (13 suburbs, e.g. Newmarket 1.88, Grafton 1.50). Above 2 the row is also not analysis-ready. |
| Missing inputs | Never filled to improve coverage: the 18 screened suburbs with fewer than 20 valid year-on-year rent observations have no volatility and stay unranked (`not_ranked_reason`). |
| Mapping | `sa2_to_suburb.csv` keeps all 633 SA2s; the 6 water SA2s are reviewed exclusions (`match_rule` excluded, `boundary_confidence` "not applicable (reviewed exclusion)", reason kept). Inlet Waitematā Harbour keeps its 3 residents in the SA2 files. `review_evidence.py` regenerates the 50-case review evidence and compares it with `sa2_to_suburb_review.csv`. |

## Metrics

### Value and price

| Metric | Column (file) | Definition | Sample / threshold | Caveat to state |
|---|---|---|---|---|
| Capital value | `median_cv_2024` (`master_flagged`) | Median council CV of all rating units in the SA2, 1 May 2024 | All rating units | **Not a sale price.** A council valuation that lags the market; mixes all property types, including commercial. |
| CV change | `cv_change_2021_2024_pct` (`master_flagged`) | (median CV 2024 ÷ median CV 2021 − 1) × 100 | All rating units | Two valuation dates only, so no price trend in between. Median SA2 −8.57%, close to the Council's reported residential average of about −9%. |
| Gross yield | `gross_yield_pct` (`master_flagged`, `risk_value_screen`) | `median_rent_weekly` × 52 ÷ `median_cv_2024` × 100 | Rent and CV both present | **"Gross yield (2024 CV proxy)".** New-tenancy rent over council CV, not over a sale price; before costs. Inflated in apartment SA2s, where small units have low CVs. |
| Auckland sale price | `median_sale_price`, `median_sale_price_real` (`auckland_sales_quarterly`) | HUD median price of homes sold in the quarter; real = in Dec 2025 dollars | Skip rows with `provisional` = True | **"The archived Urban Development TA.csv used here is Auckland-wide."** (The ministry's Property and Sales Statistics dashboard and HPI cover local boards; not used.) Moves with the mix of homes sold. |
| Auckland price index | `hpi` (legacy Fisher); `spar_index` (current SPAR) | Different HUD series; never splice or substitute them | Recent SPAR values may be absent | The archived charts used Fisher. The current sale-price headline uses the nominal median. |
| Auckland sales volume | `sales_count` (`auckland_sales_quarterly`) | Sales recorded in the quarter | As above | `provisional` = the project's low-volume rule: the latest quarter's count is under 75% of the previous four quarters' average, which suggests it is incomplete. |

### Rent

| Metric | Column (file) | Definition | Sample / threshold | Caveat to state |
|---|---|---|---|---|
| Current rent, all dwellings | `median_rent_weekly` (`master_flagged`, `rent_metrics_by_sa2`) | Mean of the last 4 quarterly MBIE bond medians (all dwelling types and bedrooms) | Published medians only | **New-tenancy rent**, not what sitting tenants pay. Shared across SA2s with the same `rent_source_sa2`. |
| Rent by dwelling and bedrooms | `rent` (`rent_by_type_sa2`) | Mean of the last 4 quarterly medians for that dwelling type × bedrooms | `lodged_bonds_4q` = new bonds over 4 quarters (the sample); `quarters` with a median | Check `flag_thin_sample` and `flag_unstable_rent` before using as a price. 1-bed rows carry `data_note` (Tenancy Services warning that bedroom counts may be wrong). |
| 3-bed house rent | `rent_3bed_house` (`rent_metrics_by_sa2`, `risk_value_screen`) | As above for House × 3 bedrooms | `lodged_3bed_house_4q`; `flag_verify_3bed_house` = fewer than 30 new lodgements **or** highest quarterly median over 1.5× the lowest | When flagged (293 SA2s) the figure is **withheld** ("— insufficient data"), never shown with a badge (since 6 Dec 2026). `bonds_3bed_house` is *active* bonds, not the sample. |
| Rent sample size | `lodged_bonds_4q`, `lodged_3bed_house_4q` | New bonds lodged (MBIE `Total Bonds`) | — | Use these, not active bonds, for "how many rents is this based on". |
| Rent growth, 10 years | `rent_cagr_10y_pct` (`rent_metrics_by_sa2`) | (current rent ÷ rent 10 years earlier)^(1/10) − 1, % a year | Needs both points | Past performance. For new developments it describes the older housing of the source area. |
| Rent change, 1 / 5 / 10 years | `rent_change_1y_pct`, `rent_change_5y_pct`, `rent_change_10y_pct` (`rent_metrics_by_sa2`) | Current rent against rent 1, 5 and 10 years earlier | — | Total change, not a yearly rate. |
| Recent rent change | `cooling_pa` (`rent_market_by_sa2`), `rent_change_2y_pa` (`risk_value_screen`) | 4-quarter mean now ÷ 4-quarter mean 2 years ago, annualised | — | Shown, **not scored**. Two-year changes are noisy. |
| Boom-period growth | `boom_pa` (`rent_market_by_sa2`) | 4-quarter mean mid-2024 ÷ mid-2020, annualised | — | — |
| Rent volatility | `rent_volatility` (`risk_value_screen`) | Standard deviation of year-on-year % change in quarterly median, last 10 years | 20+ year-on-year points | High values often mean a thin rental market, not just a risky one. |
| Turnover proxy | `turnover_pct` (`rent_market_by_sa2`) | Bonds closed over 4 quarters ÷ mean active bonds × 100 | — | **A proxy**, not a tenancy length. Never convert it to an average tenancy duration. |
| Rent spread | `rent_spread` (`rent_market_by_sa2`) | Upper-quartile ÷ lower-quartile bond rent | — | Mixes dwelling types. |

### Rent against census (File 6)

| Metric | Column (file) | Definition | Sample / threshold | Caveat to state |
|---|---|---|---|---|
| New-tenancy rent gap | `rent_premium_pct`, `rent_premium_dollars` (`rent_premium_by_sa2`) | Bond median (Oct 2022 – Mar 2023) ÷ census median rent paid (March 2023) − 1 | `in_premium_analysis`: 30+ new bonds lodged over the two quarters (`lodged_census_time`), not shared rent, both medians present: 305 SA2s | **"Observed gap"** between two populations: new tenancies and all renting households. It is not what a tenanted property earns below market. Quote it with its cut-off: 20 → +12.1%, 30 → +11.2%, 50 → +9.5%. The column name keeps "premium" for code; the label must say "gap". |
| Census rent paid | `census_median_rent_weekly` (`master_flagged`) | Stats NZ median weekly rent paid by all renting households | — | Includes social housing (income-related rent) and long-stay tenants. |

### Affordability

| Metric | Column (file) | Definition | Sample / threshold | Caveat to state |
|---|---|---|---|---|
| Area rent-to-income ratio | `rent_to_income_pct` (`rent_metrics_by_sa2`) | 2023 mean bond rent (`rent_2023_weekly`) × 52 ÷ census median household income (all households) × 100 | — | **"Area-level ratio of new-tenancy rent to all-household income"**: **not rental stress**. Income includes owners. Median across SA2s 29.4%. |

### Risk

Crime context (30 November 2026): Explore's Crime insights, Suburb in plain English and PDF/Word reports show the full assigned-SA2 counts, including hotspots, the largest contributing SA2 and the largest crime category. This supports all 295 suburbs/localities; single-SA2 and borrowed places explicitly state their limits. The smaller-area table can be searched by name and opened at SA2 level. If `has_hotspot_sa2` is present and true, the context explains that the current suburb headline excludes hotspot SA2s while the full breakdown includes them. Never infer a supermarket/shoplifting location from the theft category, call the residual area safe, or describe the app's thirds as an official Police safety rating. SA2 totals describe assigned statistical areas, not exact LINZ boundaries.

| Metric | Column (file) | Definition | Sample / threshold | Caveat to state |
|---|---|---|---|---|
| Crime rate | `crime_per_1000_residents` (`master_flagged`) | Recorded victimisations, latest 12 months, ÷ residents × 1,000 | Blank where fewer than 100 residents | **"Recorded victimisations per 1,000 residents."** Counted where crime happens but divided by people who live there, so busy centres look worse. Police data leaves out crimes inside homes other than burglary. |
| Crime by type | `crime_assault`, `crime_burglary`, `crime_theft`, … (`master_flagged`) | Counts, latest 12 months | — | Counts, not rates. |
| Rental market depth | `bonds_per_sa2` (`risk_value_screen`) | Active bonds of the rent area × `bond_share` (the SA2's share of the area's rented households) | — | Rented households include social housing, which private bonds don't cover. |

### Investment screen (File 4, `risk_value_screen.csv`)

| Item | Rule | Caveat to state |
|---|---|---|
| Who is ranked | `ranked` = analysis-ready, not a crime hotspot, 50%+ separate houses, has rent and CV, **all seven inputs**, not a new development, all-homes rent passes the sample checks (`flag_rent_fails` false: 30+ new bonds, steady price, 3+ published quarters): **450 of 530** | Unranked rows give `not_ranked_reason`. Show them listed, not hidden. |
| New development | `is_new_development` = population more than doubled 2018–23 **and** `flag_borrowed_rent` (15 complete SA2s) | Badge: "New development zone – historical rent metrics reflect the 2018 parent area". |
| Rapid growth | `flag_rapid_growth` = population more than doubled **without** borrowed rent (Long Bay) | Ranked. Badge: "Rapid growth". |
| Scores | `s_*` = percentile rank within the 450 (100 = best for an investor); `value_score`, `growth_score`, `risk_score` = group means; `score_Balanced` / `score_Income-focused` / `score_Cautious` = weights (⅓,⅓,⅓), (½,¼,¼), (¼,¼,½) | **A research screen, not investment advice.** Scores are relative to the 452, not absolute quality. Gross yield is withheld where the rent fails the sample checks. |
| Ranks | `rank_Balanced`, `rank_Income-focused`, `rank_Cautious` | Show the rank range across the three weightings, not one "best" list. |
| Risk tier | `risk_tier` = thirds of `risk_score` (Higher risk / Middle / Lower risk), except that an area in the worst tenth of ranked areas for crime per 1,000 residents is never "Lower risk" (moved to Middle; since 20 Dec 2026: Papatoetoe and Takanini suburbs, 4 Auckland SA2s) | Low volatility and many bonds can outweigh high crime in `risk_score`; say a Lower risk tier is relative to this screen, not a safety rating. |
| Top-20 context | 16 distinct rent areas (11 of 20 share rent); 16 above-median crime; 6 with a 3-bed rent marked verify; 15 of 20 saw rent fall over the last 2 years (median −1.4% a year against −0.7% for the rest) | Read the score as past performance next to `rent_change_2y_pa`. |

### Population and community

| Metric | Column (file) | Definition | Caveat to state |
|---|---|---|---|
| Population change | `pop_change_2018_2023_pct` (`master_flagged`) | (2023 ÷ 2018 − 1) × 100 | Blank where 2018 population was 0. Very large values are new subdivisions. |
| Religion, ethnicity shares | `pct_muslim`, `pct_hindu`, `pct_pacific`, … (`master_flagged`); long form in `community_by_sa2`: one row per `group`, share `pct_2023` (also 2013, 2018) | Group ÷ people who stated × 100 | Multi-response: shares can add to more than 100%. Where people **live**, not where facilities are. |
| Community hub | `is_hub` (`community_by_sa2`) | Location quotient (`lq_2023`) ≥ 2 and 300+ members, analysis-ready SA2 | — |
| Concentration | `dissimilarity_2013`, `dissimilarity_2023` (`community_summary`) | Dissimilarity index on the same SA2s in all three census years per community | 0 = spread evenly, 1 = fully separate. |
| Area figures for a community | `area_weighted_*` (`community_summary`) | Median across SA2s weighted by the group's 2023 head count | **"In the areas where members live"**, not what members pay or earn. |
| Deprivation (NZDep2023) | `nzdep2023` (decile 1–10), `nzdep2023_score` (`living_by_sa2`) | University of Otago index from nine 2023 Census variables (income, benefits, employment, qualifications, home ownership, single-parent families, crowding, damp/mould, no access to internet or a car); SA2 = population-weighted average of SA1 scores; deciles are tenths of NZ's SA2s (1 least, 10 most deprived) | **"Describes the area, not any household."** Ordinal: decile 10 is not twice as deprived as 5. All 618 analysis-ready SA2s have one (15 water, industrial or near-empty SA2s have none). Auckland spread: 85 SA2s in decile 10, 50 in decile 1. |
| Damp homes | `pct_damp` (`master_flagged`, `suburb_profiles`) | 2023 Census: dwellings always or sometimes damp ÷ dwellings that stated, × 100 | All occupied homes, not only rentals; self-reported. Healthy Homes context, not a compliance measure. Never say a home or landlord is non-compliant. |
| Land share of CV | `land_share_of_cv_pct` (`master_flagged`, `suburb_profiles`) | Median land value ÷ median CV × 100 (council valuation year) | A ratio of medians over all rating units, commercial included, so it can reach 100%. High usually means older homes on bigger sections. Not shown where no open valuation exists. |
| Islamic schools | `km_to_al_madinah_coed`, `km_to_zayed_college_girls` (`area_profiles_by_sa2`) | Straight-line km from the SA2 centre to Al-Madinah School (composite, co-educational) and Zayed College for Girls (Years 7–15, girls only) | Both are on Westney Road, Māngere, so this is effectively distance to Māngere. Not travel time. |
| Nearest mosque | `km_to_nearest_mosque`, `nearest_mosque` (`area_profiles_by_sa2`) | Straight-line km from the SA2 centre to the nearest of **33 mapped mosques**: 6 verified (`mosques_verified.csv`: street address from the operator or a directory, OpenStreetMap building at that address) and 27 from OpenStreetMap (`mosques_osm_candidates.csv`, status `keep`) | **"From 33 mapped mosques; the list may miss some, such as small musallahs."** Straight-line, not travel time. Median analysis-ready SA2 2.5 km; 60% of residents and 79% of Muslim residents within 3 km. |
| In the area (suburb) | `primary_schools_in_area`, `secondary_schools_in_area`, `year1_schools_in_area`, `mosques_in_area` (`area_profiles_by_sa2`) | Count of facilities **inside the SA2 boundary**. Schools by year levels served: primary = any of Years 1–8, secondary = any of Years 9–13 (a composite school counts as both), Year 1 = takes Year 1 | Answers "is there one in this suburb?". A zero is common (of 599 analysis-ready SA2s: 258 no primary, 501 no secondary, 274 no Year 1 school, 575 no mapped mosque) and does not mean far away: then give the nearest by name and distance. For mosques a zero reads "no mosque mapped inside this SA2". |
| GP practices | `gp_clinics_in_area`, `nearest_gp_clinic`, `km_to_nearest_gp_clinic` (`area_profiles_by_sa2`) | OSM doctors' surgeries (and clinics named like a medical centre or A&M), specialists excluded by tag or name, then 18 entries dropped by the reviewed `data/amenities/gp_clinic_corrections.csv` (osm_id, decision, reason, evidence; 7 unverified entries kept and marked) | **"From OpenStreetMap, which may be incomplete."** A zero means none mapped. Name rules can let a non-GP clinic through. Says nothing about whether a practice takes new patients. Median SA2 0.9 km to the nearest; 434 of 599 have none inside. |
| Halal food | `halal_butchers_in_area`, `nearest_halal_butcher`, `km_to_nearest_halal_butcher`, `halal_places_in_area` (`area_profiles_by_sa2`) | OSM places tagged `diet:halal` yes/only or with "halal" in the name; butchers = shop=butcher or "meat"/"butcher" in the name | **"From OpenStreetMap, which may be incomplete."** Only 17 butchers mapped (median SA2 4.9 km to the nearest). `halal_places_in_area` is mostly restaurants and takeaways. Not a certification check. |
| Playgrounds | `playgrounds_in_area`, `nearest_playground`, `km_to_nearest_playground` (`area_profiles_by_sa2`) | OSM `leisure=playground` (points and areas), public only: tagged private, no access or customers-only dropped (school, childcare, fast-food) | **"From OpenStreetMap, which may be incomplete."** A zero means none mapped. Most have no name: `nearest_playground` reads "Playground in <park>" or "(unnamed playground)". Equipment, age range and fencing not in the data. Of 599 analysis-ready SA2s, 103 have none mapped inside; median 0.3 km to the nearest. |
| Parks | `parks_in_area`, `nearest_park`, `km_to_nearest_park` (`area_profiles_by_sa2`) | OSM `leisure=park`, public only (as above) | **"From OpenStreetMap, which may be incomplete."** A park counts once whatever its size (size in `parks_auckland.csv`, `area_ha`); 763 of 3,320 are unnamed. 30 of 599 analysis-ready SA2s have none mapped inside; median 0.2 km to the nearest. |
| Supermarkets | `supermarkets_in_area`, `nearest_supermarket`, `km_to_nearest_supermarket` (`area_profiles_by_sa2`) | OSM `shop=supermarket` whose brand or name is Woolworths (or the old Countdown), New World, PAK'nSAVE, FreshChoice or SuperValue; same store within ~100 m counted once | **"Main chains only, from OpenStreetMap, which may be incomplete."** A zero means none mapped. `nearest_supermarket` is the chain plus OSM branch where tagged ("Woolworths Westgate"); 37 stores have no branch tag and read as the chain only, so always give the distance with it. Independent and ethnic grocers are not counted. Of 599 analysis-ready SA2s, 518 have none inside; median 1.1 km to the nearest. |
| Shopping centres | `shopping_centres_in_area`, `nearest_shopping_centre`, `km_to_nearest_shopping_centre` (`area_profiles_by_sa2`) | OSM `shop=mall`, named and mapped as a site of 0.5 ha or more (points and small sites were mostly single shops, clinics or arcades); City Works Depot dropped (food precinct) | **"Larger shopping centres from OpenStreetMap, which may miss some."** A zero means none mapped. Of 599 analysis-ready SA2s, 578 have none inside; median 2.4 km to the nearest. |
| Nearest Year 1 school | `nearest_year1_school`, `km_to_nearest_year1_school`, `nearest_year1_school_authority`, `nearest_year1_school_enrolment_scheme` (`area_profiles_by_sa2`) | Nearest school taking Year 1, its authority (State, State : Integrated, Private, Charter) and whether it has an enrolment scheme (home zone) | Nearest is not the zoned school; a private or integrated school has fees or entry criteria. |
| Nearest school | `nearest_primary_school`, `km_to_nearest_primary_school`, `nearest_secondary_school`, `km_to_nearest_secondary_school` (`area_profiles_by_sa2`) | Open MoE school of that level nearest the SA2 centre, straight-line km | Not the school zone: a home may be zoned for a different school. Can sit outside the SA2 even when the count inside is above 0. |
| Schools and stops nearby | `primary_schools_2km`, `secondary_schools_3km`, `pt_stops_800m` (`area_profiles_by_sa2`) | Counts within the radius of the SA2 centre | Ignores school zones and service frequency. |

### Rent forecast (File 8, `rent_forecast_by_sa2.csv`)

| Item | Rule | Caveat to state |
|---|---|---|
| Forecast rent | `forecast_rent_y1` (year to Sep 2027, `year1_period`), `forecast_rent_y2` (year to Sep 2028); mean new-tenancy rent over that year | **"Experimental Auckland-trend scenario: Auckland's damped rent trend applied to this area's current rent."** Every area gets the same % (`change_y1_pct` −0.2%, `change_y2_pct` −0.4%; Oct 2026 – Sep 2028). Show the unchanged-rent benchmark (`rent_now`) beside it. Withheld (blank) where the rent fails the sample checks (`flag_rent_fails`). |
| Range | `y1_low`–`y1_high`, `y2_low`–`y2_high`: 10th–90th percentile of the model's errors over 13 tests (2012–2024), wider where `flag_thin_sample` (under 30 new bonds in 4 quarters, 36 rent areas) | Always show the range and period with the number. Describe it by its historical coverage: ranges built from tests that ended by Sep 2024 held 72% of 2024–26 outcomes (78% at year 1, 66% at year 2). Never say it will cover 8 in 10 future outcomes. |
| Accuracy | `rent_forecast_backtest.csv`. Trained to Sep 2024, scored Oct 2024–Sep 2026: 5.0% / 6.2% mean error (years 1 / 2) against 4.7% / 5.5% for unchanged rent. Average of 13 tests (Sep 2012–2024 starts): 5.1% / 6.9% against 5.8% / 8.5% | Say both: unchanged rent did better in the latest test; the scenario did better over 13 tests, which is why it was chosen. The model expected +0.9% / +2.0% Auckland-wide; actual was −0.1% / −1.0%. A city whose range held under 60% of 2024–26 outcomes (`cover_pct` in `rent_forecast_coverage.csv`: Wellington 42%, Hamilton 40%) is labelled "Experimental (weak)"; say "weak coverage in past tests" and do not offer the range as a guide. |
| Sharing | Areas with `flag_borrowed_rent` share the forecast of their rent area; `is_new_development` areas forecast from the 2018 parent area | — |

### Family screen (File 3)

| Item | Rule |
|---|---|
| Budget filter | Caps the rent of the requested dwelling type and bedrooms (`rent_by_type_sa2`), never the all-dwelling median. |
| Result status | `ok` = passes both sample checks; `verify` = thin or unstable: the figure is withheld (not shown or searched on); `no estimate` = no published rent, neither in nor out. |
| Reporting | Always say how many SA2s pass the other filters, how many lack an estimate, and how many distinct rent areas the matches use. |
| Reference result | 3-bed house under $580/wk: **none under budget** (4 published figures there fail the sample checks and are withheld since 6 Dec 2026); 138 no estimate. Cheapest `ok` 3-bed house estimates start at about $608 (Pukekohe). |

## Auckland headline figures

| Figure | Value | Source and definition |
|---|---|---|
| Auckland median weekly rent | **$647** | MBIE official monthly series, three-month average of monthly medians (Aug, Sep, Oct 2026: $650, $640, $650). Use this, not an average of SA2 medians (which runs about $18 higher). |
| Census rent paid, Auckland | **$540** | Stats NZ published 2023 Census median, all renting households |
| New-tenancy rent at census time | **$603** | Mean of six MBIE monthly medians, Oct 2022 – Mar 2023. Gap against $540: +11.7% ($63/wk) |
| Typical SA2 rent gap | **+11.2% ($64/wk)** | 305 SA2s with 30+ new lodgements; +7.1% ($48) where under 5% of renters are in social housing |
| Median SA2 CV change 2021–24 | **−8.57%** | 599 analysis-ready SA2s; 56 rose. The Overview tile in suburb view shows −7.55%: the median of 220 analysis-ready suburbs with their own SA2s, a different unit |
| Median area rent-to-income ratio | **29.4%** | Area-level, not rental stress |
| Population 2023 | **1,656,486** | Stats NZ 2023 Census, official council-area total (the sum of the 633 SA2 counts is 1,656,417; each count is randomly rounded) |
| Muslim residents 2023 | **48,108 (2.9%)** | Stats NZ 2023 Census, religious affiliation |
| Auckland median sale price | **$952,000 (2026 Q2)** | HUD, latest non-provisional quarter under the project’s rule. 21.1% below the 2021 Q4 high in the same file. HUD 2026 Q3 ($935,000) is provisional: show it only labelled "provisional, may be revised", never as the latest price. The Story chart is a historical 2025 Q4 snapshot and quotes no current figure. |
| Rent since the price peak | **+8.8% (archived study)** | MBIE quarterly mean of monthly medians, 2021 Q4 → 2025 Q4, while the historical Fisher index fell 24% |
| Auckland sales a year | **23.9k (2025)** | HUD; 34.3k in 2021, 19.4k in 2022 |
| COVID rent dip | $570 (Apr 2020) → $550 (May); $560 (Jun) → $550 (Jul); $570 by Dec 2020, $600 by Dec 2021 | MBIE monthly series. Rent **did** fall briefly. |

## Never say

- That CV is a sale price or market value.
- That a tenanted property earns X% below market (the File 6 gap compares two populations).
- That rent-to-income measures rental stress or what renters pay.
- That the turnover proxy is an average tenancy length.
- That rent "never fell" during COVID.
- Why rent cooled in 2025 (supply, demand, migration): the data does not show the cause.
- A `verify` rent figure at all: it is withheld; say "insufficient data".
- That census shares show where mosques, temples, halal shops or faith schools are, or naming such places from general knowledge.
  Mosques may be named only from `nearest_mosque` (the verified register), with its caveat.
- That an SA2 has no mosque: say "no mosque mapped inside this SA2". That the mosque list is complete, or that a distance is travel time.
- That a borrowed (wider-area) place's census, rent or crime figure describes that place alone, or rank it against other suburbs.
- That an apportioned bond count is an observed local sample.
- That an area has no GP or halal shop when `*_in_area` is 0 (say "none mapped"), that a GP is taking patients, or that a place is halal-certified.
- A suburb or SA2 sale price from this data, or that no local-board price data exists (the ministry's HPI has it; this project doesn't use it), or quoting the provisional quarter as the latest price.
- That a top-ranked SA2 is a good investment (it is a research screen).
- A rent forecast without its band and period, or as certain; that an area's rent will grow faster or slower than another's
  (the forecast applies one Auckland trend); why rent will move (the model has no causes).
- That an area has no playground or park when `*_in_area` is 0 (say "none mapped"), or anything about equipment, age range or safety.
- That an area has no supermarket or shopping centre when `*_in_area` is 0 (say "none mapped"), or opening hours, prices or store size.
- That an NZDep decile describes a household or person living there, that an area is "bad" or "unsafe" because of it, or that
  decile 10 is twice as deprived as decile 5.

## Not in the data

| Question | Why not | Closest available |
|---|---|---|
| Sale prices by suburb or local board | REINZ, QV and CoreLogic are paid; the archived Urban Development TA.csv used here is Auckland-wide (the ministry's local-board HPI exists but is not used) | `median_cv_2024`, `cv_change_2021_2024_pct`; Auckland-wide trend in `auckland_sales_quarterly` |
| Renter household income, rental stress | No income-by-tenure table in the census pull | `rent_to_income_pct` (area-level) |
| A complete list of mosques, prayer rooms, halal shops, GPs | 33 mapped mosques (6 verified from the user's list, 27 OpenStreetMap); OpenStreetMap for GPs and halal food (community-mapped, incomplete) | `*_in_area`, `nearest_*`; point the user to other sources for anything else |
| GP enrolment (taking new patients), halal certification | Not in any source used | — |
| Building consents, future supply by area | Deferred to version 2 (decision 18 Nov) | — |
| Detailed ethnicity (Indian, Chinese, Filipino, …) by SA2 | Not downloaded yet | Broad groups in `community_by_sa2` |
| Flood and land hazards, insurance, rates, body-corporate fees | Not in scope | — |
