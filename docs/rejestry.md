# Rejestry

Pięć rejestrów globalnych w `protocol/registry/`. Każdy jest jedynym miejscem,
w którym nadaje się numery danej kategorii, i każdy podlega tej samej zasadzie:
**identyfikator raz przydzielony nigdy nie zmienia znaczenia**. Wycofany wpis
pozostaje w rejestrze ze statusem `retired`.

## Wielkości fizyczne

Plik `registry/quantities.yaml`. Jeden globalny identyfikator wielkości,
używany **jednocześnie** jako:

- identyfikator kanału telemetrii (pole `OBJ` przy `FUNC = TELEMETRY`),
- identyfikator wielkości w segmentach `READ_SENSOR` (pole `qty`),
- argument komendy `READ_AVG` (pole `ARG`).

```
wartość_fizyczna = raw × scale
```

Wartość surowa jest zawsze liczbą całkowitą w kolejności little-endian.

!!! success "Skutek ujednolicenia"
    Przed ujednoliceniem identyfikator kanału i identyfikator wielkości były
    dwiema niezależnymi numeracjami — również **wewnątrz jednego urządzenia**.
    W MPSWP `VOC_INDEX` miał numer 0x04 jako kanał i 0x07 jako wielkość, a `IAQ`
    odpowiednio 0x06 i 0x0D. Po ujednoliceniu jest to ta sama liczba wszędzie.

### Wielkości środowiskowe i systemowe (0x01–0x1F)

| Id | Nazwa | Jedn. | Skala | Opis |
|---|---|---|---|---|
| `0x01` | `TEMP` | °C | 0,01 | temperatura powietrza lub płytki |
| `0x02` | `HUM` | %RH | 0,01 | wilgotność względna |
| `0x03` | `PRESS` | Pa | 1 | ciśnienie **stacyjne**, nieredukowane do poziomu morza |
| `0x04` | `VOC_INDEX` | idx | 1 | indeks lotnych związków organicznych (SGP41, 1–500) |
| `0x05` | `NOX_INDEX` | idx | 1 | indeks tlenków azotu (SGP41, 1–500) |
| `0x06` | `IAQ` | idx | 1 | wskaźnik jakości powietrza liczony z `GAS_RES` |
| `0x07` | `GAS_RES` | Ω | 1 | rezystancja czujnika gazu (BME680, surowa) |
| `0x08` | `VOC_RAW` | raw | 1 | surowy odczyt kanału VOC, przed algorytmem indeksu |
| `0x09` | `NOX_RAW` | raw | 1 | surowy odczyt kanału NOx, przed algorytmem indeksu |
| `0x0A` | `MCU_TEMP` | °C | 0,01 | temperatura złącza MCU |
| `0x0B` | `VDDA` | V | 0,001 | napięcie zasilania analogowego |
| `0x0C` | `VBAT` | V | 0,001 | napięcie pinu podtrzymania |
| `0x0D` | `LIGHTNING_DIST` | km | 1 | szacowany dystans do wyładowania (AS3935) |
| `0x0E` | `LIGHTNING_ENERGY` | raw | 1 | względna energia wyładowania |
| `0x10` | `UPTIME` | s | 1 | czas pracy od ostatniego resetu |
| `0x11` | `CPU_LOAD` | % | 0,01 | szacowane obciążenie rdzenia |
| `0x12` | `SUPPLY_VOLTAGE` | V | 0,001 | napięcie zasilania węzła na wejściu, za układem ochrony |
| `0x13` | `SUPPLY_CURRENT` | A | 1e-6 | prąd pobierany przez węzeł z linii zasilania |

!!! warning "Identyfikatory 0x01–0x06 są zablokowane"
    Numery te odpowiadają kanałom telemetrii nadawanym przez moduł zalany.
    Podstawą blokady jest **ciągłość danych historycznych** w plikach CSV
    rejestratora, a nie niemożność zmiany firmware — aplikację MPSWP da się
    wymienić przez bootloader CAN. Zmiana numeracji zerwałaby powiązanie
    z danymi zgromadzonymi przed migracją.

### Blok napięciowo-prądowy (0x20–0x3F)

