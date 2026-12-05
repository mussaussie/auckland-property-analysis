# Auckland Property Insights

Auckland rents rose almost every year for three decades, then stopped. Sale prices have fallen about a fifth since the 2021 peak,
while rent for new tenancies still ended 2025 about 9% higher than at that peak, and the kinds of suburbs where rent rose fastest are
now cooling fastest. This project follows that story suburb by suburb, using only free public data (MBIE bonds, the 2023 Census,
council valuations, NZ Police, Otago's deprivation index, OpenStreetMap), and turns it into a dashboard that helps someone choose
where to live: what a home costs to rent, how much crime is recorded, which schools and parks are nearby, and who lives there.

**Live dashboard: [auckland-property-dashboard.streamlit.app](https://auckland-property-dashboard.streamlit.app/)**

![Auckland sale prices against rent since 1993](visualizations/05_sale_prices.png)

## Auckland in 5 numbers

| | Figure | What it means |
|---|---|---|
| Typical new-tenancy rent | **$643 a week** | Average of MBIE's monthly medians, Jul–Sep 2026. New tenancies, not what sitting tenants pay. |
| Median sale price | **$965,000 (2025 Q4), −20% from the 2021 peak** | The archived Urban Development TA.csv used here is Auckland-wide: there are no suburb sale prices in this project. |
| Council valuations 2021–24 | **−7.55%** | Median suburb with its own SA2s. Council valuations, not sale prices. |
| New-tenancy rent gap | **+11.2%** | Typical area: new-tenancy bonds against the 2023 Census rent all renters paid (305 areas with 30+ new bonds). An observed gap between two groups of renters, not what any one tenancy is short of the market. |
| 3-bed houses under $580 a week | **0 that pass the sample checks** | 4 areas came in under budget, on 2 rent areas, and every one failed the checks (too few new rentals or a jumpy price). The cheapest 3-bed house rent that passes starts at about $608 (Pukekohe). |

## What you can do in the dashboard

- **Auckland's Story**: six chapters walk through the 36 research charts (rent since 1993, sale prices, affordability, communities,
  the risk screen, the rent outlook), plus two interactive suburb charts for renters.
- **Suburb in plain English** and **Explore suburb**: everything about one suburb (rent, crime, schools, GPs, parks, deprivation,
  communities) with a downloadable PDF or Word report.
- **Find a rental under my budget** and **Family screen**: give a budget, home type and bedrooms; get the suburbs whose typical rent
  fits and passes the sample checks, with a link to live listings.
- **Ask Auckland**: ask in your own words ("3-bed houses under $700 near a primary school"). An AI model only turns the question
  into filters; every figure comes from this project's data.
- **Compare suburbs** and **Map lab**: up to eight suburbs side by side, or one measure across the whole city.
- **Rent in Auckland**: the 33-year rent trend and where rent is falling fastest.
- **Opportunity finder**: the research screen of value, growth and risk.
- **Data & Methods** and **Glossary**: every term and source in plain English.

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py
```

The chat (Ask Auckland) needs a free Google Gemini key in `.streamlit/secrets.toml` as `GEMINI_API_KEY = "your-key"`. Without it,
every other page works.

## Before you rely on it

- **Typical figures, not listings.** Rents are medians of new tenancies; passing the sample checks does not make a figure precise
  or mean a home is available at that price. Suburb figures are built from Stats NZ areas and are approximate.
- **Research, not advice.** The risk and value screen and the rent outlook are experimental research tools, not financial or
  investment advice.
- **Partial sources.** Crime is recorded victimisations per resident (busy centres look worse); schools, GPs, parks and mosques
  can be missing from the maps; census shares show where people live, not where facilities are.

Full detail: [`METHODOLOGY.md`](METHODOLOGY.md) (every formula, decision, and how to rebuild, release-check and roll back),
[`METRIC_RULES.md`](METRIC_RULES.md) (the definition and caveat for every number).
