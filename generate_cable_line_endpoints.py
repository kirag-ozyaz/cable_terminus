from __future__ import annotations

import csv
import datetime as dt
import json
import math
import os
import re
from collections import defaultdict
from decimal import Decimal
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
# Адреса/энергообъекты OSM: MultiPolygon (QGIS). Ближайший объект —
# по минимальному расстоянию до края полигона (ST_Distance / ST_DWithin), не до центра.
OSM_SCHEMA = os.environ.get("OSM_SCHEMA", "OSMFresh")
OSM_TABLE = os.environ.get("OSM_TABLE", "MapObjectOSM_UlyanovskOblast")
OSM_POWER_SCHEMA = os.environ.get("OSM_POWER_SCHEMA", "OSMFresh")
OSM_POWER_TABLE = os.environ.get("OSM_POWER_TABLE", "PowerObjectsOSM")

CABLE_TABLES = [
    ("LineCable", "Кабельные линии 10кВ"),
    ("LineCable6", "Кабельные линии 6кВ"),
    ("LineCable04", "Кабельные линии 0,4кВ"),
]

SUBSTATION_TABLES = [
    ("SubStationN", "Подстанции"),
    ("SubStation", "Подстанции"),
]

# Если ближайшая подстанция дальше этого радиуса, она все равно попадет в отчет,
# но будет помечена как найденная вне контрольного радиуса.
SUBSTATION_CONTROL_RADIUS_M = float(os.environ.get("SUBSTATION_CONTROL_RADIUS_M", "100"))
ADDRESS_SEARCH_RADIUS_M = float(os.environ.get("ADDRESS_SEARCH_RADIUS_M", "100"))
POWER_SEARCH_RADIUS_M = float(os.environ.get("POWER_SEARCH_RADIUS_M", "200"))
ADDRESS_LIMIT = int(os.environ.get("ADDRESS_LIMIT", "5"))
ADDRESS_SEARCH_RADIUS_DEG = ADDRESS_SEARCH_RADIUS_M / 50000.0
POWER_SEARCH_RADIUS_DEG = POWER_SEARCH_RADIUS_M / 50000.0

OUTPUT_DIR = Path("exports")
DOCS_DIR = Path("docs")
CSV_OUTPUT = OUTPUT_DIR / "cable_line_endpoints.csv"
JSON_OUTPUT = OUTPUT_DIR / "cable_line_endpoints.json"
ENGINEER_CSV_OUTPUT = OUTPUT_DIR / "cable_line_engineer.csv"
ENGINEER_CSV_FALLBACK_OUTPUT = OUTPUT_DIR / "cable_line_engineer_updated.csv"
DIAGNOSTICS_CSV_OUTPUT = OUTPUT_DIR / "cable_line_geometry_diagnostics.csv"
REPORT_OUTPUT = DOCS_DIR / "cable_line_endpoints_generation.md"
GENERATE_ENGINEER_CSV = os.environ.get("GENERATE_ENGINEER_CSV", "0") == "1"
SUBSTATION_MARKER_RE = re.compile(
    r"(?<![А-Яа-яA-Za-z0-9])(?:ПС|ТП|РП|ЦП|ПП)[-\s]*\d*[А-Яа-яA-Za-z0-9/]*",
    re.IGNORECASE,
)
ROUTE_SPLIT_RE = re.compile(r"\s+(?:до|от)\s+|\s*[-–—]\s*|→|->|—|–", re.IGNORECASE)
ROUTE_SOFT_SPLIT_RE = re.compile(r"\s+(?:до|от)\s+|\s+[-–—]\s+|→|->", re.IGNORECASE)


def fmt_number(value: Any, digits: int = 2) -> str:
    if value is None:
        return ""
    if isinstance(value, Decimal):
        value = float(value)
    if isinstance(value, float):
        return f"{value:.{digits}f}"
    return str(value)


def unique_in_order(values: list[str]) -> list[str]:
    seen = set()
    result = []
    for value in values:
        normalized = value.strip()
        key = normalized.lower()
        if not normalized or key in seen:
            continue
        seen.add(key)
        result.append(normalized)
    return result


def name_station_heuristic(name: str | None) -> dict[str, Any]:
    text = (name or "").strip()
    markers = unique_in_order([match.group(0) for match in SUBSTATION_MARKER_RE.finditer(text)])
    route_parts = [part.strip(" .,:;()[]") for part in ROUTE_SOFT_SPLIT_RE.split(text) if part.strip(" .,:;()[]")]
    station_parts = []
    subscriber_parts = []
    for part in route_parts:
        if SUBSTATION_MARKER_RE.search(part):
            station_parts.append(part)
        else:
            subscriber_parts.append(part)

    station_part_count = len(station_parts)
    marker_count = len(markers)
    if marker_count >= 2:
        expected = "два станционных конца"
        expected_station_ends = 2
    elif marker_count == 1:
        expected = "один станционный конец, второй абонент/адрес"
        expected_station_ends = 1
    elif station_part_count >= 2:
        expected = "два станционных конца"
        expected_station_ends = 2
    elif station_part_count == 1:
        expected = "один станционный конец, второй абонент/адрес"
        expected_station_ends = 1
    else:
        expected = "станционный конец по названию не найден"
        expected_station_ends = 0

    return {
        "markers": markers,
        "marker_count": marker_count,
        "route_parts": route_parts,
        "station_parts": station_parts,
        "subscriber_parts": subscriber_parts,
        "expected": expected,
        "expected_station_ends": expected_station_ends,
    }


