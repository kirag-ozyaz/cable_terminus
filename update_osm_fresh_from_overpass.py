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
from psycopg.rows import dict_row


CONNECTION = {
    "host": os.environ.get("PGHOST", "192.168.1.33"),
    "port": int(os.environ.get("PGPORT", "5432")),
    "dbname": os.environ.get("PGDATABASE", "U10"),
    "user": os.environ.get("PGUSER", "postgres"),
    "password": os.environ.get("PGPASSWORD", "psql"),
    "connect_timeout": 10,
}

NETWORK_SCHEMA = "NetworkElectric"
CABLE_TABLES = ["LineCable", "LineCable6", "LineCable04"]

TARGET_SCHEMA = os.environ.get("OSM_FRESH_SCHEMA", "OSMFresh")
TARGET_TABLE = os.environ.get("OSM_FRESH_TABLE", "MapObjectOSM")
OVERPASS_URL = os.environ.get("OVERPASS_URL", "https://overpass-api.de/api/interpreter")
OVERPASS_TIMEOUT_S = int(os.environ.get("OVERPASS_TIMEOUT_S", "240"))
BBOX_BUFFER_DEG = float(os.environ.get("OSM_BBOX_BUFFER_DEG", "0.01"))
QUERY_MODE = os.environ.get("OSM_QUERY_MODE", "bbox").lower()
OSM_AREA_NAME = os.environ.get("OSM_AREA_NAME", "Ульяновская область")
INCLUDE_BUILDINGS = os.environ.get("OSM_INCLUDE_BUILDINGS", "1") == "1"

DOCS_DIR = Path("docs")
REPORT_OUTPUT = DOCS_DIR / "osm_fresh_update.md"


def fetch_value(conn: psycopg.Connection, query: sql.Composable | str) -> Any:
    with conn.cursor() as cur:
        cur.execute(query)
        row = cur.fetchone()
        return row[0] if row else None


def cable_bbox(conn: psycopg.Connection) -> tuple[float, float, float, float]:
    union_sql = sql.SQL(" UNION ALL ").join(
        sql.SQL("SELECT geom FROM {schema}.{table} WHERE geom IS NOT NULL").format(
            schema=sql.Identifier(NETWORK_SCHEMA),
            table=sql.Identifier(table),
        )
        for table in CABLE_TABLES
    )
    row = fetch_value(
        conn,
        sql.SQL(
            """
            WITH all_geom AS ({union_sql})
            SELECT json_build_array(
                ST_YMin(extent),
                ST_XMin(extent),
                ST_YMax(extent),
                ST_XMax(extent)
            )
            FROM (SELECT ST_Extent(geom) AS extent FROM all_geom) AS bounds
            """
        ).format(union_sql=union_sql),
    )
    if not row:
        raise RuntimeError("Не удалось вычислить bbox по кабельным линиям.")
    south, west, north, east = [float(value) for value in row]
    return (
        south - BBOX_BUFFER_DEG,
        west - BBOX_BUFFER_DEG,
        north + BBOX_BUFFER_DEG,
        east + BBOX_BUFFER_DEG,
    )


def overpass_query_for_bbox(bbox: tuple[float, float, float, float]) -> str:
    south, west, north, east = bbox
    bbox_text = f"{south},{west},{north},{east}"
    building_query = f'nwr["building"]({bbox_text});' if INCLUDE_BUILDINGS else ""
    return f"""
    [out:json][timeout:{OVERPASS_TIMEOUT_S}];
    (
      nwr["addr:housenumber"]({bbox_text});
      nwr["addr:street"]({bbox_text});
      nwr["addr:place"]({bbox_text});
      {building_query}
    );
    out tags geom;
    """


