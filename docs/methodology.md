# The tool screens documented environmental envelopes

## Scope and evidence

The source catalog was checked directly on 26 December 2026 using the Tropical Forages species pages linked in `config/species.json`. Only short paraphrases and factual ranges are stored. No photographs, full fact sheets or proprietary assets were copied. Species data remain provisional until independently reviewed. Four profiles represent four species; the Megathyrsus profile specifically covers the tall/medium group.

## Classification

Four criteria are essential to the principal comparison: annual rainfall range, pH range, drainage and fertility. An input interval must be contained in the adopted envelope to meet it fully. A nonempty overlap without containment is partial correspondence. Disjoint intervals are outside the documented profile. Boundary contact is an overlap, not a full match. Missing values are unknown, never zero.

Where the source supplies both a main range and an extended range, containment in the main range has class 2. Containment only in the extended range has class 1. Partial overlap has class 0; disjoint conditions have class -1. A qualitative fertility mismatch has class 1 because input response and management remain possible; it does not establish physiological impossibility. Drainage mismatch is outside the adopted profile.

Seasonal drought is a supplementary criterion. A documented restriction can lower the class, including to -1. If a numerical drought rule or its necessary inputs are missing, the interface explicitly reports it as not assessed. That missing supplementary rule does not suppress the four-criterion screening. This choice permits a buffel profile without fabricating a numerical drought limit. Coverage differs, so the result is a comparison of documented profiles rather than a complete assessment of plant suitability. The interface states the unassessed factors.

The minimum known factor grade defines the class. A known outside condition takes precedence over missing information; the record still retains the completeness flag and factor explanations. Otherwise missing essential criteria return insufficient data. A profile can enter the best-match set only if all essential criteria are known and its final class is at least 1. Every profile tied in the highest eligible class is retained. No arbitrary fine-scale numerical score breaks ties.

Temperature, soil texture, frost exposure, pests, seed availability, economics, productivity, salinity, regional invasive-species rules and detailed management are not modeled. No default absence of these risks is inferred. The profile catalog is small and no global optimum is claimed.

## Source-specific decisions

- Urochloa brizantha uses the stated best-adaptation rainfall range, 1,500–3,500 mm, pH 4–8 and a six-month operational drought ceiling. Reports of growth below 1,000 mm are not converted into a lower bound without a quantified supported envelope.
- Urochloa humidicola uses the usual cultivation rainfall range, 1,000–4,000 mm, and the collected-soil pH range, 4–7. Exceptional records at pH 3.5 and 8.5 are not used as general bounds. The stated joint low-rainfall and long-dry-season limitation reduces its class when any part of the input interval triggers it.
- Cenchrus ciliaris uses native distribution rainfall, 100–1,000 mm, with a common range of 300–750 mm. These are distributional descriptions, not validated establishment requirements. The adopted pH envelope, 5.5–8, uses the reported lower value and optimum upper value. Values beyond 8 are outside this profile, not established physiological exclusions. High fertility is the principal profile; lower levels carry a management caveat.
- Megathyrsus maximus tall/medium uses rainfall 900–4,000 mm, main range 1,100–2,500 mm, and an operational drought ceiling of five months. Because pH tolerance varies by cultivar, no general pH envelope is invented. This profile remains incomplete and cannot be selected as the best match.

## Regional inputs and reproducibility

CSV input columns are `name,rain_min_mm,rain_max_mm,ph_min,ph_max,dry_months,drainage,fertility,source,period`. Source and period are optional but their absence remains visible. The other columns must exist; empty numeric entries remain missing. Use UTF-8, commas, and decimal points. Maximum import is 500 environments and HTTP payloads are limited to 2 MB. JSON rejects nonfinite numerical inputs. User values are not interpreted as observed evidence without provenance.

Drainage codes are `well`, `imperfect`, `poor`, `flooded` and `unknown`. Fertility codes are `low`, `medium`, `high` and `unknown`. Poor drainage in the humidicola profile does not establish permanent flood tolerance; permanent inundation has a separate code outside all current profiles.

Regional matching evaluates supplied environmental summaries. It performs no pixel processing, area calculation or within-region spatial allocation. The CSV template uses generic simulated environments, not fabricated regional observations. A hectare-weighted or pixel-level optimality map requires actual environmental data and a separate spatial workflow.

The downloaded analysis JSON contains input values, profile rules and source URLs, catalog version, method identifier, timestamp, factor results and optional reference results. Regional CSV outputs retain the environments, source, period, classifications, catalog version and limitation. CSV output prefixes formula-like strings to avoid spreadsheet formula execution. No imported file is saved on the server.

## Verification and pending work

Unit tests cover matching, partial overlap, tied results, missing criteria, invalid inputs, drought caveats, grids, reports, the assistant, batch CSV and local HTTP behavior. A browser test covers zoom-driven grids, comparison, cell inspection, report downloads and four screen widths.

External-reader testing and independent agronomic validation have not been done. No field validation, client acceptance or scientific endorsement is claimed.

Software verification does not constitute agronomic validation.

## Map-based screening

