"""Build the reduced data package for free hosting: Peru, Chile and the Chilecito test case.

    .venv/Scripts/python.exe scripts/build_lite.py      # writes data/lite/nina-lite-data.tar.gz

Rows are copied unchanged (no recalibration). Accounts, sessions, analyses and downloads are never copied. A margin
around the covered area is kept so that a selection touching a border gives the same result as the full product.
Stop the server first: it opens the database for writing.
"""

import hashlib
import json
import shutil
import sys
import tarfile
from pathlib import Path

import duckdb
import shapely
from shapely.geometry import mapping

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from nina import coverage, store  # noqa: E402
from nina.config import DATA, ROOT, SOURCE  # noqa: E402

MARGIN = 0.5  # degrees
OUT = ROOT / "data/lite"
STAGE = OUT / "stage"
PARQUET = "(FORMAT parquet, COMPRESSION zstd, ROW_GROUP_SIZE 100000)"
README = """NINA - reduced data package (Peru, Chile and the Chilecito test case)

{legal}

FIRMS does not recommend these data for tactical or local-scale decisions.
Harmonized product: method {method}, experimental, derived from product {parent}. Rows are unchanged; only the area
is reduced. Data up to {as_of}. Sources, versions and licenses of the other layers: source/context/**/*.json and
source/review/*/manifest.json (auxiliaries).
"""


def sql(path: Path) -> str:
    return "'" + path.as_posix().replace("'", "''") + "'"


def sha256(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main() -> None:
    allowed, _ = coverage.areas()
    area = shapely.simplify(allowed.buffer(MARGIN), 0.05)
    shapely.prepare(area)
    west, south, east, north = area.bounds
    box = (
        f"longitude BETWEEN {west} AND {east} AND latitude BETWEEN {south} AND {north} "
        "AND inside(longitude,latitude)"
    )

    def inside(lon, lat):
        return bool(shapely.contains_xy(area, lon, lat))

    shutil.rmtree(STAGE, ignore_errors=True)
    (STAGE / "source").mkdir(parents=True)
    shutil.copytree(DATA / "boundaries", STAGE / "boundaries")

    # Harmonized product: same rows and coefficients, new identifier and hashes, and its parent recorded.
    manifest = json.loads((SOURCE / "review/current.json").read_text(encoding="utf-8"))
    parent = manifest["id"]
    product = SOURCE / "review" / parent
    building = STAGE / "source/review/building"
    building.mkdir(parents=True)
    with duckdb.connect() as c:
        c.execute("SET memory_limit='4GB'")
        c.execute("SET temp_directory=" + sql(OUT / "tmp"))
        c.create_function("inside", inside, ["DOUBLE", "DOUBLE"], "BOOLEAN")
        c.execute(
            f"""CREATE TEMP TABLE cells AS SELECT * FROM {sql(product / "grid_cells.parquet")}
            WHERE country IN {coverage.COUNTRIES} OR ({box})"""
        )
        queries = {
            "grid_cells": "SELECT * FROM cells ORDER BY country,cell",
            "harmonized_cell_day": f"""SELECT * FROM {sql(product / "harmonized_cell_day.parquet")}
                WHERE cell IN (SELECT cell FROM cells) ORDER BY country,day,cell""",
            "support": f"""SELECT * FROM {sql(product / "support.parquet")}
                WHERE country IN (SELECT country FROM cells) ORDER BY country,day,sampling""",
            "dataset_versions": f"SELECT * FROM {sql(product / 'dataset_versions.parquet')}",
        }
        for name, query in queries.items():
            target = building / f"{name}.parquet"
            c.execute(f"COPY ({query}) TO {sql(target)} {PARQUET}")
            manifest["hashes"][target.name] = sha256(target)

        # Context layers of the report; the incident registries of other countries are left out. The forest layer
        # stays whole: its statistics also need the cells that never burned, which are not in the fire grid.
        original, context = SOURCE / "context", STAGE / "source/context"
        filtered = ["fire_events", "event_cell_days"]
        shutil.copytree(
            original,
            context,
            ignore=shutil.ignore_patterns("registries", *(f"{name}.parquet" for name in filtered)),
        )
        (context / "events").mkdir(exist_ok=True)
        c.execute(
            f"""CREATE TEMP TABLE members AS SELECT * FROM {sql(original / "events/event_cell_days.parquet")}
            WHERE cell IN (SELECT cell FROM cells)"""
        )
        layers = {
            "events/event_cell_days": "SELECT * FROM members ORDER BY cell,day",
            "events/fire_events": f"""SELECT * FROM {sql(original / "events/fire_events.parquet")}
                WHERE event_id IN (SELECT event_id FROM members) ORDER BY event_id""",
        }
        for name, query in layers.items():
            c.execute(f"COPY ({query}) TO {sql(context / f'{name}.parquet')} {PARQUET}")

    manifest["spatial_subset"] = {
        "parent_product": parent,
        "countries": list(coverage.COUNTRIES),
        "test_area": "Chilecito",
        "margin_degrees": MARGIN,
    }
    seed = json.dumps([parent, manifest["hashes"], manifest["spatial_subset"]], sort_keys=True)
    manifest["id"] = hashlib.sha256(seed.encode()).hexdigest()[:24]
    folder = building.rename(building.parent / manifest["id"])
    for target in (folder.parent / "current.json", folder / "manifest.json"):
        target.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    # Observation archive: a new database with the standard schema; only observations and batches are copied.
    # The batches no longer cover the planet, so their declared coverage becomes the kept area.
    store.DATA = STAGE
    store.initialize()
    with duckdb.connect(str(STAGE / "nina.duckdb")) as c:
        c.create_function("inside", inside, ["DOUBLE", "DOUBLE"], "BOOLEAN")
        c.execute(f"ATTACH {sql(DATA / 'nina.duckdb')} AS full_db (READ_ONLY)")
        c.execute(
            f"""INSERT INTO observations BY NAME SELECT * FROM full_db.main.observations
            WHERE {box} ORDER BY source,acquired"""
        )
        c.execute(
            """INSERT INTO batches BY NAME SELECT b.* REPLACE('custom' AS spatial_scope,
            ?::VARCHAR AS spatial_geometry, NULL::VARCHAR AS created_by,
            (SELECT count(*) FROM observations o WHERE o.batch_id=b.id) AS rows_loaded)
            FROM full_db.main.batches b""",
            [json.dumps(mapping(area))],
        )
        c.execute("DETACH full_db")
        for table in ("users", "sessions", "analyses", "downloads", "audit_log", "jobs"):
            if c.execute(f"SELECT count(*) FROM {table}").fetchone()[0]:
                raise SystemExit(f"{table} must be empty in a public package")
        print("observations:", c.execute("SELECT count(*) FROM observations").fetchone()[0])

    (STAGE / "README.txt").write_text(
        README.format(
            legal=manifest["legal"],
            method=manifest["method_version"],
            parent=parent,
            as_of=manifest["as_of_date"],
        ),
        encoding="utf-8",
    )
    package = OUT / "nina-lite-data.tar.gz"
    with tarfile.open(package, "w:gz", compresslevel=6) as tar:
        tar.add(STAGE, arcname=".")
    print(f"product {manifest['id']}")
    print(f"{package} ({package.stat().st_size / 2**20:.1f} MB)")
    print(f"sha256 {sha256(package)}")


if __name__ == "__main__":
    main()
