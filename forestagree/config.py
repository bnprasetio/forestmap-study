"""Datasets, forest definitions, regions and processing settings.

Everything that decides what counts as "forest in 2020" is in this file, so the study can be
re-run with a new dataset version or a different definition by changing one line. Every output
records the IDs and thresholds it was made with (see ``run_metadata``).
"""

BASELINE_YEAR = 2020  # the EUDR cut-off is 31 December 2020

# --- Forest maps compared ----------------------------------------------------------------
# Each entry describes one 2020 forest map. "key" is used in file names and tables.

# EC JRC global map of forest cover 2020, V4. Image, band "Map", 1 = forest, 10 m.
GFC2020_ID = "JRC/GFC2020/V4"

# EC JRC Tropical Moist Forest annual change, v1_2025. ImageCollection split by continent
# (mosaic it). Bands "Dec1990" ... "Dec2025". Classes: 1 undisturbed TMF, 2 degraded TMF,
# 3 deforested, 4 regrowth, 5 water, 6 other land cover.
TMF_ID = "projects/JRC/TMF/v1_2025/AnnualChanges"
TMF_FOREST_CLASSES = [1, 2]  # undisturbed + degraded moist forest in December 2020

# ESA WorldCover 10 m 2020 v100. ImageCollection with one global image, band "Map".
# 10 = tree cover, 95 = mangroves (mangroves are forest under the FAO definition).
WORLDCOVER_ID = "ESA/WorldCover/v100"
WORLDCOVER_FOREST_CLASSES = [10, 95]

# Hansen / UMD / GLAD Global Forest Change 2000-2025, v1.13. Image, ~30 m.
# treecover2000 = canopy closure (%) in 2000; lossyear = 1-25 for 2001-2025;
# datamask: 0 no data, 1 mapped land, 2 permanent water.
# 2020 forest = treecover2000 >= threshold AND no loss in 2001-2020. Gain is ignored, because
# the gain layer only covers 2000-2012 and has no canopy threshold.
HANSEN_ID = "UMD/hansen/global_forest_change_2025_v1_13"
HANSEN_DEFAULT_THRESHOLDS = [30]  # % canopy cover; add 10 for the FAO/EUDR canopy threshold

# Optional: Indonesian Ministry of Forestry national land cover (penutupan lahan) 2020.
# There is no copy in the public Earth Engine catalog. To include it, download the 2020 layer
# from the Ministry's public portal, upload it as your own Earth Engine asset and pass
# --klhk-asset (plus --klhk-field, the class column, if it is a table). See README, "Adding the national map".
# Class codes follow the Ministry's standard legend. Check them against your download.
KLHK_NATURAL_FOREST_CLASSES = [
    2001,   # hutan lahan kering primer (primary dryland forest)
    2002,   # hutan lahan kering sekunder (secondary dryland forest)
    2004,   # hutan mangrove primer (primary mangrove forest)
    2005,   # hutan rawa primer (primary swamp forest)
    20041,  # hutan mangrove sekunder (secondary mangrove forest)
    20051,  # hutan rawa sekunder (secondary swamp forest)
]
KLHK_PLANTED_FOREST_CLASSES = [2006]  # hutan tanaman (planted forest)

# --- Context layer ------------------------------------------------------------------------
# Global oil palm extent and planting year, v1.2 (Descals et al. 2024). ImageCollection,
# mosaic it. "classification" (10 m): 0 other, 1 industrial, 2 smallholder closed-canopy oil
# palm, mapped in any year 2016-2021. "planting_year" (30 m). Palm planted after 2020 is put
# in the "not oil palm" stratum, because in 2020 it was still something else.
OIL_PALM_ID = "BIOPAMA/GlobalOilPalm/v1_2"
STRATA = {0: "not oil palm", 1: "industrial oil palm", 2: "smallholder oil palm"}

# --- Study regions ------------------------------------------------------------------------
# geoBoundaries ADM1 v6.0.0 (CC BY 4.0). Province names vary between sources, so each region
# lists the spellings to try; if none matches, the run stops and prints the names available.
BOUNDARIES_ID = "WM/geoLab/geoBoundaries/600/ADM1"
BOUNDARIES_COUNTRY_FIELD = "shapeGroup"
BOUNDARIES_COUNTRY = "IDN"
BOUNDARIES_NAME_FIELD = "shapeName"
REGIONS = {
    "riau": {"label": "Riau", "names": ["Riau", "Provinsi Riau"]},
    "central_kalimantan": {
        "label": "Central Kalimantan",
        "names": ["Kalimantan Tengah", "Central Kalimantan", "Provinsi Kalimantan Tengah"],
    },
    "west_kalimantan": {
        "label": "West Kalimantan",
        "names": ["Kalimantan Barat", "West Kalimantan", "Provinsi Kalimantan Barat"],
    },
    "jambi": {"label": "Jambi", "names": ["Jambi", "Provinsi Jambi"]},
}
DEFAULT_REGIONS = ["riau", "central_kalimantan"]

# --- Processing ---------------------------------------------------------------------------
# Default comparison grid: the Hansen grid (EPSG:4326, 0.00025 degrees, about 28-30 m in
# Indonesia), which TMF shares. The 10 m maps (GFC2020, WorldCover, the oil palm map) are
# aggregated to it: a 30 m cell is forest when at least half of its 10 m pixels are forest,
# and takes the majority oil palm class. With --scale 10 the GFC2020 grid is used instead
# and the 30 m maps are sampled with nearest neighbour.
DEFAULT_SCALE_M = 30
AGGREGATION_FOREST_FRACTION = 0.5
TILE_DEG = 1.0  # regions are reduced in tiles of this size, then summed
MAX_SPLIT_DEPTH = 2  # a tile that times out is split into four, at most this many times
TILE_SCALE = 8
MAX_PIXELS = 1e13
WORKERS = 4

DATASET_LOG = [
    # (date checked in the Earth Engine catalog, dataset, ID)
    ("2026-12-19", "JRC GFC2020 V4", GFC2020_ID),
    ("2026-12-19", "JRC TMF annual change v1_2025", TMF_ID),
    ("2026-12-19", "ESA WorldCover 2020 v100", WORLDCOVER_ID),
    ("2026-12-19", "Hansen GFC v1.13", HANSEN_ID),
    ("2026-12-19", "Global oil palm v1.2", OIL_PALM_ID),
    ("2026-12-19", "geoBoundaries ADM1 v6.0.0", BOUNDARIES_ID),
]