def overpass_query_for_area(area_name: str) -> str:
    escaped_area_name = area_name.replace('"', '\\"')
    building_query = 'nwr["building"](area.searchArea);' if INCLUDE_BUILDINGS else ""
    return f"""
    [out:json][timeout:{OVERPASS_TIMEOUT_S}];
    area["boundary"="administrative"]["name"="{escaped_area_name}"]->.searchArea;
    (
      nwr["addr:housenumber"](area.searchArea);
      nwr["addr:street"](area.searchArea);
      nwr["addr:place"](area.searchArea);
      {building_query}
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
            "User-Agent": "cable-terminus-osm-refresh/1.0",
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


def house_as_int(value: str | None) -> int | None:
    if not value:
        return None
    digits = "".join(ch for ch in value if ch.isdigit())
    return int(digits) if digits else None


# ~1 м в градусах — точки OSM (addr nodes) → MultiPolygon для QGIS.
# Поиск ближайшего адреса к концу КЛ идёт до края полигона (ST_Distance), отдельная точка не нужна.
POINT_HALF_SIZE_DEG = 1e-5


def multipolygon_wkt_from_point(lon: float, lat: float) -> str:
    h = POINT_HALF_SIZE_DEG
    ring = (
        f"{lon - h} {lat - h}, {lon + h} {lat - h}, "
        f"{lon + h} {lat + h}, {lon - h} {lat + h}, {lon - h} {lat - h}"
    )
    return f"MULTIPOLYGON((({ring})))"


def multipolygon_wkt_from_ring(points: list[dict[str, Any]]) -> str | None:
    if len(points) < 4:
        return None
    coords = [(float(point["lon"]), float(point["lat"])) for point in points]
    if coords[0] != coords[-1]:
        coords.append(coords[0])
    coord_text = ", ".join(f"{lon} {lat}" for lon, lat in coords)
    return f"MULTIPOLYGON((({coord_text})))"


def element_wkt(element: dict[str, Any]) -> str | None:
    if element["type"] == "node":
        return multipolygon_wkt_from_point(float(element["lon"]), float(element["lat"]))
    geometry = element.get("geometry") or []
    return multipolygon_wkt_from_ring(geometry)


def element_row(element: dict[str, Any]) -> dict[str, Any] | None:
    tags = element.get("tags") or {}
    wkt = element_wkt(element)
    if not wkt:
        return None

    street = tags_value(tags, "addr:street")
    house_number = tags_value(tags, "addr:housenumber")
    city = tags_value(tags, "addr:city")
    place = tags_value(tags, "addr:place")
    name = tags_value(tags, "name", "name:ru")

    # Для выгрузки адресов нужны хотя бы адресные признаки или название объекта.
    if not any([street, house_number, place, name]):
        return None

    return {
        "geom_wkt": wkt,
        "fid": None,
        "BUILDING": tags_value(tags, "building"),
        "ADDR_CITY": city,
        "A_STRT": street,
        "A_SBRB": tags_value(tags, "addr:suburb"),
        "A_HSNMBR": house_number,
        "ADDR_PLACE": place,
        "B_LEVELS": tags_value(tags, "building:levels"),
        "NAME": name,
        "NAME_EN": tags_value(tags, "name:en"),
        "NAME_RU": tags_value(tags, "name:ru", "name"),
        "OSM_TYPE": element["type"],
        "OSM_ID": int(element["id"]),
        "Comments": None,
        "Picture": None,
        "isAbonent": None,
        "isMapID": None,
        "RaionName": None,
        "Sity": city,
        "streetName": street,
        "streetNameSocr": None,
        "NameSocr": None,
        "HousePrefixReplace1": None,
        "House": house_as_int(house_number),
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
                    fid bigint,
                    "BUILDING" varchar,
                    "ADDR_CITY" varchar,
                    "A_STRT" varchar,
                    "A_SBRB" varchar,
                    "A_HSNMBR" varchar,
                    "ADDR_PLACE" varchar,
                    "B_LEVELS" varchar,
                    "NAME" varchar,
                    "NAME_EN" varchar,
                    "NAME_RU" varchar,
                    "OSM_TYPE" varchar,
                    "OSM_ID" bigint,
                    "Comments" varchar,
                    "Picture" varchar,
                    "isAbonent" boolean,
                    "isMapID" boolean,
                    "RaionName" text,
                    "Sity" text,
                    "streetName" text,
                    "streetNameSocr" text,
                    "NameSocr" text,
                    "HousePrefixReplace1" text,
                    "House" integer
                )
                """
            ).format(schema=sql.Identifier(schema), table=sql.Identifier(table))
        )


