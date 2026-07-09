# Анализ базы данных PostGIS U10

Дата формирования: 2026-07-09 01:19:44

## Подключение и окружение

| Параметр | Значение |
| --- | --- |
| Хост | 192.168.1.33 |
| Порт | 5432 |
| База данных | U10 |
| Пользователь | postgres |
| PostgreSQL | PostgreSQL 10.23 (Ubuntu 10.23-0ubuntu0.18.04.2+esm3) on x86_64-pc-linux-gnu,... |
| PostGIS | POSTGIS="2.4.4 r16526" PGSQL="100" GEOS="3.6.2-CAPI-1.10.2 4d2925d6" PROJ="Re... |

## Схемы и количество таблиц

| Схема | Таблиц |
| --- | --- |
| Classifier | 15 |
| Events | 3 |
| MeteringSystems | 8 |
| NetworkElectric | 8 |
| NetworkStreetLighting | 6 |
| ProjectsWorks | 8 |
| public | 2 |
| Sity | 8 |
| Temp | 14 |
| topology | 2 |

Найденные пользовательские схемы: Classifier, Events, MeteringSystems, NetworkElectric, NetworkStreetLighting, Population, ProjectsWorks, public, Sity, Temp, topology.

## Основные таблицы кабельных линий и подстанций

| Таблица | Описание объекта | Статус | Строк | Геометрия | Комментарий |
| --- | --- | --- | --- | --- | --- |
| NetworkElectric.LineCable | Кабельные линии 10кВ | есть | 1631 | geom (MULTILINESTRING, SRID 4326) |  |
| NetworkElectric.LineCable6 | Кабельные линии 6кВ | есть | 1496 | geom (MULTILINESTRING, SRID 4326) |  |
| NetworkElectric.LineCable04 | Кабельные линии <=0,4кВ | есть | 10470 | geom (MULTILINESTRING, SRID 4326) |  |
| NetworkElectric.SubStationN | Подстанции | есть | 1729 | geom (POINT, SRID 4326) |  |

## Детализация целевых таблиц

### NetworkElectric.LineCable

Строк: 1631
Первичный ключ: id

Колонки:

| # | Колонка | Тип | Nullable | Default | Комментарий |
| --- | --- | --- | --- | --- | --- |
| 1 | id | integer | NO | nextval('"NetworkElectric"."LineCable_id_seq"'::regclass) |  |
| 2 | Name | character varying | NO |  |  |
| 3 | Description | character varying | YES |  |  |
| 4 | geom | geometry | YES |  |  |
| 5 | idVoltage | integer | YES |  |  |
| 6 | Lenght | integer | YES |  | Длина |
| 7 | idOwnership | integer | YES |  | Принадлежность сетей |
| 8 | idSchmObj | integer | YES |  | Идентификатор схемы |
| 9 | Marka | integer | YES |  | Марка кабеля |
| 10 | idOwner | smallint | YES |  | Владелец объекта |
| 11 | isProject | boolean | YES |  |  |

Профиль и возможный смысл полей:

| Поле | Тип | Заполнено | Пусто | Уникальных | Наблюдение | Частые значения | Возможный справочник |
| --- | --- | --- | --- | --- | --- | --- | --- |
| id | integer | 1631 | 0 | 1631 | первичный ключ; заполнено полностью; min=23, max=1985 | 1000 (1), 1001 (1), 1002 (1), 1003 (1), 1004 (1) |  |
| Name | character varying | 1631 | 0 | 1586 | заполнено полностью; min len=8, max len=71 | КЛ-10 кВ от Кордиант до ПС «Юбилейная... (6), КЛ-10 кВ от РП-10 яч. до ТП- яч... |  |
| Description | character varying | 65 | 1566 | 35 | заполнено 4%; min len=0, max len=37 | Документов нет (12), кабель А (8), кабель Б (6),  (2), 1 (2) |  |
| geom | geometry | 1631 | 0 |  | пространственное поле, см. раздел `Геометрия` |  |  |
| idVoltage | integer | 1595 | 36 | 2 | заполнено 98%; min=3, max=4 | 4 (1585), 3 (10) | Classifier.Voltages.id (100%, 1595/1595) |
| Lenght | integer | 1354 | 277 | 381 | заполнено 83%; min=10, max=12345 | 400 (47), 200 (33), 500 (28), 250 (25), 300 (24) |  |
| idOwnership | integer | 1591 | 40 | 4 | заполнено 98%; min=1, max=4 | 1 (1197), 2 (383), 4 (8), 3 (3) | Classifier.BalanceOwnershipSheet.id (100%, 1591/1591) |
| idSchmObj | integer | 5 | 1626 | 4 | заполнено 0%; min=-2147483647, max=12345 | -2147483647 (2), 1 (1), 12345 (1), 310 (1) |  |
| Marka | integer | 1373 | 258 | 84 | заполнено 84%; min=156, max=3220 | 823 (328), 517 (118), 822 (118), 826 (112), 516 (105) | Classifier.Cable.idEIS (100%, 1373/1373) |
| idOwner | smallint | 1125 | 506 | 2 | заполнено 69%; min=1, max=5 | 1 (1118), 5 (7) |  |
| isProject | boolean | 75 | 1556 | 1 | заполнено 5%; true=0, false=75 | false (75) |  |

