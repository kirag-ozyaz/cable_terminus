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


# Точки/линии приводим к MultiPolygon (как Sity.MapObjectOSM), чтобы QGIS видел конкретный тип.
POINT_HALF_SIZE_DEG = 1e-5
LINE_HALF_WIDTH_DEG = 1e-5


def multipolygon_wkt_from_point(lon: float, lat: float) -> str:
    h = POINT_HALF_SIZE_DEG
    ring = (
        f"{lon - h} {lat - h}, {lon + h} {lat - h}, "
        f"{lon + h} {lat + h}, {lon - h} {lat + h}, {lon - h} {lat - h}"
    )
    return f"MULTIPOLYGON((({ring})))"


def multipolygon_wkt_from_ring(coords: list[tuple[float, float]]) -> str | None:
    if len(coords) < 4:
        return None
    if coords[0] != coords[-1]:
        coords = coords + [coords[0]]
    coord_text = ", ".join(f"{lon} {lat}" for lon, lat in coords)
    return f"MULTIPOLYGON((({coord_text})))"


def multipolygon_wkt_from_linestring(coords: list[tuple[float, float]]) -> str | None:
    if len(coords) < 2:
        return None
    # Узкий «коридор» вокруг линии — достаточно для отображения и поиска по близости.
    w = LINE_HALF_WIDTH_DEG
    left: list[tuple[float, float]] = []
    right: list[tuple[float, float]] = []
    for lon, lat in coords:
        left.append((lon - w, lat - w))
        right.append((lon + w, lat + w))
    ring = left + list(reversed(right))
    ring.append(ring[0])
    return multipolygon_wkt_from_ring(ring)


def geometry_wkt(points: list[dict[str, Any]]) -> str | None:
    if len(points) < 2:
        return None
    coords = [(float(point["lon"]), float(point["lat"])) for point in points]
    if len(coords) >= 4 and coords[0] == coords[-1]:
        return multipolygon_wkt_from_ring(coords)
    return multipolygon_wkt_from_linestring(coords)


def element_wkt(element: dict[str, Any]) -> str | None:
    if element["type"] == "node":
        return multipolygon_wkt_from_point(float(element["lon"]), float(element["lat"]))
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


def create_target_table(conn: psycopg.Connection, schema: str, table: str) -> None:
    with conn.cursor() as cur:
        cur.execute(sql.SQL("CREATE SCHEMA IF NOT EXISTS {schema}").format(schema=sql.Identifier(schema)))
        cur.execute(
            sql.SQL("DROP TABLE IF EXISTS {schema}.{table}").format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
            )
        )
        cur.execute(
            sql.SQL(
                """
                CREATE TABLE {schema}.{table} (
                    id serial PRIMARY KEY,
                    geom geometry(MultiPolygon, 4326),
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
            ).format(schema=sql.Identifier(schema), table=sql.Identifier(table))
        )


def insert_rows(conn: psycopg.Connection, schema: str, table: str, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    query = sql.SQL(
        """
        INSERT INTO {schema}.{table}
            (geom, osm_type, osm_id, name, name_ru, power, substation, operator, voltage, tags)
        VALUES
            (ST_GeomFromEWKT(%s), %s, %s, %s, %s, %s, %s, %s, %s, %s::jsonb)
        """
    ).format(schema=sql.Identifier(schema), table=sql.Identifier(table))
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


def add_indexes(conn: psycopg.Connection, schema: str, table: str) -> None:
    with conn.cursor() as cur:
        cur.execute(
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} USING gist (geom)").format(
                idx=sql.Identifier(f"{table}_geom_gix"),
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
            )
        )
        cur.execute(
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} (osm_id)").format(
                idx=sql.Identifier(f"{table}_osm_id_idx"),
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
            )
        )
        cur.execute(
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} (power)").format(
                idx=sql.Identifier(f"{table}_power_idx"),
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
            )
        )
        cur.execute(
            sql.SQL("ANALYZE {schema}.{table}").format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
            )
        )


def write_report(
    schema: str,
    table: str,
    area_name: str,
    downloaded: int,
    inserted: int,
    elapsed_s: float,
    report_path: Path | None = None,
) -> Path:
    DOCS_DIR.mkdir(exist_ok=True)
    output = report_path or REPORT_OUTPUT
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# Обновление OSM-энергообъектов",
        "",
        f"Дата формирования: {generated_at}",
        "",
        f"- Источник: `{OVERPASS_URL}`.",
        f"- Область: `{area_name}`.",
        f"- Целевая таблица: `{schema}.{table}`.",
        f"- Геометрия: `MultiPolygon`, SRID 4326.",
        f"- Получено элементов Overpass: {downloaded}.",
        f"- Загружено строк в PostGIS: {inserted}.",
        f"- Время выполнения: {elapsed_s:.1f} сек.",
        "",
        "Рабочие таблицы электросетей и адресов не изменялись.",
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def run(
    *,
    schema: str | None = None,
    table: str | None = None,
    area_name: str | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Пересоздать и заполнить таблицу энергообъектов OSM (MultiPolygon, 4326)."""
    schema = schema or TARGET_SCHEMA
    table = table or TARGET_TABLE
    area_name = area_name or OSM_AREA_NAME

    started = time.monotonic()
    print(f"Downloading OSM power objects -> {schema}.{table}: area `{area_name}`")
    data = download_overpass(overpass_query(area_name))
    elements = data.get("elements", [])
    rows = [row for element in elements if (row := element_row(element))]

    with psycopg.connect(**CONNECTION) as conn:
        conn.execute("SET statement_timeout = '10min'")
        create_target_table(conn, schema, table)
        insert_rows(conn, schema, table, rows)
        add_indexes(conn, schema, table)
        conn.commit()

    elapsed_s = time.monotonic() - started
    output = write_report(schema, table, area_name, len(elements), len(rows), elapsed_s, report_path)
    print(f"Created {schema}.{table}")
    print(f"Downloaded elements: {len(elements)}")
    print(f"Inserted rows: {len(rows)}")
    print(f"Created {output}")
    return {
        "schema": schema,
        "table": table,
        "area_name": area_name,
        "downloaded": len(elements),
        "inserted": len(rows),
        "elapsed_s": elapsed_s,
        "report": str(output),
    }


def main() -> None:
    run()


if __name__ == "__main__":
    main()