The current primary interface is spatial. `codes/spatial.py` reads the real source rasters held in `shared/forage_environment` and reuses Natural Earth boundaries from shared data. CHIRPS v2 annual rainfall for 2022 is a 0.05-degree estimate covering 50° S–50° N. It is not a climatic normal. SoilGrids pH uses the provider's mean aggregate at 5 km and 0–5 cm depth, divided by ten to convert stored values to pH units. Its published checksum was verified. These are modeled spatial estimates rather than field measurements at each cell.

The GPW v1 2022 categorical mosaic has native 0.00025-degree pixels. The public Zenodo copy was read through byte ranges, without the requester-pays mirror. The tool uses provider overview level 5, copied without resampling to `gpw_2022_overview_0016deg.tif` (0.016 degrees, about 1.8 km, nodata 255). Each analysis cell takes the class at its center. The first prototype used a 0.25 x 0.18 degree reduction. That file placed the sampled class up to 14 km from the cell center, and provider overviews drop nodata as they get coarser: in a test window in the western Amazon the unclassified share is 94% in native pixels, 32% at level 5 and 0% at level 9. The finer level therefore shows more missing cells. The remaining understatement of nodata is not quantified globally. Cell counts cannot be converted into pasture hectares.

Continuous layers are averaged onto an equal-area grid of 10, 25, 50, 100 or 250 km. Categorical pasture values use nearest-neighbor assignment. Brazil's CRS is constructed by reading the canonical `BR_BDC_2.ref` values, not by substituting a generic equal-area definition. Other countries use EPSG:6933 for comparable regional screening. Country or drawn-rectangle geometry is intersected with the grid; a cell is included by its center, and its displayed polygon is clipped to the requested area. Small polygons may have no cell centers at a coarse grid and need a finer selection or larger extent.

Cells missing any core spatial layer are excluded and counted separately. Natural/semi-natural classes are distinct and excluded by default. A rainfall multiplier and pH offset change the scenario values while preserving the original values in each feature. These simple perturbations do not simulate climate dynamics, liming response, yield, investment returns or emissions. Drainage and fertility are uniform user assumptions; dry-season duration is optional and also assumed. An unknown core assumption prevents a classified best match.

The best class is evaluated independently for every eligible cell before summaries are formed. Boundary disagreement, coarse overviews, spatial averaging and unmodeled temperature or soil factors limit interpretation. Zooming the map does not improve analytical resolution. Screening results do not authorize planting or conversion and do not certify a species optimum.

Four original reference photographs are reused from the shared catalog without editing. Each has a source record, rights-holder, license, hash and visible credit. Humidicola is illustrated by an identified herbarium specimen, explicitly labeled. Photos are not cultivar confirmation or a substitute for botanical identification.

## Global map and Kenya worked case

The default global view uses 250 km cells in EPSG:6933 and preserves missing source coverage as explicit gaps. The Kenya PDF uses 10 km cells, a cultivated-grassland representative mask and uniform well-drained/medium-fertility hypotheses. Rainfall is multiplied by 0.8 for sensitivity analysis, with pH unchanged. `references/kenya_case.json` records computed summaries. Of 5,830 complete cells, 197 pass the selected pasture mask; 106 further cells lack input coverage. At baseline buffel leads in 130 selected cells, Koronivia grass in 7, and 60 tie. In the dry scenario buffel leads in 137, Koronivia grass in 15, and 45 tie. Twenty-two cells change leading option or tie status. Counts are not area estimates. The cell example retains all four profile outcomes and identifies limiting evidence; a leading option with caveats is not a validated planting recommendation.

The interface exposes an on-demand public-resource pathway to Future Seeds, ILRI and Genesys, plus a literature annotation on biological nitrification inhibition. No accession performance or emissions reduction is inferred from these links.

## Online map

The online map holds the source values of 408,151 cells in 178 areas: the world at 250 km and 177 countries and territories at their finest grid. The browser applies the same rules as the Python engine. A test compares both in 11 scenarios and 72,150 cells and finds no difference in classes, leading options, limiting factors or displayed values. Fourteen areas have no cell with all three inputs, mostly because the rainfall source stops at 50° N.

## Global platform, administrative reports and bounded assistant

The global 250 km run has 1,403 complete-input cells, 71 selected cultivated-grassland cells and 766 missing-input cells. Reducing rainfall by 20% changes the leading profile or tie in 29 selected cells; all 29 cross the published 1,000 mm or 1,500 mm limit. The Kenya 10 km run has 5,830 complete cells, 197 selected and 106 missing; 22 selected cells change, 15 at 1,500 mm and 7 at 1,000 mm. The builder stops if a changed cell crosses no documented limit. Counts are not hectares or a statistically representative global pasture sample.

Natural Earth 5.1.1 first-order units provide global administrative context; currency varies and some units are historical. Kenya overrides those units with 47 geoBoundaries counties representing 2020. Original archives/GeoJSON and provenance hashes remain in shared/forage_environment. County/country masks use cell centers on the aligned analysis grid and are intersected with the country geometry. A cell report retains the exact selected cell from the current analysis. Reports never sum classified cells into pasture hectares.

