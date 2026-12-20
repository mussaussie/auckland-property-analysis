"""Crime context from all assigned SA2s, including hotspots omitted from a suburb headline."""
import time

import city

LOADED = time.time()  # app.py reloads this module when its file is newer (Streamlit Cloud keeps modules across deploys)


TYPES = {
    "Theft": "crime_theft", "Burglary": "crime_burglary", "Assault": "crime_assault",
    "Harm or endanger": "crime_harm_or_endanger_persons", "Robbery": "crime_robbery",
    "Sexual offences": "crime_sexual_offences",
}

def crime_note():
    """The city's own 12 months (city.py crime_period), read at call time so a city switch updates it."""
    return (
        f"NZ Police recorded victimisations, {city.CFG['crime_period']}. Rates use 2023 census residents. "
        "Victimisations are counted where they happened; visitors can also be victims. "
        "These are not the percentage of residents victimised or a street-level safety rating. "
        "The source excludes incidents inside dwellings except burglary. The data does not identify "
        "whether theft happened in a supermarket, shopping centre or home. "
        "Suburb breakdowns use whole assigned statistical areas, whose boundaries can extend beyond the suburb."
    )


def crime_parts(row, sa2):
    codes = [int(c) for c in str(row["sa2_codes"]).split(";")]
    return sa2.reindex(codes).copy()


def crime_explanation(row, parts):
    """Describe concentration without assuming why it occurs or calling an area safe."""
    notes = []
    if row.get("coverage") == "borrowed":
        notes.append("Wider-area estimate: these figures cover the source statistical area and neighbouring places, not this locality alone.")
    if parts["crime_total"].isna().any():
        notes.append("Some source-area counts are missing; a complete breakdown is unavailable.")
        return notes
    total = parts.crime_total.sum()
    pop = parts.population_2023.sum()
    notes.append(f"All assigned statistical areas together: {total:,.0f} recorded victimisations"
                 + (f", {1000 * total / pop:.1f} per 1,000 residents." if pop >= 100 else "; too few residents for a rate."))
    if row.get("has_hotspot_sa2") == True:  # noqa: E712 (NaN-safe: NaN is truthy)
        notes.append("The current suburb headline excludes source areas flagged as hotspots (over 300 per 1,000). "
                     "The breakdown below includes them. Excluding an area does not establish that the remaining streets are safe.")
    if total > 0:
        if len(parts) > 1:
            top = parts.loc[parts.crime_total.idxmax()]
            notes.append(f"{top.sa2_name} accounts for {top.crime_total:,.0f} of {total:,.0f} recorded victimisations "
                         f"({100 * top.crime_total / total:.0f}%). The suburb-wide figure does not describe every part equally.")
        else:
            notes.append("Only one statistical area supports this figure; the data cannot show differences within it.")
        counts = parts[list(TYPES.values())].sum()
        largest = counts.idxmax()
        label = next(k for k, v in TYPES.items() if v == largest)
        notes.append(f"{label} is the largest recorded category: {counts[largest]:,.0f} ({100 * counts[largest] / total:.0f}% of the total).")
    else:
        notes.append("No victimisations recorded in these source areas in this extract; this does not establish that no crime occurred.")
    return notes
