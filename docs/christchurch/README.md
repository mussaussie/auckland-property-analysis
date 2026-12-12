# Christchurch: a decade of rent growth, then a plateau

Part of [NZ Property and Rental Analysis](../../README.md).
**Open the [Christchurch dashboard](https://auckland-property-dashboard.streamlit.app/?city=christchurch).**

Christchurch rents barely moved for five years after the post-earthquake rebuild. The average of MBIE's monthly medians was
about $400 a week in 2015 and still under $410 in 2020. Then it climbed every year to about $550 in 2024, and it has stayed close
to that since: $552 in 2025 and $553 in 2026 so far. Sale prices tell a different story from Auckland's. HUD's council-area
median reached its highest quarter in 2025 Q4 ($705,000) and was $703,000 in 2026 Q2, so Christchurch prices are near their high,
not well below it. Sales recovered from 7,240 in 2022 to about 10,100 in 2025.

The dashboard uses the same pipeline and rules as Auckland's, so every suburb gets the same rent, valuation, crime, school,
community and deprivation measures.

## Christchurch in 5 numbers

| | Figure | What it means |
|---|---|---|
| Typical new-tenancy rent | **$553 a week** | Average of MBIE's monthly medians, Aug–Oct 2026 (about $543 a year earlier). New tenancies, not what sitting tenants pay. |
| Median sale price | **$703,000 (2026 Q2)** | HUD's council-wide series, 0.3% below HUD's 2025 Q4 high. HUD's 2026 Q3 figure is provisional. REINZ publishes a different monthly series. No suburb sale prices. |
| Median council valuation | **$690,000** | Median of 155 analysis-ready SA2s, Christchurch City Council's rating valuation at 1 August 2025. A valuation, not a price. |
| Median gross yield | **4.6%** | Median suburb: a year's rent divided by the 2025 valuation. A screening proxy, not a net return. |
| Residents | **391,383** | Official 2023 Census count for Christchurch City (including Banks Peninsula). |

## What is different from Auckland

- **Coverage**: Christchurch City territorial authority only (123 suburbs and localities, 179 SA2s). Selwyn and Waimakariri
  are not included.
- **One valuation**: Christchurch has a single open valuation (1 August 2025), so there is no valuation-change measure, and the
  risk screen uses six inputs instead of seven.
- **Transport**: stops are mapped OpenStreetMap points, not service frequency.
- **Mosques**: 4 mapped from OpenStreetMap, not independently verified.
- **No Story page yet**: the research notebooks were rebuilt for Christchurch, but their written findings have not been. The
  figures above come straight from the Christchurch data.
- **Not like-for-like**: valuation dates differ (Auckland 1 May 2024, Christchurch 1 August 2025), and each city's sale-price
  high falls in a different quarter. Rankings compare areas within one city only.

## Data used

Stats NZ 2023 Census; MBIE Tenancy Services bonds (November 2026 release); Christchurch City Council rating valuations
(1 August 2025, CC BY 4.0); NZ Police victimisations (Oct 2025 – Sep 2026); HUD Urban Development sale prices; Ministry of
Education schools; University of Otago NZDep2023; OpenStreetMap. All re-downloaded and checked on 6 Dec 2026. Links and file
names are in the dashboard's **Data & Methods** page.