Связи с другими таблицами:

_Нет данных._

Индексы:

| Индекс | Определение |
| --- | --- |
| LineCable_pkey | CREATE UNIQUE INDEX "LineCable_pkey" ON "NetworkElectric"."LineCable" USING b... |
| sidx_LineCable_geom | CREATE INDEX "sidx_LineCable_geom" ON "NetworkElectric"."LineCable" USING gis... |

Геометрия:

| Колонка | Тип | SRID | Заполнено | Невалидных | Extent | Факт. типы | Сумма, км | Средняя, м |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| geom | MULTILINESTRING | 4326 | 1631 | 0 | BOX(48.230752453452 54.2837303614035,48.7901055928548 54.4545781803337) | ['MULTILINESTRING'] | 903.833 | 554.159 |

Распределение кабелей по напряжению (`idVoltage`):

| idVoltage | Напряжение | Описание | Строк | Сумма, км |
| --- | --- | --- | --- | --- |
| 3 | 6.0 | 6 | 10 | 2.496 |
| 4 | 10.0 | 10 | 1585 | 893.511 |
|  |  |  | 36 | 7.826 |

### NetworkElectric.LineCable6

Строк: 1496
Первичный ключ: id

Колонки:

| # | Колонка | Тип | Nullable | Default | Комментарий |
| --- | --- | --- | --- | --- | --- |
| 1 | id | integer | NO | nextval('"NetworkElectric"."LineCable6_id_seq"'::regclass) |  |
| 2 | Name | character varying | NO |  |  |
| 3 | Description | character varying | YES |  |  |
| 4 | idVoltage | integer | YES |  |  |
| 5 | Lenght | integer | YES |  | Длина |
| 6 | idOwnership | integer | YES |  | Принадлежность сетей |
| 7 | idSchmObj | integer | YES |  | Идентификатор схемы |
| 8 | geom | geometry | YES |  |  |
| 9 | Marka | integer | YES |  | Марка кабеля |
| 10 | idOwner | smallint | YES |  | Владелец объекта |
| 11 | isProject | boolean | YES |  |  |

Профиль и возможный смысл полей:

