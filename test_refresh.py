"""download_data.py --refresh: staged files replace live ones only when every check passes.  python -m unittest test_refresh"""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from download_data import swap_in


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


class SwapIn(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.stage, self.live = Path(self.tmp.name, "stage"), Path(self.tmp.name, "live")
        write(self.live / "rental" / "bonds.csv", "a,b\n" + "1,2\n" * 100)
        write(self.live / "amenities" / "mosques_osm_candidates.csv", "status,name\nkeep,reviewed\n")

    def tearDown(self):
        self.tmp.cleanup()

    def test_good_files_swap_in_and_reviewed_list_is_kept(self):
        write(self.stage / "rental" / "bonds.csv", "a,b\n" + "3,4\n" * 105)
        write(self.stage / "crime" / "new.csv", "x\n1\n")  # no live copy yet: added
        write(self.stage / "amenities" / "mosques_osm_candidates.csv", "status,name\nkeep,unreviewed\n")
        self.assertEqual(swap_in(self.stage, self.live), [])
        self.assertIn("3,4", (self.live / "rental" / "bonds.csv").read_text())
        self.assertTrue((self.live / "crime" / "new.csv").exists())
        self.assertIn("reviewed", (self.live / "amenities" / "mosques_osm_candidates.csv").read_text())
        self.assertNotIn("unreviewed", (self.live / "amenities" / "mosques_osm_candidates.csv").read_text())

    def test_one_bad_file_blocks_every_swap(self):
        write(self.stage / "crime" / "new.csv", "x\n1\n")
        write(self.stage / "rental" / "bonds.csv", "a,b\n" + "3,4\n" * 50)  # half the rows: a broken download
        failed = swap_in(self.stage, self.live)
        self.assertEqual(len(failed), 1)
        self.assertIn("50 rows vs 100 now", failed[0])
        self.assertFalse((self.live / "crime" / "new.csv").exists())
        self.assertIn("1,2", (self.live / "rental" / "bonds.csv").read_text())

    def test_changed_columns_and_shrunken_binary_fail(self):
        write(self.live / "boundaries" / "x.geojson", "x" * 1000)
        write(self.stage / "boundaries" / "x.geojson", "x" * 100)
        write(self.stage / "rental" / "bonds.csv", "a,c\n" + "3,4\n" * 100)
        failed = " ".join(swap_in(self.stage, self.live))
        self.assertIn("columns changed", failed)
        self.assertIn("100 bytes vs 1,000 now", failed)

    def test_data_root_moves_every_city_path(self):
        code = "import city; city.use('christchurch'); print(city.SHARED, city.DATA, city.SA2_FILE, sep='|')"
        out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True,
                             env={**os.environ, "DATA_ROOT": str(self.stage)}).stdout.strip().split("|")
        for p in out:
            self.assertTrue(Path(p).is_relative_to(self.stage), p)


class SourcesManifest(unittest.TestCase):
    """data/sources.yml is the one source list: the README and docs/data-sources.svg must be regenerated with it."""

    def test_manifest_complete_and_outputs_current(self):
        import sources
        fields = {"id", "name", "short", "group", "url", "format", "update_frequency", "geographic_unit", "date_range",
                  "access_date", "limitations", "used_for", "what_we_did", "file", "used_in"}
        for s in sources.M["sources"]:
            self.assertEqual(fields, set(s), s["id"])
            self.assertIn(s["group"], sources.M["groups"])
            self.assertTrue(s["url"] is None or s["url"].startswith("https://"), s["id"])
            self.assertEqual(s["used_in"]["cities"], list(s["access_date"]), s["id"])  # cities and access dates agree
        self.assertEqual((sources.ROOT / "docs" / "data-sources.svg").read_text(encoding="utf-8"),
                         sources.svg(sources.diagram(), sources.timeline()) + "\n", "run python sources.py")
        self.assertIn(sources.readme_block(), (sources.ROOT / "README.md").read_text(encoding="utf-8"), "run python sources.py")


if __name__ == "__main__":
    unittest.main()
