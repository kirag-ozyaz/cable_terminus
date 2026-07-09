# Команды, использованные при анализе PostGIS U10

Дата формирования: 2026-07-09 01:19:44

## Фактические команды терминала

```powershell
Get-Location; Get-ChildItem -Force
psql --version
git status --short
python --version
py --version
cmd /c dir
python -c "import importlib.util; print('psycopg', importlib.util.find_spec('psycopg') is not None); print('psycopg2', importlib.util.find_spec('psycopg2') is not None); print('sqlalchemy', importlib.util.find_spec('sqlalchemy') is not None)"
python -m venv .venv && .\.venv\Scripts\python.exe -m pip install --upgrade pip && .\.venv\Scripts\python.exe -m pip install "psycopg[binary]"
python -m venv .venv; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; .\.venv\Scripts\python.exe -m pip install --upgrade pip; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }; .\.venv\Scripts\python.exe -m pip install "psycopg[binary]"
.\.venv\Scripts\python.exe analyze_postgis.py
```

## Подготовка окружения

```powershell
python --version
py --version
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install "psycopg[binary]"
```

## Проверка доступности штатных инструментов

```powershell
psql --version
git status --short
cmd /c dir
```

## Запуск анализа

```powershell
.\.venv\Scripts\python.exe analyze_postgis.py
```

## Основные SQL-запросы

```sql
SELECT version();
SELECT current_database();
SELECT current_user;
SELECT PostGIS_Full_Version();
SELECT schema_name FROM information_schema.schemata;
SELECT table_schema, count(*) FROM information_schema.tables GROUP BY table_schema;
SELECT * FROM public.geometry_columns;
SELECT count(*) FROM "NetworkElectric"."LineCable";
SELECT count(*) FROM "NetworkElectric"."LineCable6";
SELECT count(*) FROM "NetworkElectric"."LineCable10";
SELECT count(*) FROM "NetworkElectric"."SubStationN";
SELECT * FROM information_schema.columns WHERE table_schema = 'NetworkElectric';
SELECT * FROM information_schema.table_constraints WHERE table_schema = 'NetworkElectric';
SELECT * FROM pg_indexes WHERE schemaname = 'NetworkElectric';
SELECT ST_Extent(geom), ST_IsValid(geom), ST_Length(geom::geography) FROM ...;
SELECT t."idVoltage", v."Name", count(*), sum(ST_Length(t.geom::geography)) FROM "NetworkElectric"."LineCable" t LEFT JOIN "Classifier"."Voltages" v ON v.id = t."idVoltage" GROUP BY t."idVoltage", v."Name";
```

## Примечания

- `psql` не был найден в системном PATH, поэтому анализ выполнялся через Python-драйвер `psycopg` в локальном `.venv`.
- Первая команда создания окружения с `&&` не выполнилась, потому что текущая версия PowerShell не поддержала этот разделитель. После этого использована совместимая последовательность с `; if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }`.
- В отчет не включались команды, изменяющие данные в базе. Использовались только чтение системных каталогов и агрегирующие SELECT-запросы.
- Пароль использован из исходного задания; в отчет он намеренно не записан.
