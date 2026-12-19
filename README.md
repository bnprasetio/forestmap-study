# How far do 2020 forest maps agree? Indonesia

A reproducible comparison of the global forest maps most often used as a **31 December 2020 forest baseline** for deforestation-free sourcing (EUDR, DCF commitments), over Indonesian provinces. It measures where the maps agree, where they disagree, by how many hectares, and in which kinds of land, and turns that into practical guidance on which map to trust where.

Why it matters: a plot is only "deforestation-free" relative to a baseline. If two credible maps disagree on whether a pixel was forest in 2020, the same plot can pass with one and fail with the other. Knowing where that happens is the first step in choosing a baseline and deciding where a manual check is needed.

Everything here uses public data on Google Earth Engine. The statistics are computed locally from a single grouped area sum per region, so the maths is tested without Earth Engine.

## Maps compared

| Key | Dataset | Earth Engine ID | Native resolution | Counted as forest in 2020 |
|---|---|---|---|---|
| `gfc2020` | EC JRC Global map of forest cover 2020, V4 | `JRC/GFC2020/V4` | 10 m | `Map == 1` |
| `tmf` | EC JRC Tropical Moist Forest annual change, v1_2025 | `projects/JRC/TMF/v1_2025/AnnualChanges` | 30 m | `Dec2020` is undisturbed (1) or degraded (2) moist forest |
| `worldcover` | ESA WorldCover 2020, v100 | `ESA/WorldCover/v100` | 10 m | tree cover (10) or mangroves (95) |
| `hansen30` | Hansen / UMD / GLAD Global Forest Change, v1.13 | `UMD/hansen/global_forest_change_2025_v1_13` | 30 m | `treecover2000 ≥ 30%` and no loss in 2001–2020 |
| `klhk` (optional) | Ministry of Forestry national land cover 2020 | your own asset | vector | natural forest classes, plus planted forest unless `--klhk-natural-only` |

Context layer: **Global oil palm extent and planting year v1.2** (`BIOPAMA/GlobalOilPalm/v1_2`). Every result is also split into *not oil palm*, *industrial oil palm* and *smallholder oil palm* (palm planted in 2020 or earlier), because tree crops are where forest maps disagree most by design.

Study regions: **Riau** and **Central Kalimantan** by default (geoBoundaries ADM1). West Kalimantan and Jambi are configured too, and any GeoJSON area can be passed with `--aoi`.

The Hansen threshold is a parameter: `--hansen-thresholds 10 30` adds a 10% canopy version, which matches the canopy part of the FAO forest definition that the EUDR uses.

## Method in short

```
5 forest maps ──► 0/1 masks for 2020 ──► common 30 m grid ──► one code per pixel ──► area per code (Earth Engine)
                                                                                      │
          agreement maps, confusion matrices, kappa, hectares by stratum ◄── local statistics (pandas)
```

1. **Harmonise the definitions.** Each map is reduced to one yes/no question: forest on 31 December 2020? The exact rule per map is in the table above and in [`forestagree/config.py`](forestagree/config.py).
2. **Put every map on one grid.** The default grid is the Hansen grid (EPSG:4326, 0.00025°, about 28 m in Indonesia), which TMF shares. The 10 m maps are aggregated: a 30 m cell counts as forest when at least half of its 10 m pixels are forest; the oil palm map takes the majority class. `--scale 10` compares on the GFC2020 grid instead.
3. **Same denominator for every map.** Only mapped land is compared (Hansen `datamask == 1`), so permanent water and no-data pixels never count as disagreement.
4. **One area sum.** Each pixel gets an integer code: bit *i* is set when map *i* says forest, and the oil palm stratum is added on top. A grouped `ee.Reducer.sum()` of `ee.Image.pixelArea()` per code (geodesic areas) gives the hectares of every combination of maps and strata. Provinces are processed in 1° tiles that are added up; a tile that times out is split into four.
5. **Statistics, locally.** From those sums: forest area per map, pairwise confusion matrices, overall agreement, Cohen's kappa and forest IoU, land area by number of maps that call it forest, area where one map disagrees with all the others, and the most common disagreement patterns, each by region and by stratum.

The full methods note, with the definitions behind each dataset and how to read the results, is in [**METHODS.md**](METHODS.md).

## Run it

```bash
pip install -r requirements.txt
earthengine authenticate                      # first time only
python run_study.py --project YOUR-EE-PROJECT
python scripts/make_figures.py outputs docs/figures
```

Useful options:

