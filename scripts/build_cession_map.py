import json
import os
import subprocess
import sys
import tempfile
import urllib.request
from pathlib import Path

from pyproj import Transformer
from shapely import get_parts, make_valid, union_all
from shapely.geometry import MultiPolygon, Polygon, box, mapping, shape
from shapely.ops import transform

# Usage: python scripts/build_cession_map.py "path to the indian-treaty-history repo"
# Writes data/cession_map.js: the Indigenous land remaining at the end of each period,
# following indian_land_cessions.R. Land is the lower 48 less every Royce cession and
# non-federal taking dated by then, smoothed, plus present reservation and trust land.
# Land no cession or taking covers stays Indigenous. Alaska and Hawaii are drawn whole. Needs Node (npx mapshaper), shapely and pyproj.
# Where Royce's schedule gives a tract two dates, the treaty that assigned it and the treaty that ceded it, the tract
# is dated by the last, and a tract counts as taken only when the last cession covering it is dated. Inside Indian
# Territory (Oklahoma less the Panhandle) Royce's earlier dates are removal-era exchanges between nations, so only
# cessions dated from the Unassigned Lands cession of 1889 count there, until the Curtis Act of 1898 ordered the
# Indian Territory lands allotted; from then only present reservation land in Oklahoma stays Indigenous.

timeline_directory = Path(__file__).resolve().parent.parent
treaty_site = Path(sys.argv[1]) if len(sys.argv) > 1 else timeline_directory.parent / "indian-treaty-history"
period_ends = [1814, 1849, 1868, 1911]
indian_territory_opened = 1889
indian_territory_allotted = 1898


def without_nan(value):
    if isinstance(value, float) and value != value:
        return None
    if isinstance(value, dict):
        return {key: without_nan(item) for key, item in value.items()}
    if isinstance(value, list):
        return [without_nan(item) for item in value]
    return value


def read_global(path):
    text = path.read_text(encoding="utf-8")
    return json.loads(text[text.index("=") + 1:].rstrip().rstrip(";"))


geo = read_global(treaty_site / "data" / "geo.js")
schedule = read_global(treaty_site / "data" / "cessions.js")
cession_year = {number: max(int(date[:4]) for date in entry["d"] if date) for number, entry in schedule.items() if any(entry["d"])}

atlas_source = os.environ.get("US_ATLAS", "https://cdn.jsdelivr.net/npm/us-atlas@3/states-10m.json")
if atlas_source.startswith("http"):
    with urllib.request.urlopen(atlas_source) as response:
        atlas = json.load(response)
else:
    atlas = json.loads(Path(atlas_source).read_text(encoding="utf-8"))
territories = {"60", "66", "69", "72", "78"}
atlas["objects"] = {"states": atlas["objects"]["states"]}
atlas["objects"]["states"]["geometries"] = [
    geometry for geometry in atlas["objects"]["states"]["geometries"] if geometry["id"] not in territories
]

to_albers = Transformer.from_crs(4326, 5070, always_xy=True).transform
to_degrees = Transformer.from_crs(5070, 4326, always_xy=True).transform


def polygons_only(geometry):
    parts = []
    for part in get_parts(geometry):
        if isinstance(part, Polygon):
            parts.append(part)
        elif isinstance(part, MultiPolygon):
            parts.extend(part.geoms)
        elif part.geom_type == "GeometryCollection":
            parts.extend(polygons_only(part).geoms)
    return MultiPolygon(parts)


def run(command):
    subprocess.run(command, shell=True, check=True)


with tempfile.TemporaryDirectory() as scratch:
    scratch = Path(scratch)
    inputs = {"ceded": geo["ceded"], "reservations": geo["res"], "states": atlas}
    for name, topology in inputs.items():
        (scratch / f"{name}.json").write_text(json.dumps(without_nan(topology)), encoding="utf-8")
        (scratch / name).mkdir()
        run(f'npx --yes mapshaper -i "{scratch / name}.json" -o format=geojson "{scratch / name}/"')

    def features(name, layer):
        return json.loads((scratch / name / f"{layer}.json").read_text(encoding="utf-8"))["features"]

    state_features = features("states", "states")
    lower_48 = make_valid(union_all([
        make_valid(transform(to_albers, shape(feature["geometry"]))) for feature in state_features if feature["id"] not in ("02", "15")
    ]))
    alaska_hawaii = union_all([shape(feature["geometry"]) for feature in state_features if feature["id"] in ("02", "15")])

    takings = [
        (
            make_valid(transform(to_albers, shape(feature["geometry"]))),
            cession_year.get(str(feature["properties"].get("n")), int(feature["properties"]["y"])),
        )
        for layer in ("cessions", "outside")
        for feature in features("ceded", layer)
        if feature["geometry"] and feature["properties"].get("y") is not None
    ]

    reservations = make_valid(union_all([
        make_valid(transform(to_albers, shape(feature["geometry"]))) for feature in features("reservations", "reservations") if feature["geometry"]
    ])).intersection(lower_48)

    oklahoma = make_valid(union_all([
        make_valid(transform(to_albers, shape(feature["geometry"]))) for feature in state_features if feature["id"] == "40"
    ]))
    indian_territory = oklahoma.difference(transform(to_albers, box(-103.1, 36.5, -100.0, 37.1)))

    remaining = []
    for end in period_ends:
        taken = union_all([geometry for geometry, year in takings if year <= end])
        taken = taken.difference(union_all([geometry for geometry, year in takings if year > end]))
        if end < indian_territory_allotted:
            taken = taken.difference(indian_territory).union(union_all([
                geometry.intersection(indian_territory) for geometry, year in takings if indian_territory_opened <= year <= end
            ]))
        else:
            taken = taken.union(indian_territory)
        land = lower_48.difference(taken).buffer(-3000).buffer(6000).buffer(-3000).intersection(lower_48)
        land = make_valid(land.union(reservations))
        remaining.append({
            "type": "Feature",
            "properties": {"end": end},
            "geometry": mapping(polygons_only(union_all([transform(to_degrees, land), alaska_hawaii]))),
        })

    (scratch / "remaining.json").write_text(json.dumps({"type": "FeatureCollection", "features": remaining}), encoding="utf-8")
    run(f'npx --yes mapshaper -i "{scratch / "remaining.json"}" name=remaining -simplify 10% keep-shapes '
        f'-o format=topojson quantization=1e5 "{scratch / "remaining_small.json"}"')
    run(f'npx --yes mapshaper -i "{scratch / "states.json"}" -dissolve name=land -simplify 12% keep-shapes '
        f'-o format=topojson quantization=1e5 "{scratch / "land_small.json"}"')
    payload = {name: json.loads((scratch / f"{name}_small.json").read_text(encoding="utf-8")) for name in ("remaining", "land")}

(timeline_directory / "data").mkdir(exist_ok=True)
(timeline_directory / "data" / "cession_map.js").write_text(
    "window.CESSION_MAP=" + json.dumps(payload, separators=(",", ":")) + ";", encoding="utf-8"
)
