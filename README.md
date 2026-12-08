# NZ Property and Rental Analysis

What does a home cost to rent, how much crime is recorded, which schools and parks are nearby, and who lives there, suburb by
suburb, in New Zealand's cities? This project answers that from free public data only (MBIE tenancy bonds, the 2023 Census,
council rating valuations, NZ Police, HUD sale prices, the University of Otago's deprivation index, OpenStreetMap) and turns it
into one dashboard with a page for each city.

**Live dashboard: [auckland-property-dashboard.streamlit.app](https://auckland-property-dashboard.streamlit.app/)**. It opens
on an NZ map; pick a city to open its dashboard.

## Cities

| City | Story | Dashboard | Coverage |
|---|---|---|---|
| **Auckland** | [Rent kept rising after prices fell](docs/auckland/README.md) | [Open](https://auckland-property-dashboard.streamlit.app/?city=auckland) | Auckland Council area: 295 suburbs and localities, 633 SA2s, 1,656,486 residents (2023 Census) |
| **Christchurch** | [A decade of rent growth, then a plateau](docs/christchurch/README.md) | [Open](https://auckland-property-dashboard.streamlit.app/?city=christchurch) | Christchurch City (incl. Banks Peninsula): 123 suburbs and localities, 179 SA2s, 391,383 residents (2023 Census) |
| **Wellington** | (no story page yet) | [Open](https://auckland-property-dashboard.streamlit.app/?city=wellington) | Wellington City: 57 suburbs, 86 SA2s, 202,689 residents (2023 Census); no open council valuations, so no capital values, yield or investor screen |

Cities are not like-for-like: council valuations are from different dates (Auckland 1 May 2024, Christchurch 1 August 2025),
and Wellington City publishes none as open data (`cv=None` in `city.py` switches those parts off); rankings and
percentiles compare areas within one city only. Adding a city is one entry in `city.py` plus
`python build_city.py <city>`.

## What you can do in the dashboard

- **Suburb in plain English** and **Explore suburb**: everything about one suburb (rent, crime, schools, GPs, parks, deprivation,
  communities) with a downloadable PDF or Word report.
- **Find a rental under my budget** and **Family screen**: give a budget, home type and bedrooms; get the suburbs whose typical rent
  fits and passes the sample checks, with a link to live listings. Rents that fail the checks are withheld, not shown.
- **Ask** (per city): ask in your own words ("3-bed houses under $700 near a primary school"). An AI model only turns the
  question into filters; every figure comes from this project's data.
- **Compare suburbs** and **Map lab**: up to eight suburbs side by side, or one measure across the whole city.
- **Rent**: the city's long-run rent trend and where rent is rising and falling.
- **Opportunity finder**: a research screen of value, growth and risk.
- **Data & Methods** and **Glossary**: every source with a link, file name and access date; every term in plain English; a CSV
  download of the area table.

## Quick start

```bash
pip install -r requirements.txt
streamlit run app.py
```

The Ask page needs a free Google Gemini key in `.streamlit/secrets.toml` as `GEMINI_API_KEY = "your-key"`. Without it, every
other page works. Streamlit 1.68 or later is needed (number formats).

## Refresh and verify

- Sales only: `python sales_data.py` (fetches the current HUD release) or `python sales_data.py --archive path/to/HUD.zip`.
  Validates both cities before writing the outputs.
- Full city rebuild: install `requirements-analysis.txt`, save the [University of Otago NZDep2023 SA2 input](https://otago.ac.nz/__data/assets/text_file/0023/593141/NZDep2023_WgtAvSA2-text.txt)
  as `data/census/nzdep2023_sa2.txt`, then run `python build_city.py auckland` or `python build_city.py christchurch`.
  Add `--refresh` to download every source again into a staging folder; files replace the live ones only if all pass the checks.
- Tests: `python -m unittest test_city_dashboard test_refresh` and `python release_checks.py`.

## Before you rely on it

- **Typical figures, not listings.** Rents are averages of published quarterly medians of new tenancies; a figure is shown only
  with at least three quarters, 30 source-area bonds and a steady price. Passing the checks does not make a figure precise or
  mean a home is available at that price. Suburb figures are built from Stats NZ areas and are approximate.
- **Research, not advice.** The risk and value screen and the rent outlook are experimental research tools, not financial or
  investment advice.
- **Partial sources.** Crime is recorded victimisations per resident (busy centres look worse); schools, GPs, parks and mosques
  can be missing from the maps; census shares show where people live, not where facilities are.

Full detail: [`METHODOLOGY.md`](METHODOLOGY.md) (every formula, decision, and how to rebuild, release-check and roll back),
[`METRIC_RULES.md`](METRIC_RULES.md) (the definition and caveat for every number).
