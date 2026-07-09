from __future__ import annotations

import datetime as dt
import json
import os
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

import psycopg
from psycopg import sql


CONNECTION = {
    "host": os.environ.get("PGHOST", "192.168.1.33"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "U10"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "psql"),
    "connect_timeout": 10,
}

TARGET_SCHEMA = os.environ.get("OSM_POWER_SCHEMA", "OSMFresh")
TARGET_TABLE = os.environ.get("OSM_POWER_TABLE", "PowerObjectsOSM")
OVERPASS_URL = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
OVERPASS_TIMEOUT_S = int(os.environ.get("OVERPASS_TIMEOUT_S", "300"))
OSM_AREA_NAME = os.environ.get("OSM_AREA_NAME", "Ульяновская область")

DOCS_DIR = Path("docs")
REPORT_OUTPUT = DOCS_DIR / "osm_power_objects_update.md"


def overpass_query(area_name: str) -> str:
    escaped_area_name = area_name.replace('"', '\\"')
    return f"""
    [out:json][timeout:{OVERPASS_TIMEOUT_S}];
    area["boundary"="administrative"]["name"="{escaped_area_name}"]->.searchArea;
    (
      nwr["power"~"^(substation|transformer|plant|generator|switchgear)$"](area.searchArea);
      nwr["substation"](area.searchArea);
      nwr["name"~"(ТП|РП|ПС|ЦП|ПП)"](area.searchArea);
      nwr["name:ru"~"(ТП|РП|ПС|ЦП|ПП)"](area.searchArea);
    );
    out tags geom;
    """


def download_overpass(query: str) -> dict[str, Any]:
    payload = urllib.parse.urlencode({"data": query}).encode("utf-8")
    request = urllib.request.Request(
        OVERPASS_URL,
        data=payload,
        headers={
            "Content-Type": "application/x-www-form-urlencoded; charset=utf-8",
            "User-Agent": "cable-terminus-osm-power-refresh/1.0",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=OVERPASS_TIMEOUT_S + 60) as response:
        return json.loads(response.read().decode("utf-8"))


def tags_value(tags: dict[str, Any], *keys: str) -> str | None:
    for key in keys:
        value = tags.get(key)
        if value not in (None, ""):
            return str(value)
    return None


def point_wkt(lon: float, lat: float) -> str:
    return f"POINT({lon} {lat})"


def geometry_wkt(points: list[dict[str, Any]]) -> str | None:
    if len(points) < 2:
        return None
    coords = [(float(point["lon"]), float(point["lat"])) for point in points]
    if len(coords) >= 4 and coords[0] == coords[-1]:
        coord_text = ", ".join(f"{lon} {lat}" for lon, lat in coords)
        return f"POLYGON(({coord_text}))"
    coord_text = ", ".join(f"{lon} {lat}" for lon, lat in coords)
    return f"LINESTRING({coord_text})"


def element_wkt(element: dict[str, Any]) -> str | None:
    if element["type"] == "node":
        return point_wkt(float(element["lon"]), float(element["lat"]))
    geometry = element.get("geometry") or []
    return geometry_wkt(geometry)


def element_row(element: dict[str, Any]) -> dict[str, Any] | None:
    tags = element.get("tags") or {}
    wkt = element_wkt(element)
    if not wkt:
        return None
    return {
        "geom_wkt": wkt,
        "osm_type": element["type"],
        "osm_id": int(element["id"]),
        "name": tags_value(tags, "name", "name:ru"),
        "name_ru": tags_value(tags, "name:ru", "name"),
        "power": tags_value(tags, "power"),
        "substation": tags_value(tags, "substation"),
        "operator": tags_value(tags, "operator"),
        "voltage": tags_value(tags, "voltage"),
        "tags": json.dumps(tags, ensure_ascii=False),
    }


def create_target_table(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {schema}").format(schema=sql.Identifier(TARGET_SCHEMA)))
        cur.execute(
            sql.SQL("DROP TABLE IF EXISTS {schema}.{table}").format(
                schema=sql.Identifier(TARGET_SCHEMA),
                table=sql.Identifier(TARGET_TABLE),
            )
        )
        cur.execute(
            sql.SQL(
                """
                CREATE TABLE {schema}.{table} (
                    id serial PRIMARY KEY,
                    geom geometry(Geometry, 4326),
                    osm_type varchar,
                    osm_id bigint,
                    name text,
                    name_ru text,
                    power text,
                    substation text,
                    operator text,
                    voltage text,
                    tags jsonb
                )
                """
            ).format(schema=sql.Identifier(TARGET_SCHEMA), table=sql.Identifier(TARGET_TABLE))
        )


def insert_rows(conn: psycopg.Connection, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    query = sql.SQL(
        """
        INSERT INTO {schema}.{table}
            (geom, osm_type, osm_id, name, name_ru, power, substation, operator, voltage, tags)
        VALUES
            (ST_GeomFromEWKT(%s), %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        """
    ).format(schema=sql.Identifier(TARGET_SCHEMA), table=sql.Identifier(TARGET_TABLE))
    values = [
        (
            f"SRID=4326;{row['geom_wkt']}",
            row["osm_type"],
            row["osm_id"],
            row["name"],
            row["name_ru"],
            row["power"],
            row["substation"],
            row["operator"],
            row["voltage"],
            row["tags"],
        )
        for row in rows
    ]
    with conn.cursor() as cur:
        cur.executemany(query, values)


def add_indexes(conn: psycopg.Connection) -> None:
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} USING gist (geom)").format(
                idx=sql.Identifier(f"{TARGET_TABLE}_geom_gix"),
                schema=sql.Identifier(TARGET_SCHEMA),
                table=sql.Identifier(TARGET_TABLE),
            )
        )
        cur.execute(
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} (osm_id)").format(
                idx=sql.Identifier(f"{TARGET_TABLE}_osm_id_idx"),
                schema=sql.Identifier(TARGET_SCHEMA),
                table=sql.Identifier(TARGET_TABLE),
            )
        )
        cur.execute(
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} (power)").format(
                idx=sql.Identifier(f"{TARGET_TABLE}_power_idx"),
                schema=sql.Identifier(TARGET_SCHEMA),
                table=sql.Identifier(TARGET_TABLE),
            )
        )
        cur.execute(sql.SQL("ANALYZE {schema}.{table}").format(schema=sql.Identifier(TARGET_SCHEMA), table=sql.Identifier(TARGET_TABLE)))


