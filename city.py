"""Which city the pipeline and dashboard work on, and where its files live.

Pipeline: set the city with an environment variable:  CITY=christchurch python build_master.py   (default: auckland).
Dashboard: app.py calls city.use(<visitor's choice>) at the top of every run. The choice is kept per thread (Streamlit runs
each visitor's script in its own thread), so two visitors on different cities never share it.
Auckland keeps its original folders (data/, data/clean/); other cities live in data/cities/<city>/ with the same layout.
National raw files (census, MBIE bonds, NZDep, schools, OpenStreetMap, HUD, SA2 boundaries) are downloaded once into data/
and shared by every city (SHARED).
"""
import os
import threading
from pathlib import Path
import time

LOADED = time.time()  # app.py reloads this module when its file is newer (Streamlit Cloud keeps modules across deploys)

# tas: Stats NZ territorial authority names (2023), also MBIE's monthly-file and HUD names for the city-wide series.
# region: NZ Police regional-council name. cv: rating valuation source (None = not published as open data).
# Dashboard wording: cv_year and cv_source describe the valuation; default_* is the area shown first; sources is the footer;
# crime_period: the 12 months build_master.py kept from the Police file (its "crime months" print); release_checks.py compares.
# ask: example areas and budget for the Ask page and chat (names that exist at both suburb and SA2 level).
CITIES = {
    "auckland": dict(name="Auckland", tas=["Auckland"], region="Auckland Region", linz_ta="Auckland", cv="auckland",
                     map_center=(-36.90, 174.78), trade_me="auckland", census_total=1656486,
                     cv_year="2024", cv_source="Auckland Council's valuation at 1 May 2024",
                     default_suburb="Auckland Central", default_sa2="Queen Street",
                     sources="Auckland Council valuations, NZ Police, HUD, MoE, Auckland Transport",
                     stops="Auckland Transport stops from its GTFS feed", crime_period="Oct 2025 – Sep 2026",
                     ask=dict(rent=650, compare="Avondale Central and Māngere East", why="New Lynn", area="Avondale Central",
                              split="Ponsonby East and Ponsonby West")),
    "christchurch": dict(name="Christchurch", tas=["Christchurch City"], region="Canterbury Region",
                         linz_ta="Christchurch City", cv="christchurch",
                         map_center=(-43.62, 172.77), trade_me="canterbury/christchurch-city", census_total=391383,
                         cv_year="2025", cv_source="Christchurch City Council's rating valuation at 1 August 2025",
                         default_suburb="Christchurch Central", default_sa2="Christchurch Central",
                         sources="Christchurch City Council valuations, NZ Police, HUD, MoE, OpenStreetMap transport stops",
                         stops="mapped stops from OpenStreetMap", crime_period="Nov 2025 – Oct 2026",  # Metro GTFS needs a subscription key
                         ask=dict(rent=550, compare="Hornby South and Aranui", why="Upper Riccarton", area="Aranui",
                                  split="Riccarton Central and Riccarton West")),
    # cv=None: Wellington City Council has no bulk open valuation file, so yield, CV figures and the investor screen are off
    "wellington": dict(name="Wellington", tas=["Wellington City"], region="Wellington Region", linz_ta="Wellington City", cv=None,
                       map_center=(-41.25, 174.77), trade_me="wellington/wellington", census_total=202689,
                       cv_year="", cv_source="not published as open data for Wellington City",
                       default_suburb="Wellington Central", default_sa2="Wellington Central",
                       sources="NZ Police, HUD, MoE, OpenStreetMap transport stops",
                       stops="mapped stops from OpenStreetMap", crime_period="Nov 2025 – Oct 2026",
                       ask=dict(rent=600, compare="Berhampore and Wadestown", why="Wellington Central", area="Berhampore",
                                split="Karori North and Karori South")),
    # cv=None: Hamilton City Council publishes no valuation file on data.govt.nz (checked 13 Dec 2026; lookup site only)
    "hamilton": dict(name="Hamilton", tas=["Hamilton City"], region="Waikato Region", linz_ta="Hamilton City", cv=None,
                     inland=True,  # File 3 names its oldest area type "Older suburbs", not "Older & coastal"
                     map_center=(-37.79, 175.28), trade_me="waikato/hamilton", census_total=174741,
                     cv_year="", cv_source="not published as open data for Hamilton City",
                     default_suburb="Hamilton Central", default_sa2="Hamilton Central",
                     sources="NZ Police, HUD, MoE, OpenStreetMap transport stops",
                     stops="mapped stops from OpenStreetMap", crime_period="Nov 2025 – Oct 2026",
                     ask=dict(rent=580, compare="Hamilton East and Glenview", why="Chartwell", area="Glenview",
                              split="Dinsdale North and Dinsdale South")),
}

ROOT = Path(__file__).parent
SHARED = Path(os.environ.get("DATA_ROOT") or ROOT / "data")  # DATA_ROOT: download_data.py --refresh stages new raw files there

_DEFAULT = os.environ.get("CITY", "auckland").lower()
if _DEFAULT not in CITIES:
    raise SystemExit(f"Unknown CITY {_DEFAULT!r}; choose one of {', '.join(CITIES)}")
_chosen = threading.local()


def use(name):
    """Set this thread's city (the dashboard's picker)."""
    if name not in CITIES:
        raise ValueError(f"Unknown city {name!r}")
    _chosen.city = name


def mosque_note():
    """Describe the same city inputs used by the facilities pipeline."""
    import csv

    am = __getattr__("DATA") / "amenities"

    def count(file, status):
        path = am / file
        if not path.exists():
            return 0
        with path.open(newline="", encoding="utf-8-sig") as f:
            return sum(row["status"] == status for row in csv.DictReader(f))

    osm = count("mosques_osm_candidates.csv", "keep")
    verified = count("mosques_verified.csv", "verified")
    detail = f"{verified} verified and {osm} from OpenStreetMap" if verified else "from OpenStreetMap, not independently verified"
    return (f"Mosques: {osm + verified} mapped ({detail}). "
            "Distance is straight-line from the area's representative point. The mapped mosque list may be incomplete.")


def __getattr__(name):  # CITY, CFG, NAME, DATA, CLEAN, VIZ, SA2_FILE, N_SA2 follow this thread's city
    c = getattr(_chosen, "city", _DEFAULT)
    data = SHARED if c == "auckland" else SHARED / "cities" / c
    sa2 = data / "boundaries" / f"{c}_sa2_2023.geojson"
    if name == "N_SA2":  # read from the boundary file only when asked for
        import json
        return len(json.loads(sa2.read_text(encoding="utf-8"))["features"])
    values = dict(CITY=c, CFG=CITIES[c], NAME=CITIES[c]["name"], DATA=data, CLEAN=data / "clean",
                  VIZ=ROOT / "visualizations" if c == "auckland" else data / "visualizations", SA2_FILE=sa2)
    if name not in values:
        raise AttributeError(name)
    return values[name]


if __name__ == "__main__":  # self-check: a thread's choice does not leak into another thread
    use("christchurch")
    seen = []
    t = threading.Thread(target=lambda: seen.append(__getattr__("CITY")))
    t.start(); t.join()
    assert __getattr__("CITY") == "christchurch" and seen == [_DEFAULT], seen
    print("city.py self-check passed")