def endpoint_rows_query(table: str, cable_type: str) -> sql.Composed:
    substation_union = sql.SQL(" UNION ALL ").join(
        sql.SQL(
            """
            SELECT
                {source_table} AS source_table,
                id,
                "Name" AS name,
                "Description" AS description,
                geom
            FROM {schema}.{table}
            WHERE geom IS NOT NULL
            """
        ).format(
            source_table=sql.Literal(source_table),
            schema=sql.Identifier(NETWORK_SCHEMA),
            table=sql.Identifier(source_table),
        )
        for source_table, _description in SUBSTATION_TABLES
    )

    return sql.SQL(
        """
        WITH raw_cables AS (
            SELECT
                id,
                "Name" AS cable_name,
                "Description" AS cable_description,
                "Lenght" AS declared_length_m,
                geom
            FROM {network_schema}.{cable_table}
            WHERE geom IS NOT NULL
        ),
        line_parts AS (
            SELECT
                raw_cables.*,
                dumped.path,
                dumped.geom AS part_geom
            FROM raw_cables
            CROSS JOIN LATERAL ST_Dump(ST_LineMerge(raw_cables.geom)) AS dumped
            WHERE GeometryType(dumped.geom) = 'LINESTRING'
        ),
        ranked_parts AS (
            SELECT
                *,
                row_number() OVER (PARTITION BY id ORDER BY path) AS rn_start,
                row_number() OVER (PARTITION BY id ORDER BY path DESC) AS rn_end
            FROM line_parts
        ),
        cable_diagnostics AS (
            SELECT
                raw_cables.id,
                count(line_parts.part_geom) AS geom_part_count,
                GeometryType(raw_cables.geom) AS original_geometry_type,
                round(ST_Length(raw_cables.geom::geography)::numeric, 2) AS geometry_length_m
            FROM raw_cables
            JOIN line_parts ON line_parts.id = raw_cables.id
            GROUP BY raw_cables.id, raw_cables.geom
        ),
        endpoints AS (
            SELECT
                {table_name} AS table_name,
                {cable_type} AS cable_type,
                id AS cable_id,
                cable_name,
                cable_description,
                declared_length_m,
                geom_part_count,
                original_geometry_type,
                geometry_length_m,
                'начало' AS endpoint_side,
                ST_StartPoint(part_geom) AS endpoint_geom
            FROM ranked_parts
            JOIN cable_diagnostics USING (id)
            WHERE rn_start = 1

            UNION ALL

            SELECT
                {table_name} AS table_name,
                {cable_type} AS cable_type,
                id AS cable_id,
                cable_name,
                cable_description,
                declared_length_m,
                geom_part_count,
                original_geometry_type,
                geometry_length_m,
                'конец' AS endpoint_side,
                ST_EndPoint(part_geom) AS endpoint_geom
            FROM ranked_parts
            JOIN cable_diagnostics USING (id)
            WHERE rn_end = 1
        ),
        substations AS (
            {substation_union}
        )
        SELECT
            endpoints.table_name,
            endpoints.cable_type,
            endpoints.cable_id,
            endpoints.cable_name,
            endpoints.cable_description,
            endpoints.declared_length_m,
            endpoints.geom_part_count,
            endpoints.original_geometry_type,
            endpoints.geometry_length_m,
            endpoints.endpoint_side,
            ST_X(endpoints.endpoint_geom) AS endpoint_lon,
            ST_Y(endpoints.endpoint_geom) AS endpoint_lat,
            nearest_substation.source_table AS substation_table,
            nearest_substation.id AS substation_id,
            nearest_substation.name AS substation_name,
            nearest_substation.description AS substation_description,
            nearest_substation.lon AS substation_lon,
            nearest_substation.lat AS substation_lat,
            nearest_substation.distance_m AS substation_distance_m,
            nearest_power_object.osm_type AS power_osm_type,
            nearest_power_object.osm_id AS power_osm_id,
            nearest_power_object.name AS power_name,
            nearest_power_object.name_ru AS power_name_ru,
            nearest_power_object.power AS power_tag,
            nearest_power_object.substation AS power_substation_tag,
            nearest_power_object.operator AS power_operator,
            nearest_power_object.voltage AS power_voltage,
            nearest_power_object.distance_m AS power_distance_m,
            osm_addresses.addresses AS osm_addresses,
            osm_addresses.address_items AS osm_address_items
        FROM endpoints
        LEFT JOIN LATERAL (
            SELECT
                substations.source_table,
                substations.id,
                substations.name,
                substations.description,
                ST_X(substations.geom) AS lon,
                ST_Y(substations.geom) AS lat,
                ST_Distance(substations.geom::geography, endpoints.endpoint_geom::geography) AS distance_m
            FROM substations
            ORDER BY substations.geom <-> endpoints.endpoint_geom
            LIMIT 1
        ) AS nearest_substation ON true
        LEFT JOIN LATERAL (
            SELECT
                power_objects.osm_type,
                power_objects.osm_id,
                power_objects.name,
                power_objects.name_ru,
                power_objects.power,
                power_objects.substation,
                power_objects.operator,
                power_objects.voltage,
                ST_Distance(power_objects.geom::geography, endpoints.endpoint_geom::geography) AS distance_m
            FROM {power_schema}.{power_table} AS power_objects
            WHERE power_objects.geom IS NOT NULL
              AND power_objects.geom && ST_Expand(endpoints.endpoint_geom, {power_radius_deg})
              AND ST_DWithin(power_objects.geom::geography, endpoints.endpoint_geom::geography, {power_radius})
            ORDER BY power_objects.geom <-> endpoints.endpoint_geom
            LIMIT 1
        ) AS nearest_power_object ON true
        LEFT JOIN LATERAL (
            SELECT
                string_agg(
                    address_text || ' (' || round(distance_m::numeric, 1)::text || ' м)',
                    '; ' ORDER BY distance_m, address_text
                ) AS addresses,
                json_agg(
                    json_build_object(
                        'address', address_text,
                        'distance_m', round(distance_m::numeric, 1)
                    )
                    ORDER BY distance_m, address_text
                ) AS address_items
            FROM (
                SELECT DISTINCT
                    trim(concat_ws(
                        ' ',
                        nullif(coalesce(osm."Sity", osm."ADDR_CITY"), ''),
                        nullif(coalesce(osm."streetName", osm."A_STRT", osm."ADDR_PLACE"), ''),
                        nullif(osm."NameSocr", ''),
                        nullif(coalesce(osm."House"::text, osm."A_HSNMBR"), ''),
                        nullif(coalesce(osm."NAME_RU", osm."NAME"), '')
                    )) AS address_text,
                    ST_Distance(osm.geom::geography, endpoints.endpoint_geom::geography) AS distance_m
                FROM {osm_schema}.{osm_table} AS osm
                WHERE osm.geom IS NOT NULL
                  AND osm.geom && ST_Expand(endpoints.endpoint_geom, {address_radius_deg})
                  AND ST_DWithin(osm.geom::geography, endpoints.endpoint_geom::geography, {address_radius})
                  AND (
                      nullif(coalesce(osm."streetName", osm."A_STRT"), '') IS NOT NULL
                      OR nullif(coalesce(osm."House"::text, osm."A_HSNMBR"), '') IS NOT NULL
                      OR nullif(osm."ADDR_PLACE", '') IS NOT NULL
                  )
                ORDER BY distance_m, address_text
                LIMIT {address_limit}
            ) AS nearest_addresses
            WHERE address_text <> ''
        ) AS osm_addresses ON true
        ORDER BY endpoints.cable_id, endpoints.endpoint_side
        """
    ).format(
        network_schema=sql.Identifier(NETWORK_SCHEMA),
        cable_table=sql.Identifier(table),
        table_name=sql.Literal(f"{NETWORK_SCHEMA}.{table}"),
        cable_type=sql.Literal(cable_type),
        substation_union=substation_union,
        osm_schema=sql.Identifier(OSM_SCHEMA),
        osm_table=sql.Identifier(OSM_TABLE),
        power_schema=sql.Identifier(OSM_POWER_SCHEMA),
        power_table=sql.Identifier(OSM_POWER_TABLE),
        address_radius=sql.Literal(ADDRESS_SEARCH_RADIUS_M),
        address_radius_deg=sql.Literal(ADDRESS_SEARCH_RADIUS_DEG),
        power_radius=sql.Literal(POWER_SEARCH_RADIUS_M),
        power_radius_deg=sql.Literal(POWER_SEARCH_RADIUS_DEG),
        address_limit=sql.Literal(ADDRESS_LIMIT),
    )


