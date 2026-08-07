# cable_terminus

Инструменты для анализа кабельных линий (КЛ) электросетей в PostGIS и выгрузки их конечных точек с привязкой к подстанциям и адресам OpenStreetMap.

Проект работает с базой PostgreSQL/PostGIS (схема `NetworkElectric`) и локальными копиями OSM-данных в БД.

## Возможности

- **Анализ БД** — структура таблиц, геометрия, статистика по кабельным линиям и подстанциям.
- **Выгрузка концов КЛ** — координаты начала/конца, ближайшие подстанции, адреса домов и энергообъекты OSM.
- **Инженерный CSV** — упрощённая таблица для работы в Excel (см. [docs/cable_line_engineer_csv.md](docs/cable_line_engineer_csv.md)).
- **Обновление OSM из Overpass** — загрузка адресных полигонов и энергетических объектов в локальную БД.

## Структура проекта

```
cable_terminus/
├── analyze_postgis.py                  # Анализ PostGIS-базы, отчёты в docs/
├── generate_cable_line_endpoints.py    # Выгрузка концов КЛ в exports/
├── update_osm_all_from_overpass.py     # Полное обновление OSMFresh (адреса + энергообъекты)
├── update_osm_fresh_from_overpass.py   # Обновление адресов OSM (MapObjectOSM)
├── update_osm_power_objects_from_overpass.py  # Обновление энергообъектов OSM
├── docs/                               # Документация и сгенерированные отчёты
└── exports/                            # CSV/JSON выгрузки (генерируются локально, не в git)
```

## Требования

- Python 3.10+
- PostgreSQL с PostGIS
- Доступ к БД с таблицами `NetworkElectric.LineCable*`, `SubStation*`, OSM-схемами

## Установка

```bash
python -m venv .venv
.venv\Scripts\activate          # Windows
pip install -r requirements.txt
```

## Подключение к БД

Параметры задаются переменными окружения (значения по умолчанию в скриптах — только для локальной разработки):

| Переменная   | Описание              |
|--------------|-----------------------|
| `PGHOST`     | Хост PostgreSQL       |
| `PGPORT`     | Порт (по умолчанию 5432) |
| `PGDATABASE` | Имя базы данных       |
| `PGUSER`     | Пользователь          |
| `PGPASSWORD` | Пароль                |

Пример (PowerShell):

```powershell
$env:PGHOST = "192.168.1.33"
$env:PGDATABASE = "U10"
$env:PGUSER = "postgres"
$env:PGPASSWORD = "your_password"
```

## Использование

### Анализ базы данных

```bash
python analyze_postgis.py
```

Результат: `docs/postgis_database_analysis.md`, `docs/postgis_analysis_commands.md`.

### Выгрузка концов кабельных линий

```bash
python generate_cable_line_endpoints.py
```

Результат (файлы создаются в `exports/`, в репозиторий не попадают):

| Файл | Описание |
|------|----------|
| `exports/cable_line_endpoints.csv` | Полная выгрузка (до 5 адресов на конец) |
| `exports/cable_line_engineer.csv` | Упрощённая выгрузка для инженера |
| `exports/cable_line_endpoints.json` | JSON-версия полной выгрузки |
| `exports/cable_line_geometry_diagnostics.csv` | Диагностика геометрии КЛ |
| `docs/cable_line_endpoints_generation.md` | Отчёт о последнем запуске |

Подробнее о логике: [docs/cable_line_endpoints_generation.md](docs/cable_line_endpoints_generation.md).

### Обновление OSM-данных из Overpass API

Полное пересоздание и заполнение таблиц `OSMFresh` (геометрия `MultiPolygon`, SRID 4326):

```bash
python update_osm_all_from_overpass.py
```

Заполняет:
- `OSMFresh.MapObjectOSM` — адреса по bbox кабельных линий
- `OSMFresh.MapObjectOSM_UlyanovskOblast` — адреса по области
- `OSMFresh.PowerObjectsOSM` — энергообъекты по области

Отдельные шаги:

```bash
python update_osm_fresh_from_overpass.py
python update_osm_power_objects_from_overpass.py
```

Дополнительные переменные: `OSM_AREA_NAME`, `OVERPASS_URL`, `OSM_FRESH_SCHEMA`, `OSM_POWER_SCHEMA`,
`OSM_SKIP_BBOX`, `OSM_SKIP_AREA`, `OSM_SKIP_POWER`.

Подробнее (таблицы, QGIS, что брать в endpoints): [docs/osm_fresh_guide.md](docs/osm_fresh_guide.md).

## Логика определения концов КЛ

1. Для каждой геометрии КЛ строятся точки начала и конца (`ST_LineMerge` / `ST_Dump`).
2. Для каждого конца ищется ближайшая подстанция из `SubStationN` / `SubStation` (точки).
3. Подбираются ближайшие адресные полигоны OSM и энергообъекты: расстояние до **края** полигона, не до центра.
4. По наименованию КЛ (маркеры ПС, ТП, РП и т.п.) уточняется, какой конец считается «станционным».

OSM в `OSMFresh` хранится как **`MultiPolygon`** (удобно для QGIS); отдельное точечное поле для поиска не нужно.

Контрольный радиус подстанций и поиска адресов по умолчанию — **100 м** (настраивается через `SUBSTATION_CONTROL_RADIUS_M`, `ADDRESS_SEARCH_RADIUS_M`).

## Документация

- [OSMFresh: обновление и использование](docs/osm_fresh_guide.md)
- [Описание инженерного CSV](docs/cable_line_engineer_csv.md)
- [Анализ PostGIS-базы](docs/postgis_database_analysis.md)
- [Обновление OSM адресов](docs/osm_fresh_update.md)
- [Обновление OSM энергообъектов](docs/osm_power_objects_update.md)


