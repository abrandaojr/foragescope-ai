"""Map real environmental cells; do not infer pasture hectares from overviews."""
from bisect import bisect_left, bisect_right
from collections import Counter
from functools import lru_cache
import json
import math
from pathlib import Path

import geopandas as gpd
import numpy as np
from pyproj import CRS, Transformer
import rasterio
import shapely
from rasterio.features import geometry_mask
from rasterio.transform import from_origin
from rasterio.warp import reproject, Resampling
from shapely.geometry import box, mapping, shape
from shapely.ops import transform as transform_geometry
from shapely.ops import unary_union

from engine import breakpoints, evaluate, number, validate

ROOT = Path(__file__).resolve().parents[1]
WORKSPACE = ROOT / "vendor" if (ROOT / "vendor").is_dir() else ROOT.parents[2]
DATA = WORKSPACE / "shared/forage_environment"
COUNTRIES = WORKSPACE / "imazon/01_shared_data/radar_verde/cartographic_context/natural_earth_5_1_2/ne_110m_admin_0_countries.shp"
PHOTO_CATALOG = WORKSPACE / "shared/forage_reference_photos/catalog.json"
BDC_REF = WORKSPACE / "imazon/00_admin/resources/BR_BDC_2.ref"


# Interactive limit: about 15,000 vector cells reach the browser and redraw without a long wait.
MAX_CELLS = 15000
# Raster window limit. New Zealand and France need up to 1.7 million cells because of distant islands.
MAX_WINDOW = 2_000_000
GRIDS = [10, 25, 50, 100, 250]


@lru_cache(maxsize=1)
def countries():
    frame = gpd.read_file(COUNTRIES).to_crs(4326)
    records = {}
    for _, row in frame.iterrows():
        code = row.get("ADM0_A3")
        records[code] = {"code": code, "name": row.get("NAME_PT") or row["NAME"], "name_en": row["NAME"], "continent": row.get("CONTINENT"), "geometry": row.geometry}
    return records



@lru_cache(maxsize=1)
def administrative_units():
    frame=gpd.read_file('zip://'+str(DATA/'inputs/ne_10m_admin_1_states_provinces.zip')).to_crs(4326)
    rows={}
    for _,r in frame.iterrows():
        code=str(r['adm1_code'])
        if not isinstance(r['name'],str) or not r['name'].strip():continue
        rows[code]={'id':code,'country':r['adm0_a3'],'name':r['name'],'kind':r['type_en'] if isinstance(r['type_en'],str) else '','geometry':r.geometry,'source':'Natural Earth 5.1.1, cartographic administrative units; currency varies'}
    kenya=DATA/'inputs/geoBoundaries-KEN-ADM1.geojson'
    if kenya.exists():
        rows={k:v for k,v in rows.items() if v['country']!='KEN'}
        for f in json.loads(kenya.read_text())['features']:
            p=f['properties'];code=str(p['shapeID'])
            rows[code]={'id':code,'country':'KEN','name':p['shapeName'],'geometry':shape(f['geometry']),'source':'geoBoundaries gbOpen Kenya ADM1, 47 counties, boundary year 2020; source license Public Domain'}
    return rows


def admin1_catalog(country):
    rows=[{k:v for k,v in row.items() if k not in ('geometry','kind')}|{'label':row['name'],'kind':row.get('kind','')} for row in administrative_units().values() if row['country']==country]
    for field in ('kind','id'):
        repeated={label for label,n in Counter(r['label'] for r in rows).items() if n>1}
        for r in rows:
            if r['label'] in repeated and r[field]:r['label']=f"{r['name']} ({r[field]})"
    return sorted(rows,key=lambda r:r['label'])


@lru_cache(maxsize=1)
def finest_grids():
    """Smallest cell size that keeps each national map within the interactive limit."""
    project = Transformer.from_crs(4326, 6933, always_xy=True).transform
    area = {code: transform_geometry(project, row["geometry"]).area for code, row in countries().items()}
    return {code: next((g for g in GRIDS if a / (g * 1000)**2 <= MAX_CELLS * .98), GRIDS[-1]) for code, a in area.items()}