def endpoint_label(row: dict[str, Any]) -> str:
    return (
        f"{row['endpoint_side']} "
        f"({fmt_number(row['endpoint_lat'], 7)}, {fmt_number(row['endpoint_lon'], 7)})"
    )


def point_coordinates(row: dict[str, Any] | None, lat_key: str, lon_key: str) -> str:
    if not row or row.get(lat_key) is None or row.get(lon_key) is None:
        return ""
    return f"{fmt_number(row[lat_key], 7)}, {fmt_number(row[lon_key], 7)}"


def haversine_m(start: dict[str, Any] | None, end: dict[str, Any] | None) -> float | None:
    if not start or not end:
        return None
    if start.get("endpoint_lat") is None or start.get("endpoint_lon") is None:
        return None
    if end.get("endpoint_lat") is None or end.get("endpoint_lon") is None:
        return None
    lat1 = math.radians(float(start["endpoint_lat"]))
    lon1 = math.radians(float(start["endpoint_lon"]))
    lat2 = math.radians(float(end["endpoint_lat"]))
    lon2 = math.radians(float(end["endpoint_lon"]))
    dlat = lat2 - lat1
    dlon = lon2 - lon1
    a = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 6371000.0 * 2 * math.atan2(math.sqrt(a), math.sqrt(1 - a))


