"""Compare the calculation of 28 December 2026 (version 1) with the changes proposed by the literature review.

Every variant scores the same record and background cells. Gain: change in the mean AUC of the 16 forages against version 1,
with an interval that resamples countries. Because the variant is chosen after seeing the results, the last line chooses it
in a random half of the countries and measures the gain in the other half, 200 times. Results go to config/method_comparison.json.
"""
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import pandas as pd
import rasterio

import build_soil_scores as soil
import validate_forages as v

CHELSA = v.RAW / "chelsa_v21_1981_2010"
ECOCROP_LOW = {"brizantha": 15, "decumbens": 19, "maximus": 6, "purpureus": 15, "clandestinus": 5, "nlemfuensis": 10, "notatum": 5}


def monthly(lat, lon):
    def read(name):
        with rasterio.open(CHELSA / f"CHELSA_{name}_1981-2010_V.2.1.tif") as s:
            r, c, out = ((s.bounds.top - lat) * 120).astype(int), ((lon - s.bounds.left) * 120).astype(int), np.zeros(len(lat), "float32")
            for row in range(0, s.height, 1320):
                here = (r >= row) & (r < row + 1320)
                if here.any():
                    out[here] = s.read(1, window=rasterio.windows.Window(0, row, s.width, min(1320, s.height - row)))[r[here] - row, c[here]]
        return out * .1
    with ThreadPoolExecutor(6) as pool:
        a = np.stack(list(pool.map(read, [f"{k}_{m:02d}" for k in ("pr", "tas") for m in range(1, 13)])))
    return a[:12], a[12:] - 273.15


def growing(rain, temp, wet):
    grows = wet & (temp >= 5); n = grows.sum(0); top = np.argsort(-rain, 0)[:3]
    return np.where(n >= 3, (temp * grows).sum(0) / np.maximum(n, 1), np.take_along_axis(temp, top, 0).mean(0))


def main():
    rng = np.random.default_rng(20261228)
    profiles = json.loads((v.ROOT / "config/forages.json").read_text())["profiles"]
    _, found, groups = v.points(rng)
    back = pd.concat(groups.values()).rename(columns={"iso_a2": "country"}); back = back.sample(min(400000, len(back)), random_state=1)
    rain, temp = monthly(np.r_[found.lat, back.lat], np.r_[found.lon, back.lon]); n = len(found)
    kinds = {"yearly": temp.mean(0), "growing 60 mm": growing(rain, temp, rain >= 60), "growing 2T": growing(rain, temp, rain >= 2 * temp), "60 mm": (rain < 60).sum(0), "2T": (rain < 2 * temp).sum(0)}
    for k, x in kinds.items():
        found[k], back[k] = x[:n], x[n:]
    grounds = {"no soil": None, "drainage and clay": soil.unit_scores(parts=("drainage", "clay")), "all soil": soil.unit_scores()}
    soil.AL_TOXIC = 10; strict = soil.unit_scores(rules={k: r if r["al"] == "s" else dict(r, al="t") for k, r in soil.RULES.items()}); soil.AL_TOXIC = 60
    grounds["all soil, aluminum 10%"] = np.where(np.isnan(strict), np.nan, np.minimum(strict, grounds["all soil"]))
    groups = {k: g for k, g in back.groupby("country") if len(g) >= 50}
    plans = {"version 1": ("yearly", False, "60 mm", "no soil"), "growing season, measured base": ("growing 60 mm", True, "60 mm", "no soil"),
             "same, with soil": ("growing 60 mm", True, "60 mm", "all soil"), "dry month 2T": ("growing 2T", True, "2T", "no soil"),
             "dry month 2T, drainage and clay": ("growing 2T", True, "2T", "drainage and clay"), "adopted": ("growing 2T", True, "2T", "all soil"),
             "adopted, aluminum 10%": ("growing 2T", True, "2T", "all soil, aluminum 10%"), "yearly temperature, 2T, soil": ("yearly", False, "2T", "all soil")}
    tables = {}
    for name, (heat, measured, dry, ground) in plans.items():
        rows = []
        for k, p in enumerate(profiles):
            q = dict(p)
            if not measured and p["id"] in ECOCROP_LOW:
                q["temp"] = [ECOCROP_LOW[p["id"]], *p["temp"][1:]]

            def low(e):
                s = v.scores(q, e.assign(temp=e[heat], dry=e[dry]))[:5].min(0)
                return s if grounds[ground] is None else np.minimum(s, grounds[ground][e.unit.astype(int), k])
            for country, mine in found[found.forage == p["id"]].groupby("country"):
                if country in groups:
                    a, b = low(mine), low(groups[country]); rows.append((p["id"], country, v.auc(a, b), len(mine), (a >= 60).mean(), (b >= 60).mean()))
        tables[name] = pd.DataFrame(rows, columns=["forage", "country", "auc", "n", "records", "background"])
    first = tables["version 1"]; countries = first.country.unique()

    def mean(t, column="auc", index=slice(None)):
        g = pd.DataFrame({"f": t.forage.values[index], "x": (t[column] * t.n).values[index], "n": t.n.values[index]}).groupby("f").sum()
        return (g.x / g.n).mean()
    members, result = {c: np.nonzero(first.country.values == c)[0] for c in countries}, {}
    draws = [np.concatenate([members[c] for c in rng.choice(countries, len(countries))]) for _ in range(400)]
    for name, t in tables.items():
        gain = [mean(t, index=i) - mean(first, index=i) for i in draws]
        by = {f: round(float(np.average(g.auc, weights=g.n)), 3) for f, g in t.groupby("forage")}
        result[name] = {"mean_auc": round(mean(t), 3), "gain": round(mean(t) - mean(first), 3), "gain_95": [round(float(x), 3) for x in np.percentile(gain, [2.5, 97.5])], "records_60": round(mean(t, "records"), 3), "background_60": round(mean(t, "background"), 3), "auc": by}
        print(name, {k: x for k, x in result[name].items() if k != "auc"}, flush=True)
    held, names = [], [k for k in tables if k != "version 1"]
    for _ in range(200):
        half = np.isin(first.country.values, rng.choice(countries, len(countries) // 2, replace=False)); a, b = np.nonzero(half)[0], np.nonzero(~half)[0]
        best = max(names, key=lambda k: mean(tables[k], index=a)); held.append((best, mean(tables[best], index=b) - mean(first, index=b)))
    gains = np.array([h[1] for h in held])
    result["held_out"] = {"mean_gain": round(gains.mean(), 3), "range_95": [round(float(x), 3) for x in np.percentile(gains, [2.5, 97.5])], "times_chosen": pd.Series([h[0] for h in held]).value_counts().to_dict()}
    print(result["held_out"])
    (v.ROOT / "config/method_comparison.json").write_text(json.dumps(result, indent=1))


if __name__ == "__main__":
    main()
