# ForageScope AI

ForageScope AI is a local web map that compares rainfall and soil pH with the published growing ranges of four tropical forage grasses. Users change rainfall, pH, drainage, fertility or dry-season length and see which species still fits, cell by cell, and which factor rules the others out.

**[Open the online map](https://abrandaojr.github.io/foragescope-ai/)**

With 20% less rainfall, the leading species or tie changes in 29 of the 71 cultivated-grassland cells in the 250 km world view. In Kenya, at 10 km, it changes in 22 of 197. Every changed cell crosses a published rainfall limit, 1,000 mm for Koronivia grass or 1,500 mm for palisade grass.

![World view with 250 km cells: 1,403 complete, 71 selected as cultivated grassland, 766 with missing inputs](docs/images/world_250km.png)

*World view, 250 km cells. Yellow marks cultivated grassland, tan marks natural grassland and dashed cells lack an input layer.*

![Kenya with 10 km cells, reference on the left and 20% less rainfall on the right](docs/images/kenya_10km_compare.png)

*Kenya, 10 km cells. Reference on the left, 20% less rainfall on the right. Orange marks buffel grass, blue marks Koronivia grass and purple marks a tie.*

> **Prototype.** No agronomist has reviewed the profiles and no field trial has tested the results. Do not use the output as planting advice.

## Use it online

The [online map](https://abrandaojr.github.io/foragescope-ai/) runs entirely in the browser. It covers the world at 250 km and each country at its finest grid, with the same rules as the Python version. PDF reports, drawn areas, states and provinces, and other grid sizes need the local version below.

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
| Scenarios | Rainfall, pH, drainage, fertility and dry-season length, compared with a saved reference |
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

`codes/build_pages.py` builds the online map in `work/pages`. `tests/browser_pages.py` then compares it with the Python engine in 11 scenarios and 72,150 cells. That check also needs Playwright and Chromium.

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