def substation_label(row: dict[str, Any], outside_radius: bool) -> str:
    name = row.get("substation_name") or "без названия"
    table = row.get("substation_table") or ""
    substation_id = row.get("substation_id") or ""
    distance = fmt_number(row.get("substation_distance_m"), 1)
    suffix = f", {distance} м"
    if outside_radius:
        suffix += f", вне радиуса {fmt_number(SUBSTATION_CONTROL_RADIUS_M, 0)} м"
    return f"{name} [{table}.{substation_id}{suffix}]"


def power_object_label(row: dict[str, Any] | None) -> str:
    if not row or row.get("power_osm_id") is None:
        return ""
    name = row.get("power_name_ru") or row.get("power_name") or "без названия"
    tags = []
    if row.get("power_tag"):
        tags.append(f"power={row['power_tag']}")
    if row.get("power_substation_tag"):
        tags.append(f"substation={row['power_substation_tag']}")
    if row.get("power_voltage"):
        tags.append(f"voltage={row['power_voltage']}")
    tag_text = ", ".join(tags)
    distance = fmt_number(row.get("power_distance_m"), 1)
    return f"{name} [{row.get('power_osm_type')}/{row.get('power_osm_id')}, {tag_text}, {distance} м]"


def power_object_dict(row: dict[str, Any]) -> dict[str, Any] | None:
    if row.get("power_osm_id") is None:
        return None
    return {
        "osm_type": row.get("power_osm_type"),
        "osm_id": row.get("power_osm_id"),
        "name": row.get("power_name") or "",
        "name_ru": row.get("power_name_ru") or "",
        "power": row.get("power_tag") or "",
        "substation": row.get("power_substation_tag") or "",
        "operator": row.get("power_operator") or "",
        "voltage": row.get("power_voltage") or "",
        "distance_m": normalize_json_value(row.get("power_distance_m")),
    }


def station_confidence(row: dict[str, Any] | None) -> str:
    if not row:
        return "none"
    if row.get("power_osm_id") is not None and row.get("power_distance_m") is not None:
        if float(row["power_distance_m"]) <= SUBSTATION_CONTROL_RADIUS_M:
            return "high_osm_power"
    if is_station_endpoint(row):
        distance = float(row["substation_distance_m"])
        if distance <= 50:
            return "medium_network_db_50m"
        return "low_network_db_100m"
    if row.get("power_osm_id") is not None:
        return "low_osm_power_200m"
    return "none"


def normalize_station_text(value: str | None) -> str:
    return re.sub(r"[^а-яa-z0-9]+", "", (value or "").lower())


def voltage_label(cable_type: str) -> str:
    if "10кВ" in cable_type:
        return "10кВ"
    if "6кВ" in cable_type:
        return "6кВ"
    if "0,4кВ" in cable_type:
        return "0,4кВ"
    return ""


def endpoint_station_name(row: dict[str, Any] | None) -> str:
    if not row:
        return ""
    return row.get("substation_name") or row.get("power_name_ru") or row.get("power_name") or ""


def endpoint_matches_marker(row: dict[str, Any] | None, markers: list[str]) -> bool:
    if not row or not markers:
        return False
    haystack = normalize_station_text(
        " ".join(
            [
                str(row.get("substation_name") or ""),
                str(row.get("substation_description") or ""),
                str(row.get("power_name") or ""),
                str(row.get("power_name_ru") or ""),
            ]
        )
    )
    return any(normalize_station_text(marker) in haystack for marker in markers)


def endpoint_station_score(row: dict[str, Any] | None) -> float:
    if not row:
        return float("inf")
    distances = []
    if row.get("substation_distance_m") is not None:
        distances.append(float(row["substation_distance_m"]))
    if row.get("power_distance_m") is not None:
        distances.append(float(row["power_distance_m"]))
    return min(distances) if distances else float("inf")


