# OSMFresh: обновление и использование

Локальные копии OSM в схеме `OSMFresh` для QGIS и привязки концов КЛ.  
`Sity.MapObjectOSM` скриптами Overpass **не изменяется**.

## Таблицы

| Таблица | Содержимое | Как заполняется |
|--------|------------|-----------------|
| `OSMFresh.MapObjectOSM` | Адреса/здания в bbox вокруг кабельных линий | Overpass, режим `bbox` |
| `OSMFresh.MapObjectOSM_UlyanovskOblast` | Адреса/здания по области | Overpass, режим `area` |
| `OSMFresh.PowerObjectsOSM` | ТП, ПС, РП и др. энергообъекты | Overpass по области |

Геометрия во всех таблицах: одно поле **`geom`** типа **`MultiPolygon`**, SRID **4326**.

Концепция:

- **QGIS** — один слой с полигонами (здания, площадки; бывшие OSM-node → квадрат ~1 м).
- **Поиск ближайшего здания/энергообъекта к концу КЛ** — по минимальному расстоянию до **края** полигона (`ST_Distance` / `ST_DWithin`), не до центра и не через отдельное точечное поле.
- Отдельное поле `geom_point` не используется: для привязки адреса достаточно расстояния до контура.

## Обновление и заполнение

Полный прогон (рекомендуется):

```bash
python update_osm_all_from_overpass.py
```

Создаёт/перезаполняет все три таблицы выше. Отчёт: `docs/osm_all_update.md`.

Отдельные скрипты (их не удалять — их вызывает «all»):

```bash
python update_osm_fresh_from_overpass.py          # одна адресная таблица
python update_osm_power_objects_from_overpass.py  # энергообъекты
```

### Переменные окружения

| Переменная | По умолчанию | Назначение |
|------------|--------------|------------|
| `OSM_AREA_NAME` | `Ульяновская область` | Область Overpass |
| `OSM_FRESH_SCHEMA` | `OSMFresh` | Схема адресов |
| `OSM_POWER_SCHEMA` | `OSMFresh` | Схема энергообъектов |
| `OSM_FRESH_TABLE` | `MapObjectOSM` | Таблица bbox-адресов |
| `OSM_AREA_TABLE` | `MapObjectOSM_UlyanovskOblast` | Таблица адресов по области |
| `OSM_POWER_TABLE` | `PowerObjectsOSM` | Таблица энергообъектов |
| `OVERPASS_URL` | `https://overpass-api.de/api/interpreter` | Endpoint Overpass |
| `OSM_SKIP_BBOX` | `0` | `1` — не обновлять bbox-адреса |
| `OSM_SKIP_AREA` | `0` | `1` — не обновлять адреса по области |
| `OSM_SKIP_POWER` | `0` | `1` — не обновлять энергообъекты |

Пример (только область + power):

```powershell
$env:OSM_SKIP_BBOX = "1"
python update_osm_all_from_overpass.py
```

## Что брать в `generate_cable_line_endpoints.py`

Скрипт ищет адреса в **одной** таблице (`OSM_SCHEMA` / `OSM_TABLE`) и энергообъекты в другой.

| Назначение | Рекомендация | Почему |
|------------|--------------|--------|
| Энергообъекты | `OSMFresh.PowerObjectsOSM` | Свежие данные; так уже по умолчанию |
| Адреса (основной вариант) | `OSMFresh.MapObjectOSM_UlyanovskOblast` | Актуальный OSM по всей области |
| Адреса (узкий вариант) | `OSMFresh.MapObjectOSM` | Только зона вокруг КЛ, быстрее |
| Адреса (наследие) | `Sity.MapObjectOSM` | Локальный контур; Overpass его не обновляет |

По умолчанию в endpoints: адреса из `OSMFresh.MapObjectOSM_UlyanovskOblast`, power из `OSMFresh.PowerObjectsOSM`.

Наследие `Sity.MapObjectOSM` (тоже MultiPolygon, Overpass его не трогает):

```powershell
$env:OSM_SCHEMA = "Sity"
$env:OSM_TABLE = "MapObjectOSM"
python generate_cable_line_endpoints.py
```

### OSMFresh или Sity — или оба?

- **OSMFresh** — основной источник: свежесть и пересборка из Overpass.
- **Sity** — если там лучше локальные поля (`Sity`, `streetName`, `House`) или есть ручные правки.
- Endpoints ходит только в одну адресную таблицу; для сравнения качества можно прогнать оба варианта по очереди.

## QGIS

После обновления переподключите слой (или обновите соединение PostGIS).  
Тип `MultiPolygon` в `geometry_columns` убирает ложное предупреждение DB Manager про «отсутствие записи в geometry_columns» (оно появлялось при общем типе `Geometry`).

## Связанные файлы

- Скрипт полного обновления: `update_osm_all_from_overpass.py`
- Отчёт последнего полного прогона: `docs/osm_all_update.md`
- Отчёт адресов: `docs/osm_fresh_update.md`
- Отчёт энергообъектов: `docs/osm_power_objects_update.md`
- Инженерный CSV: `docs/cable_line_engineer_csv.md`