| Поле | Тип | Заполнено | Пусто | Уникальных | Наблюдение | Частые значения | Возможный справочник |
| --- | --- | --- | --- | --- | --- | --- | --- |
| id | integer | 1496 | 0 | 1496 | первичный ключ; заполнено полностью; min=1, max=1616 | 1 (1), 10 (1), 100 (1), 1000 (1), 1001 (1) |  |
| Name | character varying | 1496 | 0 | 1412 | заполнено полностью; min len=7, max len=86 | КЛ-6 кВ от Контактор яч. до ПС Центра... (4), КЛ-6 кВ от ТП-1431э яч. до РП-1... |  |
| Description | character varying | 140 | 1356 | 62 | заполнено 9%; min len=0, max len=40 | Документов нет (31), кабель А (23), кабель Б (23), Авиастар-ОПЭ (2), АПвПу-6-... |  |
| idVoltage | integer | 1474 | 22 | 3 | заполнено 99%; min=2, max=4 | 3 (1469), 4 (3), 2 (2) | Classifier.Voltages.id (100%, 1474/1474) |
| Lenght | integer | 1200 | 296 | 359 | заполнено 80%; min=6, max=4132 | 350 (31), 20 (25), 300 (25), 250 (23), 280 (20) |  |
| idOwnership | integer | 1490 | 6 | 4 | заполнено 100%; min=1, max=4 | 1 (1083), 2 (404), 3 (2), 4 (1) | Classifier.BalanceOwnershipSheet.id (100%, 1490/1490) |
| idSchmObj | integer | 1 | 1495 | 1 | заполнено 0%; min=260, max=260 | 260 (1) |  |
| geom | geometry | 1496 | 0 |  | пространственное поле, см. раздел `Геометрия` |  |  |
| Marka | integer | 1203 | 293 | 54 | заполнено 80%; min=504, max=3218 | 813 (372), 812 (155), 816 (132), 814 (87), 507 (76) | Classifier.Cable.idEIS (100%, 1203/1203) |
| idOwner | smallint | 1020 | 476 | 2 | заполнено 68%; min=1, max=5 | 1 (1016), 5 (4) |  |
| isProject | boolean | 79 | 1417 | 1 | заполнено 5%; true=0, false=79 | false (79) |  |

Связи с другими таблицами:

_Нет данных._

Индексы:

| Индекс | Определение |
| --- | --- |
| LineCable6_pkey | CREATE UNIQUE INDEX "LineCable6_pkey" ON "NetworkElectric"."LineCable6" USING... |
| sidx_LineCable6_geom | CREATE INDEX "sidx_LineCable6_geom" ON "NetworkElectric"."LineCable6" USING g... |

Геометрия:

| Колонка | Тип | SRID | Заполнено | Невалидных | Extent | Факт. типы | Сумма, км | Средняя, м |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| geom | MULTILINESTRING | 4326 | 1496 | 0 | BOX(48.2490317369403 54.2179938505578,48.5178452183587 54.3704522916483) | ['MULTILINESTRING'] | 831.306 | 555.686 |

Распределение кабелей по напряжению (`idVoltage`):

| idVoltage | Напряжение | Описание | Строк | Сумма, км |
| --- | --- | --- | --- | --- |
| 2 | 0.4 | 0,4 | 2 | 0.561 |
| 3 | 6.0 | 6 | 1469 | 825.561 |
| 4 | 10.0 | 10 | 3 | 0.413 |
|  |  |  | 22 | 4.771 |

### NetworkElectric.LineCable04

Строк: 10470
Первичный ключ: id

Колонки:

| # | Колонка | Тип | Nullable | Default | Комментарий |
| --- | --- | --- | --- | --- | --- |
| 1 | id | integer | NO | nextval('"NetworkElectric"."LineCable04_id_seq"'::regclass) |  |
| 2 | Name | character varying | NO |  |  |
| 3 | Description | character varying | YES |  |  |
| 4 | idVoltage | integer | YES |  |  |
| 5 | Lenght | integer | YES |  | Длина |
| 6 | idOwnership | integer | YES |  | Принадлежность сетей |
| 7 | idSchmObj | integer | YES |  | Идентификатор схемы |
| 8 | geom | geometry | YES |  |  |
| 9 | Marka | integer | YES |  | Марка кабеля |
| 10 | idOwner | smallint | YES |  | Владелец объекта |
| 11 | isProject | boolean | YES |  | Проектный |

Профиль и возможный смысл полей:

