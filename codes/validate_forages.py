"""Test the published ranges against places where each forage was recorded.

The records played no part in the ranges and the ranges are never tuned to them. For each forage:
  reach   share of record cells that score at or above 1, 40, 60 and 80
  auc     chance that a record cell scores higher than a random grassland cell of the same country (ties count half)
Records are thinned to one for each 0.1 degree cell. AUC intervals resample countries, because records cluster in them.

The earlier calculation and its alternatives are compared in compare_methods.py.
"""
import json
from pathlib import Path

import geopandas as gpd
import numpy as np
import pandas as pd
import rasterio

from build_atlas_data import CELL, NORTH, RAW, READY, STEP

ROOT = Path(__file__).resolve().parents[1]
FACTORS = ["rain", "temp", "cold", "dry", "ph", "soil"]
VALUES = ["rain", "temp", "cold", "dry", "ph", "unit"]
SCALE = {"rain": 5, "cold": .5}
SOIL = np.load(READY / "hwsd2_unit_scores.npy")  # rows are soil units, columns follow config/forages.json
ORDER = [p["id"] for p in json.loads((ROOT / "config/forages.json").read_text())["profiles"]]


def range_score(v, limits):
    low, first, last, high = limits
    out = np.full(len(v), 100.)
    if low is not None and first > low:
        out = np.where(v < first, 100 * (v - low) / (first - low), out)
    if high is not None and high > last:
        out = np.where(v > last, 100 * (high - v) / (high - last), out)
    bad = (v < low if low is not None else False) | (v > high if high is not None else False)
    # A value that scores exactly 60 must not become 59.999 by rounding of the computer.
    return np.round(np.where(bad, 0, out), 6)


def scores(p, e):
    return np.stack([range_score(e.rain.values, p["rain"]), range_score(e.temp.values, p["temp"]),
                     np.where(e.cold.values >= p["cold"], 100, 0) if p["cold"] is not None else np.full(len(e), 100.),
                     np.where(e.dry.values <= p["dry"], 100, 0) if p["dry"] is not None else np.full(len(e), 100.), range_score(e.ph.values, p["ph"]), SOIL[e.unit.values.astype(int), ORDER.index(p["id"])]])


def environment(lat, lon):
    out = pd.DataFrame({"lat": lat, "lon": lon})
    row, col = ((NORTH - out.lat) / STEP).astype(int).values, ((out.lon + 180) / STEP).astype(int).values
    ok = (row >= 0) & (col >= 0) & (col < 43200) & (row < 15840)
    with np.load(READY / "climate_1km.npz") as z:
        for name in SCALE:
            values = z[name]
            out[name] = np.where(ok, values[np.clip(row, 0, 15839), np.clip(col, 0, 43199)] * float(SCALE[name]), np.nan)
            del values
        land = z["land"][np.clip(row, 0, 15839), np.clip(col, 0, 43199)]
    with rasterio.open(RAW / "openlandmap_soildb_ph_h2o_0_30cm_overview_960m.tif") as s:
        soil, (r, c) = s.read(1), rasterio.transform.rowcol(s.transform, out.lon.values, out.lat.values)
        r, c = np.asarray(r, int), np.asarray(c, int)
        inside = (r >= 0) & (c >= 0) & (r < s.height) & (c < s.width)
        ph = np.where(inside, soil[np.clip(r, 0, s.height - 1), np.clip(c, 0, s.width - 1)], 255)
    with np.load(READY / "season_1km.npz") as z:
        for name, scale in (("growing", .2), ("dry", 1), ("unit", 1)):
            values = z[name]
            v = values[np.clip(row, 0, 15839), np.clip(col, 0, 43199)]
            out[{"growing": "temp"}.get(name, name)] = np.where(ok & (v > -999), v * float(scale), np.nan)
            del values
    # Water, ice and units without data have no soil score.
    out.loc[out.unit.notna() & np.isnan(SOIL[out.unit.fillna(0).astype(int), 0]), "unit"] = np.nan
    out["ph"] = np.where(ph == 255, np.nan, ph / 10)
    out.loc[~ok | (land == 0), "rain"] = np.nan
    return out


