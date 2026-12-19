# Methods note

This note documents how the comparison is built, so that it can be reproduced and challenged, and how to read the results when choosing a 2020 forest baseline. Section 6 gives the answers from the run of 19 December 2026.

## 1. Question

For a given area, how much land does each public 2020 forest map call forest, where do the maps agree, where do they disagree, and is the disagreement concentrated in particular kinds of land? The target use is a forest baseline at the EUDR cut-off date (31 December 2020) for plot-level screening in Indonesia.

## 2. What each map means by "forest"

The maps answer different questions, and much of the disagreement follows from that. The descriptions below summarise the producers' own documentation; they are not findings of this study.

| Map | What it maps | How 2020 forest is derived here | Points to keep in mind |
|---|---|---|---|
| JRC GFC2020 V4 | Forest presence or absence in 2020, built for the EU Observatory on deforestation, following the FAO forest definition used by the EUDR (land over 0.5 ha with trees over 5 m and canopy cover over 10%, not predominantly agricultural or urban use) | `Map == 1` | A combination of existing global and regional layers, not a new classification. The producer states that it is not legally binding and has no exclusive status for EUDR compliance. |
| JRC TMF v1_2025 | Tropical moist forest dynamics from the full Landsat archive since 1982, as annual classes: undisturbed, degraded, deforested, regrowth, water, other | December 2020 class undisturbed or degraded | Covers humid tropical forest only. Being a time series, it classifies land by its history of disturbance, which helps separate degradation from clearing. |
| ESA WorldCover 2020 v100 | Land cover from Sentinel-1 and Sentinel-2 at 10 m in 11 classes | tree cover or mangroves | A land cover map, not a land use map: the tree cover class is defined by tree canopy presence, so tree crops can fall into it. |
| Hansen GFC v1.13 | Tree canopy closure in 2000 and annual stand-replacing loss | canopy cover in 2000 at or above the threshold, minus any loss in 2001–2020 | Maps tree cover, which includes plantations. Gain is not used (the gain layer covers 2000–2012 only and has no canopy threshold), so trees that grew in after 2000 are not counted. The threshold is a choice: 30% is common in global reporting; 10% matches the canopy part of the FAO definition. |
| Ministry of Forestry land cover 2020 (optional) | National land cover from visual interpretation of Landsat imagery, with separate classes for primary and secondary dryland, swamp and mangrove forest and for planted forest | natural forest classes, plus planted forest (class 2006) unless excluded | The official national reference. Vector polygons, so its level of detail differs from the pixel-based maps. Whether planted forest counts depends on the definition used; both options are supported. |

## 3. Harmonisation

**Grid.** All maps are compared on the Hansen grid: EPSG:4326 with a cell size of 0.00025° (about 27.8 m at the equator). TMF uses the same grid. The reduction is run with that CRS and its exact transform, so cells are not resampled a second time.

**Aggregating 10 m maps.** GFC2020 and WorldCover are averaged over each 30 m cell (`reduceResolution` with a mean reducer) and the cell is forest when the forest share is at least 0.5. This keeps total forest area close to the 10 m total while avoiding the bias of nearest-neighbour sampling, which takes one 10 m pixel out of about nine. The oil palm map is aggregated with a majority (mode) reducer. `--scale 10` runs the comparison on the 10 m GFC2020 grid with the 30 m maps sampled by nearest neighbour, as a check on how much the aggregation matters.

**Land mask.** Only cells with Hansen `datamask == 1` (mapped land) are compared. Permanent water and no-data cells are excluded from every map, so all maps share one denominator.

**Areas.** Hectares come from `ee.Image.pixelArea()`, which gives the true (geodesic) area of each cell, so the geographic CRS does not distort the totals.

**Region boundaries.** geoBoundaries ADM1 v6.0.0. Cells are assigned to a region when their centre falls inside its boundary (`paint` rasterisation on the comparison grid).

**Oil palm stratum.** From the global oil palm map v1.2: industrial or smallholder closed-canopy oil palm with a planting year of 2020 or earlier. Palm planted after 2020 is put in the "not oil palm" stratum, because in December 2020 that land was still something else.

## 4. Computation

Each cell gets an integer code: bit *i* is 1 when map *i* calls the cell forest, and the oil palm stratum (0, 1 or 2) is added as `stratum × 2^n` for *n* maps. One grouped sum of cell areas by code then returns the area of every combination of maps and strata. With four maps there are 16 combinations per stratum.

Provinces are reduced in 1° tiles aligned to whole degrees. Tile edges fall exactly on cell edges of both comparison grids, so no cell is counted twice; the tests check this. A tile that exceeds Earth Engine's time or memory limits is split into four and retried, and a rate-limited tile is retried after a pause. The tile sums are added together.

All statistics are derived from the table of area per code (`groups.csv`), which is published with every run. Anyone can recompute them without Earth Engine: `python run_study.py --from-groups groups.csv`.

