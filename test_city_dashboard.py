"""Cross-city regressions using only committed dashboard data: python -m unittest test_city_dashboard."""
import json
import unittest
from urllib.parse import parse_qs, urlparse

import pandas as pd
from streamlit.testing.v1 import AppTest

import city
from sales_data import council_sales
from search import load_data, with_home_rent


def app(view, name="christchurch", level="suburb", mosques=False):
    at = AppTest.from_file("app.py", default_timeout=35)
    for k, v in {"view": view, "city": name, "level": level, "show_mosques": mosques}.items():
        at.session_state[k] = v
    return at.run()


def copy(at):
    return "\n".join(x.value for x in at.markdown)


class CityDashboardTests(unittest.TestCase):
    def test_overview_switch_reconciles_headlines(self):
        at = app("Overview", "auckland")
        for key, values in (
            ("auckland", ("$643/wk", "$952,000", "1,656,486")),
            ("christchurch", ("$550/wk", "$703,000", "391,383")),
            ("auckland", ("$643/wk", "$952,000", "1,656,486")),
        ):
            at.selectbox(key="city").set_value(key).run()
            self.assertFalse(at.exception)
            for value in (*values, "2026 Q2", "2026 Q3"):
                self.assertIn(value, copy(at))

    def test_map_centres_are_local_at_both_levels(self):
        for name in ("auckland", "christchurch"):
            for level in ("suburb", "sa2"):
                at = app("Map lab", name, level)
                self.assertFalse(at.exception)
                fig = json.loads(at.get("plotly_chart")[0].proto.spec)
                center = fig["layout"]["mapbox"]["center"]
                self.assertEqual((center["lat"], center["lon"]), city.CITIES[name]["map_center"])
                self.assertTrue(fig["data"][0]["hovertext"])

    def test_christchurch_methods_and_mosque_source(self):
        at = app("Data & Methods", mosques=True)
        self.assertFalse(at.exception)
        message = copy(at)
        for value in ("179 Stats NZ", "1 August 2025", "4 mapped", "Christchurch City territorial authority", "90%"):
            self.assertIn(value, message)
        self.assertNotIn("633 Stats NZ", message)
        self.assertNotIn("Auckland Council", message)
        self.assertNotIn("33 mapped", message)

    def test_christchurch_listing_routes_and_filters(self):
        for level in ("suburb", "sa2"):
            at = app("Find a rental under my budget", level=level)
            self.assertFalse(at.exception)
            links = [u for table in at.dataframe for u in table.value.get("Live listings", [])]
            self.assertTrue(links)
            for link in links:
                url = urlparse(link)
                self.assertIn("/rent/canterbury/christchurch-city/", url.path)
                self.assertEqual(parse_qs(url.query)["price_max"], ["600"])
                self.assertEqual(parse_qs(url.query)["bedrooms_min"], ["3"])
                self.assertEqual(parse_qs(url.query)["property_type"], ["house"])

    def test_inner_city_defaults_and_partial_coverage(self):
        for view, widget in (("Find a rental under my budget", "find_apt_"), ("Family screen", "apt_")):
            at = app(view)
            self.assertFalse(at.checkbox(key=widget + "House").value)
            for kind in ("ALL", "Flat", "Apartment"):
                next(s for s in at.selectbox if s.label in ("Dwelling", "Home type")).set_value(kind).run()
                self.assertFalse(at.exception)
                self.assertTrue(at.checkbox(key=widget + kind).value)
        city.use("christchurch")
        try:
            data = load_data()
            row = with_home_rent(data["sa2"].query("sa2_name == 'Riccarton'"), data, "Flat", "ALL").iloc[0]
            self.assertEqual(row.quarters, 2)
            self.assertEqual(row.check, "verify")
            self.assertIn("2 of 4 quarters", row.check_note)
        finally:
            city.use("auckland")

    def test_auckland_school_cards_hidden_after_switch_and_riccarton_mosque(self):
        at = app("Explore suburb", "auckland", mosques=True)
        self.assertFalse(at.exception)
        for name in ("Al-Madinah School", "Zayed College for Girls"):
            self.assertIn(name, copy(at))
        at.selectbox(key="city").set_value("christchurch").run()
        at.selectbox(key="suburb").set_value("Riccarton").run()
        self.assertFalse(at.exception)
        message = copy(at)
        for name in ("Al-Madinah School", "Zayed College for Girls"):
            self.assertNotIn(name, message)
        mosque = next(row for table in at.dataframe for _, row in table.value.iterrows()
                      if row.get("Facility") == "Mosques (mapped)")
        self.assertEqual(mosque["Nearest"], "Al Noor Mosque")
        self.assertEqual(mosque["Straight-line distance"], "1.0 km")

    def test_sales_reader_does_not_treat_spar_as_fisher(self):
        raw = pd.DataFrame({
            "NAME": "Example City", "Date": pd.date_range("2025-03-31", periods=5, freq="QE"),
            "Median_SP": [600000, 610000, 615000, 620000, 625000],
            "Median_SP_Real": [610000, 620000, 625000, 628000, 625000],
            "Quantity": [1000, 1000, 1000, 1000, 200],
            "spar_chained": [1.1, 1.2, 1.3, None, None],
        })
        series = council_sales(raw, "Example City")
        self.assertEqual(series.provisional.tolist(), [False] * 4 + [True])
        self.assertTrue(series.hpi.isna().all())
        self.assertEqual(series.spar_index.dropna().tolist(), [1.1, 1.2, 1.3])
        self.assertEqual(series.loc[~series.provisional, "median_sale_price"].iloc[-1], 620000)
        with self.assertRaises(ValueError):
            council_sales(raw, "Wrong City")


if __name__ == "__main__":
    unittest.main()
