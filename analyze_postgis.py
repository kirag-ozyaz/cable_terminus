from __future__ import annotations

import datetime as dt
import os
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

TARGET_SCHEMA = "NetworkElectric"
CLASSIFIER_SCHEMA = "Classifier"
TARGET_TABLES = ["LineCable", "LineCable6", "LineCable04", "SubStationN"]
NETWORK_TABLE_DESCRIPTIONS = {
    "LineCable": "Кабельные линии 10кВ",
    "LineCable6": "Кабельные линии 6кВ",
    "LineCable04": "Кабельные линии <=0,4кВ",
    "SubStationN": "Подстанции",
    "AirCable": "Воздушные линии электропередачи",
    "OtherEquipment": "Прочее оборудование электросетей",
    "PillarsAirCable": "Опоры воздушных линий",
    "SubStation": "Подстанции",
}
OUTPUT_DIR = Path("docs")
ANALYSIS_REPORT = OUTPUT_DIR / "postgis_database_analysis.md"
COMMANDS_REPORT = OUTPUT_DIR / "postgis_analysis_commands.md"
NUMERIC_TYPES = {
    "bigint",
    "double precision",
    "integer",
    "numeric",
    "real",
    "smallint",
}
DATE_TYPES = {"date", "timestamp without time zone", "timestamp with time zone"}
TEXT_TYPES = {"character varying", "text", "character"}
PREFERRED_CLASSIFIER_KEYS = {
    "idvoltage": ("Voltages", "id"),
    "idvoltagenn": ("Voltages", "id"),
    "idownership": ("BalanceOwnershipSheet", "id"),
    "idschmobj": ("tSchm_ObjList", "idSchmObj"),
    "idtypeobject": ("tSchm_ObjList", "TypeCodeId"),
    "marka": ("Cable", "idEIS"),
    "sety": ("Divisions", "id"),
}