| Zakres | Nazwa | Jedn. | Skala |
|---|---|---|---|
| `0x20`–`0x2F` | `VOLTAGE_CH0` … `VOLTAGE_CH15` | V | 0,001 |
| `0x30`–`0x33` | `CURRENT_CH0` … `CURRENT_CH3` | A | 0,001 |

### Radiometria (0x40–0x4F)

| Id | Nazwa | Jedn. | Skala | Opis |
|---|---|---|---|---|
| `0x40` | `DOSE_RATE` | µSv/h | 0,01 | moc dawki równoważnika promieniowania |
| `0x41` | `CPM` | 1/min | 1 | zliczenia na minutę, przed przelicznikiem tuby |
| `0x42` | `DOSE_ACC` | µSv | 0,01 | dawka skumulowana od ostatniego zerowania |
| `0x43` | `TUBE_HV` | V | 0,1 | napięcie anodowe tuby Geigera-Müllera |

### Nawigacja (0x50–0x5F)

| Id | Nazwa | Jedn. | Skala | Opis |
|---|---|---|---|---|
| `0x50` | `LATITUDE` | ° | 1e-7 | szerokość geograficzna WGS84, dodatnia = północ |
| `0x51` | `LONGITUDE` | ° | 1e-7 | długość geograficzna WGS84, dodatnia = wschód |
| `0x52` | `ALTITUDE` | m | 0,01 | wysokość nad elipsoidą WGS84 |
| `0x53` | `SPEED` | m/s | 0,01 | prędkość względem ziemi |
| `0x54` | `COURSE` | ° | 0,01 | kurs nad ziemią, 0–360 |
| `0x55` | `SATELLITES` | — | 1 | liczba satelitów użytych w rozwiązaniu |
| `0x56` | `HDOP` | — | 0,01 | horizontal dilution of precision |
| `0x57` | `FIX_TYPE` | — | 1 | 0 = brak, 1 = 2D, 2 = 3D, 3 = DGPS, 4 = RTK fix, 5 = RTK float |

### Orientacja i ruch (0x60–0x6F)

Osie odnoszą się do układu węzła, nie układu scalonego. Przeliczenie z osi
czujnika wynika z orientacji montażu płytki i należy do firmware węzła, więc
znaczenie wartości nie zależy od użytego czujnika ani sposobu montażu.

| Id | Nazwa | Jedn. | Skala | Opis |
|---|---|---|---|---|
| `0x60`–`0x62` | `ACCEL_X` … `ACCEL_Z` | m/s² | 0,001 | przyspieszenie w osiach węzła, z grawitacją |
| `0x63`–`0x65` | `MAG_X` … `MAG_Z` | µT | 0,01 | indukcja pola magnetycznego w osiach węzła, po korekcji hard-iron |
| `0x66` | `PITCH` | ° | 0,01 | pochylenie względem poziomu, −90–90 |
| `0x67` | `ROLL` | ° | 0,01 | przechylenie względem poziomu, −180–180 |
| `0x68` | `HEADING_MAG` | ° | 0,01 | kurs magnetyczny z kompensacją pochylenia, 0–360, bez deklinacji |
| `0x69` | `MOTION_STATE` | — | 1 | 0 = nieznany, 1 = spoczynek, 2 = przenoszenie, 3 = jazda |

## Typy czujników

Plik `registry/sensor_types.yaml`. Identyfikator czujnika trafia do pola `ARG`
komendy `READ_SENSOR`, do `OBJ` zdarzeń pochodzących od czujnika oraz do par
zwracanych przez `LIST_SENSORS`.