| Поле | Тип | Заполнено | Пусто | Уникальных | Наблюдение | Частые значения | Возможный справочник |
| --- | --- | --- | --- | --- | --- | --- | --- |
| id | integer | 10470 | 0 | 10470 | первичный ключ; заполнено полностью; min=3, max=11017 | 10 (1), 100 (1), 1000 (1), 10000 (1), 10001 (1) |  |
| Name | character varying | 10470 | 0 | 6300 | заполнено полностью; min len=1, max len=105 | к (76), КЛ-0,4 кВ от ТП руб. до ВРУ-0,4 кВ ж/д (58), КЛ 0,4 кВ (37), КЛ-0,4 к... |  |
| Description | character varying | 1442 | 9028 | 603 | заполнено 14%; min len=0, max len=71 | документов нет (68), данных нет (46), Документов нет (34), кабель АПВБ 3х50+1... |  |
| idVoltage | integer | 10188 | 282 | 4 | заполнено 97%; min=1, max=4 | 2 (10170), 1 (10), 3 (5), 4 (3) | Classifier.Voltages.id (100%, 10188/10188) |
| Lenght | integer | 6685 | 3785 | 308 | заполнено 64%; min=0, max=112120 | 100 (314), 80 (294), 70 (291), 60 (266), 120 (252) |  |
| idOwnership | integer | 10203 | 267 | 4 | заполнено 97%; min=1, max=4 | 1 (7016), 2 (3141), 3 (31), 4 (15) | Classifier.BalanceOwnershipSheet.id (100%, 10203/10203) |
| idSchmObj | integer | 0 | 10470 | 0 | поле пустое; min=, max= |  |  |
| geom | geometry | 10470 | 0 |  | пространственное поле, см. раздел `Геометрия` |  |  |
| Marka | integer | 5815 | 4655 | 352 | заполнено 56%; min=4, max=3205 | 2558 (489), 2860 (317), 2947 (144), 2557 (126), 2954 (122) | Classifier.Cable.idEIS (99%, 5767/5815) |
| idOwner | smallint | 4825 | 5645 | 2 | заполнено 46%; min=1, max=5 | 1 (4799), 5 (26) |  |
| isProject | boolean | 726 | 9744 | 1 | заполнено 7%; true=0, false=726 | false (726) |  |

Связи с другими таблицами:

_Нет данных._

Индексы:

| Индекс | Определение |
| --- | --- |
| LineCable04_pkey | CREATE UNIQUE INDEX "LineCable04_pkey" ON "NetworkElectric"."LineCable04" USI... |
| sidx_LineCable04_geom | CREATE INDEX "sidx_LineCable04_geom" ON "NetworkElectric"."LineCable04" USING... |

Геометрия:

| Колонка | Тип | SRID | Заполнено | Невалидных | Extent | Факт. типы | Сумма, км | Средняя, м |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| geom | MULTILINESTRING | 4326 | 10470 | 1 | BOX(48.201570019374 54.2156495850422,48.6632924094472 54.4076636804562) | ['MULTILINESTRING'] | 1159.408 | 110.736 |

Распределение кабелей по напряжению (`idVoltage`):

| idVoltage | Напряжение | Описание | Строк | Сумма, км |
| --- | --- | --- | --- | --- |
| 1 | 0.23 | 0,23 | 10 | 0.815 |
| 2 | 0.4 | 0,4 | 10170 | 1131.728 |
| 3 | 6.0 | 6 | 5 | 0.572 |
| 4 | 10.0 | 10 | 3 | 0.365 |
|  |  |  | 282 | 25.928 |

### NetworkElectric.SubStationN

Строк: 1729
Первичный ключ: id

Колонки:

| # | Колонка | Тип | Nullable | Default | Комментарий |
| --- | --- | --- | --- | --- | --- |
| 1 | id | integer | NO | nextval('"NetworkElectric"."SubStationN_id_seq"'::regclass) |  |
| 2 | Name | character varying | NO |  |  |
| 3 | Description | character varying | YES |  |  |
| 4 | Sety | integer | YES |  |  |
| 5 | idVoltage | integer | YES |  | Напряжение по высокой стороне |
| 6 | Picture | text | YES |  |  |
| 7 | idOwnership | integer | YES |  | Принадлежность объекта |
| 8 | idOwner | smallint | YES |  | Владелец объекта |
| 9 | idTypeObject | smallint | YES |  | Тип энерго объекта |
| 10 | idSchmObj | smallint | YES |  | Объект энергосхемы |
| 11 | isPrivateSecurityEnterprise | boolean | YES | false | Частное Охранное Предприятие |
| 12 | geom | geometry | YES |  |  |
| 13 | idVoltageNN | integer | YES |  | Напряжение по низкой стороне |
| 14 | isProject | boolean | YES |  |  |

Профиль и возможный смысл полей:

| Поле | Тип | Заполнено | Пусто | Уникальных | Наблюдение | Частые значения | Возможный справочник |
| --- | --- | --- | --- | --- | --- | --- | --- |
| id | integer | 1729 | 0 | 1729 | первичный ключ; заполнено полностью; min=6, max=1904 | 10 (1), 100 (1), 1000 (1), 1001 (1), 1002 (1) |  |
| Name | character varying | 1729 | 0 | 1710 | заполнено полностью; min len=2, max len=32 | ТП (3), Ктп-0 (2), КТП-10 (2), КТП-2 (2), КТП-4 (2) |  |
| Description | character varying | 1641 | 88 | 1498 | заполнено 95%; min len=0, max len=267 |  (64), запад нг (15), Запад (12), запад нг лента (3), СНТ Солнышко (3) |  |
| Sety | integer | 1724 | 5 | 6 | заполнено 100%; min=0, max=5 | 2 (449), 4 (413), 1 (386), 3 (377), 5 (63) | Classifier.Divisions.id (98%, 1688/1724) |
| idVoltage | integer | 1256 | 473 | 7 | заполнено 73%; min=1, max=17 | 4 (671), 3 (554), 15 (22), 2 (6), 1 (1) | Classifier.Voltages.id (100%, 1256/1256) |
| Picture | text | 2 | 1727 | 2 | заполнено 0%; min len=50, max len=51 | media/upload/u10/SubStationN/Picture/... (1), media/upload/u10/SubStation/Pic... |  |
| idOwnership | integer | 1318 | 411 | 4 | заполнено 76%; min=1, max=4 | 1 (922), 2 (331), 3 (63), 4 (2) | Classifier.BalanceOwnershipSheet.id (100%, 1318/1318) |
| idOwner | smallint | 888 | 841 | 2 | заполнено 51%; min=1, max=5 | 1 (887), 5 (1) |  |
| idTypeObject | smallint | 1727 | 2 | 6 | заполнено 100%; min=3, max=34 | 3 (1563), 4 (83), 5 (43), 6 (29), 10 (8) |  |
| idSchmObj | smallint | 0 | 1729 | 0 | поле пустое; min=, max= |  |  |
| isPrivateSecurityEnterprise | boolean | 1729 | 0 | 2 | заполнено полностью; true=95, false=1634 | false (1634), true (95) |  |
| geom | geometry | 1719 | 10 |  | пространственное поле, см. раздел `Геометрия` |  |  |
| idVoltageNN | integer | 1191 | 538 | 4 | заполнено 69%; min=1, max=4 | 2 (1169), 4 (10), 3 (7), 1 (5) | Classifier.Voltages.id (100%, 1191/1191) |
| isProject | boolean | 7 | 1722 | 2 | заполнено 0%; true=1, false=6 | false (6), true (1) |  |

Связи с другими таблицами:

_Нет данных._

Индексы:

| Индекс | Определение |
| --- | --- |
| SubStationN_idx | CREATE INDEX "SubStationN_idx" ON "NetworkElectric"."SubStationN" USING btree... |
| SubStationN_idx1 | CREATE INDEX "SubStationN_idx1" ON "NetworkElectric"."SubStationN" USING btre... |
| SubStationN_pkey | CREATE UNIQUE INDEX "SubStationN_pkey" ON "NetworkElectric"."SubStationN" USI... |
| idx_SubStationN_Sety | CREATE INDEX "idx_SubStationN_Sety" ON "NetworkElectric"."SubStationN" USING ... |
| sidx_SubStationN_geom | CREATE INDEX "sidx_SubStationN_geom" ON "NetworkElectric"."SubStationN" USING... |

Геометрия:

| Колонка | Тип | SRID | Заполнено | Невалидных | Extent | Факт. типы | Сумма, км | Средняя, м |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| geom | POINT | 4326 | 1719 | 0 | BOX(48.0839838687648 54.1172379366254,48.7908478456526 54.4539211484809) | ['POINT'] |  |  |

## Остальные элементы электросетей в схеме NetworkElectric

