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

## Results

No run has been published yet. The first run's outputs and figures will be added under `examples/` with the date of the run.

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