| Id | Nazwa | Opis |
|---|---|---|
| `0x01` | `HTU21D` | temperatura i wilgotność |
| `0x02` | `SHT45` | temperatura i wilgotność, wysoka dokładność |
| `0x03` | `MPL3115A2` | ciśnienie i temperatura |
| `0x04` | `LPS25HB` | ciśnienie i temperatura |
| `0x05` | `BME680` | środowiskowy 4 w 1 z czujnikiem gazu |
| `0x06` | `SGP41` | jakość powietrza VOC/NOx |
| `0x07` | `STS31_CPU` | temperatura przy MCU, płytka procesora |
| `0x08` | `STS31_SENS` | temperatura na płytce czujników |
| `0x09` | `TMP117` | temperatura, najwyższa dokładność |
| `0x0A` | `AS3935` | detektor wyładowań atmosferycznych |
| `0x0B` | `PCF8574` | ekspander wejść/wyjść — nie mierzy, jest źródłem przerwań |
| `0x0C` | `MCU` | wewnętrzny przetwornik ADC |
| `0x10` | `AFE` | wejścia napięciowe przez dzielniki |
| `0x11` | `SUPPLY_MON` | monitor zasilania węzła — napięcie wejściowe i pobierany prąd |
| `0x20` | `GNSS` | odbiornik nawigacyjny |
| `0x21` | `FXOS8700CQ` | akcelerometr i magnetometr 6-osiowy |
| `0x22` | `LSM303AGR` | akcelerometr i magnetometr 6-osiowy |
| `0x23` | `ORIENTATION` | orientacja i stan ruchu wyliczane w firmware, niezależne od układu IMU |
| `0x30` | `GM_TUBE` | licznik Geigera-Müllera |
| `0x31` | `HV_MONITOR` | pomiar napięcia zasilania tuby |

Rejestr obejmuje także układy, które nie wykonują pomiaru — jak `PCF8574`.
Jest to celowe: `LIST_SENSORS` służy również do stwierdzenia obecności układu
na magistrali I2C.

## Typy urządzeń

Plik `registry/device_types.yaml`. Wartość `DEVICE_TYPE` (u16) jedzie w ramce
identyfikacyjnej oraz w odpowiedzi `HELLO` bootloadera od wersji 1.1. Jest
kluczem, po którym host wybiera tablice parametrów, opcode'ów i zdarzeń
specyficznych.

| Id | Nazwa | Zakres adresów | Adres bootloadera | Stan |
|---|---|---|---|---|
| `0x0001` | MPSWP — stacja pogodowa | 0x01–0x0F | 0x01 | aktywny |
| `0x0002` | MPCC — sterownik zasilania | 0x10–0x1F | 0x10 | aktywny |
| `0x0003` | CanGnssNode — węzeł nawigacyjny | 0x20–0x2F | 0x20 | planowany |
| `0x0004` | CanGeigerProbe — sonda radiometryczna | 0x30–0x3F | 0x30 | planowany |

Wpis każdego typu zawiera także wersję bootloadera i opcode wejścia w tryb
programowania. Adres bootloadera jest **wkompilowany w jego obraz** i pozostaje
niezależny od `NODE_ID` skonfigurowanego w aplikacji — narzędzie flashujące
musi zatem znać oba.

## Plan adresacji

Plik `registry/node_addresses.yaml`. Każdy typ urządzenia otrzymuje rozłączny
zakres 16 adresów, co daje miejsce na 16 egzemplarzy każdego typu na jednej
magistrali.

| Zakres | Przeznaczenie |
|---|---|
| `0x00` | węzeł bez nadanego adresu — nie nadaje telemetrii |
| `0x01`–`0x0F` | MPSWP |
| `0x10`–`0x1F` | MPCC |
| `0x20`–`0x2F` | CanGnssNode |
| `0x30`–`0x3F` | CanGeigerProbe |
| `0x40`–`0xBF` | wolne — przydział wyłącznie przez wpis w rejestrze |
| `0xC0`–`0xFD` | pula stanowiska testowego, bez gwarancji unikalności |
| `0xFE` | stanowisko hosta |
| `0xFF` | rozgłoszenie |

Rejestr prowadzi ponadto **ewidencję egzemplarzy**: adres, typ, etykietę,
96-bitowy numer UID odczytany z ramki identyfikacyjnej, rodzaj obudowy i wersję
firmware. UID jednoznacznie identyfikuje płytkę niezależnie od nadanego adresu,
co pozwala potwierdzić, że obraz trafił do właściwego urządzenia.

## Zakresy numerów

Plik `registry/opcode_ranges.yaml`. Przydział przestrzeni nazw opisany
w [Model warstwowy](warstwy.md). Walidator odrzuca każdą definicję wychodzącą
poza swój zakres — również w plikach `device.yaml` poszczególnych urządzeń.
