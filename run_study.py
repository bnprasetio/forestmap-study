"""Compare 2020 forest maps over Indonesian provinces.

Examples
--------
Full run on the default provinces (Riau, Central Kalimantan):

    python run_study.py --project YOUR-EE-PROJECT

Add the 10% canopy Hansen variant and a third province:

    python run_study.py --project YOUR-EE-PROJECT --hansen-thresholds 10 30 \
        --regions riau central_kalimantan west_kalimantan

Your own area of interest (GeoJSON in WGS84):

    python run_study.py --project YOUR-EE-PROJECT --aoi my_area.geojson --aoi-name "My area"

Recompute the tables from an earlier run's area sums, without Earth Engine:

    python run_study.py --from-groups outputs/groups.csv
"""

import argparse
import datetime as dt
import json
import sys
from pathlib import Path

import pandas as pd

from forestagree import config as C
from forestagree import stats
from forestagree.report import write_outputs


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--project", help="Google Cloud project registered for Earth Engine")
    p.add_argument("--regions", nargs="+", default=C.DEFAULT_REGIONS, choices=sorted(C.REGIONS),
                   help="provinces to compare (default: %(default)s)")
    p.add_argument("--aoi", help="GeoJSON file to use instead of --regions")
    p.add_argument("--aoi-name", default="Custom area", help="label for --aoi")
    p.add_argument("--scale", type=int, default=C.DEFAULT_SCALE_M, choices=[10, 30],
                   help="comparison grid: 30 = Hansen/TMF grid (default), 10 = GFC2020 grid")
    p.add_argument("--hansen-thresholds", type=int, nargs="+", default=C.HANSEN_DEFAULT_THRESHOLDS,
                   help="Hansen canopy cover thresholds in %% (default: %(default)s)")
    p.add_argument("--klhk-asset", help="your Earth Engine asset with the national land cover 2020")
    p.add_argument("--klhk-field", help="class column (table asset) or band name (image asset)")
    p.add_argument("--klhk-natural-only", action="store_true",
                   help="count only natural forest classes as forest, not planted forest (2006)")
    p.add_argument("--tile-deg", type=float, default=C.TILE_DEG, help="tile size in degrees")
    p.add_argument("--workers", type=int, default=C.WORKERS, help="tiles reduced in parallel")
    p.add_argument("--out", default="outputs", help="output folder (default: %(default)s)")
    p.add_argument("--no-preview", action="store_true", help="skip the PNG agreement maps")
    p.add_argument("--export-drive", metavar="FOLDER",
                   help="also export full-resolution GeoTIFFs (agreement count + code) to this Drive folder")
    p.add_argument("--from-groups", help="recompute tables from an earlier groups.csv (no Earth Engine)")
    return p.parse_args(argv)


def recompute(groups_csv: str, out_dir: str) -> Path:
    groups_path = Path(groups_csv)
    meta = json.loads((groups_path.parent / "metadata.json").read_text(encoding="utf-8"))
    keys = [m["key"] for m in meta["maps"]]
    labels = {m["key"]: m["label"] for m in meta["maps"]}
    groups = pd.read_csv(groups_path, encoding="utf-8")
    tables = stats.all_tables(groups, keys)
    return write_outputs(out_dir, groups, tables, labels, meta)


def run(args) -> Path:
    import ee

    from forestagree import layers, maps as mapviz
    from forestagree.compute import make_tiles, reduce_tile_ee, reduce_tiles

    if not args.project:
        sys.exit("--project is required for an Earth Engine run (or use --from-groups).")
    ee.Initialize(project=args.project)

    forest_maps = layers.build_maps(
        args.hansen_thresholds, args.klhk_asset, args.klhk_field, not args.klhk_natural_only)
    keys = [m.key for m in forest_maps]
    labels = {m.key: m.label for m in forest_maps}
    proj = layers.target_projection(args.scale)
    info = proj.getInfo()
    proj_info = {"crs": info.get("crs") or info.get("wkt"), "transform": info["transform"]}

    if args.aoi:
        aoi = json.loads(Path(args.aoi).read_text(encoding="utf-8"))
        regions = [("custom", args.aoi_name, layers.region_from_geojson(aoi), args.aoi)]
    else:
        regions = [(k, C.REGIONS[k]["label"], layers.region_from_boundaries(k), C.BOUNDARIES_ID)
                   for k in args.regions]

    out = Path(args.out)
    rows, region_meta = [], []
    for key, label, fc, source in regions:
        bounds = layers.region_bounds(fc)
        tiles = make_tiles(bounds, args.tile_deg)
        print(f"{label}: {len(tiles)} tiles over {tuple(round(b, 3) for b in bounds)}")
        image = layers.area_image(forest_maps, fc, proj, args.scale)
        sums = reduce_tiles(tiles, lambda t: reduce_tile_ee(image, t, proj_info), workers=args.workers)
        rows += [{"region": label, "code": code, "area_ha": ha} for code, ha in sorted(sums.items())]
        region_meta.append({"key": key, "label": label, "boundary_source": source,
                            "bounds": bounds, "tiles": len(tiles)})

        if not args.no_preview:
            png = out / f"agreement_{key}.png"
            agreement = layers.agreement_image(forest_maps, on_grid=False)
            mapviz.agreement_preview(agreement, fc, len(forest_maps), png)
            print(f"  preview map: {png}")
        if args.export_drive:
            both = layers.agreement_image(forest_maps, proj, args.scale).addBands(
                layers.code_image(forest_maps, proj, args.scale))
            task = mapviz.export_geotiff(both, fc, proj_info, f"forest_agreement_{key}",
                                         args.export_drive)
            print(f"  Drive export started: task {task.id}")

    groups = pd.DataFrame(rows, columns=["region", "code", "area_ha"])
    meta = {
        "run_date": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d"),
        "baseline_year": C.BASELINE_YEAR,
        "grid": ("Hansen/TMF grid, 0.00025 degrees (about 30 m); 10 m maps aggregated "
                 f"(forest if >= {C.AGGREGATION_FOREST_FRACTION:.0%} of 10 m pixels)"
                 if args.scale == 30 else
                 "GFC2020 grid (10 m); 30 m maps sampled with nearest neighbour"),
        "scale_m": args.scale,
        "projection": proj_info,
        "land_mask": "Hansen datamask == 1",
        "code_layout": "bit i = maps[i] says forest; stratum = code // 2**len(maps)",
        "strata": C.STRATA,
        "maps": [{"key": m.key, "label": m.label, "native": m.native, "definition": m.definition}
                 for m in forest_maps],
        "regions": region_meta,
        "dataset_log": C.DATASET_LOG,
        "earthengine_api": ee.__version__,
    }
    tables = stats.all_tables(groups, keys)
    write_outputs(out, groups, tables, labels, meta)
    print(f"Done. Tables and summary in {out}/ (start with summary.md)")
    return out


def main(argv=None):
    args = parse_args(argv)
    if args.from_groups:
        out = recompute(args.from_groups, args.out)
        print(f"Recomputed tables in {out}/")
        return
    run(args)


if __name__ == "__main__":
    main()