def metadata():
    return {"countries": [{k: v for k, v in row.items() if k != "geometry"} | {"finest_km": finest_grids()[row["code"]]} for row in countries().values()], "boundaries": {"type": "FeatureCollection", "features": [{"type": "Feature", "geometry": mapping(row["geometry"]), "properties": {"code": row["code"], "name": row["name"]}} for row in countries().values()]}, "photos": json.loads(PHOTO_CATALOG.read_text()), "sources": [
        {"label": "Estimated annual rainfall, CHIRPS v2, 2022", "url": "https://doi.org/10.1038/sdata.2015.66"},
        {"label": "pH in water at 0–5 cm, SoilGrids 2.0, 5 km aggregate", "url": "https://doi.org/10.5194/soil-7-217-2021"},
        {"label": "Grasslands, Global Pasture Watch v1, 2022; representative overview", "url": "https://doi.org/10.1038/s41597-024-04139-6"}], "resolution_note": "Regional analysis grid. Representative grassland classes, no hectare estimates. Not field-scale inference.", "year": 2022}


def brazil_crs():
    text = BDC_REF.read_text()
    def read(label):
        return next(line.split(":", 1)[1].strip() for line in text.splitlines() if line.startswith(label))
    return CRS.from_proj4(f"+proj=aea +lat_1={read('stand ln 1')} +lat_2={read('stand ln 2')} +lat_0={read('origin lat')} +lon_0={read('origin long')} +x_0={read('origin X')} +y_0={read('origin Y')} +ellps=GRS80 +towgs84=0,0,0 +units=m +no_defs")


@lru_cache(maxsize=32)
def national_territory(code):
    """Join the administrative units: the 1:110m outline drops islands and most of the coastline."""
    units = [shapely.make_valid(u["geometry"]) for u in administrative_units().values() if u["country"] == code]
    return unary_union(units).intersection(box(-180, -85, 180, 85)) if units else countries()[code]["geometry"]


def get_area(raw):
    code = raw.get("country", "BRA")
    if code == "WORLD":
        geometry = world_geometry()
    else:
        if code not in countries():
            raise ValueError("Unknown country.")
        geometry = national_territory(code)
    if raw.get('admin1'):
        unit=administrative_units().get(raw['admin1'])
        if not unit or unit['country']!=code:
            raise ValueError('The administrative unit does not belong to the selected country.')
        # The 1:110m country outline omits islands and coastline, so the unit keeps its own boundary.
        geometry=unit['geometry']
    if raw.get("bounds") is not None:
        bounds = raw["bounds"]
        if not isinstance(bounds, list) or len(bounds) != 4:
            raise ValueError("Provide four coordinates for the drawn area.")
        west, south, east, north = [number(v, "Coordinate", -180, 180) for v in bounds]
        if None in [west, south, east, north] or not (-85 <= south < north <= 85 and west < east):
            raise ValueError("Invalid bounds or an area crossing the antimeridian.")
        geometry = geometry.intersection(box(west, south, east, north))
    if geometry.is_empty:
        raise ValueError("The drawn area does not intersect the selected territory.")
    return code, geometry


@lru_cache(maxsize=1)
def world_geometry():
    land = unary_union([c["geometry"] for c in countries().values() if c["code"] != "ATA"])
    return land.intersection(box(-180,-85,180,85))


@lru_cache(maxsize=12)
def read_grid(path, crs, transform, width, height, categorical=False):
    array = np.full((height, width), np.nan, dtype="float32")
    with rasterio.open(path) as source:
        reproject(source=rasterio.band(source, 1), destination=array,
                  src_transform=source.transform, src_crs=source.crs,
                  src_nodata=source.nodata if source.nodata is not None else -9999,
                  dst_transform=transform, dst_crs=crs, dst_nodata=np.nan,
                  resampling=Resampling.nearest if categorical else Resampling.average,
                  num_threads=2)
    array.setflags(write=False)
    return array


