"""One command for a city's whole pipeline:  python build_city.py christchurch   (cities: city.py CITIES)

download_data.py -> build_master.py -> notebooks 01-08 -> living.py -> build_suburbs.py, all with CITY set.
Downloads skip files that exist, so a re-run only rebuilds; add --refresh (python build_city.py <city> --refresh) to download again. Auckland's notebooks run in place (they are the project's record);
other cities' executed copies go to data/cities/<city>/notebooks/.
"""
import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).parent
city = sys.argv[1].lower() if len(sys.argv) > 1 else sys.exit(__doc__)
env = {**os.environ, "CITY": city, "PYTHONIOENCODING": "utf-8", "MPLBACKEND": "Agg"}
from city import CITIES, SHARED  # noqa: E402
if city not in CITIES:
    sys.exit(f"Unknown city {city!r}; choose one of {', '.join(CITIES)}")
nzdep = SHARED / "census" / "nzdep2023_sa2.txt"
if not nzdep.is_file():
    sys.exit(f"Required NZDep2023 input missing: {nzdep}. See README before downloading raw files.")
out = [] if city == "auckland" else ["--output-dir", str(ROOT / "data" / "cities" / city / "notebooks")]

steps = [[sys.executable, "download_data.py", *(["--refresh"] if "--refresh" in sys.argv else [])], [sys.executable, "build_master.py"]]
steps += [[sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", "--ExecutePreprocessor.timeout=1800",
           *(["--inplace"] if city == "auckland" else out), str(nb)]
          # 05 before 04: File 4 reads File 5's rent_market_by_sa2.csv
          for n in ["01", "02", "03", "05", "04", "06", "07", "08"] for nb in ROOT.glob(f"{n}_*.ipynb")]
if not CITIES[city]["cv"]:  # no open valuation: File 4's value screen can't run; write its file with nothing ranked
    i = next(i for i, c in enumerate(steps) if c[-1].endswith("04_risk_value_screen.ipynb"))
    steps[i] = [sys.executable, "-c", "import build_suburbs; build_suburbs.sa2_screen_without_cv()"]
    for c in steps:  # and drop the notebook cells tagged needs_cv (CV charts) before they run
        if "nbconvert" in c:
            c[c.index("--execute"):c.index("--execute")] = ['--TagRemovePreprocessor.remove_cell_tags=["needs_cv"]',
                                                            "--TagRemovePreprocessor.enabled=True"]  # off unless enabled
steps += [[sys.executable, "living.py"], [sys.executable, "build_suburbs.py"]]
for cmd in steps:
    t = time.time()
    print(">>", " ".join(Path(c).name if c.endswith((".py", ".ipynb", ".exe")) else c for c in cmd[:6]), flush=True)
    subprocess.run(cmd, cwd=ROOT, env=env, check=True)
    print(f"   done in {time.time() - t:.0f}s", flush=True)
print(f"{city}: ready. Clean files in", "data/clean" if city == "auckland" else f"data/cities/{city}/clean")