## 5. Metrics

For two maps A and B over the same land area T:

| Metric | Formula | Reads as |
|---|---|---|
| both, A only, B only, neither | hectares in each cell of the 2 × 2 confusion matrix | where the two maps differ, in hectares |
| Overall agreement | (both + neither) / T | share of land on which they agree; inflated when most land is clearly forest or clearly not |
| Forest IoU | both / (both + A only + B only) | how well their forest areas overlap, ignoring land both call non-forest |
| Cohen's kappa | (p_o − p_e) / (1 − p_e), with p_o the overall agreement and p_e = f_A·f_B + (1 − f_A)(1 − f_B) for forest shares f_A, f_B | agreement beyond what the two forest shares would give by chance |

Across all maps:

- **Agreement count**: land area called forest by 0, 1, … n maps. Land called forest by all maps is a high-confidence baseline; land called forest by some maps is where the baseline choice changes the answer.
- **Sole dissent**: for each map, the area it calls forest when no other map does, and the area it calls non-forest when every other map calls forest. This shows which map is the outlier, and in which direction.
- **Disagreement patterns**: the most common combinations of maps calling land forest, by area.
- **By stratum**: forest area each map reports inside industrial and smallholder oil palm. Under the FAO and EUDR definitions, land used for oil palm is not forest, so forest reported inside palm is a direct measure of how each map treats tree crops (allowing for errors in the palm map itself).

## 6. Reading the results: which map to trust where

Answers from the run of 19 December 2026 (four maps, 30 m grid, Riau and Central Kalimantan; outputs in `examples/2026-12-19/`). Each answer points to the table it comes from.

1. **How much does 2020 forest area depend on the map?** A lot in Riau, little in Central Kalimantan. Riau: 2.58 Mha (TMF) to 3.84 Mha (Hansen ≥30%) among the forest-oriented maps, and 7.79 Mha in WorldCover. Central Kalimantan: 10.50 to 10.87 Mha, and 13.31 Mha in WorldCover. (`map_totals.csv`)
2. **Which maps agree best?** GFC2020 and TMF (kappa 0.56 in Riau, 0.77 in Central Kalimantan), then TMF and Hansen. Every pair with WorldCover has kappa of 0.34 or less, and 0.10 or less in Riau. (`pairwise.csv`)
3. **How much land is contested?** Land called forest by one to three of the four maps: 74.9% of Riau and 37.4% of Central Kalimantan. Leaving WorldCover out, 40.8% and 23.4%. (`agreement_counts.csv`, recomputed from `groups.csv` for the three-map figure)
4. **Which map is the odd one out?** WorldCover, by adding forest: 2.95 Mha in Riau and 1.99 Mha in Central Kalimantan are forest in WorldCover only. Hansen ≥30% is the second outlier in Central Kalimantan, by leaving out 0.86 Mha that the other three call forest. (`sole_dissent.csv`, `patterns.csv`)
5. **How does each map treat oil palm?** Of 4.42 Mha of oil palm planted by 2020: WorldCover 97.0% tree cover, Hansen ≥30% 24.7% forest, TMF 1.4%, GFC2020 118 ha. 95% or more of oil palm in both provinces is contested, against 64% (Riau) and 30% (Central Kalimantan) of the land outside oil palm. (`stratum_totals.csv`, `agreement_counts_by_stratum.csv`)
6. **Does the province matter?** Yes. Disagreement is roughly twice as high in Riau, both inside and outside oil palm, and oil palm covers 31% of Riau's land against 11% of Central Kalimantan's. (`agreement_counts_by_stratum.csv`)

Guidance that follows from these numbers:

- Do not use a land cover tree class (WorldCover) as a forest baseline in plantation landscapes.
- Mask tree cover (Hansen) with a land-use layer before using it as a forest baseline.
- Use GFC2020 and TMF together and send the land where they disagree (1.66 Mha in Riau, 1.49 Mha in Central Kalimantan, nearly all outside oil palm) to manual review.
- Next tests: the 10% Hansen threshold, the national land cover map, and an accuracy assessment that uses the agreement classes as sampling strata.

## 7. Limitations

- Agreement is not accuracy. An accuracy assessment needs independent reference data, such as a stratified random sample interpreted on very high-resolution imagery, with the agreement classes used as strata. That is the natural next step.
- Part of the disagreement is definitional (tree cover against forest; with or without planted forest) rather than error. The study keeps the producers' definitions so that it reflects how the maps are actually used.
- The 50% aggregation rule and the Hansen canopy threshold are choices. Both can be changed from the command line, and their effect can be measured by re-running.
- The oil palm stratum depends on one map, with its own omission and commission errors, and covers closed-canopy palm only; young palm and other tree crops (rubber, coconut, timber plantations) are not separated.
- Results describe the dataset versions listed in `metadata.json`. New versions of these maps can change the numbers; the IDs are kept in one place (`config.py`) so a re-run is a one-line change.
