"""Cross-city regressions using only committed dashboard data: python -m unittest test_city_dashboard."""
import json
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlparse

import pandas as pd
import streamlit as st
from streamlit.testing.v1 import AppTest

import city
import search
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
            ("auckland", ("$647/wk", "$952,000", "1,656,486")),
            ("christchurch", ("$553/wk", "$703,000", "391,383")),
            ("auckland", ("$647/wk", "$952,000", "1,656,486")),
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
                self.assertEqual(parse_qs(url.query)["price_max"], [str(at.number_input[0].value)])  # the budget the page starts at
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

    def test_long_session_switching_never_shows_the_other_citys_areas(self):
        # One long-lived session (like a visitor flipping the City picker), not a fresh app per city: the 5 Dec bug showed
        # Auckland's Papakura/Pukekohe rows under a Christchurch heading after a switch, from a cache keyed too loosely.
        only = {}
        for name in ("auckland", "christchurch"):
            city.use(name)
            only[name] = {n for level in ("suburb", "sa2") for n in load_data(level)["sa2"]["sa2_name"]}
        city.use("auckland")
        only = {"auckland": only["auckland"] - only["christchurch"], "christchurch": only["christchurch"] - only["auckland"]}
        at = app("Overview", "auckland")
        for view in ("Overview", "Yield & rent screen", "Find a rental under my budget", "Family screen"):
            at.session_state["view"] = view
            for name in ("christchurch", "auckland", "christchurch", "auckland"):
                at.selectbox(key="city").set_value(name).run()
                self.assertFalse(at.exception, (view, name))
                other = "auckland" if name == "christchurch" else "christchurch"
                shown = {v for t in at.dataframe for col in ("Area", "Suburb") if col in t.value for v in t.value[col]}
                self.assertTrue(shown, (view, name))
                self.assertFalse(shown & only[other], (view, name, sorted(shown & only[other])[:5]))
                self.assertIn(city.CITIES[name]["name"], copy(at))

    def test_stale_loader_cannot_put_auckland_rows_under_christchurch(self):
        # Simulates the 5 Dec cause: an old search.py on the server kept loading Auckland after the switch.
        real = search.load_data

        def stale(level="suburb"):
            chosen = city.CITY
            city.use("auckland")
            try:
                return real(level)
            finally:
                city.use(chosen)

        st.cache_data.clear()
        with mock.patch.object(search, "load_data", stale):
            at = app("Overview", "auckland")
            self.assertFalse(at.exception)
            self.assertTrue(at.dataframe)
            at.selectbox(key="city").set_value("christchurch").run()
            self.assertFalse(at.dataframe)  # nothing rendered from the wrong city
            self.assertIn("Christchurch data did not load correctly", "\n".join(e.value for e in at.error))
        st.cache_data.clear()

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

    def test_wellington_without_valuations(self):
        """cv=None: every page opens at both levels, no investment-screen card, the Rent & Market tab, no Auckland schools."""
        views = ["Overview", "Ask Wellington", "Rent in Wellington", "Explore suburb", "Compare suburbs", "Map lab",
                 "Suburb in plain English", "Find a rental under my budget", "Family screen", "Data & Methods", "Glossary"]
        for level in ("suburb", "sa2"):
            for view in views:
                at = app(view, "wellington", level)
                self.assertFalse(at.exception, f"{view} ({level}): {[e.value for e in at.exception][:1]}")
                if view == "Explore suburb":
                    self.assertNotIn("Not in the investment screen", copy(at))
                    self.assertIn("Rent & Market", [t.label for t in at.tabs])
                    self.assertNotIn("Al-Madinah School", copy(at))
        self.assertNotIn("Yield & rent screen", at.radio(key="view").options)
        for c in ("christchurch", "wellington"):
            cols = pd.read_csv(city.SHARED / "cities" / c / "clean" / "suburb_profiles.csv", nrows=1).columns
            self.assertFalse({"km_to_al_madinah_coed", "km_to_zayed_college_girls"} & set(cols), c)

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