| Таблица | Описание объекта | Строк | Геометрия | Комментарий |
| --- | --- | --- | --- | --- |
| AirCable | Воздушные линии электропередачи | 56 | geom (MULTILINESTRING, SRID 4326) |  |
| OtherEquipment | Прочее оборудование электросетей | 13 | geom (POINT, SRID 4326) |  |
| PillarsAirCable | Опоры воздушных линий | 517 | geom (POINT, SRID 4326) |  |
| SubStation | Подстанции | 1651 | geom (POINT, SRID 4326) |  |

## Классификаторы в схеме Classifier

| Таблица | Строк | Основные колонки | Комментарий |
| --- | --- | --- | --- |
| BalanceOwnershipSheet | 4 | id, Name, NameSocr |  |
| Cable | 3220 | idEIS, CableMakeup, Wires, CrossSection, WiresAddl, CrossSectionAddl, WiresLi... |  |
| Cable2 | 3 | id, CableMakeup, Wires |  |
| CableUO | 223 | id, CableMakeup |  |
| ClassifierUO | 143 | id, idCaddy, Name, Group, idItem, SubType, SubGroup |  |
| Divisions | 5 | id, Name |  |
| tBrands | 2 | id, Name, Description, PartNumber |  |
| tR_Classifier | 44 | id, Name, isGroupBy, idGroupBy, Value, NameSocr, ValueEIS | классификатор |
| tR_KladrDoma | 126 | tid, Id, StreetId, Name, Korp, Socr, KladrCode, Index |  |
| tR_KladrObj | 91 | tid, Id, ParentId, Name, Socr, KladrCode, Index, GNINMB |  |
| tR_KladrSocr | 124 | tid, Id, Level, scname, SocrName |  |
| tR_KladrStreet | 1036 | tid, Id, KladrObjId, Name, Socr, KladrCode, Index, GNINMB |  |
| tSchm_ObjList | 2112 | id, Name, TypeCodeId, IdParent, idParentAddl, FullName, LevelVoltage, idSchmObj | Объекты схемы |
| TypeAlarms | 4 | id, Name, Description |  |
| Voltages | 7 | id, Name, Description, idEIS |  |

## Примеры записей классификаторов

### Classifier.BalanceOwnershipSheet

| id | Name | NameSocr |
| --- | --- | --- |
| 3 | Прочий |  |
| 4 | Балансово-абонентская |  |
| 1 | Балансовая |  |
| 2 | Абонентская | АБ |

### Classifier.Cable

| idEIS | CableMakeup | Wires | CrossSection | WiresAddl | CrossSectionAddl |
| --- | --- | --- | --- | --- | --- |
| 2 | АВВГ | 3 | 0.2 |  |  |
| 3 | Авпа | 3 | 4.0 |  |  |
| 5 | ЗИП | 2 | 0.2 |  |  |
| 15 | КРПТ | 3 | 35.0 | 1 | 16.0 |
| 16 | АВВГ | 3 | 2.0 |  |  |

### Classifier.Cable2

| id | CableMakeup | Wires |
| --- | --- | --- |
| 4 | 1 | 1 |
| 6 | асб 2х5 | 3 |
| 5 | АВВГ 1х3 |  |

### Classifier.CableUO

| id | CableMakeup |
| --- | --- |
| 1 | АВБбШв 4х25 |
| 2 | АВБбШв 3х35+1х25 |
| 3 | 3x16+1x25 |
| 4 | 3х25+54,6 |
| 5 | 2*25 |

### Classifier.ClassifierUO

| id | idCaddy | Name | Group | idItem | SubType |
| --- | --- | --- | --- | --- | --- |
| 157 |  | б/н | light_subtype | 0 |  |
| 158 |  | Ртутные | light_subtype | 1 |  |
| 84 |  |  "УльГЭС" | company | 1 |  |
| 85 |  |  "МРСК Волги" | company | 2 |  |
| 86 |  |  "Авиастар-ОПЭ" | company | 3 |  |

### Classifier.Divisions

| id | Name |
| --- | --- |
| 1 | Сетевой район №1 |
| 2 | Сетевой район №2 |
| 3 | Сетевой район №3 |
| 4 | Сетевой район №4 |
| 5 | Прочие организации |

### Classifier.tBrands

| id | Name | Description | PartNumber |
| --- | --- | --- | --- |
| 2 | Круглая | 1 | 1 |
| 8 | Квадратная |  |  |

### Classifier.tR_Classifier

