"""Download georeferenced records of the 16 forages from GBIF, up to 300 for each of the 20 countries with most records."""
import csv
import datetime
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT.parents[2] / "shared/forage_environment/inputs/gbif_forage_occurrences.csv"
API = "https://api.gbif.org/v1/"
# GBIF joins signal grass and ruzi grass in one species (Urochloa eminii). Each keeps only records filed under its own names.
OWN_NAMES = {"decumbens": [4150847, 2705864], "ruziziensis": [2705863, 2705866]}


def get(path, **query):
    for attempt in range(5):
        try:
            with urlopen(Request(API + path + "?" + urlencode(query, doseq=True), headers={"User-Agent": "forage-map-build/1.0"}), timeout=40) as r:
                return json.load(r)
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def main():
    profiles = json.loads((ROOT / "config/forages.json").read_text())["profiles"]
    only = sys.argv[1:]  # names of forages to download again, or nothing for all
    kept = [r for r in csv.reader(OUT.open()) if r[0] not in only][1:] if only else []
    profiles = [p for p in profiles if not only or p["id"] in only]
    base = dict(hasCoordinate="true", hasGeospatialIssue="false", occurrenceStatus="PRESENT")
    def countries(p):
        match = get("species/match", name=p["name"], kingdom="Plantae")
        key = OWN_NAMES.get(p["id"], match.get("acceptedUsageKey", match["usageKey"]))
        facet = get("occurrence/search", taxonKey=key, facet="country", facetLimit=20, limit=0, **base)
        return (key, match["scientificName"], match["matchType"], match["rank"]), [(p["id"], key, c["name"]) for c in facet["facets"][0]["counts"]]
    with ThreadPoolExecutor(3) as pool:
        found = list(pool.map(countries, profiles))
        taxa, jobs = {p["id"]: f[0] for p, f in zip(profiles, found)}, [j for f in found for j in f[1]]
        print(len(jobs), "queries", flush=True)
        pages = list(pool.map(lambda j: get("occurrence/search", taxonKey=j[1], country=j[2], limit=300, **base)["results"], jobs))
    with OUT.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["forage", "country", "lat", "lon", "uncertainty_m", "year", "basis", "establishment", "dataset", "key"])
        w.writerows(kept)
        for (forage, _, country), page in zip(jobs, pages):
            for r in page:
                w.writerow([forage, country, r["decimalLatitude"], r["decimalLongitude"], r.get("coordinateUncertaintyInMeters", ""), r.get("year", ""), r["basisOfRecord"], r.get("establishmentMeans", ""), r["datasetKey"], r["key"]])
    if only:
        taxa = json.loads(OUT.with_suffix(".json").read_text())["taxa"] | taxa
    OUT.with_suffix(".json").write_text(json.dumps({"source": "GBIF.org occurrence search API", "accessed": str(datetime.date.today()), "filters": base, "limit_per_country": 300, "countries_per_forage": 20, "taxa": taxa}, indent=1))
    print(sum(map(len, pages)), "records", len(jobs), "country queries", json.dumps(taxa))


if __name__ == "__main__":
    main()
