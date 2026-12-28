# ForageScope AI

ForageScope AI compares the rainfall, temperature, dry season, frost, soil pH, drainage, aluminum and salinity of the world's grasslands with the published growing ranges of 16 tropical forages.

**[Open the online atlas](https://abrandaojr.github.io/foragescope-ai/)** or go straight to a country, such as [Kenya](https://abrandaojr.github.io/foragescope-ai/#KEN).

Buffel grass fits 62% of the 26 million hectares of grassland mapped in Kenya in 2024. With 30% less rain the share rises to 69%.

> **Prototype.** No agronomist has reviewed the ranges and no field trial has tested the results. Compared with 14,950 places where GBIF records the forages, a place with a record outscores random grassland of the same country 60 times in 100, and 7 of the 16 forages do not clearly beat chance. Do not use the output as planting advice.

The method is in [docs/methodology.md](docs/methodology.md), its review against the literature in [docs/calculation_review.md](docs/calculation_review.md) and the comparison with earlier tools in [docs/related_projects.md](docs/related_projects.md). The atlas code is in `codes/atlas` and its data steps in `codes/build_atlas_data.py`. Large source files are not in the repository; the scripts and `vendor/shared/forage_environment/sources.json` give their addresses.

# Local application

The rest of this page describes the earlier application in Python. It uses four forages, 2022 rainfall and cells of 10 to 250 km, and adds PDF reports.

## Run it locally

Python 3.12 is the tested version. The repository includes the data, so the application needs no account, API key or internet connection after installation.

```bash
git clone https://github.com/abrandaojr/foragescope-ai.git
cd foragescope-ai
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python codes/server.py
```

Open http://127.0.0.1:8765. Add `--port 8766` if the port is busy. The server accepts connections only from the same computer.

PDF reports need the Arial font, which this repository cannot redistribute. Place `Arial.TTF` and `Arialbd.TTF` in `~/.local/share/fonts/imazon-atlas`. The map works without them.

## What it does

| Function | Detail |
|---|---|
| Grids | The world opens at 250 km. Zooming into a country loads 10 km cells, or 25 to 50 km in the largest countries |
| Areas | Country, state or province, drawn rectangle or single cell |
| Scenarios | Rainfall, pH, drainage, fertility and dry-season length, compared with 2022 conditions or a saved starting point |
| Evidence | Each cell lists the four species, the limiting factor and the source |
| Reports | PDF for a country, an administrative unit or a cell |
| Sprout, the map guide | Turns a typed request into map actions with fixed rules. No language model is connected |

## How a species is classified

The most restrictive factor sets the class, so a favorable factor cannot offset an unfavorable one. Missing data stay missing, and ties stay visible. The ranges come from [Tropical Forages](https://tropicalforages.info/). That source gives no numerical pH range for Guinea grass, so the species never leads. The full rules are in [docs/methodology.md](docs/methodology.md).

![Workflow in six steps, from choosing an area to reporting the result](outputs/foragescope_method.png)

## Limits

- Rainfall is the 2022 total, not a climate normal, and covers 50° S to 50° N.
- Drainage, fertility and dry-season length are assumptions applied to the whole area, not mapped data.
- Temperature, soil texture, pests, yield, cost and emissions are not assessed.
- Each cell takes the grassland class at its center. Cell counts are not hectares.

## Tests

```bash
.venv/bin/python -m unittest discover -s tests
```

The 48 tests cover the rules, the grids, the reports, the map guide and the HTTP server. Report tests need Arial.

`tests/test_atlas_rules.py` compares the scores of the atlas with an independent Python version and needs Node.js. `tests/browser_atlas.py` checks the atlas in Chromium with Playwright.

## Repository layout

| Folder | Content |
|---|---|
| `codes` | Rule engine, spatial analysis, server, reports and web interface |
| `config` | Species ranges, evidence links and interface settings |
| `docs` | Method and screenshots |
| `references` | Paper list and computed summaries for the world and Kenya |
| `tests` | Unit tests |
| `vendor` | Source data, photographs, Leaflet and shared figure settings |

## Data and credits

| Source | Use | Terms |
|---|---|---|
| [CHIRPS v2.0](https://doi.org/10.1038/sdata.2015.66), Funk et al. (2015) | Rainfall, 2022 | Public domain |
| [SoilGrids 2.0](https://doi.org/10.5194/soil-7-217-2021), Poggio et al. (2021) | Soil pH, 0 to 5 cm | CC BY 4.0 |
| [Harmonized World Soil Database 2.0](https://doi.org/10.4060/cc3823en), FAO and IIASA (2023) | Drainage, aluminum, salinity and clay in the atlas, changed into scores | CC BY-NC-SA 3.0 IGO, noncommercial; the derived scores keep these terms |
| [CHIRPS 3.0](https://doi.org/10.15780/G2JQ0P), Climate Hazards Center | Rain of the driest year in five, 1991 to 2020, in the atlas | See the provider |
| [Global Pasture Watch v1](https://doi.org/10.1038/s41597-024-04139-6), Parente et al. (2024) | Grassland class, 2022, provider overview | CC BY 4.0 |
| [Natural Earth](https://www.naturalearthdata.com/) | Country and administrative outlines | Public domain |
| [geoBoundaries](https://www.geoboundaries.org/) | Kenya counties | Public domain |
| [MapBiomas](https://brasil.mapbiomas.org/) | Legend colors | Credited to the project |
| [Leaflet](https://leafletjs.com/) | Map library | BSD 2-Clause |

The species photographs are by Samantha Bazan (CC BY 4.0), Angelika Baumann (CC BY 4.0), Damien Wallace (CC0 1.0) and the RBR Herbarium of the Universidade Federal Rural do Rio de Janeiro (CC BY 4.0). Source links and file hashes are in `vendor/shared/forage_reference_photos/catalog.json`.

## License

The author has not yet chosen a license for the code. Third-party data, photographs and libraries keep the terms listed above.

## Author

Amintas Brandão Jr. AI tools assisted with the code and the text.