def write_report(downloaded: int, inserted: int, elapsed_s: float) -> None:
    DOCS_DIR.mkdir(exist_ok=True)
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# Обновление OSM-энергообъектов",
        "",
        f"Дата формирования: {generated_at}",
        "",
        f"- Источник: `{OVERPASS_URL}`.",
        f"- Область: `{OSM_AREA_NAME}`.",
        f"- Целевая таблица: `{TARGET_SCHEMA}.{TARGET_TABLE}`.",
        f"- Получено элементов Overpass: {downloaded}.",
        f"- Загружено строк в PostGIS: {inserted}.",
        f"- Время выполнения: {elapsed_s:.1f} сек.",
        "",
        "Рабочие таблицы электросетей и адресов не изменялись.",
    ]
    REPORT_OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    started = time.monotonic()
    print(f"Downloading OSM power objects for area: {OSM_AREA_NAME}")
    data = download_overpass(overpass_query(OSM_AREA_NAME))
    elements = data.get("elements", [])
    rows = [row for element in elements if (row := element_row(element))]

    with psycopg.connect(**CONNECTION) as conn:
        conn.execute("SET statement_timeout = '10min'")
        create_target_table(conn)
        insert_rows(conn, rows)
        add_indexes(conn)
        conn.commit()

    elapsed_s = time.monotonic() - started
    write_report(len(elements), len(rows), elapsed_s)
    print(f"Created {TARGET_SCHEMA}.{TARGET_TABLE}")
    print(f"Downloaded elements: {len(elements)}")
    print(f"Inserted rows: {len(rows)}")
    print(f"Created {REPORT_OUTPUT}")


if __name__ == "__main__":
    main()