National territory is the union of a country's administrative units, because the 1:110m outline removed 127 units, including Zanzibar and most small islands. Country, unit and cell views share these boundaries. The world view keeps the 1:110m outline. Units without a name are excluded and repeated names carry their type or identifier.

Grid sizes are 10, 25, 50, 100 and 250 km. The world opens at 250 km. Selecting a country, or zooming into it, loads the finest grid that keeps the map near 15,000 cells: 10 km for most countries, 25 or 50 km for the largest. A saved starting point, a drawn area or an explicit country choice is never replaced by zooming. Unless the user saves a starting point, changes are counted from 2022 rainfall, mapped pH, good drainage, medium fertility and no dry-season value. Rainfall and pH sources have cells of about 5 km, so 10 km is the finest grid offered. Cells between the same rule limits share one engine result; a test compares this with a cell-by-cell evaluation. When two or more factors share the worst class, the limiting-factor map shows 'Several factors'.

ForageScope AI follows a documented-evidence policy. Each profile retains the literature link and applicability limits. The assistant only applies allowlisted map actions. Optional model output is parsed for intent; its free-form prose is not shown as scientific advice. Scientific interpretations are rendered from the same rule engine and cite its profiles. No local model is installed or configured in this release, so the active guide is explicitly deterministic. No external AI request or model inference was used in testing.

## Online atlas of 16 forages, 28 December 2026

The online map no longer uses the four profiles, the 2022 rainfall or the grids described above. Those still describe the Python application and the PDF documents.

### Inputs

| Variable | Source | Resolution and period |
|---|---|---|
| Grassland class | Global Pasture Watch, Parente et al. (2024), version 2 | 30 m, yearly from 2000 to 2024 |
| Rainfall, monthly temperature, coldest month | CHELSA 2.1, Karger et al. (2017) | 1 km, mean of 1981 to 2010 |
| Soil pH in water, 0 to 30 cm | OpenLandMap soil database | 30 m on the map, 960 m overview in the area tables, 2020 to 2022 |
| Drainage, aluminum saturation, salinity, Vertisols | Harmonized World Soil Database 2.0, FAO and IIASA (2023) | 1 km map units, 0 to 40 cm |
| Rain of the driest year in five, as a share of the mean | CHIRPS 3.0 | 5 km, 1991 to 2020 |
| Growing ranges | Tropical Forages (Cook et al.), FAO EcoCrop and field studies of base temperature | 16 forages, `config/forages.json` |
| Context layers | GPW cattle density, vegetation height and plant growth, GLC_FCS30D, HYDE 3.2 | 30 m to 10 km |

### Score

Each forage has an outer lower limit, a main range and an outer upper limit for rainfall, temperature of the growing months and pH. The factor scores 0 at and beyond the outer limits, 100 in the main range and in proportion between them. The coldest month must reach the published killing temperature plus 5 °C, and the number of dry months must not exceed the longest dry season published. Those two factors score 0 or 100. A month is dry when its rain in mm is below twice its temperature in °C. Growing months are not dry and have at least 5 °C; with fewer than three, the three wettest months are used. The soil scores the share of the land without a published obstacle for the forage. The reasons and tests for these choices are in `docs/calculation_review.md`. The lowest factor sets the score. A score of 60 or more counts as a fit. The page names the factor that alone rules a forage out on the largest area; several factors can do so in the same place, so their areas overlap.

Rainfall and pH come from Tropical Forages when it gives a number, because its authors describe forage use. EcoCrop fills the gaps and supplies temperature, except for the lower limit of seven grasses, which comes from field studies. `config/forages.json` stores the source of every limit.

### Areas

`build_atlas_data.py pasture` counts all 30 m pixels of cultivated and natural or semi-natural grassland in cells of 0.008 degree (32 by 32 pixels). `countries` multiplies the counts by the pixel area on the sphere and adds them in classes of rainfall (2.5% wide), temperature (0.5 °C), coldest month (1 °C), dry months, pH (0.1) and soil class. A second table uses the rain of the driest year in five. The world uses classes twice as wide for rainfall, temperature and pH. In Kenya, the shares were compared with a separate calculation cell by cell, without classes and the largest difference among the 16 forages was 1.0 percentage point. Open shrubland is excluded. Areas are pixel counts and are not adjusted for map error.

### Test against field records

`fetch_occurrences.py` downloads GBIF records, up to 300 for each of the 20 countries with most records of a forage. `validate_forages.py` drops records with a stated uncertainty above 5 km or whole-degree coordinates and keeps one record for each 0.1 degree cell. It reports the share of record cells that reach each threshold, and the chance that a record cell scores higher than a random grassland cell of the same country. The interval resamples countries. The ranges were set before the test and were not adjusted to it.

### Map

Below the zoom at which 30 m detail is visible, the map paints tiles stored with the page, 1 km for climate and 2 km for grassland and pH, with color strength following the share of grassland. Closer in, the browser reads the 30 m archives of OpenGeoHub directly. The background is OpenStreetMap.
