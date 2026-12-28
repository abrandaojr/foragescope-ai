"""Score every soil unit of the Harmonized World Soil Database 2 for every forage.

A unit holds up to 12 soils with their share of the area. Each soil gets the lowest of four ratings (drainage, aluminum,
salt and heavy clay) and the unit gets the mean of its soils by share, so 60 means that the forage meets no published
soil obstacle on about 60% of the unit. Limits of the obstacles: Fertility Capability Classification, version 4 (Sanchez et al., 2003).
Ratings by forage: soil section of its Tropical Forages page, stored in config/forages.json.
"""
import json
import sys
import tempfile
import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parents[2] / "shared/forage_environment"
AL_TOXIC, SALINE = 60, 4  # percent of the exchange complex, dS/m

# Rating on poorly and very poorly drained soils; al: s sensitive, m not stated or moderate, t tolerant (s and m share one limit, see docs/calculation_review.md); salt: rating on saline soils;
# clay: rating on Vertisols, the heavy cracking clays, which replaces the drainage rating when the page names them.
RULES = {
    "brizantha": dict(poor=0, very_poor=0, al="t", why="Generally intolerant of poorly drained soils. Tolerant of high aluminum."),
    "decumbens": dict(poor=50, very_poor=0, al="t", clay=0, why="The page says not even temporary waterlogging, but Dias-Filho and Carvalho (2000) measured moderate tolerance; heavy clays are a problem. Tolerant of high aluminum saturation."),
    "humidicola": dict(poor=100, very_poor=50, al="t", clay=100, why="Found in seasonally swampy grassland; sands to heavy cracking clays; high aluminum saturation."),
    "ruziziensis": dict(poor=0, very_poor=0, al="m", why="Does not persist on poorly drained soils. Aluminum tolerance varies."),
    "maximus": dict(poor=50, very_poor=0, al="m", salt=0, why="Some varieties tolerate poorer drainage; generally intolerant of waterlogging and salinity."),
    "ciliaris": dict(poor=0, very_poor=0, al="s", clay=100, why="Does not survive prolonged waterlogging; grows well on black cracking clay once established; very sensitive to aluminum."),
    "purpureus": dict(poor=0, very_poor=0, al="t", why="Does not tolerate prolonged waterlogging. Adapted to extremely acid soils."),
    "clandestinus": dict(poor=50, very_poor=0, al="t", why="Prefers at least moderately drained soils; tolerates some waterlogging and high aluminum."),
    "gayana": dict(poor=100, very_poor=0, al="s", clay=0, why="Tolerates seasonal waterlogging; not on very heavy clays; low pH only where aluminum is low; very tolerant of salt."),
    "gayanus": dict(poor=50, very_poor=0, al="t", salt=0, why="Can tolerate some temporary waterlogging; above 80% aluminum saturation; not salinity."),
    "nlemfuensis": dict(poor=0, very_poor=0, al="m", clay=100, why="Withstands waterlogging for 2 to 3 days; sands to heavy clays."),
    "notatum": dict(poor=100, very_poor=50, al="m", why="Survives over 30 days of inundation; presumably moderate tolerance of aluminum."),
    "guianensis": dict(poor=50, very_poor=0, al="m", salt=0, clay=0, why="Tolerance of waterlogging varies with ecotype; poor on heavy montmorillonitic clays; not high salinity."),
    "pubescens": dict(poor=50, very_poor=0, al="m", why="Some tolerance of waterlogging. Aluminum not stated."),
    "pintoi": dict(poor=100, very_poor=0, al="t", salt=50, why="Tolerant of periods of waterlogging and high aluminum; low to moderate tolerance of salinity."),
    "leucocephala": dict(poor=0, very_poor=0, al="s", clay=100, why="Does not tolerate waterlogged soils; native on cracking clays; poor growth with high aluminum."),
}


def layers():
    cache = SHARED / "outputs/hwsd2_layers_0_40cm.parquet"
    if not cache.exists():
        from access_parser import AccessParser  # pip install access-parser
        with tempfile.TemporaryDirectory() as folder:
            zipfile.ZipFile(SHARED / "inputs/hwsd_v2/HWSD2_DB.zip").extract("HWSD2.mdb", folder)
            full = pd.DataFrame(AccessParser(folder + "/HWSD2.mdb").parse_table("HWSD2_LAYERS"))
        full = full[full.LAYER.isin(["D1", "D2"])]
        full[["HWSD2_SMU_ID", "SEQUENCE", "SHARE", "LAYER", "DRAINAGE", "WRB2", "ALUM_SAT", "ELEC_COND", "CLAY", "PH_WATER", "CEC_SOIL", "BSAT", "ORG_CARBON"]].astype({"HWSD2_SMU_ID": int}).to_parquet(cache)
    return pd.read_parquet(cache)


def unit_scores(rules=RULES, parts=("drainage", "al", "salt", "clay")):
    """Matrix of units by forages, NaN where the unit has no soil (water, ice, rock without data)."""
    f = layers()
    for c in ("ALUM_SAT", "ELEC_COND", "SHARE", "SEQUENCE"):
        f[c] = pd.to_numeric(f[c], errors="coerce")
    f = f[f.PH_WATER.astype(float) > 0]
    g = f.groupby(["HWSD2_SMU_ID", "SEQUENCE"]).agg(share=("SHARE", "first"), drain=("DRAINAGE", "first"), kind=("WRB2", "first"), al=("ALUM_SAT", "max"), ec=("ELEC_COND", "max")).reset_index()
    known = np.load(SHARED / "outputs/hwsd2_units.npy")
    at = np.searchsorted(known, g.HWSD2_SMU_ID.values)
    assert (known[np.minimum(at, len(known) - 1)] == g.HWSD2_SMU_ID.values).mean() > .99
    ok = known[np.minimum(at, len(known) - 1)] == g.HWSD2_SMU_ID.values
    g, at = g[ok], at[ok]
    weight = np.bincount(at, g.share, len(known))
    out = np.full((len(known), len(rules)), np.nan)
    for k, r in enumerate(rules.values()):
        s = np.full(len(g), 100.)
        if "drainage" in parts:
            s = np.where(g.drain == "P", r["poor"], np.where(g.drain == "VP", r["very_poor"], s))
        if "clay" in parts and "clay" in r:
            s = np.where(g.kind == "VR", r["clay"], s)
        if "al" in parts:
            limit = 101 if r["al"] == "t" else AL_TOXIC
            s = np.where(g.al > limit, 0, s)
        if "salt" in parts and "salt" in r:
            s = np.where(g.ec > SALINE, np.minimum(s, r["salt"]), s)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[:, k] = np.bincount(at, g.share * s, len(known)) / weight
    return np.round(out)


def main():
    path = ROOT / "config/forages.json"
    config = json.loads(path.read_text())
    for p in config["profiles"]:
        p["soil"] = RULES[p["id"]]
    path.write_text(json.dumps(config, indent=1, ensure_ascii=False) + "\n")
    s = unit_scores(); np.save(SHARED / "outputs/hwsd2_unit_scores.npy", s.astype("float32"))
    print(s.shape, "without soil", int(np.isnan(s[:, 0]).sum()), "distinct rows", len(np.unique(np.nan_to_num(np.round(s), nan=-1), axis=0)))
    print({k: round(float(np.nanmean(s[:, i] < 60)), 2) for i, k in enumerate(RULES)})


if __name__ == "__main__":
    main()