```bash
# 10% and 30% canopy versions of Hansen, three provinces
python run_study.py --project YOUR-EE-PROJECT --hansen-thresholds 10 30 \
    --regions riau central_kalimantan west_kalimantan

# your own area, and full-resolution GeoTIFFs of the agreement map in Google Drive
python run_study.py --project YOUR-EE-PROJECT --aoi my_area.geojson --aoi-name "My area" \
    --export-drive forest_agreement

# recompute every table from an earlier run's area sums, no Earth Engine needed
python run_study.py --from-groups outputs/groups.csv --out outputs_again
```

Outputs (in `outputs/`):

| File | Contents |
|---|---|
| `summary.md` | all key tables, per region, in one readable file |
| `map_totals.csv` | forest area and share of land per map |
| `pairwise.csv` | confusion matrix in hectares, overall agreement, kappa and forest IoU for every pair |
| `agreement_counts.csv`, `agreement_counts_by_stratum.csv` | land area by how many maps call it forest |
| `sole_dissent.csv` | area where one map disagrees with all the others, in both directions |
| `patterns.csv` | most common combinations of maps calling land forest |
| `stratum_totals.csv` | forest area each map reports inside oil palm |
| `groups.csv` | the raw area sums per code: everything else is derived from this |
| `metadata.json` | dataset IDs, grid, definitions, regions and run date |
| `agreement_<region>.png` | preview map of the agreement count |

The notebook [`notebooks/forest_map_agreement.ipynb`](notebooks/forest_map_agreement.ipynb) runs the same steps on a small box and shows each map and the agreement layer on an interactive map.

## Adding the national map

The Ministry of Forestry's land cover map is the official national reference, but there is no copy in the public Earth Engine catalog. To include it:

1. Download the 2020 land cover layer for your province from the Ministry's public geoportal.
2. Upload it to Earth Engine as an asset (Assets → New → Shapefile, or a GeoTIFF).
3. Check the class codes against `KLHK_NATURAL_FOREST_CLASSES` and `KLHK_PLANTED_FOREST_CLASSES` in `config.py`.
4. Run with `--klhk-asset users/you/your_asset --klhk-field CLASS_COLUMN`.

## Results: run of 19 December 2026

Four maps (GFC2020, TMF, WorldCover, Hansen at 30% canopy) on the default 30 m grid, over Riau (8.78 Mha of land) and Central Kalimantan (15.25 Mha). All outputs are in [`examples/2026-12-19/`](examples/2026-12-19/), starting with [`summary.md`](examples/2026-12-19/summary.md). Figures are made with `python scripts/make_figures.py examples/2026-12-19 docs/figures/2026-12-19`.

![Number of maps calling each 30 m cell forest in 2020, Riau and Central Kalimantan](docs/figures/2026-12-19/agreement_maps.png)

*Preview maps are drawn at display resolution; all numbers below come from the full 30 m comparison.*

| | Riau | Central Kalimantan |
|---|---:|---:|
| Forest in 2020, JRC GFC2020 | 2.94 Mha (33.4%) | 10.87 Mha (71.3%) |
| Forest in 2020, JRC TMF | 2.58 Mha (29.4%) | 10.50 Mha (68.9%) |
| Forest in 2020, Hansen ≥30% | 3.84 Mha (43.8%) | 10.73 Mha (70.4%) |
| Forest in 2020, ESA WorldCover | 7.79 Mha (88.7%) | 13.31 Mha (87.3%) |
| Forest in all four maps | 19.1% of land | 57.8% of land |
| Forest in one to three maps (contested) | 74.9% | 37.4% |
| Contested, leaving WorldCover out | 40.8% | 23.4% |
| Best-agreeing pair: GFC2020 / TMF, kappa | 0.56 | 0.77 |
| Land where GFC2020 and TMF disagree | 1.66 Mha (18.9%) | 1.49 Mha (9.8%) |

![Share of land called forest by each map](docs/figures/2026-12-19/forest_share.png)

**What the run shows**

