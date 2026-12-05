"""Validate and refresh the HUD council-level sale-price series without rebuilding the rent pipeline."""
import argparse
import io
import tempfile
from pathlib import Path
from zipfile import ZipFile

import pandas as pd

import city

CATALOGUE = "https://catalogue.data.govt.nz/api/3/action/package_show?id=urban-development"
MEMBER = "data_download/TA.csv"
CORE = {"NAME", "Date", "Median_SP", "Median_SP_Real", "Quantity"}


def read_archive(archive):
    with ZipFile(archive).open(MEMBER) as f:
        frame = pd.read_csv(f)
    if missing := CORE - set(frame.columns):
        raise ValueError(f"HUD TA.csv missing columns: {', '.join(sorted(missing))}")
    return frame


def council_sales(raw, authority):
    frame = raw.loc[raw["NAME"].eq(authority) & raw["Median_SP"].notna()].copy()
    frame["Date"] = pd.to_datetime(frame["Date"], errors="raise")
    series = frame.set_index("Date").sort_index()
    series.index.name = "quarter_end"
    if len(series) < 5 or not series.index.is_unique or not series.index.is_quarter_end.all():
        raise ValueError(f"Invalid quarterly HUD series for {authority}")
    if not series.index.equals(pd.date_range(series.index[0], series.index[-1], freq="QE", name="quarter_end")):
        raise ValueError(f"HUD series has missing quarters for {authority}")
    out = series.rename(columns={"Median_SP": "median_sale_price", "Median_SP_Real": "median_sale_price_real", "Quantity": "sales_count"})
    out = out[["median_sale_price", "median_sale_price_real", "sales_count"]].apply(pd.to_numeric, errors="raise")
    if out[["median_sale_price", "sales_count"]].isna().any().any() or (out[["median_sale_price", "sales_count"]] <= 0).any().any():
        raise ValueError(f"Invalid sale prices or sales counts for {authority}")
    # Different methods, never splice or pass off SPAR as the legacy Fisher index.
    out["hpi"] = pd.to_numeric(series["Fisher_PI"], errors="raise") if "Fisher_PI" in series else float("nan")
    out["spar_index"] = pd.to_numeric(series["spar_chained"], errors="raise") if "spar_chained" in series else float("nan")
    low = out.sales_count < 0.75 * out.sales_count.rolling(4).mean().shift(1)
    out["provisional"] = low & (out.index == out.index.max())
    return out


def fetch_archive():
    import requests

    r = requests.get(CATALOGUE, timeout=45)
    r.raise_for_status()
    resources = r.json()["result"]["resources"]
    url = next(x["url"] for x in resources if x["name"].startswith("NPS UD data catalogue"))
    archive = requests.get(url, timeout=120)
    archive.raise_for_status()
    return io.BytesIO(archive.content)


def refresh(raw):
    outputs = {}
    for key, cfg in city.CITIES.items():
        city.use(key)
        series = council_sales(raw, cfg["tas"][0])
        path = city.CLEAN / "auckland_sales_quarterly.csv"  # existing app and notebook filename
        if path.exists():
            existing = pd.read_csv(path, parse_dates=["quarter_end"])
            if (series.index.max() < existing.quarter_end.max() or series.index.min() > existing.quarter_end.min()):
                raise ValueError(f"HUD archive would shorten the saved series for {key}")
        outputs[path] = series

    # Validate every city before touching any destination. Stage each file on the same filesystem.
    staged = {}
    try:
        for path, series in outputs.items():
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", newline="", dir=path.parent, delete=False) as f:
                staged[path] = Path(f.name)
                series.to_csv(f)
        for path, temp in staged.items():
            temp.replace(path)
            series = outputs[path]
            latest = series.loc[~series.provisional].iloc[-1]
            print(f"{path}: {latest.name.date()} ${latest.median_sale_price:,.0f} (latest non-provisional)")
    finally:
        for temp in staged.values():
            temp.unlink(missing_ok=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--archive", type=Path, help="Use a local HUD archive instead of downloading the current one.")
    args = p.parse_args()
    refresh(read_archive(args.archive or fetch_archive()))
