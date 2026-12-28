"""Prepare the data behind the ForageScope map. Run one part at a time, because climate and pasture need several GB each:

  climate    1 km rainfall, temperature, coldest-month minimum, dry months and cattle, as browser tiles
  pasture    grassland shares of every 0.008 degree cell, counted from all 30 m pixels of 2024
  grass      the same shares and soil pH as 2 km browser tiles (needs pasture)
  cogs       byte index of the remote 30 m archives that the browser reads directly
  places     country outlines, names and towns
  season     growing-season temperature, dry months, share of the rain left in a dry year and soil unit, 1 km
  ground     soil class and dry-year share as browser tiles (needs season and build_soil_scores.py)
  countries  pasture area of each country by climate and soil (needs climate, pasture, places and ground)
  dryyear    the same areas with the rain of the driest year in five

Inputs are listed in shared/forage_environment/sources.json.
"""
import json
import os
import struct
import sys
import zipfile
import zlib
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

os.environ.setdefault("GDAL_CACHEMAX", "256")  # MB for each process; the default is 5% of the memory

import geopandas as gpd
import numpy as np
import rasterio
import shapely
from rasterio.features import rasterize
from rasterio.transform import from_origin
from rasterio.warp import Resampling, reproject
from rasterio.windows import Window

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT.parents[2] / "shared/forage_environment"
RAW, READY = SHARED / "inputs", SHARED / "outputs"
SITE = ROOT / "work/pages/data"
CHELSA = RAW / "chelsa_v21_1981_2010"
GPW = RAW / "gpw_grassland_c_30m_2024_v2.tif"
TILE, NORTH, SOUTH, STEP = 512, 76, -56, 1 / 120
CELL = 0.008  # 32 pixels of 30 m; also the grid of the 960 m soil pH overview
DRY_MM = 60   # a month below 60 mm is dry in the tropical classes of Köppen


ROWS, COLS, BAND = (NORTH - SOUTH) * 120, 43200, 1320


def chelsa(name, row):
    """One band of rows, so that no global float grid stays in memory."""
    with rasterio.open(CHELSA / f"CHELSA_{name}_1981-2010_V.2.1.tif") as s:
        top = round((s.bounds.top - NORTH) / STEP)
        return s.read(1, window=Window(0, top + row, COLS, BAND)).astype("float32") * np.float32(.1)


def outlines():
    frame = gpd.read_file("zip://" + str(RAW / "ne_10m_admin_1_states_provinces.zip")).to_crs(4326)
    frame["geometry"] = shapely.make_valid(frame.geometry.values)
    return frame[["adm0_a3", "admin", "geometry"]]


PLANES = ["rain", "temp", "cold", "dry", "cattle"]


def climate_grids():
    cache = READY / "climate_1km.npz"
    if cache.exists():
        return dict(np.load(cache))
    grid = {name: np.zeros((ROWS, COLS), "int16") for name in PLANES}
    for row in range(0, ROWS, BAND):
        at = slice(row, row + BAND)
        rain, dry = np.zeros((BAND, COLS), "float32"), np.zeros((BAND, COLS), "int16")
        for m in range(1, 13):
            month = chelsa(f"pr_{m:02d}", row)
            rain += month
            dry += month < DRY_MM
        grid["rain"][at], grid["dry"][at] = np.round(rain / 5), dry
        grid["temp"][at] = np.round((chelsa("bio1", row) - 273.15) * 5)
        grid["cold"][at] = np.round((chelsa("bio6", row) - 273.15) * 2)
    with rasterio.open(RAW / "gpw_cattle_density_1km_2022_v1.tif") as s:
        scale, cattle = s.scales[0] or 1, grid["cattle"]
        reproject(rasterio.band(s, 1), cattle, dst_transform=from_origin(-180, NORTH, STEP, STEP), dst_crs="EPSG:4326", dst_nodata=-1, resampling=Resampling.nearest, num_threads=8)
        for row in range(0, ROWS, BAND):
            part = cattle[row:row + BAND]
            part[:] = np.where(part < 0, -1, np.round(part * np.float32(scale)))
    land = rasterize(((g, 1) for g in outlines().geometry.buffer(.03)), (ROWS, COLS), transform=from_origin(-180, NORTH, STEP, STEP), dtype="uint8")
    grid["land"] = land
    np.savez(cache, **grid)
    return grid


