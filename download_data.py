"""Download the free raw datasets for one city's property dashboard (city.py: data/ for Auckland, data/cities/<city>/).

Run: python download_data.py   (re-running skips files that already exist)
     CITY=christchurch python download_data.py   (national files are shared from data/, see city.py)
     python download_data.py --refresh   (download everything again into data_refresh/, check it, then swap it in; see refresh())
"""
import csv
import os
import shutil
import subprocess
import sys
import time

import geopandas as gpd
import pandas as pd
import requests

from city import CFG, CITY, DATA, ROOT, SA2_FILE, SHARED
STATSNZ = "https://services2.arcgis.com/vKb0s8tBIA3bdocZ/arcgis/rest/services"
AKL = "https://services1.arcgis.com/n4yPwebTjJCmXB6W/arcgis/rest/services"
CKAN = "https://catalogue.data.govt.nz/api/3/action/package_show?id="
# shortcut: tenancy.govt.nz file names carry the release month, update these when MBIE republishes
TENANCY = "https://www.tenancy.govt.nz/assets/Uploads/Tenancy/Rental-bond-data/"


def get_json(url, params=None):
    for attempt in range(4):
        try:
            r = requests.get(url, params=params, timeout=120)
            r.raise_for_status()
            d = r.json()
            if "error" in d:
                raise RuntimeError(d["error"])
            return d
        except Exception as e:  # these services drop the odd request; retry before giving up
            if attempt == 3:
                raise
            print("  retry:", e)
            time.sleep(5 * (attempt + 1))


def download(url, path):
    if path.exists():
        return print("skip", path.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".part")
    with requests.get(url, stream=True, timeout=300) as r:
        r.raise_for_status()
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
    tmp.rename(path)
    print("ok  ", path.name, f"{path.stat().st_size / 1e6:.1f} MB")


def ckan_url(dataset, name_starts):
    for res in get_json(CKAN + dataset)["result"]["resources"]:
        if res["name"].startswith(name_starts):
            return res["url"]
    raise LookupError(f"{name_starts!r} not in {dataset}")


