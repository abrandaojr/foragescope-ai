# Review of the calculations against the forage literature, 28 December 2026

## How the reading was chosen

`codes/build_reading_panel.py` ranks authors by their papers on the 16 forages and a climate or soil limit, from 1,680 papers found in Semantic Scholar, and keeps 100. Half of the places are divided among six topics: temperature, drought, waterlogging, acid soil, fertility, and climate suitability and germplasm. The list only guides the reading. Nobody on it was contacted, agreed to take part or approved the result. An AI assistant did the review from abstracts, open pages and the 16 Tropical Forages pages, so it does not replace a review by a forage agronomist.

The index holds few papers from before 1980 and separates or joins some authors by mistake, so the list is not a ranking of the best researchers.

## What changed

| Problem in the first version | Evidence | Change |
|---|---|---|
| EcoCrop temperature ranges describe growth, but were compared with the yearly mean | The EcoCrop model scores monthly temperature over the season (CIAT code, `dapa-climate-change` repository) | Mean temperature of the growing months |
| The lower EcoCrop limit differs from the temperature at which growth stopped in field studies. Signal grass had 19 °C against 15.4 °C measured | Studies in the next table | Measured base temperature for seven grasses |
| A month under 60 mm counted as dry even in cool highlands, where less water evaporates | Bagnouls and Gaussen (1953) | A month is dry when its rain in mm is below twice its temperature in °C |
| Drainage, aluminum, salinity and heavy clay were not scored | Tropical Forages soil sections; limits of the Fertility Capability Classification (Sanchez et al., 2003, https://doi.org/10.1016/S0016-7061(03)00040-5), read in a paper that reproduces its table | Soil score from HWSD 2.0, 1 km |
| The 30-year mean hid dry years | CHIRPS 3.0, 1991 to 2020 | Option with the rain of the driest year in five |

## Temperature at which growth stops

| Forage | Studies, °C | Used, median |
|---|---|---|
| Palisade grass | 10.5 and 12.4 (irrigated trial, 2012, https://doi.org/10.1590/S1516-35982012000300014); 10.6 (Pezzopane et al., 2018); 17.2 (Cruz et al., 2011) | 11.5 |
| Signal grass | 15.4 (irrigated trial, 2012) | 15.4 |
| Guinea grass | 14.2 and 13.4 (irrigated trial, 2012); 11 and 7 (Moreno et al., 2014); 15.6 (Guinea grass modeling study) | 13.4 |
| Napier grass | 15 (2007, https://doi.org/10.1590/S0103-84782007000200039) | 15 |
| African star grass | 12 (2007, same study) | 12 |
| Bahia grass | 14.3 (2025, https://doi.org/10.17138/tgft(13)28-39) | 14.3 |
| Kikuyu grass | 4.0, 3.7, 3.9 and 3.6 by leaf (2021, https://doi.org/10.15446/abc.v26n2.83199) | 3.8 |

The values of Pezzopane, Cruz and Moreno and the 15.6 °C come from search summaries, not from the full papers. The 17.2 °C was cited at second hand.

## Soil rules

A soil unit of HWSD holds several soils with their share of the area. Each soil takes the lowest rating below and the unit takes the mean by share.

| Forage | Poorly drained | Very poorly drained | Aluminum saturation | Salinity above 4 dS/m | Vertisol | Basis |
|---|---|---|---|---|---|---|
| Palisade grass | 0 | 0 | not scored | not scored | as poor drainage | Generally intolerant of poorly drained soils. Tolerant of high aluminum. |
| Signal grass | 50 | 0 | not scored | not scored | 0 | The page says not even temporary waterlogging, but Dias-Filho and Carvalho (2000) measured moderate tolerance; heavy clays are a problem. Tolerant of high aluminum saturation. |
| Koronivia grass | 100 | 50 | not scored | not scored | 100 | Found in seasonally swampy grassland; sands to heavy cracking clays; high aluminum saturation. |
| Ruzi grass | 0 | 0 | 0 above 60% | not scored | as poor drainage | Does not persist on poorly drained soils. Aluminum tolerance varies. |
| Guinea grass | 50 | 0 | 0 above 60% | 0 | as poor drainage | Some varieties tolerate poorer drainage; generally intolerant of waterlogging and salinity. |
| Buffel grass | 0 | 0 | 0 above 60% | not scored | 100 | Does not survive prolonged waterlogging; grows well on black cracking clay once established; very sensitive to aluminum. |
| Napier grass | 0 | 0 | not scored | not scored | as poor drainage | Does not tolerate prolonged waterlogging. Adapted to extremely acid soils. |
| Kikuyu grass | 50 | 0 | not scored | not scored | as poor drainage | Prefers at least moderately drained soils; tolerates some waterlogging and high aluminum. |
| Rhodes grass | 100 | 0 | 0 above 60% | not scored | 0 | Tolerates seasonal waterlogging; not on very heavy clays; low pH only where aluminum is low; very tolerant of salt. |
| Gamba grass | 50 | 0 | not scored | 0 | as poor drainage | Can tolerate some temporary waterlogging; above 80% aluminum saturation; not salinity. |
| African stargrass | 0 | 0 | 0 above 60% | not scored | 100 | Withstands waterlogging for 2 to 3 days; sands to heavy clays. |
| Bahia grass | 100 | 50 | 0 above 60% | not scored | as poor drainage | Survives over 30 days of inundation; presumably moderate tolerance of aluminum. |
| Stylo | 50 | 0 | 0 above 60% | 0 | 0 | Tolerance of waterlogging varies with ecotype; poor on heavy montmorillonitic clays; not high salinity. |
| Centro | 50 | 0 | 0 above 60% | not scored | as poor drainage | Some tolerance of waterlogging. Aluminum not stated. |
| Pinto peanut | 100 | 0 | not scored | 50 | as poor drainage | Tolerant of periods of waterlogging and high aluminum; low to moderate tolerance of salinity. |
| Leucaena | 0 | 0 | 0 above 60% | not scored | 100 | Does not tolerate waterlogged soils; native on cracking clays; poor growth with high aluminum. |

A rating of 50 marks sources that disagree or tolerance that varies among cultivars.

## Did the changes help?

Every version was scored on the same places with GBIF records and the same random grassland. The value is the chance that a place with a record scores higher than random grassland of the same country, averaged over the 16 forages. Chance alone gives 0.500.

| Version | Mean chance | Gain | 95% interval |
|---|---|---|---|
| First version: yearly temperature, dry month under 60 mm, no soil | 0.583 |  |  |
| Growing-season temperature and measured base | 0.587 | +0.004 | +0.001 to +0.008 |
| The same, with soil | 0.593 | +0.011 | −0.002 to +0.021 |
| Growing-season temperature, measured base, dry month by 2T | 0.593 | +0.010 | +0.004 to +0.017 |
| The same, with drainage and clay | 0.598 | +0.015 | +0.005 to +0.027 |
| **Adopted:** the same, with drainage, clay, aluminum and salinity | 0.598 | +0.016 | +0.005 to +0.027 |
| Adopted, with an aluminum limit of 10% for three sensitive forages | 0.592 | +0.010 | −0.003 to +0.022 |
| Yearly temperature, dry month by 2T, soil | 0.594 | +0.011 | +0.001 to +0.022 |

The adopted version was chosen after seeing these results. When the choice used a random half of the countries, the gain in the other half was +0.013 on average, with a range of +0.002 to +0.023 in 200 draws.

The gain is small. Records still separate suitable places poorly, and the test does not clearly beat chance for signal grass, koronivia grass, ruzi grass, napier grass, gamba grass, centro, pinto peanut. Gamba grass passed the first test and no longer does. The page shows the result of each forage.

A stricter aluminum limit of 10%, meant for very sensitive crops such as cotton and alfalfa, was tested on buffel grass, Rhodes grass and leucaena and lowered the agreement. It was not adopted.

## Still open

- Fertility changes with fertilizer, so it is not scored. HWSD does not show local wet spots.
- Global data do not separate cultivars. The rules describe species.
- Global data on irrigation were not used, so records on irrigated land count against dry-climate scores.
- Yield needs field trials. Independent review by a forage agronomist has not occurred.