| id | Name | isGroupBy | idGroupBy | Value | NameSocr |
| --- | --- | --- | --- | --- | --- |
| 21 | Районы | True |  |  |  |
| 18 | Ремонт | False | 17 | 1.00 |  |
| 19 | Раскопки | False | 17 | 2.00 |  |
| 17 | Типы событий в сетях | True |  |  |  |
| 20 | Авария | False | 17 | 3.00 |  |

### Classifier.tR_KladrDoma

| tid | Id | StreetId | Name | Korp | Socr |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | 419 | Ч(146-198),199-999 |  | ДОМ |
| 2 | 2 | 419 | Ч(20-140),Н(21-197) |  | ДОМ |
| 3 | 3 | 259 | 1-40 |  | ДОМ |
| 4 | 4 | 259 | 41-999 |  | ДОМ |
| 5 | 5 | 268 | Н(1-81),Ч(2-98) |  | ДОМ |

### Classifier.tR_KladrObj

| tid | Id | ParentId | Name | Socr | KladrCode |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 |  | РФ |  |  |
| 2 | 2 | 1 | Ульяновская | обл | 7300000000000 |
| 3 | 3 | 2 | Мелекесский | р-н | 7300900000000 |
| 4 | 4 | 2 | Николаевский | р-н | 7301000000000 |
| 5 | 5 | 2 | Новомалыклинский | р-н | 7301100000000 |

### Classifier.tR_KladrSocr

| tid | Id | Level | scname | SocrName |
| --- | --- | --- | --- | --- |
| 1 | 1 | 1 | АО | Автономный округ |
| 2 | 2 | 1 | Аобл | Автономная область |
| 3 | 3 | 1 | г | Город |
| 4 | 4 | 1 | край | Край |
| 5 | 5 | 1 | обл | Область |

### Classifier.tR_KladrStreet

| tid | Id | KladrObjId | Name | Socr | KladrCode |
| --- | --- | --- | --- | --- | --- |
| 1 | 1 | 24 | Тулайковское | ш | 73000001000089800 |
| 2 | 2 | 24 | Ясный | пер | 73000001000089900 |
| 3 | 3 | 24 | Королевская | ул | 73000001000090000 |
| 4 | 4 | 24 | Королевский | пер | 73000001000090100 |
| 5 | 5 | 24 | Новослободская | ул | 73000001000090200 |

### Classifier.tSchm_ObjList

| id | Name | TypeCodeId | IdParent | idParentAddl | FullName |
| --- | --- | --- | --- | --- | --- |
| 5481 | 4084 | 535 |  |  | ПС 10 кВ ПП-4084 |
| 5482 | 4085 | 535 |  |  | ПС 10 кВ ПП-4085 |
| 5483 | 4086 | 535 |  |  | ПС 10 кВ ПП-4086 |
| 5484 | 4087 | 535 |  |  | ПС 10 кВ ПП-4087 |
| 5485 | 4093 | 535 |  |  | ПС 10 кВ ПП-4093 |

### Classifier.TypeAlarms

| id | Name | Description |
| --- | --- | --- |
| 5 | Наряд на работу |  |
| 1 | Авария |  |
| 2 | Раскопки |  |
| 3 | Ремонт |  |

### Classifier.Voltages

| id | Name | Description | idEIS |
| --- | --- | --- | --- |
| 1 | 0.23 | 0,23 | 1139 |
| 2 | 0.4 | 0,4 | 1140 |
| 3 | 6.0 | 6 | 1144 |
| 4 | 10.0 | 10 | 1143 |
| 5 | 35.0 | 35 | 1142 |

## Выводы

- База доступна для чтения, PostGIS установлен и отвечает на пространственные функции.
- Основной анализ выполнен по схеме `NetworkElectric` и классификаторам `Classifier`.
- Для кабельных линий дополнительно рассчитаны заполненность геометрии, невалидные геометрии, охват координат и длины в километрах, если геометрия допускает приведение к geography.
- Поле `idVoltage` в кабельных линиях трактуется как напряжение кабеля и сопоставляется с классификатором `Classifier.Voltages`.
- Связи с классификаторами и другими объектами отражены через внешние ключи там, где они явно заданы в базе.