def engineer_station_flags(
    start: dict[str, Any] | None,
    end: dict[str, Any] | None,
    name_heuristic: dict[str, Any],
) -> tuple[bool, bool]:
    expected_station_ends = int(name_heuristic["expected_station_ends"])
    markers = list(name_heuristic["markers"])
    if expected_station_ends >= 2:
        return True, True
    if expected_station_ends == 1:
        start_match = endpoint_matches_marker(start, markers)
        end_match = endpoint_matches_marker(end, markers)
        if start_match and not end_match:
            return True, False
        if end_match and not start_match:
            return False, True
        return endpoint_station_score(start) <= endpoint_station_score(end), endpoint_station_score(end) < endpoint_station_score(start)
    return station_confidence(start) != "none", station_confidence(end) != "none"


def endpoint_sort_key(row: dict[str, Any]) -> int:
    return 0 if row["endpoint_side"] == "начало" else 1


def normalize_json_value(value: Any) -> Any:
    if isinstance(value, Decimal):
        return float(value)
    return value


def is_station_endpoint(row: dict[str, Any] | None) -> bool:
    if not row or row.get("substation_distance_m") is None:
        return False
    return float(row["substation_distance_m"]) <= SUBSTATION_CONTROL_RADIUS_M


def address_items(row: dict[str, Any]) -> list[dict[str, Any]]:
    raw_items = row.get("osm_address_items") or []
    items: list[dict[str, Any]] = []
    for item in raw_items:
        items.append(
            {
                "address": item.get("address") or "",
                "distance_m": normalize_json_value(item.get("distance_m")),
            }
        )
    return items


def nearest_address(row: dict[str, Any] | None) -> str:
    if not row:
        return ""
    items = address_items(row)
    if not items:
        return ""
    nearest = items[0]
    distance = fmt_number(nearest.get("distance_m"), 1)
    return f"{nearest['address']} ({distance} м)" if distance else nearest["address"]


def substation_dict(row: dict[str, Any]) -> dict[str, Any]:
    distance = normalize_json_value(row.get("substation_distance_m"))
    outside_radius = distance is not None and float(distance) > SUBSTATION_CONTROL_RADIUS_M
    return {
        "table": row.get("substation_table") or "",
        "id": row.get("substation_id"),
        "name": row.get("substation_name") or "",
        "description": row.get("substation_description") or "",
        "latitude": normalize_json_value(row.get("substation_lat")),
        "longitude": normalize_json_value(row.get("substation_lon")),
        "distance_m": distance,
        "outside_control_radius": outside_radius,
    }


def endpoint_dict(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "side": row["endpoint_side"],
        "is_station_endpoint": is_station_endpoint(row),
        "latitude": normalize_json_value(row.get("endpoint_lat")),
        "longitude": normalize_json_value(row.get("endpoint_lon")),
        "nearest_substation": substation_dict(row),
        "nearest_osm_power_object": power_object_dict(row),
        "station_confidence": station_confidence(row),
        "osm_addresses": address_items(row),
    }


def collect_endpoint_rows(conn: psycopg.Connection) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with conn.cursor(row_factory=dict_row) as cur:
        for table, cable_type in CABLE_TABLES:
            cur.execute(endpoint_rows_query(table, cable_type))
            rows.extend(dict(row) for row in cur.fetchall())
    return rows


