"""Living-standard measures by SA2 -> data/clean/living_by_sa2.csv (keyed on sa2_code).

Now: NZDep2023 (University of Otago, CC BY 4.0), manual download, see download_data.py.
Run: python living.py   (then python build_suburbs.py for the suburb figures)
"""
from pathlib import Path

import pandas as pd

DATA = Path(__file__).parent / "data"
NZDEP = DATA / "census" / "nzdep2023_sa2.txt"


def nzdep():
    """SA2 average NZDep2023: decile 1 (least deprived) to 10 (most) and the population-weighted SA1 score."""
    d = pd.read_csv(NZDEP, sep="\t")
    d = d.rename(columns={"SA22023_code": "sa2_code", "SA2_average_NZDep2023": "nzdep2023",
                          "SA2_average_NZDep2023_score": "nzdep2023_score"})
    return d[["sa2_code", "nzdep2023", "nzdep2023_score"]]


def decile_cutoffs():
    """Highest score in national deciles 1-9 (each decile is a tenth of NZ's SA2s); used to place suburb scores."""
    d = nzdep().dropna()
    return d.groupby("nzdep2023").nzdep2023_score.max().iloc[:9].to_numpy()


if __name__ == "__main__":
    sa2 = pd.read_csv(DATA / "clean" / "master_flagged.csv", usecols=["sa2_code", "analysis_ready"])
    out = sa2[["sa2_code"]].merge(nzdep(), on="sa2_code", how="left")
    ready = out.sa2_code.isin(sa2.loc[sa2.analysis_ready, "sa2_code"])
    assert out.loc[ready, "nzdep2023"].notna().all(), "an analysis-ready SA2 has no NZDep"
    assert out.nzdep2023.dropna().between(1, 10).all()
    out.to_csv(DATA / "clean" / "living_by_sa2.csv", index=False)
    print("ok  living_by_sa2.csv", len(out), "SA2s,", out.nzdep2023.notna().sum(), "with NZDep")
