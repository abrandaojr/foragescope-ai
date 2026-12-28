"""Assemble the online atlas in work/pages from codes/atlas, the data parts and the specimens.

Run codes/build_atlas_data.py and codes/build_specimens.py first. This step takes a few seconds.
"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "work/pages"
LEAFLET = ROOT.parents[2] / "shared/web_components/leaflet"
DATA = ["climate", "country", "climate.json", "grass", "grass.json", "ground", "ground.json", "soils.json", "cogs.json", "places.json", "borders.json", "countries.json", "forages.json"]


def build():
    (SITE / "vendor").mkdir(parents=True, exist_ok=True)
    for source in (ROOT / "codes/atlas").iterdir():
        shutil.copyfile(source, SITE / source.name)
    for name in ("leaflet.js", "leaflet.css", "LICENSE"):
        shutil.copyfile(LEAFLET / name, SITE / "vendor" / name)
    shutil.copyfile(ROOT / "outputs/foragescope_symbol.png", SITE / "symbol.png")
    forages = json.loads((ROOT / "config/forages.json").read_text())
    check = ROOT / "config/validation.json"
    if check.exists():
        forages["validation"] = json.loads(check.read_text())
    forages["invasive"] = json.loads((ROOT / "config/invasive.json").read_text())
    (SITE / "data/forages.json").write_text(json.dumps(forages, ensure_ascii=False, separators=(",", ":")))
    (SITE / ".nojekyll").touch()
    missing = [n for n in DATA if not (SITE / "data" / n).exists()] + [p["id"] for p in forages["profiles"] if not (SITE / f"specimen/{p['id']}.webp").exists()]
    size = sum(p.stat().st_size for p in SITE.rglob("*") if p.is_file() and ".git" not in p.parts)
    print(round(size / 1e6), "MB; missing:", missing or "nothing")


if __name__ == "__main__":
    build()
