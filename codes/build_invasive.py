"""List the countries where each forage is recorded as alien or invasive in GRIIS (Pagad et al. 2022, doi 10.5281/zenodo.6348164)."""
import csv
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT.parents[2] / "shared/forage_environment/inputs/griis_country_compendium_v1_0.csv"
NAMES = {
    "brizantha": ["Urochloa brizantha", "Brachiaria brizantha"], "decumbens": ["Urochloa decumbens", "Brachiaria decumbens"],
    "humidicola": ["Urochloa humidicola", "Brachiaria humidicola", "Urochloa dictyoneura"], "ruziziensis": ["Urochloa ruziziensis", "Brachiaria ruziziensis"],
    "maximus": ["Megathyrsus maximus", "Panicum maximum", "Urochloa maxima"], "ciliaris": ["Cenchrus ciliaris", "Pennisetum ciliare"],
    "purpureus": ["Cenchrus purpureus", "Pennisetum purpureum"], "clandestinus": ["Cenchrus clandestinus", "Pennisetum clandestinum"],
    "gayana": ["Chloris gayana"], "gayanus": ["Andropogon gayanus"], "nlemfuensis": ["Cynodon nlemfuensis"], "notatum": ["Paspalum notatum"],
    "guianensis": ["Stylosanthes guianensis"], "pubescens": ["Centrosema molle", "Centrosema pubescens"], "pintoi": ["Arachis pintoi"], "leucocephala": ["Leucaena leucocephala"]}
# Country codes that differ between GRIIS (ISO) and Natural Earth.
CODES = {"SSD": "SDS", "PSE": "PSX", "ESH": "SAH"}


def main():
    forage = {n: k for k, names in NAMES.items() for n in names}
    found = {k: {"invasive": set(), "alien": set()} for k in NAMES}
    for r in csv.DictReader(SOURCE.open(encoding="utf-8")):
        name = r["species"] if r["species"] in forage else " ".join(r["scientificName"].split()[:2])
        if name in forage and r["establishmentMeans"] == "ALIEN":
            found[forage[name]]["invasive" if r["isInvasive"] == "INVASIVE" or r["isInvasive"] == "TRUE" else "alien"].add(CODES.get(r["countryCode_alpha3"], r["countryCode_alpha3"]))
    out = {k: {"invasive": sorted(v["invasive"]), "alien": sorted(v["alien"] - v["invasive"])} for k, v in found.items()}
    (ROOT / "config/invasive.json").write_text(json.dumps(out, indent=1))
    print({k: (len(v["invasive"]), len(v["alien"])) for k, v in out.items()}, "KEN", [k for k, v in out.items() if "KEN" in v["invasive"]], "alien", [k for k, v in out.items() if "KEN" in v["alien"]])


if __name__ == "__main__":
    main()
