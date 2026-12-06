# Auckland: rent kept rising after prices fell

Part of [NZ Property and Rental Analysis](../../README.md).
**Open the [Auckland dashboard](https://auckland-property-dashboard.streamlit.app/?city=auckland).**

Auckland rents rose almost every year for three decades, then stopped. Sale prices have fallen about a fifth since the 2021 peak,
while rent for new tenancies still ended 2025 about 9% higher than at that peak, and the kinds of suburbs where rent rose fastest are
now cooling fastest. The dashboard follows that story suburb by suburb, using only free public data (MBIE bonds, the 2023 Census,
council valuations, NZ Police, Otago's deprivation index, OpenStreetMap), to help someone choose where to live: what a home costs
to rent, how much crime is recorded, which schools and parks are nearby, and who lives there.

![Auckland sale prices against rent since 1993 (historical chart, 2025 Q4 snapshot)](../../visualizations/05_sale_prices.png)

*The chart is a historical snapshot to 2025 Q4. Current figures are in the table below and on the dashboard's Overview.*

## Auckland in 5 numbers

| | Figure | What it means |
|---|---|---|
| Typical new-tenancy rent | **$643 a week** | Average of MBIE's monthly medians, Jul–Sep 2026. New tenancies, not what sitting tenants pay. |
| Median sale price | **$952,000 (2026 Q2), −21% from HUD's 2021 Q4 high** | HUD's council-wide series: there are no suburb sale prices in this project. HUD's 2026 Q3 figure ($935,000) is provisional and may be revised. |
| Council valuations 2021–24 | **−7.55% (median suburb), −8.57% (median SA2)** | Council valuations, not sale prices. The two figures use different units; both are explained in Data & Methods. |
| New-tenancy rent gap | **+11.2%** | Typical area: new-tenancy bonds against the 2023 Census rent all renters paid (305 areas with 30+ new bonds). An observed gap between two groups of renters, not what any one tenancy is short of the market. |
| 3-bed houses under $580 a week | **None with a figure that passes the sample checks** | The 4 areas with a published figure under $580 had too few new rentals or a jumpy price, so their figures are withheld. The cheapest 3-bed house rent that passes starts at about $608 (Pukekohe). |

Residents: 1,656,486 at the 2023 Census (official council-area count). Stats NZ's later population estimates are higher.

## The story in six chapters

The dashboard's **Auckland's Story** page walks through 36 research charts (Notebooks 01–08):

1. **Big picture and geography**: who lives where, what homes are valued at, and why areas differ.
2. **Rent over 33 years**: rent rose almost every year from 1993; 2025 and 2026 are the first back-to-back falls in 27 years.
3. **Sale prices and rent**: prices fell after the 2021 peak while rent for new tenancies kept rising until 2024.
4. **Affordability and the rent gap**: new tenancies pay more than the census rent all renters paid.
5. **Communities**: where Auckland's communities live (census shares, not where facilities are).
6. **The research screen and the rent outlook**: value, growth and risk by area, and an experimental rent scenario tested
   against "rent stays the same".

## Data used

Stats NZ 2023 Census; MBIE Tenancy Services bonds (quarterly by area to Jul–Sep 2026, monthly city series); Auckland Council
rating valuations (1 June 2021 and 1 May 2024); NZ Police victimisations (Oct 2025 – Sep 2026); HUD Urban Development sale prices;
Ministry of Education schools; Auckland Transport stops; University of Otago NZDep2023; OpenStreetMap. Links, file names and
access dates are in the dashboard's **Data & Methods** page; definitions are in [`METRIC_RULES.md`](../../METRIC_RULES.md).