def auc(record, background):
    values = np.sort(background)
    return (np.searchsorted(values, record, "left") + np.searchsorted(values, record, "right")).mean() / 2 / len(values)


def points(rng):
    """Record cells and random grassland cells by country, both with their climate and soil."""
    found = pd.read_csv(RAW / "gbif_forage_occurrences.csv", low_memory=False, keep_default_na=False, na_values=[""])
    raw = len(found)
    found = found[(found.uncertainty_m.isna() | (found.uncertainty_m <= 5000)) & ~((found.lat % 1 == 0) & (found.lon % 1 == 0))]
    found["cell"] = (found.lat // .1).astype(int).astype(str) + "/" + (found.lon // .1).astype(int).astype(str)
    found = found.drop_duplicates(["forage", "cell"]).reset_index(drop=True)
    found = pd.concat([found, environment(found.lat.values, found.lon.values)[[*VALUES]]], axis=1).dropna(subset=VALUES)

    with rasterio.open(READY / "gpw_2024_pixels_per_cell_0008deg.tif") as s:
        t, grass = s.transform, s.read(1).astype("uint32") + s.read(2)
    r, c = np.nonzero(grass)
    weight = grass[r, c] * np.cos(np.radians(t.f - (r + .5) * CELL))
    del grass
    picked = np.searchsorted(np.cumsum(weight), rng.random(1_500_000) * weight.sum())
    sample = environment(t.f - (r[picked] + .5) * CELL, t.c + (c[picked] + .5) * CELL).dropna(subset=VALUES)
    countries = gpd.read_file("zip://" + str(RAW / "ne_10m_admin_1_states_provinces.zip"))[["iso_a2", "geometry"]].to_crs(4326)
    sample = gpd.sjoin(gpd.GeoDataFrame(sample, geometry=gpd.points_from_xy(sample.lon, sample.lat), crs=4326), countries, predicate="within").drop_duplicates(["lat", "lon"])
    groups = {k: g for k, g in sample.groupby("iso_a2")}

    return raw, found, groups


def main():
    rng = np.random.default_rng(20261228)
    profiles = json.loads((ROOT / "config/forages.json").read_text())["profiles"]
    raw, found, groups = points(rng)
    result = {}
    for p in profiles:
        mine = found[found.forage == p["id"]]
        s = scores(p, mine); low = s.min(0)
        parts = []
        for country, index in mine.reset_index(drop=True).groupby("country").groups.items():
            back = groups.get(country)
            if back is not None and len(back) >= 50:
                parts.append((auc(low[index], scores(p, back).min(0)), len(index)))
        parts = np.array(parts)
        draws = rng.integers(0, len(parts), (2000, len(parts)))
        boot = (parts[draws, 0] * parts[draws, 1]).sum(1) / parts[draws, 1].sum(1)
        result[p["id"]] = {"cells": len(mine), "countries": int(mine.country.nunique()), "reach": {str(k): round(float((low >= k).mean()), 3) for k in (1, 40, 60, 80)},
                           "auc": round(float(np.average(parts[:, 0], weights=parts[:, 1])), 3), "auc_95": [round(float(v), 3) for v in np.percentile(boot, [2.5, 97.5])],
                           "factors_below_60": {f: int(n) for f, n in zip(FACTORS, (s < 60).sum(1))},
                           "record_quantiles_5_50_95": {f: [round(float(v), 1) for v in np.percentile(mine[f], [5, 50, 95])] for f in VALUES[:5]}}
        print(p["id"], {k: v for k, v in result[p["id"]].items() if k != "record_quantiles_5_50_95"}, flush=True)
    meta = json.loads((RAW / "gbif_forage_occurrences.json").read_text())
    every = [v["reach"]["60"] for v in result.values()]
    (ROOT / "config/validation.json").write_text(json.dumps({"source": meta["source"], "accessed": meta["accessed"], "records": raw, "cells": len(found), "thinning_degrees": .1,
        "mean_reach_60": round(float(np.mean(every)), 3), "mean_auc": round(float(np.mean([v["auc"] for v in result.values()])), 3), "forages": result}, indent=1))


if __name__ == "__main__":
    main()