1. **The baseline choice matters far more in Riau than in Central Kalimantan.** In Central Kalimantan three of the maps agree on total forest within 0.4 Mha (69–71% of land). In Riau they range from 2.58 to 3.84 Mha, and only 19.1% of the land is forest in all four maps.
2. **ESA WorldCover is the outlier, because it maps tree cover, not forest.** It is the only map calling 2.95 Mha of Riau forest (a third of the province) and 1.99 Mha of Central Kalimantan. Of that, 1.81 Mha and 1.37 Mha lie in mapped oil palm.
3. **The maps treat oil palm very differently.** Across 4.42 Mha of oil palm planted by 2020 in the two provinces, WorldCover counts 97.0% as tree cover and Hansen ≥30% counts 24.7% as forest, while TMF counts 1.4% and GFC2020 only 118 ha. Without a land-use mask, tree cover maps would flag many palm plots against a forest baseline they were never part of.
4. **GFC2020 and TMF agree best, and still disagree on large areas.** Kappa is 0.56 in Riau and 0.77 in Central Kalimantan, yet they disagree on 1.66 Mha and 1.49 Mha, and 97–99% of that lies outside mapped oil palm. This is land where a plot can pass with one baseline and fail with the other.
5. **Hansen at 30% misses forest the other three agree on in Central Kalimantan.** 0.86 Mha is forest in GFC2020, TMF and WorldCover but not in Hansen, almost all of it outside oil palm. Possible reasons, not tested here: canopy below 30% in 2000, or trees that grew in after 2000, since the gain layer is not used. A run with `--hansen-thresholds 10 30` would test the first.

![Land by number of maps calling it forest, by oil palm stratum](docs/figures/2026-12-19/agreement_by_stratum.png)

![Area where one map disagrees with all the others](docs/figures/2026-12-19/sole_dissent.png)

![Cohen's kappa for every pair of maps](docs/figures/2026-12-19/pairwise_kappa.png)

**What this means for choosing a baseline**

- A land cover tree class (WorldCover) is not a substitute for a forest map in plantation landscapes; it is useful as a "trees present" layer.
- Tree cover from Hansen needs a land-use mask, such as an oil palm map, before it is used as a 2020 forest baseline.
- GFC2020 and TMF are the closest pair and both leave out almost all oil palm. Using both and flagging the land where they disagree, rather than picking one, puts manual review where the choice changes the answer.

These are agreement results, not accuracy results: where maps agree they can still be wrong together. The figures for oil palm also inherit the errors of the oil palm map.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

The statistics are checked against direct pixel sums on synthetic data, including Cohen's kappa; the tiling is checked for gaps, overlaps and alignment with both grids; and the command-line run is tested end to end with Earth Engine replaced by a stand-in. GitHub Actions runs the tests on every push.

## Limitations

- Agreement is not accuracy. Where all maps agree they can still all be wrong; where they disagree, this study shows where to look, not which map is right. An accuracy assessment needs independent reference points (for example a stratified sample interpreted on very high-resolution imagery), which is the natural next step.
- Definitions differ on purpose. Tree cover (Hansen, WorldCover) is not the same as forest (GFC2020, TMF, the national map). Part of the disagreement measured here is definitional, not error.
- Aggregating 10 m maps to 30 m with a 50% rule changes small patches and edges. `--scale 10` gives the comparison without aggregation.
- The oil palm stratum comes from one map, which has its own errors, and it covers closed-canopy palm only.

## Related project

[eudr-check](https://github.com/bnprasetio/eudr-check): plot-level EUDR deforestation screening for Indonesia on Earth Engine, using GFC2020, Hansen and TMF and flagging plots where the datasets disagree. This study looks at the same disagreement at landscape scale.

## Data sources and citations

- Bourgoin, C. et al. (2026). *Global map of forest cover 2020 – version 4*. European Commission, Joint Research Centre. doi:10.2905/JRC.3KATEH8
- Vancutsem, C. et al. (2021). Long-term (1990–2019) monitoring of forest cover changes in the humid tropics. *Science Advances* 7(10), eabe1603. doi:10.1126/sciadv.abe1603
- Zanaga, D. et al. (2021). *ESA WorldCover 10 m 2020 v100*. doi:10.5281/zenodo.5571936 (CC BY 4.0)
- Hansen, M. C. et al. (2013). High-Resolution Global Maps of 21st-Century Forest Cover Change. *Science* 342, 850–853. doi:10.1126/science.1244693
- Descals, A. et al. (2024). Global mapping of oil palm planting year from 1990 to 2021. *Earth System Science Data* 16, 5111–5129. doi:10.5194/essd-16-5111-2024
- Runfola, D. et al. (2020). geoBoundaries: A global database of political administrative boundaries. *PLoS ONE* 15(4), e0231866. doi:10.1371/journal.pone.0231866 (CC BY 4.0)

## Author

Bayu Nanda Prasetio ([@bnprasetio](https://github.com/bnprasetio)). Code under the MIT License; each dataset keeps its own licence and terms.