def arcgis_table(layer, path, centroid=False):
    """Page through an ArcGIS layer's attributes into a CSV; also write its field dictionary."""
    if path.exists():
        return print("skip", path.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    fields = get_json(layer, {"f": "json"})["fields"]
    with open(path.with_name(path.stem + "_fields.csv"), "w", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows([["name", "alias"]] + [[x["name"], x["alias"]] for x in fields])
    cols = [x["name"] for x in fields] + (["lon", "lat"] if centroid else [])
    tmp, offset = path.with_suffix(".part"), 0
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, cols)
        w.writeheader()
        while True:
            d = get_json(layer + "/query", {
                "where": "1=1", "outFields": "*", "returnGeometry": "false",
                "returnCentroid": str(centroid).lower(), "outSR": 4326,
                "orderByFields": "OBJECTID", "resultOffset": offset, "f": "json"})
            feats = d["features"]
            for ft in feats:
                row = ft["attributes"]
                if centroid and ft.get("centroid"):
                    row["lon"], row["lat"] = ft["centroid"]["x"], ft["centroid"]["y"]
                w.writerow(row)
            offset += len(feats)
            if offset % 50000 < len(feats):
                print("  ", path.name, offset, flush=True)
            if not feats or not d.get("exceededTransferLimit"):
                break
    tmp.rename(path)
    print("ok  ", path.name, offset, "rows")


def read_layer(name):
    """Read a whole Stats NZ boundary layer, paging past the 2,000 feature limit."""
    # maxAllowableOffset ~10 m keeps the national file small enough for a web map
    q = "/FeatureServer/0/query?where=1%3D1&outFields=*&outSR=4326&maxAllowableOffset=0.0001&f=geojson"
    parts, offset = [], 0
    while True:
        g = gpd.read_file(f"{STATSNZ}/{name}{q}&orderByFields=OBJECTID&resultOffset={offset}")
        parts.append(g)
        offset += len(g)
        if len(g) < 2000:
            return pd.concat(parts)


def boundaries():
    out = SA2_FILE
    if out.exists():
        return print("skip", out.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    nat = SHARED / "boundaries"
    # 2018 SA2s are needed to map MBIE rents (published on older SA2 codes) onto 2023 SA2s; national files, shared by all cities
    if not (nat / "nz_sa2_2023.geojson").exists():
        nat.mkdir(parents=True, exist_ok=True)
        read_layer("Statistical_Area_2_2018").to_file(nat / "nz_sa2_2018.geojson", driver="GeoJSON")
        read_layer("Statistical_Area_2_2023").to_file(nat / "nz_sa2_2023.geojson", driver="GeoJSON")
    sa2 = gpd.read_file(nat / "nz_sa2_2023.geojson")
    if CITY == "auckland":  # the Auckland region (one council)
        rc = read_layer("Regional_Council_2023")
        area = rc[rc.filter(like="NAME").iloc[:, 0].str.contains("Auckland")].geometry.iloc[0]
    else:  # the city's territorial authorities
        ta = read_layer("Territorial_Authority_2023")
        area = ta[ta["TA2023_V1_00_NAME"].isin(CFG["tas"])].union_all()
    sa2 = sa2[sa2.geometry.notna()]
    sa2 = sa2[sa2.representative_point().within(area)]
    assert len(sa2) > 10 and (CITY != "auckland" or 500 < len(sa2) < 700), len(sa2)  # Auckland has roughly 600 SA2s
    sa2.to_file(out, driver="GeoJSON")
    print("ok  ", out.name, len(sa2), "SA2s")


def suburbs():
    """LINZ NZ Suburbs and Localities (CC BY 4.0) in the city: suburbs, rural localities and islands; bays and lakes are water."""
    out = DATA / "boundaries" / f"{CITY}_suburbs_linz.geojson"
    if out.exists():
        return print("skip", out.name)
    url = ("https://services.arcgis.com/xdsHIIxuCWByZiCB/arcgis/rest/services/LINZ_NZ_Suburbs_and_Localities/FeatureServer/0/query"
           # LIKE: border suburbs (Pukekohe, Waiuku) are tagged "Auckland, Waikato District"
           f"?where=territorial_authority_ascii+like+%27%25{CFG['linz_ta'].replace(' ', '+')}%25%27+and+type+in+(%27Suburb%27,%27Locality%27,%27Island%27)"
           "&outFields=id,name,name_ascii,additional_name,type,major_name,population_estimate&outSR=4326&f=geojson")
    g = gpd.read_file(url)
    assert 10 < len(g) < 2000, len(g)  # under the 2,000 page limit, so one request is the whole set
    g.to_file(out, driver="GeoJSON")
    print("ok  ", out.name, len(g), dict(g["type"].value_counts()))  # g.type is the geometry type


def city_bbox():
    """The city's SA2 extent (lon/lat), to read only its part of the OpenStreetMap extract."""
    return tuple(gpd.read_file(SA2_FILE).total_bounds)


def sa1_population():
    """2023 census residents by SA1 (Stats NZ, coast-clipped layer); evidence for the SA2 -> suburb review."""
    out = DATA / "census" / f"sa1_2023_population_{CITY}.geojson"
    if out.exists():
        return print("skip", out.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    x0, y0, x1, y1 = gpd.read_file(SA2_FILE).total_bounds
    q = (f"{STATSNZ}/2023_Census_totals_by_topic_for_individuals_by_SA1/FeatureServer/0/query?where=1%3D1"
         f"&geometry={x0},{y0},{x1},{y1}&geometryType=esriGeometryEnvelope&inSR=4326&spatialRel=esriSpatialRelIntersects"
         "&outFields=SA12023_V1_00,VAR_1_3&outSR=4326&orderByFields=OBJECTID&f=geojson")  # VAR_1_3 = 2023 residents
    parts, offset = [], 0
    while True:  # the envelope also takes in some Northland and Waikato SA1s; match SA1s to Auckland SA2s before use
        g = gpd.read_file(f"{q}&resultOffset={offset}")
        parts.append(g)
        offset += len(g)
        if len(g) < 2000:
            break
    pd.concat(parts).to_file(out, driver="GeoJSON")
    print("ok  ", out.name, offset, "SA1s")


def crime():
    """Police victimisations for the city's region by month, crime type and meshblock (Tableau CSV export).
    The region (e.g. Canterbury) is wider than the city; build_master keeps only meshblocks inside the city's SA2s."""
    out = DATA / "crime" / f"police_victimisations_{CITY}_meshblock.csv"
    if out.exists():
        return print("skip", out.name)
    out.parent.mkdir(parents=True, exist_ok=True)
    url = "https://public.tableau.com/views/VictimisationsTimeandPlace/Map.csv"
    divisions = ["Assault", "Sexual Offences", "Harm or endanger persons",
                 "Robbery, blackmail, and extortion", "Burglary", "Theft"]
    tmp, total = out.with_suffix(".part"), 0
    with open(tmp, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["year_month", "anzsoc_division", "meshblock", "lat", "lon", "victimisations"])
        # the report holds a rolling 4 years; months outside it come back empty
        for month in pd.date_range("2022-01-01", pd.Timestamp.today(), freq="MS").strftime("%Y-%m-%d"):
            for div in divisions:
                for attempt in range(4):
                    try:
                        r = requests.get(url, timeout=120, headers={"User-Agent": "Mozilla/5.0"}, params={
                            ":showVizHome": "no", "Region": CFG["region"], "Year Month": month,
                            # Tableau splits filter values on commas unless they are escaped
                            "ANZSOC Division": div.replace(",", "\\,"),
                            "Select Level of Detail for Map": "4"})  # 4 = meshblock
                        if r.ok:
                            break
                    except requests.RequestException as e:  # Tableau drops the odd connection (6 Dec 2026, at 2025-01)
                        if attempt == 3:
                            raise
                        print("  retry:", e, flush=True)
                    time.sleep(5 * (attempt + 1))
                r.raise_for_status()
                for row in csv.DictReader(r.content.decode("utf-8-sig").splitlines()):
                    n = int(row["Number of Victimisations"].replace(",", ""))
                    total += n
                    w.writerow([month[:7], div, row["Map Detail Name"], row["Latitude (generated)"],
                                row["Longitude (generated)"], n])
            print("  ", month[:7], total, flush=True)
    assert total > (100000 if CITY == "auckland" else 1000), total  # Auckland records roughly 100k victimisations a year
    tmp.rename(out)
    print("ok  ", out.name, total, "victimisations")


def osm_amenities():
    """Auckland GP practices and halal food places from the Geofabrik NZ OpenStreetMap extract (ODbL)."""
    am = DATA / "amenities"
    am.mkdir(parents=True, exist_ok=True)
    gp_out, halal_out = am / f"gp_clinics_{CITY}.csv", am / f"halal_shops_{CITY}.csv"
    if gp_out.exists() and halal_out.exists():
        return print("skip", gp_out.name, halal_out.name)
    import re
    import numpy as np
    import pyogrio  # GDAL's OSM driver reads .pbf directly; no extra package needed
    pbf = SHARED / "amenities" / "osm" / "new-zealand-latest.osm.pbf"
    where = "other_tags LIKE '%doctor%' OR other_tags LIKE '%halal%' OR other_tags LIKE '%clinic%' OR name LIKE '%halal%'"
    parts = []
    for layer, extra in [("points", ""), ("multipolygons", " OR amenity IN ('doctors','clinic')")]:
        g = pyogrio.read_dataframe(pbf, layer=layer, bbox=city_bbox(), where=where + extra)
        g["osm_id"] = g.filter(regex="^osm_(way_)?id$").bfill(axis=1).iloc[:, 0]
        g["geometry"] = g.to_crs(2193).representative_point().to_crs(4326)  # buildings -> one point
        parts.append(g)
    g = pd.concat(parts, ignore_index=True)
    sa2 = gpd.read_file(SA2_FILE)[["geometry"]].to_crs(4326)
    g = g[g.index.isin(gpd.sjoin(g, sa2, predicate="within").index)].copy()  # inside an Auckland SA2 (no union: polygons are simplified)
    tag = lambda k: g.other_tags.str.extract(r'"' + re.escape(k) + r'"=>"([^"]*)"')[0]
    for k in ["amenity", "shop", "healthcare", "healthcare:speciality", "diet:halal", "cuisine"]:
        g[k] = g[k].fillna(tag(k)) if k in g else tag(k)
    g["lat"], g["lon"] = g.geometry.y.round(6), g.geometry.x.round(6)
    name = g.name.fillna("")

    # GP: a doctors' surgery (or a clinic named like one), not tagged with a non-general speciality, not a specialist by name
    general = g["healthcare:speciality"].isna() | g["healthcare:speciality"].str.contains("general", na=False)
    gp_name = name.str.contains(r"medical|family (?:practice|doctor|health)|doctors|accident|urgent|health cent", case=False)
    not_gp = name.str.contains(r"specialist|gyn|physio|dermat|radiolog|imaging|orthop|surgical|eye|skin|cosmetic|face doctor|oriental|fertility|dental|lab", case=False)
    is_gp = ((g.amenity.eq("doctors") | g.healthcare.eq("doctor")) | (g.amenity.eq("clinic") & gp_name)) & general & ~not_gp
    gp = g[is_gp].drop_duplicates(["name", "lat", "lon"])

    # Halal: tagged diet:halal yes/only, or 'halal' in the name unless tagged no
    halal = g[g["diet:halal"].isin(["yes", "only"]) | (name.str.contains("halal", case=False) & g["diet:halal"].ne("no"))].copy()
    meat = halal.shop.str.contains("butcher", na=False) | halal.name.str.contains(r"meat|butcher", case=False, na=False)
    halal["kind"] = np.where(meat, "butcher", np.where(halal.shop.notna(), "shop", "eatery"))
    halal = halal.drop_duplicates(["name", "lat", "lon"])

    cols = ["osm_id", "name", "amenity", "shop", "healthcare", "healthcare:speciality", "diet:halal", "cuisine", "lat", "lon"]
    gp[cols].to_csv(gp_out, index=False)
    halal[["kind", *cols]].to_csv(halal_out, index=False)
    print("ok  ", gp_out.name, len(gp), "|", halal_out.name, len(halal), dict(halal.kind.value_counts()))


def osm_parks():
    """Auckland public playgrounds and parks from the same OpenStreetMap extract (ODbL). Slow: ~3 min to scan the pbf."""
    am = DATA / "amenities"
    am.mkdir(parents=True, exist_ok=True)
    pg_out, park_out = am / f"playgrounds_{CITY}.csv", am / f"parks_{CITY}.csv"
    if pg_out.exists() and park_out.exists():
        return print("skip", pg_out.name, park_out.name)
    import pyogrio
    pbf, bbox = SHARED / "amenities" / "osm" / "new-zealand-latest.osm.pbf", city_bbox()
    pts = pyogrio.read_dataframe(pbf, layer="points", bbox=bbox, where="other_tags LIKE '%\"leisure\"=>\"playground\"%' OR other_tags LIKE '%\"leisure\"=>\"park\"%'")
    pts["leisure"] = pts.other_tags.str.extract(r'"leisure"=>"([^"]*)"')[0]
    polys = pyogrio.read_dataframe(pbf, layer="multipolygons", bbox=bbox, where="leisure IN ('playground','park')")
    polys["osm_id"] = polys.filter(regex="^osm_(way_)?id$").bfill(axis=1).iloc[:, 0]
    g = pd.concat([pts, polys], ignore_index=True)[["osm_id", "name", "leisure", "other_tags", "geometry"]].to_crs(2193)
    access = g.other_tags.str.extract(r'"access"=>"([^"]*)"')[0]
    private = access.isin(["private", "no", "customers"])  # school, childcare and fast-food playgrounds; private parks
    print(f"     dropped {private.sum()} private / customer-only features")
    g = g[~private].copy()
    g["area_ha"] = (g.area / 1e4).round(2)
    parks = g[g.leisure == "park"]
    play = g[g.leisure == "playground"].copy()
    # Most playgrounds have no name: label them by the park they sit in
    inside = gpd.sjoin(gpd.GeoDataFrame(play[[]], geometry=play.representative_point()), parks[["name", "area_ha", "geometry"]], predicate="within")
    play["park_name"] = inside.sort_values("area_ha").groupby(level=0)["name"].first()  # smallest enclosing park
    sa2 = gpd.read_file(SA2_FILE)[["geometry"]].to_crs(2193)
    out = []
    for d in (play, parks):
        d = d.assign(geometry=d.representative_point())
        d = d[d.index.isin(gpd.sjoin(d, sa2, predicate="within").index)].to_crs(4326)
        d["lat"], d["lon"] = d.geometry.y.round(6), d.geometry.x.round(6)
        out.append(d.drop_duplicates(["lat", "lon"]))
    play, parks = out
    play[["osm_id", "name", "park_name", "area_ha", "lat", "lon"]].to_csv(pg_out, index=False)
    parks[["osm_id", "name", "area_ha", "lat", "lon"]].to_csv(park_out, index=False)
    print("ok  ", pg_out.name, len(play), f"({play.park_name.notna().sum()} inside a mapped park) |", park_out.name, len(parks))


def osm_shops():
    """Auckland supermarkets of the main chains and shopping centres, same OpenStreetMap extract (ODbL)."""
    am = DATA / "amenities"
    am.mkdir(parents=True, exist_ok=True)
    sm_out, mall_out = am / f"supermarkets_{CITY}.csv", am / f"shopping_centres_{CITY}.csv"
    if sm_out.exists() and mall_out.exists():
        return print("skip", sm_out.name, mall_out.name)
    import pyogrio
    pbf, bbox = SHARED / "amenities" / "osm" / "new-zealand-latest.osm.pbf", city_bbox()
    pts = pyogrio.read_dataframe(pbf, layer="points", bbox=bbox, where="other_tags LIKE '%\"shop\"=>\"supermarket\"%' OR other_tags LIKE '%\"shop\"=>\"mall\"%'")
    pts["shop"] = pts.other_tags.str.extract(r'"shop"=>"([^"]*)"')[0]
    polys = pyogrio.read_dataframe(pbf, layer="multipolygons", bbox=bbox, where="shop IN ('supermarket','mall')")
    polys["osm_id"] = polys.filter(regex="^osm_(way_)?id$").bfill(axis=1).iloc[:, 0]
    g = pd.concat([pts, polys], ignore_index=True)[["osm_id", "name", "shop", "other_tags", "geometry"]].to_crs(2193)
    g["brand"] = g.other_tags.str.extract(r'"brand"=>"([^"]*)"')[0]
    g["branch"] = g.other_tags.str.extract(r'"branch"=>"([^"]*)"')[0]
    g["site_ha"] = (g.area / 1e4).round(2)  # 0 for points
    g = g.assign(geometry=g.representative_point())  # buildings -> one point
    sa2 = gpd.read_file(SA2_FILE)[["geometry"]].to_crs(2193)
    g = g[g.index.isin(gpd.sjoin(g, sa2, predicate="within").index)].to_crs(4326)
    g["lat"], g["lon"] = g.geometry.y.round(6), g.geometry.x.round(6)
    # Main chains by brand tag, else by name. Countdown was renamed Woolworths (2023-24); old tags still say Countdown.
    chains = {"Woolworths": r"woolworths|countdown", "New World": r"new world", "PAK'nSAVE": r"pak.?n.?save",
              "FreshChoice": r"fresh ?choice", "SuperValue": r"super ?value"}
    text = g.brand.fillna("") + " " + g.name.fillna("")
    g["chain"] = None
    for chain, pattern in chains.items():
        g.loc[g.chain.isna() & text.str.contains(pattern, case=False), "chain"] = chain
    sm = g[(g.shop == "supermarket") & g.chain.notna()].copy()
    # Name stores by chain and branch ("Woolworths Westgate"); most OSM names are the chain alone
    has_branch = [isinstance(b, str) and b not in str(n) for n, b in zip(sm.name, sm.branch)]
    sm["name"] = (sm.chain + " " + sm.branch).where(has_branch, sm.name.fillna(sm.chain))
    # A store mapped as both a point and a building counts once: same name within about 100 m (3 decimals of a degree)
    near = lambda d: d.assign(_k=d.lat.round(3).astype(str) + d.lon.round(3).astype(str)).drop_duplicates(["name", "_k"])
    sm = near(sm.assign(name=sm.chain).sort_values("branch")).assign(name=lambda d: sm.name.loc[d.index])  # by chain: one copy may lack the branch; keep the one with it
    # Shopping centre = named shop=mall mapped as a site of 0.5 ha or more. Points and small sites are mostly single shops,
    # clinics or arcades tagged 'mall' (checked 24 Nov 2026). City Works Depot is a food and creative precinct, not a centre.
    mall = near(g[(g.shop == "mall") & g.name.notna() & (g.site_ha >= 0.5) & (g.name != "City Works Depot")])
    sm[["osm_id", "name", "chain", "brand", "branch", "lat", "lon"]].to_csv(sm_out, index=False)
    mall[["osm_id", "name", "site_ha", "lat", "lon"]].to_csv(mall_out, index=False)
    print("ok  ", sm_out.name, len(sm), dict(sm.chain.value_counts()), "|", mall_out.name, len(mall))


def osm_mosques():
    """The city's Muslim places of worship from the same OpenStreetMap extract (ODbL), cleaned for review.
    Writes every candidate with keep/drop and the reason; File 3 should only use it after the user has reviewed the list."""
    am = DATA / "amenities"
    am.mkdir(parents=True, exist_ok=True)
    out = am / "mosques_osm_candidates.csv"
    if out.exists():
        return print("skip", out.name)
    import re
    import pyogrio
    pbf, bbox = SHARED / "amenities" / "osm" / "new-zealand-latest.osm.pbf", city_bbox()
    where = "other_tags LIKE '%\"religion\"=>\"muslim\"%'"
    parts = []
    for layer in ("points", "multipolygons"):
        g = pyogrio.read_dataframe(pbf, layer=layer, bbox=bbox, where=where)
        g["osm_id"] = g.filter(regex="^osm_(way_)?id$").bfill(axis=1).iloc[:, 0]
        g["mapped_as"] = "point" if layer == "points" else "building/area"
        parts.append(g)
    g = pd.concat(parts, ignore_index=True)
    tag = lambda k: g.other_tags.str.extract(r'"' + re.escape(k) + r'"=>"([^"]*)"')[0]
    g["amenity"] = g["amenity"].fillna(tag("amenity")) if "amenity" in g else tag("amenity")
    g["building"] = g["building"].fillna(tag("building")) if "building" in g else tag("building")
    for k in ["addr:housenumber", "addr:street", "addr:suburb", "operator", "denomination"]:
        g[k] = tag(k)
    g = g[g.amenity.eq("place_of_worship") | g.building.eq("mosque")].to_crs(2193)
    g = g.assign(geometry=g.representative_point())
    sa2 = gpd.read_file(SA2_FILE)[["geometry"]].to_crs(2193)
    g = g[g.index.isin(gpd.sjoin(g, sa2, predicate="within").index)].copy()
    g["address"] = (g["addr:housenumber"].fillna("") + " " + g["addr:street"].fillna("") + ", " + g["addr:suburb"].fillna("")).str.strip(" ,")
    g["status"], g["reason"] = "keep", ""

    # Institutional prayer rooms (not open community mosques), by name or operator
    inst = (g.name.fillna("") + " " + g.operator.fillna("")).str.contains(
        r"universit|\baut\b|hospital|airport|school|college|campus|prayer room|chaplain", case=False)
    g.loc[inst, ["status", "reason"]] = ["drop", "institutional prayer room (name/operator)"]

    # Within ~100 m of a verified mosque: the same site, already counted
    if (am / "mosques_verified.csv").exists():  # Auckland: the user's verified list; Hamilton: a site OSM tags otherwise
        v = pd.read_csv(am / "mosques_verified.csv").query("status == 'verified'")
        v = gpd.GeoDataFrame(v, geometry=gpd.points_from_xy(v.lon, v.lat), crs=4326).to_crs(2193)
        hit = gpd.sjoin_nearest(g[["geometry"]], v[["name", "geometry"]], max_distance=100, distance_col="m")
        hit = hit[~hit.index.duplicated()]
        dup_v = g.index.isin(hit.index) & g.status.eq("keep")
        g.loc[dup_v, "status"] = "drop"
        g.loc[dup_v, "reason"] = "same site as verified: " + hit.loc[g.index[dup_v], "name"]

    # Point + building of one site: keep one per ~100 m (prefer the building, then a named feature)
    g = g.sort_values(["mapped_as", "name"], na_position="last")  # 'building/area' sorts before 'point'
    kept = g[g.status.eq("keep")]
    for i in kept.index:
        if g.at[i, "status"] != "keep":
            continue
        near = kept.index[(kept.distance(g.at[i, "geometry"]) <= 100) & (kept.index != i)]
        near = [j for j in near if g.at[j, "status"] == "keep"]
        g.loc[near, ["status", "reason"]] = ["drop", f"duplicate of osm {g.at[i, 'osm_id']} within 100 m"]
        if pd.isna(g.at[i, "name"]) and g.loc[near, "name"].notna().any():  # unnamed building takes its point's name
            g.at[i, "name"] = g.loc[near, "name"].dropna().iloc[0]

    g = g.to_crs(4326)
    g["lat"], g["lon"] = g.geometry.y.round(6), g.geometry.x.round(6)
    g = g.sort_values(["status", "name"], ascending=[False, True])
    g[["status", "reason", "osm_id", "name", "address", "operator", "denomination", "mapped_as", "lat", "lon"]].to_csv(out, index=False)
    print("ok  ", out.name, len(g), dict(g.status.value_counts()))


def arcgis_points(layer, path, oid, fields):
    """Page through a point layer (fields + lon/lat) into a CSV; for councils whose layer is not keyed on OBJECTID."""
    if path.exists():
        return print("skip", path.name)
    path.parent.mkdir(parents=True, exist_ok=True)
    rows, offset = [], 0
    while True:
        d = get_json(layer + "/query", {"where": "1=1", "outFields": ",".join(fields), "returnGeometry": "true", "outSR": 4326,
                                        "orderByFields": oid, "resultOffset": offset, "resultRecordCount": 2000, "f": "json"})
        rows += [{**f["attributes"], "lon": f["geometry"]["x"], "lat": f["geometry"]["y"]} for f in d["features"] if f.get("geometry")]
        offset += len(d["features"])
        if not d["features"] or not d.get("exceededTransferLimit"):
            break
    pd.DataFrame(rows).to_csv(path, index=False)
    print("ok  ", path.name, len(rows), "rows")


def osm_stops():
    """Bus and train stops from the OpenStreetMap extract (ODbL), for cities without an Auckland Transport GTFS feed.
    Same columns as GTFS stops.txt; location_type 0 = a stop or platform."""
    out = DATA / "amenities" / f"{CITY}_stops.csv"
    if out.exists():
        return print("skip", out.name)
    import pyogrio
    pbf = SHARED / "amenities" / "osm" / "new-zealand-latest.osm.pbf"
    g = pyogrio.read_dataframe(pbf, layer="points", bbox=city_bbox(), where=(
        "highway = 'bus_stop' OR other_tags LIKE '%\"public_transport\"=>\"platform\"%' OR other_tags LIKE '%\"railway\"=>\"halt\"%'"))
    g = g[g.index.isin(gpd.sjoin(g, gpd.read_file(SA2_FILE)[["geometry"]], predicate="within").index)]
    pd.DataFrame({"stop_lat": g.geometry.y.round(6), "stop_lon": g.geometry.x.round(6), "location_type": 0}).drop_duplicates().to_csv(out, index=False)
    print("ok  ", out.name, len(g), "stops")


REVIEWED = {"mosques_osm_candidates.csv", "mosques_verified.csv"}  # edited by hand: a refresh never overwrites them


def shape(path):
    """A CSV's header line and data-line count (quoted line breaks would count twice; none of the raw CSVs have them)."""
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        return f.readline().strip(), sum(1 for _ in f)


def problems(new, old):
    """Why a staged file should not replace the live one: empty, a changed CSV header, 10%+ fewer rows, or under half the size."""
    if new.stat().st_size == 0:
        return ["empty"]
    if new.suffix == ".csv":
        (h_new, n_new), (h_old, n_old) = shape(new), shape(old)
        return ((["columns changed"] if h_new != h_old else []) +
                ([f"{n_new:,} rows vs {n_old:,} now"] if n_new < 0.9 * n_old else []))
    return [f"{new.stat().st_size:,} bytes vs {old.stat().st_size:,} now"] if new.stat().st_size < 0.5 * old.stat().st_size else []


def swap_in(stage, live):
    """Move every staged file over its live copy, but only if all pass problems(); hand-reviewed lists stay in stage.
    Returns the failures (nothing is moved when there are any)."""
    moves, failed = [], []
    for new in sorted(p for p in stage.rglob("*") if p.is_file() and not p.name.endswith(".part")):
        old = live / new.relative_to(stage)
        if old.name in REVIEWED and old.exists():
            print("kept (reviewed by hand):", old, "| new list to review:", new)
            continue
        failed += [f"{old.relative_to(live)}: {p}" for p in (problems(new, old) if old.exists() else [])]
        moves.append((new, old))
    if failed:
        return failed
    for new, old in moves:
        old.parent.mkdir(parents=True, exist_ok=True)
        os.replace(new, old)
        print("updated", old.relative_to(live))
    return []


def refresh():
    """Rebuilding alone reuses old snapshots (how the sale prices went stale, Dec 2026). Download every source again into
    data_refresh/ (a normal run with DATA_ROOT pointing there), then swap the files in only if every check passes.
    shortcut: the MBIE file names carry their release month (TENANCY below); update them first or the same files come back."""
    stage, live = ROOT / "data_refresh", SHARED
    shutil.rmtree(stage, ignore_errors=True)
    subprocess.run([sys.executable, __file__], env={**os.environ, "DATA_ROOT": str(stage)}, check=True)
    failed = swap_in(stage, live)
    if failed:
        sys.exit("Refresh NOT applied (live files unchanged; new files left in data_refresh/):\n  " + "\n  ".join(failed))
    print("Refresh applied. Rebuild next: python build_city.py", CITY)


if __name__ == "__main__" and "--refresh" in sys.argv:
    refresh()
elif __name__ == "__main__":
    nat = SHARED  # national files, downloaded once and shared by every city
    crime()
    download(TENANCY + "detailed-quarterly-tenancy-q1-2020q3-november-2026.csv", nat / "rental" / "mbie_quarterly_sa2_2020_2026.csv")
    download(TENANCY + "detailed-quarterly-tenancy-93-to-19.zip", nat / "rental" / "mbie_quarterly_sa2_1993_2019.zip")
    download(TENANCY + "detailed-monthly-tla-tenancy-december-2026.csv", nat / "rental" / "mbie_monthly_ta.csv")

    download(ckan_url("c1923d33-e781-46c9-9ea1-d9b850082be4", "Schools Directory"), nat / "amenities" / "schools_directory.csv")

    download(ckan_url("urban-development", "NPS UD data catalogue"), nat / "property_prices" / "hud_ta_sales_rents.zip")

    # manual: NZDep2023 by SA2 (University of Otago, CC BY 4.0); the server refuses scripts (403), so save it from a browser:
    # https://otago.ac.nz/__data/assets/text_file/0023/593141/NZDep2023_WgtAvSA2-text.txt -> data/census/nzdep2023_sa2.txt
    if not (ROOT / "data" / "census" / "nzdep2023_sa2.txt").exists():  # live copy: a --refresh run does not stage it
        print("MISSING data/census/nzdep2023_sa2.txt: download it by hand (see comment above)")

    boundaries()
    suburbs()
    sa1_population()

    # OpenStreetMap NZ extract (~400 MB, ODbL); the osm_* functions keep the city's GPs, halal food, parks and shops
    download("https://download.geofabrik.de/australia-oceania/new-zealand-latest.osm.pbf", nat / "amenities" / "osm" / "new-zealand-latest.osm.pbf")
    osm_amenities()
    osm_parks()
    osm_shops()

    census = STATSNZ + "/2023_Census_totals_by_topic_for_{}_by_SA2/FeatureServer/{}"
    # layer 3 = individuals part 2; its coast-clipped twin (layer 2) is published empty. National tables: every city shares them.
    for topic, layer in [("individuals", 0), ("individuals", 3), ("households", 0), ("dwellings", 0)]:
        suffix = "_part2" if layer == 3 else ""
        arcgis_table(census.format(topic, layer), nat / "census" / f"census_2013_2018_2023_{topic}{suffix}_sa2.csv")

    if CITY == "auckland":
        download("https://gtfs.at.govt.nz/gtfs.zip", DATA / "amenities" / "at_gtfs.zip")
        # slowest step: ~624k rating units at 2,000 per request
        arcgis_table(AKL + "/AGOL_RateAccountInfo1_gdb/FeatureServer/0", DATA / "property_prices" / "auckland_cv_2021_2024.csv", centroid=True)
    else:
        osm_stops()
        osm_mosques()  # unreviewed OpenStreetMap list (Auckland's was reviewed by hand)
    if CFG["cv"] == "christchurch":  # Christchurch City Council VDH current rating values (CC BY 4.0): 2025 revaluation
        arcgis_points("https://gis.ccc.govt.nz/server/rest/services/OpenData/Property/FeatureServer/21",
                      DATA / "property_prices" / "christchurch_cv.csv", "drvVDHCurrentRatingUnitValueID",
                      ["ValuationReference", "CapitalValue", "LandValue", "ImprovementsValue"])