def fetch_all(conn: psycopg.Connection, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(query, params)
        return list(cur.fetchall())


def fetch_value(conn: psycopg.Connection, query: str, params: tuple[Any, ...] = ()) -> Any:
    with conn.cursor() as cur:
        cur.execute(query, params)
        row = cur.fetchone()
        return row[0] if row else None


def relation_exists(conn: psycopg.Connection, schema: str, table: str) -> bool:
    return bool(
        fetch_value(
            conn,
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.tables
                WHERE table_schema = %s AND table_name = %s
            )
            """,
            (schema, table),
        )
    )


def exact_count(conn: psycopg.Connection, schema: str, table: str) -> int | None:
    if not relation_exists(conn, schema, table):
        return None
    with conn.cursor() as cur:
        cur.execute(sql.SQL("SELECT count(*) FROM {}.{}").format(sql.Identifier(schema), sql.Identifier(table)))
        return int(cur.fetchone()[0])


def table_columns(conn: psycopg.Connection, schema: str, table: str) -> list[dict[str, Any]]:
    return fetch_all(
        conn,
        """
        SELECT
            ordinal_position,
            column_name,
            data_type,
            udt_name,
            is_nullable,
            column_default,
            character_maximum_length,
            numeric_precision,
            numeric_scale
        FROM information_schema.columns
        WHERE table_schema = %s AND table_name = %s
        ORDER BY ordinal_position
        """,
        (schema, table),
    )


def column_exists(conn: psycopg.Connection, schema: str, table: str, column: str) -> bool:
    return bool(
        fetch_value(
            conn,
            """
            SELECT EXISTS (
                SELECT 1
                FROM information_schema.columns
                WHERE table_schema = %s
                  AND table_name = %s
                  AND column_name = %s
            )
            """,
            (schema, table, column),
        )
    )


def primary_keys(conn: psycopg.Connection, schema: str, table: str) -> list[str]:
    rows = fetch_all(
        conn,
        """
        SELECT kcu.column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.table_schema = kcu.table_schema
         AND tc.table_name = kcu.table_name
        WHERE tc.constraint_type = 'PRIMARY KEY'
          AND tc.table_schema = %s
          AND tc.table_name = %s
        ORDER BY kcu.ordinal_position
        """,
        (schema, table),
    )
    return [str(row["column_name"]) for row in rows]


def foreign_keys(conn: psycopg.Connection, schema: str, table: str) -> list[dict[str, Any]]:
    return fetch_all(
        conn,
        """
        SELECT
            tc.constraint_name,
            kcu.column_name,
            ccu.table_schema AS foreign_table_schema,
            ccu.table_name AS foreign_table_name,
            ccu.column_name AS foreign_column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu
          ON tc.constraint_name = kcu.constraint_name
         AND tc.table_schema = kcu.table_schema
         AND tc.table_name = kcu.table_name
        JOIN information_schema.constraint_column_usage ccu
          ON ccu.constraint_name = tc.constraint_name
         AND ccu.table_schema = tc.table_schema
        WHERE tc.constraint_type = 'FOREIGN KEY'
          AND tc.table_schema = %s
          AND tc.table_name = %s
        ORDER BY tc.constraint_name, kcu.ordinal_position
        """,
        (schema, table),
    )


def geometry_columns(conn: psycopg.Connection, schema: str | None = None, table: str | None = None) -> list[dict[str, Any]]:
    where = []
    params: list[Any] = []
    if schema:
        where.append("f_table_schema = %s")
        params.append(schema)
    if table:
        where.append("f_table_name = %s")
        params.append(table)
    where_sql = "WHERE " + " AND ".join(where) if where else ""
    return fetch_all(
        conn,
        f"""
        SELECT
            f_table_schema,
            f_table_name,
            f_geometry_column,
            coord_dimension,
            srid,
            type
        FROM public.geometry_columns
        {where_sql}
        ORDER BY f_table_schema, f_table_name, f_geometry_column
        """,
        tuple(params),
    )


def geometry_stats(conn: psycopg.Connection, schema: str, table: str, column: str) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL(
                """
                SELECT
                    count(*) AS rows_total,
                    count({geom}) AS geometry_filled,
                    count(*) FILTER (WHERE {geom} IS NOT NULL AND NOT ST_IsValid({geom})) AS invalid_geometry,
                    ST_Extent({geom})::text AS extent,
                    array_agg(DISTINCT GeometryType({geom})) FILTER (WHERE {geom} IS NOT NULL) AS geometry_types
                FROM {schema}.{table}
                """
            ).format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                geom=sql.Identifier(column),
            )
        )
        row = cur.fetchone()
        return dict(row) if row else {}


def line_length_stats(conn: psycopg.Connection, schema: str, table: str, column: str) -> dict[str, Any]:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL(
                """
                SELECT
                    round((sum(ST_Length({geom}::geography)) / 1000.0)::numeric, 3) AS total_km,
                    round((avg(ST_Length({geom}::geography)))::numeric, 3) AS avg_m
                FROM {schema}.{table}
                WHERE {geom} IS NOT NULL
                """
            ).format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                geom=sql.Identifier(column),
            )
        )
        row = cur.fetchone()
        return dict(row) if row else {}


def voltage_distribution(conn: psycopg.Connection, schema: str, table: str, geom_column: str | None) -> list[dict[str, Any]]:
    if not column_exists(conn, schema, table, "idVoltage") or not relation_exists(conn, CLASSIFIER_SCHEMA, "Voltages"):
        return []

    length_sql = sql.SQL("NULL::numeric AS total_km")
    if geom_column:
        length_sql = sql.SQL("round((sum(ST_Length(t.{geom}::geography)) / 1000.0)::numeric, 3) AS total_km").format(
            geom=sql.Identifier(geom_column)
        )

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL(
                """
                SELECT
                    t."idVoltage",
                    v."Name" AS voltage_name,
                    v."Description" AS voltage_description,
                    count(*) AS rows_total,
                    {length_sql}
                FROM {schema}.{table} AS t
                LEFT JOIN {classifier_schema}."Voltages" AS v
                  ON v.id = t."idVoltage"
                GROUP BY t."idVoltage", v."Name", v."Description"
                ORDER BY v."Name" NULLS LAST, t."idVoltage" NULLS LAST
                """
            ).format(
                length_sql=length_sql,
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                classifier_schema=sql.Identifier(CLASSIFIER_SCHEMA),
            )
        )
        return [dict(row) for row in cur.fetchall()]


def table_comment(conn: psycopg.Connection, schema: str, table: str) -> str | None:
    return fetch_value(
        conn,
        """
        SELECT obj_description(c.oid)
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        WHERE n.nspname = %s AND c.relname = %s
        """,
        (schema, table),
    )


def column_comments(conn: psycopg.Connection, schema: str, table: str) -> dict[str, str]:
    rows = fetch_all(
        conn,
        """
        SELECT a.attname, col_description(c.oid, a.attnum) AS comment
        FROM pg_class c
        JOIN pg_namespace n ON n.oid = c.relnamespace
        JOIN pg_attribute a ON a.attrelid = c.oid
        WHERE n.nspname = %s
          AND c.relname = %s
          AND a.attnum > 0
          AND NOT a.attisdropped
          AND col_description(c.oid, a.attnum) IS NOT NULL
        ORDER BY a.attnum
        """,
        (schema, table),
    )
    return {str(row["attname"]): str(row["comment"]) for row in rows}


def indexes(conn: psycopg.Connection, schema: str, table: str) -> list[dict[str, Any]]:
    return fetch_all(
        conn,
        """
        SELECT indexname, indexdef
        FROM pg_indexes
        WHERE schemaname = %s AND tablename = %s
        ORDER BY indexname
        """,
        (schema, table),
    )


def classifier_preview(conn: psycopg.Connection, table: str, limit: int = 5) -> list[dict[str, Any]]:
    cols = table_columns(conn, CLASSIFIER_SCHEMA, table)
    if not cols:
        return []
    selected_cols = [c["column_name"] for c in cols if c["data_type"] not in ("bytea",)]
    selected_cols = selected_cols[:6]
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL("SELECT {} FROM {}.{} LIMIT {}").format(
                sql.SQL(", ").join(sql.Identifier(str(c)) for c in selected_cols),
                sql.Identifier(CLASSIFIER_SCHEMA),
                sql.Identifier(table),
                sql.Literal(limit),
            )
        )
        return [dict(row) for row in cur.fetchall()]


def format_md_value(value: Any, max_len: int = 80) -> str:
    if value is None:
        return ""
    text = str(value).replace("\n", " ").replace("|", "\\|")
    return text if len(text) <= max_len else text[: max_len - 3] + "..."


def top_values(conn: psycopg.Connection, schema: str, table: str, column: str, limit: int = 5) -> str:
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL(
                """
                SELECT {column}::text AS value, count(*) AS rows_total
                FROM {schema}.{table}
                WHERE {column} IS NOT NULL
                GROUP BY {column}
                ORDER BY count(*) DESC, {column}::text
                LIMIT {limit}
                """
            ).format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                column=sql.Identifier(column),
                limit=sql.Literal(limit),
            )
        )
        rows = cur.fetchall()
    return ", ".join(f"{format_md_value(row['value'], 40)} ({row['rows_total']})" for row in rows)


def scalar_column_stats(conn: psycopg.Connection, schema: str, table: str, column: str, data_type: str) -> dict[str, Any]:
    detail_sql = sql.SQL("'' AS details")
    if data_type in NUMERIC_TYPES or data_type in DATE_TYPES:
        detail_sql = sql.SQL("concat('min=', min({column})::text, ', max=', max({column})::text) AS details").format(
            column=sql.Identifier(column)
        )
    elif data_type in TEXT_TYPES:
        detail_sql = sql.SQL(
            "concat('min len=', min(length({column})), ', max len=', max(length({column}))) AS details"
        ).format(column=sql.Identifier(column))
    elif data_type == "boolean":
        detail_sql = sql.SQL(
            "concat('true=', count(*) FILTER (WHERE {column} IS TRUE), ', false=', count(*) FILTER (WHERE {column} IS FALSE)) AS details"
        ).format(column=sql.Identifier(column))

    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL(
                """
                SELECT
                    count(*) AS rows_total,
                    count({column}) AS filled,
                    count(*) - count({column}) AS empty,
                    count(DISTINCT {column}) AS distinct_values,
                    {detail_sql}
                FROM {schema}.{table}
                """
            ).format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                column=sql.Identifier(column),
                detail_sql=detail_sql,
            )
        )
        row = cur.fetchone()
        return dict(row) if row else {}


def classifier_key_columns(cols: list[dict[str, Any]]) -> list[str]:
    result = []
    for col in cols:
        name = str(col["column_name"])
        lower_name = name.lower()
        data_type = str(col["data_type"])
        if data_type not in NUMERIC_TYPES:
            continue
        if lower_name in {"id", "ideis", "tid", "value", "typecodeid"} or lower_name.startswith("id"):
            result.append(name)
    return result


def classifier_match_coverage(
    conn: psycopg.Connection,
    schema: str,
    table: str,
    column: str,
    classifier_table: str,
    key_column: str,
) -> tuple[int, int]:
    if not relation_exists(conn, CLASSIFIER_SCHEMA, classifier_table) or not column_exists(
        conn, CLASSIFIER_SCHEMA, classifier_table, key_column
    ):
        return 0, 0
    with conn.cursor(row_factory=dict_row) as cur:
        cur.execute(
            sql.SQL(
                """
                WITH target_values AS (
                    SELECT {target_column}::text AS value
                    FROM {schema}.{table}
                    WHERE {target_column} IS NOT NULL
                ),
                classifier_values AS (
                    SELECT DISTINCT {key_column}::text AS value
                    FROM {classifier_schema}.{classifier_table}
                    WHERE {key_column} IS NOT NULL
                )
                SELECT
                    count(*) AS checked_rows,
                    count(*) FILTER (WHERE classifier_values.value IS NOT NULL) AS matched_rows
                FROM target_values
                LEFT JOIN classifier_values
                  ON classifier_values.value = target_values.value
                """
            ).format(
                schema=sql.Identifier(schema),
                table=sql.Identifier(table),
                target_column=sql.Identifier(column),
                classifier_schema=sql.Identifier(CLASSIFIER_SCHEMA),
                classifier_table=sql.Identifier(classifier_table),
                key_column=sql.Identifier(key_column),
            )
        )
        row = cur.fetchone()
    return int(row["checked_rows"] or 0), int(row["matched_rows"] or 0)


def classifier_candidate(
    conn: psycopg.Connection,
    schema: str,
    table: str,
    column: str,
    classifier_tables: list[dict[str, Any]],
) -> str:
    lower_column = column.lower()
    if lower_column == "id" or not (lower_column.startswith("id") or lower_column in {"marka", "sety"}):
        return ""

    preferred = PREFERRED_CLASSIFIER_KEYS.get(lower_column)
    if preferred:
        classifier_table, key_column = preferred
        checked, matched = classifier_match_coverage(conn, schema, table, column, classifier_table, key_column)
        if checked and matched:
            coverage = matched / checked
            return f"{CLASSIFIER_SCHEMA}.{classifier_table}.{key_column} ({coverage:.0%}, {matched}/{checked})"
        return ""

    return ""


def field_profile_rows(
    conn: psycopg.Connection,
    schema: str,
    table: str,
    classifier_tables: list[dict[str, Any]],
) -> list[list[Any]]:
    rows = []
    pks = set(primary_keys(conn, schema, table))
    for col in table_columns(conn, schema, table):
        column = str(col["column_name"])
        data_type = str(col["data_type"])
        type_name = str(col["udt_name"]) if data_type == "USER-DEFINED" else data_type

        if type_name == "geometry":
            with conn.cursor(row_factory=dict_row) as cur:
                cur.execute(
                    sql.SQL(
                        """
                        SELECT
                            count({column}) AS filled,
                            count(*) - count({column}) AS empty
                        FROM {schema}.{table}
                        """
                    ).format(
                        schema=sql.Identifier(schema),
                        table=sql.Identifier(table),
                        column=sql.Identifier(column),
                    )
                )
                stats = dict(cur.fetchone())
            rows.append(
                [
                    column,
                    type_name,
                    stats.get("filled"),
                    stats.get("empty"),
                    "",
                    "пространственное поле, см. раздел `Геометрия`",
                    "",
                    "",
                ]
            )
            continue

        stats = scalar_column_stats(conn, schema, table, column, data_type)
        details = stats.get("details") or ""
        distinct_values = stats.get("distinct_values")
        note = []
        if column in pks:
            note.append("первичный ключ")
        if stats.get("empty") == 0:
            note.append("заполнено полностью")
        elif stats.get("filled") == 0:
            note.append("поле пустое")
        else:
            total = int(stats.get("rows_total") or 0)
            filled = int(stats.get("filled") or 0)
            if total:
                note.append(f"заполнено {filled / total:.0%}")
        if details:
            note.append(details)

        rows.append(
            [
                column,
                type_name,
                stats.get("filled"),
                stats.get("empty"),
                distinct_values,
                "; ".join(note),
                top_values(conn, schema, table, column),
                classifier_candidate(conn, schema, table, column, classifier_tables),
            ]
        )
    return rows


def md_table(headers: list[str], rows: list[list[Any]]) -> list[str]:
    if not rows:
        return ["_Нет данных._"]
    out = ["| " + " | ".join(headers) + " |", "| " + " | ".join(["---"] * len(headers)) + " |"]
    for row in rows:
        out.append("| " + " | ".join(format_md_value(v) for v in row) + " |")
    return out


def write_reports(conn: psycopg.Connection) -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    server_version = fetch_value(conn, "SELECT version()")
    current_database = fetch_value(conn, "SELECT current_database()")
    current_user = fetch_value(conn, "SELECT current_user")
    postgis_version = fetch_value(conn, "SELECT PostGIS_Full_Version()")
    schemas = fetch_all(
        conn,
        """
        SELECT schema_name
        FROM information_schema.schemata
        WHERE schema_name NOT IN ('information_schema', 'pg_catalog')
          AND schema_name NOT LIKE 'pg_toast%%'
          AND schema_name NOT LIKE 'pg_temp%%'
        ORDER BY schema_name
        """,
    )
    table_counts = fetch_all(
        conn,
        """
        SELECT table_schema, count(*) AS table_count
        FROM information_schema.tables
        WHERE table_type = 'BASE TABLE'
          AND table_schema NOT IN ('information_schema', 'pg_catalog')
          AND table_schema NOT LIKE 'pg_toast%%'
        GROUP BY table_schema
        ORDER BY table_schema
        """,
    )
    all_network_tables = fetch_all(
        conn,
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = %s AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """,
        (TARGET_SCHEMA,),
    )
    classifier_tables = fetch_all(
        conn,
        """
        SELECT table_name
        FROM information_schema.tables
        WHERE table_schema = %s AND table_type = 'BASE TABLE'
        ORDER BY table_name
        """,
        (CLASSIFIER_SCHEMA,),
    )

    analysis: list[str] = [
        "# Анализ базы данных PostGIS U10",
        "",
        f"Дата формирования: {generated_at}",
        "",
        "## Подключение и окружение",
        "",
        *md_table(
            ["Параметр", "Значение"],
            [
                ["Хост", CONNECTION["host"]],
                ["Порт", CONNECTION["port"]],
                ["База данных", current_database],
                ["Пользователь", current_user],
                ["PostgreSQL", server_version],
                ["PostGIS", postgis_version],
            ],
        ),
        "",
        "## Схемы и количество таблиц",
        "",
        *md_table(["Схема", "Таблиц"], [[r["table_schema"], r["table_count"]] for r in table_counts]),
        "",
        "Найденные пользовательские схемы: " + ", ".join(str(r["schema_name"]) for r in schemas) + ".",
        "",
        "## Основные таблицы кабельных линий и подстанций",
        "",
    ]

    target_summary: list[list[Any]] = []
    for table in TARGET_TABLES:
        count = exact_count(conn, TARGET_SCHEMA, table)
        geoms = geometry_columns(conn, TARGET_SCHEMA, table)
        target_summary.append(
            [
                f"{TARGET_SCHEMA}.{table}",
                NETWORK_TABLE_DESCRIPTIONS.get(table, ""),
                "есть" if count is not None else "нет",
                count,
                ", ".join(f"{g['f_geometry_column']} ({g['type']}, SRID {g['srid']})" for g in geoms) or "-",
                table_comment(conn, TARGET_SCHEMA, table) or "",
            ]
        )
    analysis.extend(md_table(["Таблица", "Описание объекта", "Статус", "Строк", "Геометрия", "Комментарий"], target_summary))
    analysis.extend(["", "## Детализация целевых таблиц", ""])

    for table in TARGET_TABLES:
        analysis.extend([f"### {TARGET_SCHEMA}.{table}", ""])
        if not relation_exists(conn, TARGET_SCHEMA, table):
            analysis.extend(["Таблица не найдена.", ""])
            continue

        pks = primary_keys(conn, TARGET_SCHEMA, table)
        fks = foreign_keys(conn, TARGET_SCHEMA, table)
        comments = column_comments(conn, TARGET_SCHEMA, table)
        geoms = geometry_columns(conn, TARGET_SCHEMA, table)

        analysis.extend(
            [
                f"Строк: {exact_count(conn, TARGET_SCHEMA, table)}",
                f"Первичный ключ: {', '.join(pks) if pks else 'не найден'}",
                "",
                "Колонки:",
                "",
            ]
        )
        analysis.extend(
            md_table(
                ["#", "Колонка", "Тип", "Nullable", "Default", "Комментарий"],
                [
                    [
                        c["ordinal_position"],
                        c["column_name"],
                        c["udt_name"] if c["data_type"] == "USER-DEFINED" else c["data_type"],
                        c["is_nullable"],
                        c["column_default"] or "",
                        comments.get(str(c["column_name"]), ""),
                    ]
                    for c in table_columns(conn, TARGET_SCHEMA, table)
                ],
            )
        )
        analysis.extend(["", "Профиль и возможный смысл полей:", ""])
        analysis.extend(
            md_table(
                ["Поле", "Тип", "Заполнено", "Пусто", "Уникальных", "Наблюдение", "Частые значения", "Возможный справочник"],
                field_profile_rows(conn, TARGET_SCHEMA, table, classifier_tables),
            )
        )
        analysis.extend(["", "Связи с другими таблицами:", ""])
        analysis.extend(
            md_table(
                ["Ограничение", "Колонка", "Связанная таблица", "Связанная колонка"],
                [
                    [
                        fk["constraint_name"],
                        fk["column_name"],
                        f"{fk['foreign_table_schema']}.{fk['foreign_table_name']}",
                        fk["foreign_column_name"],
                    ]
                    for fk in fks
                ],
            )
        )
        analysis.extend(["", "Индексы:", ""])
        analysis.extend(md_table(["Индекс", "Определение"], [[i["indexname"], i["indexdef"]] for i in indexes(conn, TARGET_SCHEMA, table)]))
        analysis.extend(["", "Геометрия:", ""])
        geom_rows: list[list[Any]] = []
        for geom in geoms:
            stats = geometry_stats(conn, TARGET_SCHEMA, table, str(geom["f_geometry_column"]))
            length_stats = {}
            if str(geom["type"]).upper() in {"LINESTRING", "MULTILINESTRING", "GEOMETRY"}:
                try:
                    length_stats = line_length_stats(conn, TARGET_SCHEMA, table, str(geom["f_geometry_column"]))
                except Exception as exc:
                    length_stats = {"total_km": f"ошибка расчета: {exc}", "avg_m": ""}
            geom_rows.append(
                [
                    geom["f_geometry_column"],
                    geom["type"],
                    geom["srid"],
                    stats.get("geometry_filled"),
                    stats.get("invalid_geometry"),
                    stats.get("extent"),
                    stats.get("geometry_types"),
                    length_stats.get("total_km", ""),
                    length_stats.get("avg_m", ""),
                ]
            )
        analysis.extend(
            md_table(
                ["Колонка", "Тип", "SRID", "Заполнено", "Невалидных", "Extent", "Факт. типы", "Сумма, км", "Средняя, м"],
                geom_rows,
            )
        )
        if table.startswith("LineCable"):
            geom_column = str(geoms[0]["f_geometry_column"]) if geoms else None
            voltage_rows = voltage_distribution(conn, TARGET_SCHEMA, table, geom_column)
            analysis.extend(["", "Распределение кабелей по напряжению (`idVoltage`):", ""])
            analysis.extend(
                md_table(
                    ["idVoltage", "Напряжение", "Описание", "Строк", "Сумма, км"],
                    [
                        [
                            row["idVoltage"],
                            row["voltage_name"],
                            row["voltage_description"],
                            row["rows_total"],
                            row["total_km"],
                        ]
                        for row in voltage_rows
                    ],
                )
            )
        analysis.append("")

    analysis.extend(["## Остальные элементы электросетей в схеме NetworkElectric", ""])
    network_rows = []
    for row in all_network_tables:
        table = str(row["table_name"])
        if table in TARGET_TABLES:
            continue
        geoms = geometry_columns(conn, TARGET_SCHEMA, table)
        network_rows.append(
            [
                table,
                NETWORK_TABLE_DESCRIPTIONS.get(table, ""),
                exact_count(conn, TARGET_SCHEMA, table),
                ", ".join(f"{g['f_geometry_column']} ({g['type']}, SRID {g['srid']})" for g in geoms) or "-",
                table_comment(conn, TARGET_SCHEMA, table) or "",
            ]
        )
    analysis.extend(md_table(["Таблица", "Описание объекта", "Строк", "Геометрия", "Комментарий"], network_rows))
    analysis.extend(["", "## Классификаторы в схеме Classifier", ""])

    classifier_rows = []
    for row in classifier_tables:
        table = str(row["table_name"])
        cols = table_columns(conn, CLASSIFIER_SCHEMA, table)
        classifier_rows.append(
            [
                table,
                exact_count(conn, CLASSIFIER_SCHEMA, table),
                ", ".join(str(c["column_name"]) for c in cols[:8]),
                table_comment(conn, CLASSIFIER_SCHEMA, table) or "",
            ]
        )
    analysis.extend(md_table(["Таблица", "Строк", "Основные колонки", "Комментарий"], classifier_rows))
    analysis.extend(["", "## Примеры записей классификаторов", ""])
    for row in classifier_tables[:20]:
        table = str(row["table_name"])
        analysis.extend([f"### {CLASSIFIER_SCHEMA}.{table}", ""])
        preview = classifier_preview(conn, table)
        if preview:
            headers = list(preview[0].keys())
            analysis.extend(md_table(headers, [[item.get(h) for h in headers] for item in preview]))
        else:
            analysis.append("_Нет данных._")
        analysis.append("")

    analysis.extend(
        [
            "## Выводы",
            "",
            "- База доступна для чтения, PostGIS установлен и отвечает на пространственные функции.",
            f"- Основной анализ выполнен по схеме `{TARGET_SCHEMA}` и классификаторам `{CLASSIFIER_SCHEMA}`.",
            "- Для кабельных линий дополнительно рассчитаны заполненность геометрии, невалидные геометрии, охват координат и длины в километрах, если геометрия допускает приведение к geography.",
            "- Поле `idVoltage` в кабельных линиях трактуется как напряжение кабеля и сопоставляется с классификатором `Classifier.Voltages`.",
            "- Связи с классификаторами и другими объектами отражены через внешние ключи там, где они явно заданы в базе.",
        ]
    )

    commands = [
        "# Команды, использованные при анализе PostGIS U10",
        "",
        f"Дата формирования: {generated_at}",
        "",
        "## Фактические команды терминала",
        "",
        "```powershell",
        "Get-Location; Get-ChildItem -Force",
        "psql --version",
        "git status --short",
        "python --version",
        "py --version",
        "cmd /c dir",
        "python -c \"import importlib.util; print('psycopg', importlib.util.find_spec('psycopg') is not None); print('psycopg2', importlib.util.find_spec('psycopg2') is not None); print('sqlalchemy', importlib.util.find_spec('sqlalchemy') is not None)\"",
        "python -m venv .venv && .\\.venv\\Scripts\\python.exe -m pip install --upgrade pip && .\\.venv\\Scripts\\python.exe -m pip install \"psycopg[binary]\"",
        "python -m venv .venv; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; .\\.venv\\Scripts\\python.exe -m pip install --upgrade pip; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; .\\.venv\\Scripts\\python.exe -m pip install \"psycopg[binary]\"",
        ".\\.venv\\Scripts\\python.exe analyze_postgis.py",
        "```",
        "",
        "## Подготовка окружения",
        "",
        "```powershell",
        "python --version",
        "py --version",
        "python -m venv .venv",
        ".\\.venv\\Scripts\\python.exe -m pip install --upgrade pip",
        ".\\.venv\\Scripts\\python.exe -m pip install \"psycopg[binary]\"",
        "```",
        "",
        "## Проверка доступности штатных инструментов",
        "",
        "```powershell",
        "psql --version",
        "git status --short",
        "cmd /c dir",
        "```",
        "",
        "## Запуск анализа",
        "",
        "```powershell",
        ".\\.venv\\Scripts\\python.exe analyze_postgis.py",
        "```",
        "",
        "## Основные SQL-запросы",
        "",
        "```sql",
        "SELECT version();",
        "SELECT current_database();",
        "SELECT current_user;",
        "SELECT PostGIS_Full_Version();",
        "SELECT schema_name FROM information_schema.schemata;",
        "SELECT table_schema, count(*) FROM information_schema.tables GROUP BY table_schema;",
        "SELECT * FROM public.geometry_columns;",
        "SELECT count(*) FROM \"NetworkElectric\".\"LineCable\";",
        "SELECT count(*) FROM \"NetworkElectric\".\"LineCable6\";",
        "SELECT count(*) FROM \"NetworkElectric\".\"LineCable10\";",
        "SELECT count(*) FROM \"NetworkElectric\".\"SubStationN\";",
        "SELECT * FROM information_schema.columns WHERE table_schema = 'NetworkElectric';",
        "SELECT * FROM information_schema.table_constraints WHERE table_schema = 'NetworkElectric';",
        "SELECT * FROM pg_indexes WHERE schemaname = 'NetworkElectric';",
        "SELECT ST_Extent(geom), ST_IsValid(geom), ST_Length(geom::geography) FROM ...;",
        "SELECT t.\"idVoltage\", v.\"Name\", count(*), sum(ST_Length(t.geom::geography)) FROM \"NetworkElectric\".\"LineCable\" t LEFT JOIN \"Classifier\".\"Voltages\" v ON v.id = t.\"idVoltage\" GROUP BY t.\"idVoltage\", v.\"Name\";",
        "```",
        "",
        "## Примечания",
        "",
        "- `psql` не был найден в системном PATH, поэтому анализ выполнялся через Python-драйвер `psycopg` в локальном `.venv`.",
        "- Первая команда создания окружения с `&&` не выполнилась, потому что текущая версия PowerShell не поддержала этот разделитель. После этого использована совместимая последовательность с `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }`.",
        "- В отчет не включались команды, изменяющие данные в базе. Использовались только чтение системных каталогов и агрегирующие SELECT-запросы.",
        "- Пароль использован из исходного задания; в отчет он намеренно не записан.",
    ]

    ANALYSIS_REPORT.write_text("\n".join(analysis) + "\n", encoding="utf-8")
    COMMANDS_REPORT.write_text("\n".join(commands) + "\n", encoding="utf-8")


def main() -> None:
    with psycopg.connect(**CONNECTION) as conn:
        conn.execute("SET statement_timeout = '5min'")
        write_reports(conn)
    print(f"Created {ANALYSIS_REPORT}")
    print(f"Created {COMMANDS_REPORT}")


if __name__ == "__main__":
    main()