def pyramid(name, planes, scale, coarser, first=0):
    """One gzip file per 512 x 512 tile: int16 planes, each split in low and high bytes after a row difference."""
    out, listing = SITE / name, []
    out.mkdir(parents=True, exist_ok=True)
    for level in range(first, 6):
        grids = [coarser(p, level) for p in planes]
        h, w = grids[0].shape

        def write(job):
            y, x = job
            block = np.full((len(grids), TILE, TILE), -999, "int16")
            for i, p in enumerate(grids):
                part = p[y * TILE:(y + 1) * TILE, x * TILE:(x + 1) * TILE]
                block[i, :part.shape[0], :part.shape[1]] = part
            if (block == -999).all():
                return None
            delta = np.diff(block, axis=2, prepend=0).astype("<i2").view("uint8").reshape(len(grids), -1, 2)
            packed = zlib.compressobj(9, zlib.DEFLATED, 31)
            data = packed.compress(delta.transpose(0, 2, 1).tobytes()) + packed.flush()
            (out / f"{level}_{y}_{x}.bin").write_bytes(data)
            return f"{level}_{y}_{x}", len(data)
        with ThreadPoolExecutor(12) as pool:
            done = [d for d in pool.map(write, [(y, x) for y in range(-(-h // TILE)) for x in range(-(-w // TILE))]) if d]
        listing += [d[0] for d in done]
        print(name, "level", level, len(done), "tiles", round(sum(d[1] for d in done) / 1e6, 1), "MB", flush=True)
    (SITE / f"{name}.json").write_text(json.dumps({"planes": list(planes), "scale": scale, "step": STEP, "north": NORTH, "size": TILE, "levels": 6, "first": first, "tiles": listing}, separators=(",", ":")))


GROW_C = 5  # a growing month is not dry and is at least this warm, as in the growing period of GAEZ


def season_grids():
    """Mean temperature of the growing months, dry months, rain of the driest year in five as a share of the mean, soil unit of HWSD 2.

    A month is dry when its rain in mm is below twice its temperature in degrees Celsius (Bagnouls and Gaussen, 1953).
    """
    cache = READY / "season_1km.npz"
    if cache.exists():
        return cache
    out = {name: np.zeros((ROWS, COLS), "int16") for name in ("growing", "dry", "share", "unit")}
    files = sorted((RAW / "chirps_annual").glob("chirps-v3.0.*.tif"))
    assert len(files) == 30, len(files)
    with rasterio.open(files[0]) as s:
        years, t = np.stack([rasterio.open(f).read(1) for f in files]), s.transform
    years[years < 0] = np.nan
    mean = years.mean(0)
    # Below 20 mm a year the ratio of two small numbers has no meaning.
    ratio = np.where(mean >= 20, np.quantile(years, .2, axis=0) / mean, np.nan).astype("float32")
    del years
    cx = np.floor((-180 + (np.arange(COLS) + .5) * STEP - t.c) / t.a).astype(int) % ratio.shape[1]
    for row in range(0, ROWS, BAND):
        at = slice(row, row + BAND)
        total, months = np.zeros((BAND, COLS), "float32"), np.zeros((BAND, COLS), "int8")
        wettest = np.full((3, BAND, COLS), -1, "float32"); heat = np.zeros((3, BAND, COLS), "float32")
        for m in range(1, 13):
            rain, temp = chelsa(f"pr_{m:02d}", row), chelsa(f"tas_{m:02d}", row) - np.float32(273.15)
            wet = rain >= 2 * temp
            out["dry"][at] += ~wet
            grows = wet & (temp >= GROW_C)
            total += np.where(grows, temp, 0); months += grows
            for k in range(3):
                higher = rain > wettest[k]
                wettest[k], rain = np.where(higher, rain, wettest[k]), np.where(higher, wettest[k], rain)
                heat[k], temp = np.where(higher, temp, heat[k]), np.where(higher, heat[k], temp)
        out["growing"][at] = np.round(np.where(months >= 3, total / np.maximum(months, 1), heat.mean(0)) * 5)
        cy = np.floor((t.f - (NORTH - (np.arange(row, row + BAND) + .5) * STEP)) / -t.e).astype(int)
        inside = (cy >= 0) & (cy < ratio.shape[0])
        r = np.where(inside[:, None], ratio[np.clip(cy, 0, ratio.shape[0] - 1)][:, cx], np.nan)
        out["share"][at] = np.where(np.isfinite(r), np.round(np.minimum(np.nan_to_num(r), 1) * 100), -999)
    units = np.frombuffer(zipfile.ZipFile(RAW / "hwsd_v2/HWSD2_RASTER.zip").read("HWSD2.bil"), "<u2").reshape(21600, COLS)[(90 - NORTH) * 120:(90 - SOUTH) * 120]
    # Units are numbered again from 0 so that they fit in 16 bits.
    known = np.unique(units); known = known[known < 65535]
    np.save(READY / "hwsd2_units.npy", known)
    out["unit"][:] = np.where(units < 65535, np.searchsorted(known, units), -999)
    np.savez(cache, **out)
    return cache


def climate():
    grid = climate_grids()
    with np.load(season_grids()) as z:
        grid["temp"], grid["dry"] = z["growing"], z["dry"]
    sea = grid["land"] == 0
    for name in PLANES:
        grid[name][sea] = -999
    del sea

    def coarser(name, level):
        f = 2 ** level
        return grid[name][f // 2::f, f // 2::f]
    pyramid("climate", PLANES, [5, .2, .5, 1, 1], coarser)


def soil_classes():
    """Units with the same rounded scores for the 16 forages form one class; the last class has no soil data."""
    scores = np.load(READY / "hwsd2_unit_scores.npy")
    rows, unit = np.unique(np.nan_to_num(np.round(scores), nan=-1).astype("int16"), axis=0, return_inverse=True)
    return rows, unit.ravel().astype("int16")


def ground():
    rows, of_unit = soil_classes()
    with np.load(season_grids()) as z:
        unit, share = z["unit"], z["share"]
    grid = {"soil": np.where(unit >= 0, of_unit[np.maximum(unit, 0)], -999).astype("int16"), "share": share}
    del unit
    with np.load(READY / "climate_1km.npz") as z:
        sea = z["land"] == 0
    for name in grid:
        grid[name][sea] = -999

    def coarser(name, level):
        f = 2 ** level
        return grid[name][f // 2::f, f // 2::f]
    pyramid("ground", ["soil", "share"], [1, 1], coarser)
    order = [p["id"] for p in json.loads((ROOT / "config/forages.json").read_text())["profiles"]]
    (SITE / "soils.json").write_text(json.dumps({"forages": order, "scores": rows.tolist()}, separators=(",", ":")))


def grass():
    """Grassland share (per 1,000) and soil pH on a 2 km grid, for the first view of the map."""
    lat, lon = NORTH - (np.arange(ROWS) + .5) * STEP, -180 + (np.arange(COLS) + .5) * STEP

    def on_grid(path, band, nodata):
        with rasterio.open(path) as s:
            values, t = s.read(band), s.transform
        r, c = np.floor((t.f - lat) / t.a).astype(int), np.floor((lon - t.c) / t.a).astype(int)
        inside_r, inside_c = (r >= 0) & (r < values.shape[0]), (c >= 0) & (c < values.shape[1])
        out = np.full((ROWS, COLS), nodata, "int16")
        out[np.ix_(inside_r, inside_c)] = values[np.ix_(r[inside_r], c[inside_c])]
        return out
    counts = READY / "gpw_2024_pixels_per_cell_0008deg.tif"
    share = {name: np.round(on_grid(counts, band, 0) * np.float32(1000 / 1024)).astype("int16") for name, band in (("cultivated", 1), ("natural", 2))}
    soil = on_grid(RAW / "openlandmap_soildb_ph_h2o_0_30cm_overview_960m.tif", 1, 255)
    soil[soil == 255] = -999

    def coarser(name, level):
        f = 2 ** level
        if name == "ph":
            return soil[f // 2::f, f // 2::f]
        # Shares are averaged, so small pastures do not vanish from the world view.
        return np.ceil(share[name][:ROWS // f * f, :COLS // f * f].reshape(ROWS // f, f, COLS // f, f).mean((1, 3), dtype="float32")).astype("int16")
    pyramid("grass", ["cultivated", "natural", "ph"], [.1, .1, .1], coarser, first=1)


def count_rows(row):
    """Count the 30 m pixels of each class in 32 x 32 blocks along one row of file tiles."""
    with rasterio.open(GPW) as s:
        width, height = s.width // 32, min(2048, s.height - row) // 32
        found = np.zeros((3, height, width), "uint16")
        for col in range(0, s.width, 2048):
            data = s.read(1, window=Window(col, row, min(2048, s.width - col), height * 32))
            if not ((data > 0) & (data < 4)).any():
                continue
            n = data.shape[1] // 32
            blocks = data[:, :n * 32].reshape(height, 32, n, 32)
            for k in (1, 2, 3):
                found[k - 1, :, col // 32:col // 32 + n] = (blocks == k).sum((1, 3), dtype="uint16")
    return row // 32, found


def pasture():
    with rasterio.open(GPW) as s:
        rows, shape, bounds = range(0, s.height - 31, 2048), (3, s.height // 32, s.width // 32), s.bounds
    total = np.zeros(shape, "uint16")
    with ProcessPoolExecutor(6) as pool:
        for at, found in pool.map(count_rows, rows):
            total[:, at:at + found.shape[1]] = found
    profile = dict(driver="GTiff", width=shape[2], height=shape[1], count=3, dtype="uint16", crs="EPSG:4326", transform=from_origin(bounds.left, bounds.top, CELL, CELL), compress="deflate", predictor=2, tiled=True)
    with rasterio.open(READY / "gpw_2024_pixels_per_cell_0008deg.tif", "w", **profile) as d:
        d.write(total)
        d.update_tags(meaning="30 m pixels of cultivated, natural or semi-natural grassland and open shrubland among 1,024 in each cell")
    print("pasture", shape, total.sum((1, 2), dtype="int64"))


SIZES = {1: 1, 2: 1, 3: 2, 4: 4, 5: 8, 6: 1, 7: 1, 8: 2, 9: 4, 10: 8, 11: 4, 12: 8, 13: 4, 16: 8, 17: 8, 18: 8}
S3, STAC = "https://s3.opengeohub.org/", "https://s3.eu-central-1.wasabisys.com/arco/"
ARCHIVES = {f"gpw{y}": S3 + f"gpw/arco/gpw_grassland_rf.med.filt.bthr_c_30m_{y}0101_{y}1231_go_epsg.4326_v2.tif" for y in range(2000, 2025)} | {
    "cultivated": STAC + "gpw_cultiv.grassland_rf.med.filt_p_30m_20240101_20241231_go_epsg.4326_v2.tif",
    "natural": STAC + "gpw_nat.semi.grassland_rf.med.filt_p_30m_20240101_20241231_go_epsg.4326_v2.tif",
    "changes": STAC + "gpw_grassland.n.chgs_rf.med.filt.bthr_c_30m_20000101_20241231_go_epsg.4326_v2.tif",
    "height": S3 + "gpw/arco/gpw_short.veg.height_egbt_m_30m_s_20240101_20241231_go_epsg.4326_v1.tif",
    "gpp": S3 + "gpw/arco/gpw_gpp.grass_lue.model_m_30m_s_20220101_20221231_go_epsg.4326_v1.tif",
    "glc": S3 + "global/lc/lc_glc.fcs30d_c_30m_s_20220101_20221231_go_epsg.4326_v20231026.tif",
    "hyde": "https://s3.openlandmap.org/arco/landuse.pasture_hyde_p_10km_s_20160101_20161231_go_epsg.4326_v3.2.tif",
    "ph": S3 + "global-soil/global_soil_props_v20250204_mosaics/ph.h2o_iso.10390.2021.index_m_30m_b0cm..30cm_20200101_20221231_g_epsg.4326_v20250204.tif"}


def index(item):
    name, url = item

    def read(start, size):
        for attempt in range(4):
            try:
                with urlopen(Request(url, headers={"Range": f"bytes={start}-{start + size - 1}"}), timeout=30) as r:
                    return r.read()
            except OSError:
                if attempt == 3:
                    raise
    head = read(0, 65536)
    big = struct.unpack("<H", head[2:4])[0] == 43
    if head[:2] != b"II":
        raise RuntimeError("Big-endian file: " + name)
    offset = struct.unpack("<Q", head[8:16])[0] if big else struct.unpack("<I", head[4:8])[0]
    levels, origin, scale, nodata = [], None, None, None
    while offset:
        block = head[offset:offset + 4096] if offset + 4096 <= len(head) else read(offset, 4096)
        n = struct.unpack("<Q" if big else "<H", block[:8 if big else 2])[0]
        at, size, tags = 8 if big else 2, 20 if big else 12, {}
        for i in range(n):
            entry = block[at + i * size:at + (i + 1) * size]
            tag, kind = struct.unpack("<HH", entry[:4])
            count = struct.unpack("<Q" if big else "<I", entry[4:12] if big else entry[4:8])[0]
            value = entry[12:] if big else entry[8:]
            inline = SIZES[kind] * count <= len(value)
            where = None if inline else struct.unpack("<Q" if big else "<I", value)[0]
            tags[tag] = (kind, count, value[:SIZES[kind] * count] if inline else None, where)

        def first(tag, default=0):
            return int.from_bytes(tags[tag][2], "little") if tag in tags else default

        def payload(tag):
            kind, count, value, where = tags[tag]
            return value if value is not None else read(where, SIZES[kind] * count)
        if origin is None:
            scale = struct.unpack("<3d", payload(33550))[0]
            origin = struct.unpack("<6d", payload(33922))[3:5]
            nodata = float(payload(42113).split(b"\0")[0]) if 42113 in tags else None
        record = {"w": first(256), "h": first(257), "t": first(322), "p": first(317, 1), "b": first(258), "s": first(339, 1), "c": first(259)}
        for key, tag in (("o", 324), ("n", 325)):
            kind, count, value, where = tags[tag]
            # Small tables travel with the index; the browser reads the large ones in pieces.
            if value is not None or count <= 800:
                record[key] = [int(v) for v in np.frombuffer(payload(tag), dtype={3: "<u2", 4: "<u4", 16: "<u8"}[kind])]
            else:
                record[key] = {"at": where, "size": SIZES[kind]}
        levels.append(record)
        offset = struct.unpack("<Q" if big else "<I", block[at + n * size:at + n * size + (8 if big else 4)])[0]
    return name, {"url": url, "x": origin[0], "y": origin[1], "step": scale, "nodata": nodata, "levels": levels}


def cogs():
    with ThreadPoolExecutor(8) as pool:
        done = dict(pool.map(index, ARCHIVES.items()))
    (SITE / "cogs.json").write_text(json.dumps({k: done[k] for k in ARCHIVES}, separators=(",", ":")))
    print("cogs", len(done), (SITE / "cogs.json").stat().st_size // 1000, "kB", {k: (v["step"], v["nodata"], v["levels"][0]["b"]) for k, v in done.items() if k in ("gpw2024", "glc", "gpp", "height", "hyde", "ph")})


def country_frame():
    units = outlines()
    units = units[units.adm0_a3 != "ATA"]
    return units.dissolve("adm0_a3", aggfunc={"admin": "first"}).reset_index().sort_values("admin").reset_index(drop=True)


def places():
    frame = country_frame()
    base = gpd.read_file(ROOT.parents[2] / "imazon/01_shared_data/radar_verde/cartographic_context/natural_earth_5_1_2/ne_110m_admin_0_countries.shp")
    ranks = {r.ADM0_A3: (int(r.LABELRANK), round(r.LABEL_X, 2), round(r.LABEL_Y, 2), r.NAME) for r in base.itertuples()}
    rows, shapes = [], []
    for r in frame.itertuples():
        g = r.geometry
        biggest = max(getattr(g, "geoms", [g]), key=lambda p: p.area)
        rank, x, y, name = ranks.get(r.adm0_a3, (6, round(biggest.representative_point().x, 2), round(biggest.representative_point().y, 2), r.admin))
        # Bounds follow the pieces that hold most of the territory, so far islands do not shrink the view.
        parts = sorted(getattr(g, "geoms", [g]), key=lambda p: -p.area)
        near = [p for p in parts if p.area > .02 * parts[0].area and p.distance(parts[0]) < 12]
        rows.append({"code": r.adm0_a3, "name": r.admin, "short": name, "rank": rank, "at": [x, y], "bounds": [round(float(v), 2) for v in shapely.unary_union(near).bounds]})
        lines = shapely.get_parts(shapely.simplify(shapely.boundary(g), .01))
        for line in lines:
            for piece in getattr(line, "geoms", [line]):
                xy = shapely.get_coordinates(piece)
                if len(xy) > 3 or piece.length > .1:
                    shapes.append([r.Index, np.round(xy * 100).astype(int)])
    packed = [[i, *xy[0].tolist(), *np.diff(xy, axis=0).ravel().tolist()] for i, xy in shapes]
    (SITE / "borders.json").write_text(json.dumps(packed, separators=(",", ":")))
    towns = gpd.read_file("zip://" + str(RAW / "ne_10m_populated_places_simple.zip"))
    towns = towns[(towns.scalerank <= 7) & (towns.pop_max > 20000)].sort_values(["scalerank", "pop_max"], ascending=[True, False])
    (SITE / "places.json").write_text(json.dumps({"countries": rows, "towns": [[t.name_en if isinstance(getattr(t, "name_en", None), str) else t.name, round(t.geometry.x, 3), round(t.geometry.y, 3), int(t.scalerank)] for t in towns.itertuples(index=False)]}, ensure_ascii=False, separators=(",", ":")))
    print("places", len(rows), len(towns), (SITE / "borders.json").stat().st_size // 1000, "kB")


# Rainfall classes of the country tables start at 20 mm and are 2.5 percent wide, so 255 classes reach 12,000 mm.
RAIN = 1.0254


def countries(dry_year=False):
    """Add the grassland of each country in climate and soil classes, one band of rows at a time to keep memory low."""
    frame = country_frame()
    source = rasterio.open(READY / "gpw_2024_pixels_per_cell_0008deg.tif")
    t, height, width = source.transform, source.height, source.width
    code = rasterize(((g, i + 1) for i, g in enumerate(frame.geometry)), (height, width), transform=t, dtype="uint8")
    with rasterio.open(RAW / "openlandmap_soildb_ph_h2o_0_30cm_overview_960m.tif") as s:
        shift = round((t.c - s.transform.c) / CELL)
        soil = s.read(1, window=Window(shift, 0, width, height), boundless=True, fill_value=255)
    with np.load(READY / "climate_1km.npz") as z:
        grid = {k: z[k] for k in ("rain", "cold")}
    with np.load(season_grids()) as z:
        grid |= {"temp": z["growing"], "dry": z["dry"], "share": z["share"], "unit": z["unit"]}
    classes, of_unit = soil_classes()
    empty = int(np.nonzero(classes[:, 0] < 0)[0][0])
    x = np.clip(((t.c + (np.arange(width) + .5) * CELL + 180) / STEP).astype(int), 0, COLS - 1)

    def add(key, a, b):
        unique, inverse = np.unique(key, return_inverse=True)
        return unique, np.bincount(inverse, a, len(unique)), np.bincount(inverse, b, len(unique))
    parts, cells = [], np.zeros(len(frame) + 1, "int64")
    for row in range(0, height, 512):
        rows = min(512, height - row)
        pixels = source.read((1, 2), window=Window(0, row, width, rows))
        r, c = np.nonzero(pixels.any(0))
        if not len(r):
            continue
        lat = t.f - (row + r + .5) * CELL
        # Area of a 30 m pixel on the authalic sphere, in hectares.
        pixel = (np.radians(.00025) * 6371.0072) ** 2 * np.cos(np.radians(lat)) * 100
        at = np.clip(((NORTH - lat) / STEP).astype(int), 0, ROWS - 1), x[c]
        nation = code[row + r, c].astype("int64")
        cells += np.bincount(nation, minlength=len(cells))
        left = grid["share"][at]
        mm = grid["rain"][at] * 5. * (np.where(left >= 0, left, 100) / 100 if dry_year else 1)
        unit = grid["unit"][at]
        ground = np.where(unit >= 0, of_unit[np.maximum(unit, 0)], empty).astype("int64")
        rain = np.round(np.log(np.clip(mm, 20, 12000) / 20) / np.log(RAIN)).astype("int64")
        temp = np.round(grid["temp"][at] * .4).astype("int64") + 100
        cold = np.clip(np.floor(grid["cold"][at] * .5), -8, 14).astype("int64") + 8
        key = (((((nation * 256 + rain) * 256 + temp) * 32 + cold) * 16 + grid["dry"][at]) * 256 + soil[row + r, c]) * 4096 + ground
        parts.append(add(key, pixels[0, r, c] * pixel, pixels[1, r, c] * pixel))
    source.close()
    key, cultivated, natural = add(*(np.concatenate(p) for p in zip(*parts)))
    out, totals, size = SITE / "country", {}, 0
    out.mkdir(parents=True, exist_ok=True)
    # Bits of the key: country, rainfall 8, temperature 8, coldest month 5, dry months 4, pH 8, soil class 12.
    nation, ph, ground = key >> 45, key >> 12 & 255, key & 4095
    fields = [key >> 37 & 255, key >> 29 & 255, key >> 24 & 31, key >> 20 & 15, ph, ground]
    known_soil = (ph < 255) & (ground != empty)

    def table(name, mask, coarse):
        q, known = 2 if coarse else 1, mask & known_soil
        rain, temp, cold, dry, soil_ph, kind = (f[known] for f in fields)
        joined = (((((rain // q * q) * 256 + temp // q * q) * 32 + cold) * 16 + dry) * 256 + soil_ph // q * q) * 4096 + kind
        unique, a, b = add(joined, cultivated[known], natural[known])
        keep = a + b >= (a + b).sum() * 1e-8
        unique, a, b = unique[keep], a[keep], b[keep]
        ints = np.stack([unique >> 37, unique >> 29 & 255, unique >> 24 & 31, unique >> 20 & 15, unique >> 12 & 255, unique & 255, unique >> 8 & 15]).astype("uint8")
        packed = zlib.compressobj(9, zlib.DEFLATED, 31)
        data = packed.compress(ints.tobytes() + a.astype("<f4").tobytes() + b.astype("<f4").tobytes()) + packed.flush()
        (out / f"{name}{'_dry' if dry_year else ''}.bin").write_bytes(data)
        # Cultivated, natural and without soil data, in hectares; classes; class width.
        totals[name] = [round(float(cultivated[mask].sum())), round(float(natural[mask].sum())), round(float((cultivated + natural)[mask & ~known_soil].sum())), len(unique), q]
        return len(data)
    for i, name in enumerate(frame.adm0_a3):
        if cells[i + 1]:
            size += table(name, nation == i + 1, False)
    size += table("WORLD", nation > 0, True)
    if not dry_year:
        (SITE / "countries.json").write_text(json.dumps({"rain_base": RAIN, "totals": totals}, separators=(",", ":")))
    print("countries", len(totals), size // 1000, "kB; WORLD", totals["WORLD"], "KEN", totals.get("KEN"), "BRA", totals.get("BRA"), "outside any country (ha)", round(float((cultivated + natural)[nation == 0].sum())))


if __name__ == "__main__":
    SITE.mkdir(parents=True, exist_ok=True)
    for part in sys.argv[1:]:
        {"climate": climate, "pasture": pasture, "grass": grass, "cogs": cogs, "season": season_grids, "places": places, "countries": countries, "dryyear": lambda: countries(True), "ground": ground}[part]()