@lru_cache(maxsize=4)
def cell_geometries(territory, crs, left, top, size, mask, shape_):
    """Clip cells to the territory once; scenario changes reuse the same shapes."""
    area = shapely.from_wkb(territory)
    rows, cols = np.nonzero(np.frombuffer(mask, dtype=bool).reshape(shape_))
    cells = shapely.box(left + cols*size, top - (rows+1)*size, left + (cols+1)*size, top - rows*size)
    shapely.prepare(area)
    edge = ~shapely.covers(area, cells)
    cells[edge] = shapely.intersection(cells[edge], area)
    inverse = Transformer.from_crs(crs, 4326, always_xy=True)
    lonlat = shapely.transform(cells, lambda xy: np.column_stack(inverse.transform(xy[:, 0], xy[:, 1])))
    return {(int(r), int(c)): mapping(g) for r, c, g in zip(rows, cols, lonlat)}


def analyze(raw, catalog):
    if not isinstance(raw, dict):
        raise ValueError("Submit map parameters.")
    code, geometry = get_area(raw)
    resolution = raw.get("resolution_km", 50)
    if resolution not in GRIDS:
        raise ValueError("Choose a 10, 25, 50, 100 or 250 km grid.")
    grid_crs = brazil_crs() if code == "BRA" else CRS.from_epsg(6933)
    forward = Transformer.from_crs(4326, grid_crs, always_xy=True).transform
    metric_geometry = transform_geometry(forward, geometry)
    left, bottom, right, top = metric_geometry.bounds
    size = resolution * 1000
    left, bottom = math.floor(left / size) * size, math.floor(bottom / size) * size
    right, top = math.ceil(right / size) * size, math.ceil(top / size) * size
    width, height = max(1, round((right-left)/size)), max(1, round((top-bottom)/size))
    if metric_geometry.area / size**2 > MAX_CELLS or width * height > MAX_WINDOW:
        raise ValueError(f"This area is too large for a {resolution} km grid. Choose a state or province, draw a smaller area, or use a coarser grid.")
    transform = from_origin(left, top, size, size)
    inside = geometry_mask([mapping(metric_geometry)], (height, width), transform, invert=True)
    rain = read_grid(DATA / "inputs/chirps-v2.0.2022.tif", grid_crs, transform, width, height)
    ph = read_grid(DATA / "inputs/phh2o_0-5cm_mean_5000.tif", grid_crs, transform, width, height) / 10
    pasture = read_grid(DATA / "outputs/gpw_2022_overview_0016deg.tif", grid_crs, transform, width, height, True)
    settings = validate({"rain_min_mm": raw.get("rain_min_mm", 0), "rain_max_mm": raw.get("rain_max_mm", 12000), "ph_min": raw.get("ph_min", 0), "ph_max": raw.get("ph_max", 14), "dry_months": raw.get("dry_months"), "drainage": raw.get("drainage", "well"), "fertility": raw.get("fertility", "medium")})
    multiplier = number(raw.get("rain_multiplier", 1), "Rainfall multiplier", .1, 3)
    ph_shift = number(raw.get("ph_shift", 0), "pH change", -3, 3)
    if multiplier is None or ph_shift is None:
        raise ValueError("Enter scenario adjustments.")
    grass_class = raw.get("pasture", "cultivated")
    if grass_class not in ["cultivated", "natural", "both", "all"]:
        raise ValueError("Invalid grassland class.")
    features, missing_features, counts = [], [], {}
    no_data = 0
    classes, rain_breaks, ph_breaks = {}, breakpoints(catalog, "rain"), breakpoints(catalog, "ph")
    filtered = 0
    candidate_count = 0
    shapes = cell_geometries(metric_geometry.wkb, grid_crs, left, top, size, inside.tobytes(), inside.shape)
    def cell_geometry(row, col):
        return shapes[int(row), int(col)]
    for row, col in zip(*np.where(inside)):
        r, p, g = float(rain[row,col]), float(ph[row,col]), float(pasture[row,col])
        if not np.isfinite(r) or not np.isfinite(p) or not np.isfinite(g):
            no_data += 1
            missing_names = [name for name,value in [("rainfall",r),("pH",p),("grassland",g)] if not np.isfinite(value)]
            missing_features.append({"type":"Feature", "geometry":cell_geometry(row,col), "properties":{"id":f"missing-{row}-{col}","missing":True,"reason":missing_names}})
            continue
        adjusted_r, adjusted_p = r * multiplier, p + ph_shift
        if not 0 <= adjusted_r <= 12000 or not 0 <= adjusted_p <= 14:
            no_data += 1
            missing_features.append({"type":"Feature","geometry":cell_geometry(row,col),"properties":{"id":f"invalid-{row}-{col}","missing":True,"reason":["scenario values outside the supported range"]}})
            continue
        selected_class = grass_class == "all" or grass_class == "both" and int(g) in (1,2) or grass_class == "cultivated" and int(g)==1 or grass_class=="natural" and int(g)==2
        meets = (settings["rain_min_mm"] is None or adjusted_r >= settings["rain_min_mm"]) and (settings["rain_max_mm"] is None or adjusted_r <= settings["rain_max_mm"]) and (settings["ph_min"] is None or adjusted_p >= settings["ph_min"]) and (settings["ph_max"] is None or adjusted_p <= settings["ph_max"])
        eligible = bool(selected_class and meets)
        env = {"name": f"Cell {row}-{col}", "rain_min_mm": adjusted_r, "rain_max_mm": adjusted_r, "ph_min": adjusted_p, "ph_max": adjusted_p, "dry_months": settings["dry_months"], "drainage": settings["drainage"], "fertility": settings["fertility"], "source": "CHIRPS 2022 and SoilGrids; drainage, fertility and dry season are user assumptions", "period": "2022 rainfall; reference soil"}
        # Cells between the same rule breakpoints share one class, so the engine runs once per combination.
        key = tuple(bisect_left(v, x) + bisect_right(v, x) for v, x in [(rain_breaks, adjusted_r), (ph_breaks, adjusted_p)])
        if key not in classes:
            classes[key] = evaluate(env, catalog)
        result = classes[key]
        best_ids = [x["id"] for x in result["profiles"] if x["winner"]] if eligible else []
        if eligible:
            candidate_count += 1
            if not best_ids:
                counts["none"] = counts.get("none",0)+1
            elif len(best_ids)>1:
                counts["tie"] = counts.get("tie",0)+1
            else:
                counts[best_ids[0]] = counts.get(best_ids[0],0)+1
        else:
            filtered += 1
        mapped_geometry = cell_geometry(row,col)
        ranks = {x["id"]: x["rank"] for x in result["profiles"]}
        limiting = {}
        for profile in result["profiles"]:
            if profile["rank"] is None:
                limiting[profile["id"]] = "Insufficient evidence"
            elif profile["rank"] == 2:
                limiting[profile["id"]] = "No assessed constraint"
            else:
                factors = [f for f in profile["factors"] if f["grade"] is not None]
                tied = [f["factor"] for f in factors if f["grade"] == profile["rank"]]
                limiting[profile["id"]] = tied[0] if len(tied) == 1 else "Several factors"
        features.append({"type":"Feature", "geometry": mapped_geometry, "properties":{"id": f"{row}-{col}", "rain":round(r,1), "ph":round(p,2), "scenario_rain":round(adjusted_r,1), "scenario_ph":round(adjusted_p,2), "pasture":int(g), "eligible":eligible, "best": best_ids, "ranks":ranks, "limiting":limiting, "environment":env}})
    return {"type":"FeatureCollection", "features":features, "missing_features":missing_features, "summary":{"cells":len(features), "candidate_cells":candidate_count, "no_data":no_data, "filtered":filtered, "best_counts":counts}, "settings":raw, "resolution_km":resolution, "crs":"BR_BDC_2" if code=="BRA" else "EPSG:6933", "bounds":list(geometry.bounds), "outline":None if code=="WORLD" else mapping(shapely.simplify(geometry, .005)), "assumptions":{"drainage":settings["drainage"],"fertility":settings["fertility"],"dry_months":settings["dry_months"]}, "catalog_version":catalog["version"], "limitation":"Regional cell screening conditioned on management assumptions. The grassland overview is not area preserving; cell counts cannot be converted into pasture hectares."}