def insert_rows(conn: psycopg.Connection, schema: str, table: str, rows: list[dict[str, Any]]) -> None:
    if not rows:
        return
    columns = [
        "geom_wkt",
        "fid",
        "BUILDING",
        "ADDR_CITY",
        "A_STRT",
        "A_SBRB",
        "A_HSNMBR",
        "ADDR_PLACE",
        "B_LEVELS",
        "NAME",
        "NAME_EN",
        "NAME_RU",
        "OSM_TYPE",
        "OSM_ID",
        "Comments",
        "Picture",
        "isAbonent",
        "isMapID",
        "RaionName",
        "Sity",
        "streetName",
        "streetNameSocr",
        "NameSocr",
        "HousePrefixReplace1",
        "House",
    ]
    insert_columns = [
        "geom",
        "fid",
        "BUILDING",
        "ADDR_CITY",
        "A_STRT",
        "A_SBRB",
        "A_HSNMBR",
        "ADDR_PLACE",
        "B_LEVELS",
        "NAME",
        "NAME_EN",
        "NAME_RU",
        "OSM_TYPE",
        "OSM_ID",
        "Comments",
        "Picture",
        "isAbonent",
        "isMapID",
        "RaionName",
        "Sity",
        "streetName",
        "streetNameSocr",
        "NameSocr",
        "HousePrefixReplace1",
        "House",
    ]
    values_sql = sql.SQL(", ").join([sql.SQL("ST_GeomFromEWKT(%s)")] + [sql.Placeholder() for _ in columns[1:]])
    query = sql.SQL(
        """
        INSERT INTO {schema}.{table} ({insert_columns})
        VALUES ({values_sql})
        """
    ).format(
        schema=sql.Identifier(schema),
        table=sql.Identifier(table),
        insert_columns=sql.SQL(", ").join(sql.Identifier(col) for col in insert_columns),
        values_sql=values_sql,
    )
    prepared_rows = []
    for row in rows:
        values = [row[col] for col in columns]
        values[0] = f"SRID=4326;{values[0]}"
        prepared_rows.append(values)
    with conn.cursor() as cur:
        cur.executemany(query, prepared_rows)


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
            sql.SQL("CREATE INDEX {idx} ON {schema}.{table} ({osm_id})").format(
                idx=sql.Identifier(f"{table}_osm_id_idx"),
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                osm_id=sql.Identifier("OSM_ID"),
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
    query_description: str,
    bbox: tuple[float, float, float, float] | None,
    downloaded: int,
    inserted: int,
    elapsed_s: float,
    report_path: Path | None = None,
) -> Path:
    DOCS_DIR.mkdir(exist_ok=True)
    output = report_path or REPORT_OUTPUT
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# Обновление свежих OSM-адресов",
        "",
        f"Дата формирования: {generated_at}",
        "",
        f"- Источник: `{OVERPASS_URL}`.",
        f"- Целевая таблица: `{schema}.{table}`.",
        f"- Режим запроса: {query_description}.",
        f"- BBOX: south={bbox[0]}, west={bbox[1]}, north={bbox[2]}, east={bbox[3]}." if bbox else "- BBOX: не использовался.",
        f"- Включать здания без адресов: {'да' if INCLUDE_BUILDINGS else 'нет'}.",
        f"- Геометрия: `MultiPolygon`, SRID 4326.",
        f"- Получено элементов Overpass: {downloaded}.",
        f"- Загружено строк в PostGIS: {inserted}.",
        f"- Время выполнения: {elapsed_s:.1f} сек.",
        "",
        "Старая таблица `Sity.MapObjectOSM` не изменялась.",
    ]
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return output


def run(
    *,
    schema: str | None = None,
    table: str | None = None,
    query_mode: str | None = None,
    area_name: str | None = None,
    report_path: Path | None = None,
) -> dict[str, Any]:
    """Пересоздать и заполнить таблицу адресов OSM (MultiPolygon, 4326)."""
    schema = schema or TARGET_SCHEMA
    table = table or TARGET_TABLE
    query_mode = (query_mode or QUERY_MODE).lower()
    area_name = area_name or OSM_AREA_NAME

    started = time.monotonic()
    bbox = None
    if query_mode == "area":
        query_description = f"административная область `{area_name}`"
        query = overpass_query_for_area(area_name)
    elif query_mode == "bbox":
        with psycopg.connect(**CONNECTION) as conn:
            conn.execute("SET statement_timeout = '10min'")
            bbox = cable_bbox(conn)
        query_description = "bbox по кабельным линиям"
        query = overpass_query_for_bbox(bbox)
    else:
        raise ValueError("OSM_QUERY_MODE должен быть `bbox` или `area`.")

    print(f"Downloading Overpass addresses -> {schema}.{table}: {query_description}")
    data = download_overpass(query)
    elements = data.get("elements", [])
    rows = [row for element in elements if (row := element_row(element))]

    with psycopg.connect(**CONNECTION) as conn:
        conn.execute("SET statement_timeout = '10min'")
        create_target_table(conn, schema, table)
        insert_rows(conn, schema, table, rows)
        add_indexes(conn, schema, table)
        conn.commit()

    elapsed_s = time.monotonic() - started
    output = write_report(schema, table, query_description, bbox, len(elements), len(rows), elapsed_s, report_path)
    print(f"Created {schema}.{table}")
    print(f"Downloaded elements: {len(elements)}")
    print(f"Inserted rows: {len(rows)}")
    print(f"Created {output}")
    return {
        "schema": schema,
        "table": table,
        "query_mode": query_mode,
        "query_description": query_description,
        "downloaded": len(elements),
        "inserted": len(rows),
        "elapsed_s": elapsed_s,
        "report": str(output),
    }


def main() -> None:
    run()


if __name__ == "__main__":
    main()
