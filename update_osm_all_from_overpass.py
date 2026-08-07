"""Полное обновление и заполнение OSMFresh из Overpass.

Создаёт/перезаполняет:
  - OSMFresh.MapObjectOSM                  — адреса по bbox кабельных линий
  - OSMFresh.MapObjectOSM_UlyanovskOblast   — адреса по области
  - OSMFresh.PowerObjectsOSM               — энергообъекты по области

Геометрия во всех таблицах: MultiPolygon, SRID 4326 (QGIS + поиск до края полигона).

Запуск:
  python update_osm_all_from_overpass.py

Опционально через env:
  OSM_AREA_NAME, OSM_FRESH_SCHEMA, OSM_POWER_SCHEMA,
  OSM_SKIP_BBOX=1, OSM_SKIP_AREA=1, OSM_SKIP_POWER=1
"""

from __future__ import annotations

import datetime as dt
import os
import time
from pathlib import Path
from typing import Any

import update_osm_fresh_from_overpass as osm_addresses
import update_osm_power_objects_from_overpass as osm_power

DOCS_DIR = Path("docs")
REPORT_OUTPUT = DOCS_DIR / "osm_all_update.md"

SCHEMA = os.environ.get("OSM_FRESH_SCHEMA", "OSMFresh")
AREA_NAME = os.environ.get("OSM_AREA_NAME", "Ульяновская область")
AREA_TABLE = os.environ.get("OSM_AREA_TABLE", "MapObjectOSM_UlyanovskOblast")
BBOX_TABLE = os.environ.get("OSM_FRESH_TABLE", "MapObjectOSM")
POWER_SCHEMA = os.environ.get("OSM_POWER_SCHEMA", SCHEMA)
POWER_TABLE = os.environ.get("OSM_POWER_TABLE", "PowerObjectsOSM")

SKIP_BBOX = os.environ.get("OSM_SKIP_BBOX", "0") == "1"
SKIP_AREA = os.environ.get("OSM_SKIP_AREA", "0") == "1"
SKIP_POWER = os.environ.get("OSM_SKIP_POWER", "0") == "1"


def write_summary(results: list[dict[str, Any]], elapsed_s: float) -> Path:
    DOCS_DIR.mkdir(exist_ok=True)
    generated_at = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    lines = [
        "# Полное обновление OSM из Overpass",
        "",
        f"Дата формирования: {generated_at}",
        "",
        f"- Схема адресов: `{SCHEMA}`.",
        f"- Область: `{AREA_NAME}`.",
        f"- Геометрия: `MultiPolygon`, SRID 4326.",
        f"- Общее время: {elapsed_s:.1f} сек.",
        "",
        "## Таблицы",
        "",
    ]
    for item in results:
        lines.append(
            f"- `{item['schema']}.{item['table']}`: "
            f"элементов Overpass={item['downloaded']}, "
            f"вставлено={item['inserted']}, "
            f"время={item['elapsed_s']:.1f} сек."
        )
    lines.extend(
        [
            "",
            "Старые таблицы `Sity.*` и `NetworkElectric.*` не изменялись.",
            "",
        ]
    )
    REPORT_OUTPUT.write_text("\n".join(lines), encoding="utf-8")
    return REPORT_OUTPUT


def main() -> None:
    started = time.monotonic()
    results: list[dict[str, Any]] = []

    if not SKIP_BBOX:
        results.append(
            osm_addresses.run(
                schema=SCHEMA,
                table=BBOX_TABLE,
                query_mode="bbox",
                report_path=DOCS_DIR / "osm_fresh_update_bbox.md",
            )
        )
    else:
        print(f"Skip {SCHEMA}.{BBOX_TABLE} (OSM_SKIP_BBOX=1)")

    if not SKIP_AREA:
        results.append(
            osm_addresses.run(
                schema=SCHEMA,
                table=AREA_TABLE,
                query_mode="area",
                area_name=AREA_NAME,
                report_path=DOCS_DIR / "osm_fresh_update.md",
            )
        )
    else:
        print(f"Skip {SCHEMA}.{AREA_TABLE} (OSM_SKIP_AREA=1)")

    if not SKIP_POWER:
        results.append(
            osm_power.run(
                schema=POWER_SCHEMA,
                table=POWER_TABLE,
                area_name=AREA_NAME,
                report_path=DOCS_DIR / "osm_power_objects_update.md",
            )
        )
    else:
        print(f"Skip {POWER_SCHEMA}.{POWER_TABLE} (OSM_SKIP_POWER=1)")

    if not results:
        raise SystemExit("Нечего обновлять: все шаги пропущены через OSM_SKIP_*.")

    elapsed_s = time.monotonic() - started
    summary = write_summary(results, elapsed_s)
    print("---")
    print(f"OSM update finished in {elapsed_s:.1f}s")
    for item in results:
        print(f"  {item['schema']}.{item['table']}: {item['inserted']} rows")
    print(f"Summary: {summary}")


if __name__ == "__main__":
    main()