def build_export_rows(endpoint_rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    grouped: dict[tuple[str, int], list[dict[str, Any]]] = defaultdict(list)
    for row in endpoint_rows:
        grouped[(str(row["table_name"]), int(row["cable_id"]))].append(row)

    export_rows: list[dict[str, Any]] = []
    for (_table_name, _cable_id), endpoints in sorted(grouped.items(), key=lambda item: (item[0][0], item[0][1])):
        endpoints = sorted(endpoints, key=endpoint_sort_key)
        if not endpoints:
            continue

        base = endpoints[0]
        by_side = {row["endpoint_side"]: row for row in endpoints}
        start = by_side.get("начало")
        end = by_side.get("конец")

        start_distance = float(start["substation_distance_m"]) if start and start["substation_distance_m"] is not None else None
        end_distance = float(end["substation_distance_m"]) if end and end["substation_distance_m"] is not None else None
        endpoint_distance_m = haversine_m(start, end)
        geom_part_count = int(base.get("geom_part_count") or 0)
        is_multipart = geom_part_count > 1
        endpoints_coincide = endpoint_distance_m is not None and endpoint_distance_m <= 0.5
        start_is_station = is_station_endpoint(start)
        end_is_station = is_station_endpoint(end)
        both_ends_station = start_is_station and end_is_station
        geometry_station_end_count = int(start_is_station) + int(end_is_station)
        name_heuristic = name_station_heuristic(base["cable_name"])
        name_matches_geometry = geometry_station_end_count == name_heuristic["expected_station_ends"]
        use_name_heuristic = name_heuristic["marker_count"] > 0
        final_both_ends_station = name_heuristic["expected_station_ends"] == 2 if use_name_heuristic else both_ends_station
        final_logic_source = "наименование" if use_name_heuristic else "геометрия"
        engineer_start_station, engineer_end_station = engineer_station_flags(start, end, name_heuristic)

        export_rows.append(
            {
                "Таблица": base["table_name"],
                "Тип КЛ": base["cable_type"],
                "ID КЛ": base["cable_id"],
                "Наименование КЛ": base["cable_name"] or "",
                "Тип геометрии": base.get("original_geometry_type") or "",
                "Количество частей геометрии": geom_part_count,
                "Multipart": "да" if is_multipart else "нет",
                "Длина геометрии, м": fmt_number(base.get("geometry_length_m"), 2),
                "Расстояние между началом и концом, м": fmt_number(endpoint_distance_m, 2),
                "Начало и конец совпадают": "да" if endpoints_coincide else "нет",
                "Оба конца станционные": "да" if both_ends_station else "нет",
                "Итог: оба конца станционные": "да" if final_both_ends_station else "нет",
                "Источник итогового признака": final_logic_source,
                "Ожидание по названию": name_heuristic["expected"],
                "Маркеры подстанций в названии": "; ".join(name_heuristic["markers"]),
                "Станционные части названия": "; ".join(name_heuristic["station_parts"]),
                "Абонентские/адресные части названия": "; ".join(name_heuristic["subscriber_parts"]),
                "Геометрия совпадает с названием": "да" if name_matches_geometry else "нет",
                "Начало координаты": endpoint_label(start) if start else "",
                "Начало станционный конец": "да" if start_is_station else "нет",
                "Начало ближайшая подстанция": substation_label(
                    start, bool(start_distance is not None and start_distance > SUBSTATION_CONTROL_RADIUS_M)
                )
                if start
                else "",
                "Начало расстояние до подстанции, м": fmt_number(start_distance, 1),
                "Начало ближайший OSM энергообъект": power_object_label(start),
                "Начало уверенность станционного конца": station_confidence(start),
                "Начало адреса OSM": start.get("osm_addresses") if start else "",
                "Конец координаты": endpoint_label(end) if end else "",
                "Конец станционный конец": "да" if end_is_station else "нет",
                "Конец ближайшая подстанция": substation_label(
                    end, bool(end_distance is not None and end_distance > SUBSTATION_CONTROL_RADIUS_M)
                )
                if end
                else "",
                "Конец расстояние до подстанции, м": fmt_number(end_distance, 1),
                "Конец ближайший OSM энергообъект": power_object_label(end),
                "Конец уверенность станционного конца": station_confidence(end),
                "Конец адреса OSM": end.get("osm_addresses") if end else "",
                "Декларированная длина, м": base["declared_length_m"] or "",
                "Описание КЛ": base["cable_description"] or "",
                "_json": {
                    "table": base["table_name"],
                    "type": base["cable_type"],
                    "id": base["cable_id"],
                    "name": base["cable_name"] or "",
                    "declared_length_m": normalize_json_value(base["declared_length_m"]),
                    "description": base["cable_description"] or "",
                    "geometry_diagnostics": {
                        "original_geometry_type": base.get("original_geometry_type") or "",
                        "part_count": geom_part_count,
                        "is_multipart": is_multipart,
                        "geometry_length_m": normalize_json_value(base.get("geometry_length_m")),
                        "endpoint_distance_m": endpoint_distance_m,
                        "endpoints_coincide": endpoints_coincide,
                    },
                    "both_ends_station": both_ends_station,
                    "final_both_ends_station": final_both_ends_station,
                    "final_logic_source": final_logic_source,
                    "name_station_heuristic": {
                        **name_heuristic,
                        "geometry_station_end_count": geometry_station_end_count,
                        "matches_geometry": name_matches_geometry,
                    },
                    "endpoints": [endpoint_dict(row) for row in endpoints],
                },
                "_engineer": {
                    "id линии": base["cable_id"],
                    "наименование": base["cable_name"] or "",
                    "напряжение": voltage_label(base["cable_type"]),
                    "координаты начала линии": point_coordinates(start, "endpoint_lat", "endpoint_lon"),
                    "координаты конца линии": point_coordinates(end, "endpoint_lat", "endpoint_lon"),
                    "подстанция начало": endpoint_station_name(start) if engineer_start_station else "",
                    "координаты подстанции начало": point_coordinates(start, "substation_lat", "substation_lon") if engineer_start_station else "",
                    "подстанция конец": endpoint_station_name(end) if engineer_end_station else "",
                    "координаты подстанции конец": point_coordinates(end, "substation_lat", "substation_lon") if engineer_end_station else "",
                    "адрес начало": nearest_address(start),
                    "адрес конец": nearest_address(end),
                },
            }
        )

    return export_rows


def write_csv(rows: list[dict[str, Any]]) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    fieldnames = [
        "Таблица",
        "Тип КЛ",
        "ID КЛ",
        "Наименование КЛ",
        "Тип геометрии",
        "Количество частей геометрии",
        "Multipart",
        "Длина геометрии, м",
        "Расстояние между началом и концом, м",
        "Начало и конец совпадают",
        "Оба конца станционные",
        "Итог: оба конца станционные",
        "Источник итогового признака",
        "Ожидание по названию",
        "Маркеры подстанций в названии",
        "Станционные части названия",
        "Абонентские/адресные части названия",
        "Геометрия совпадает с названием",
        "Начало координаты",
        "Начало станционный конец",
        "Начало ближайшая подстанция",
        "Начало расстояние до подстанции, м",
        "Начало ближайший OSM энергообъект",
        "Начало уверенность станционного конца",
        "Начало адреса OSM",
        "Конец координаты",
        "Конец станционный конец",
        "Конец ближайшая подстанция",
        "Конец расстояние до подстанции, м",
        "Конец ближайший OSM энергообъект",
        "Конец уверенность станционного конца",
        "Конец адреса OSM",
        "Декларированная длина, м",
        "Описание КЛ",
    ]
    with CSV_OUTPUT.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_engineer_csv(rows: list[dict[str, Any]]) -> Path:
    OUTPUT_DIR.mkdir(exist_ok=True)
    fieldnames = [
        "id линии",
        "наименование",
        "напряжение",
        "координаты начала линии",
        "координаты конца линии",
        "подстанция начало",
        "координаты подстанции начало",
        "подстанция конец",
        "координаты подстанции конец",
        "адрес начало",
        "адрес конец",
    ]
    try:
        output_path = ENGINEER_CSV_OUTPUT
        output = output_path.open("w", encoding="utf-8-sig", newline="")
    except PermissionError:
        output_path = ENGINEER_CSV_FALLBACK_OUTPUT
        output = output_path.open("w", encoding="utf-8-sig", newline="")

    with output:
        writer = csv.DictWriter(output, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in rows:
            writer.writerow(row["_engineer"])
    return output_path


def write_geometry_diagnostics_csv(rows: list[dict[str, Any]]) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    fieldnames = [
        "Таблица",
        "ID КЛ",
        "Наименование КЛ",
        "Тип геометрии",
        "Количество частей геометрии",
        "Multipart",
        "Длина геометрии, м",
        "Расстояние между началом и концом, м",
        "Начало и конец совпадают",
        "Начало координаты",
        "Конец координаты",
        "Ожидание по названию",
        "Геометрия совпадает с названием",
    ]
    suspicious_rows = [
        row
        for row in rows
        if row.get("Multipart") == "да"
        or row.get("Начало и конец совпадают") == "да"
        or row.get("Геометрия совпадает с названием") == "нет"
    ]
    with DIAGNOSTICS_CSV_OUTPUT.open("w", encoding="utf-8-sig", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=fieldnames, delimiter=";")
        writer.writeheader()
        for row in suspicious_rows:
            writer.writerow({field: row.get(field, "") for field in fieldnames})


def write_json(rows: list[dict[str, Any]]) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    payload = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "source": {
            "database": CONNECTION["dbname"],
            "network_schema": NETWORK_SCHEMA,
            "osm_source": f"{OSM_SCHEMA}.{OSM_TABLE}",
            "osm_power_source": f"{OSM_POWER_SCHEMA}.{OSM_POWER_TABLE}",
            "note": "Адреса берутся из локальной таблицы OSM в базе, без прямых запросов к openstreetmap.org.",
        },
        "parameters": {
            "substation_control_radius_m": SUBSTATION_CONTROL_RADIUS_M,
            "address_search_radius_m": ADDRESS_SEARCH_RADIUS_M,
            "power_search_radius_m": POWER_SEARCH_RADIUS_M,
            "address_limit": ADDRESS_LIMIT,
        },
        "cable_lines": [row["_json"] for row in rows],
    }
    JSON_OUTPUT.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report(
    rows: list[dict[str, Any]],
    endpoint_rows: list[dict[str, Any]],
    engineer_csv_path: Path | None = None,
) -> None:
    DOCS_DIR.mkdir(exist_ok=True)
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    endpoint_count = len(endpoint_rows)
    endpoints_with_addresses = sum(1 for row in endpoint_rows if row.get("osm_addresses"))
    endpoints_with_power = sum(1 for row in endpoint_rows if row.get("power_osm_id") is not None)
    both_ends_station = sum(1 for row in rows if row.get("Оба конца станционные") == "да")
    final_both_ends_station = sum(1 for row in rows if row.get("Итог: оба конца станционные") == "да")
    name_mismatches = sum(1 for row in rows if row.get("Геометрия совпадает с названием") == "нет")
    multipart_count = sum(1 for row in rows if row.get("Multipart") == "да")
    coincident_endpoint_count = sum(1 for row in rows if row.get("Начало и конец совпадают") == "да")
    outside_radius = sum(
        1
        for row in endpoint_rows
        if row["substation_distance_m"] is not None and float(row["substation_distance_m"]) > SUBSTATION_CONTROL_RADIUS_M
    )

    lines = [
        "# Выгрузка концов кабельных линий",
        "",
        f"Дата формирования: {generated_at}",
        "",
        "## Параметры",
        "",
        f"- Таблицы КЛ: {', '.join(table for table, _cable_type in CABLE_TABLES)}.",
        f"- Таблицы подстанций: {', '.join(table for table, _description in SUBSTATION_TABLES)}.",
        f"- Контрольный радиус подстанций: {fmt_number(SUBSTATION_CONTROL_RADIUS_M, 0)} м.",
        f"- Радиус поиска адресов OSM: {fmt_number(ADDRESS_SEARCH_RADIUS_M, 0)} м.",
        f"- Лимит адресов на конец КЛ: {ADDRESS_LIMIT}.",
        "",
        "## Результат",
        "",
        f"- CSV-файл: `{CSV_OUTPUT}`.",
        f"- Инженерный CSV-файл: `{engineer_csv_path}`." if engineer_csv_path else "- Инженерный CSV-файл: не пересобирался.",
        f"- Диагностический CSV-файл: `{DIAGNOSTICS_CSV_OUTPUT}`.",
        f"- JSON-файл: `{JSON_OUTPUT}`.",
        f"- Строк в выгрузке: {len(rows)}.",
        f"- КЛ с геометрией из нескольких частей: {multipart_count}.",
        f"- КЛ, где начало и конец совпадают в пределах 0.5 м: {coincident_endpoint_count}.",
        f"- КЛ, у которых оба конца станционные: {both_ends_station}.",
        f"- КЛ, у которых итогово оба конца станционные с учетом названия: {final_both_ends_station}.",
        f"- КЛ, где число станционных концов по геометрии расходится с названием: {name_mismatches}.",
        f"- Концов КЛ обработано: {endpoint_count}.",
        f"- Концов КЛ с найденными адресами OSM: {endpoints_with_addresses}.",
        f"- Концов КЛ с найденными OSM-энергообъектами: {endpoints_with_power}.",
        f"- Концов КЛ, где ближайшая подстанция дальше контрольного радиуса: {outside_radius}.",
        "",
        "## Логика",
        "",
        "- Для каждой геометрии КЛ строятся две точки: начало и конец линии после `ST_LineMerge`/`ST_Dump`.",
        "- Для каждого конца ищется ближайшая подстанция из `NetworkElectric.SubStationN` и `NetworkElectric.SubStation` (точки) по минимальному расстоянию.",
        f"- Для каждого конца подбираются ближайшие адресные полигоны `{OSM_SCHEMA}.{OSM_TABLE}`: расстояние до **края** полигона (`ST_Distance`/`ST_DWithin`), не до центра.",
        f"- Аналогично ищется ближайший OSM-энергообъект из `{OSM_POWER_SCHEMA}.{OSM_POWER_TABLE}` (тоже MultiPolygon, расстояние до края).",
        "- По наименованию КЛ дополнительно ищутся маркеры подстанций `ПС`, `ТП`, `РП`, `ЦП`, `ПП` и сравниваются с геометрическим признаком станционных концов.",
        "- Если в названии есть подстанционные маркеры, итоговый признак станционности концов берется по названию; если маркеров нет, используется геометрия.",
        "- Прямые запросы к OpenStreetMap не используются: для массовой выгрузки применяются локальные OSM-данные из базы.",
        "- Если ближайшая подстанция дальше контрольного радиуса, в CSV она помечается как `вне радиуса`.",
    ]
    REPORT_OUTPUT.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    with psycopg.connect(**CONNECTION) as conn:
        conn.execute("SET statement_timeout = '10min'")
        endpoint_rows = collect_endpoint_rows(conn)

    export_rows = build_export_rows(endpoint_rows)
    write_csv(export_rows)
    engineer_csv_path = write_engineer_csv(export_rows) if GENERATE_ENGINEER_CSV else None
    write_geometry_diagnostics_csv(export_rows)
    write_json(export_rows)
    write_report(export_rows, endpoint_rows, engineer_csv_path)
    print(f"Created {CSV_OUTPUT}")
    if engineer_csv_path:
        print(f"Created {engineer_csv_path}")
    print(f"Created {DIAGNOSTICS_CSV_OUTPUT}")
    print(f"Created {JSON_OUTPUT}")
    print(f"Created {REPORT_OUTPUT}")
    print(f"Rows: {len(export_rows)}")


if __name__ == "__main__":
    main()
