# Komendy

## Komendy uniwersalne (`OBJ` 0x00–0x1F)

Obowiązkowe na każdym węźle. Host może na nich polegać, nie wiedząc nic o typie
urządzenia.

| Opcode | Nazwa | `ARG` | Odpowiedź | Opis |
|---|---|---|---|---|
| 0x00 | `PING` | — | `RESPONSE` | test obecności; używane także do wykrywania konfliktu adresów |
| 0x01 | `GET_INFO` | — | `STREAM` | ramka identyfikacyjna, 28 B |
| 0x02 | `READ_AVG` | wielkość | `RESPONSE` | bieżąca wartość kanału, 5 B |
| 0x03 | `READ_SENSOR` | czujnik | `STREAM` | wszystkie wielkości jednego czujnika |
| 0x04 | `READ_PARAM` | parametr | `RESPONSE` | odczyt parametru |
| 0x05 | `WRITE_PARAM` | parametr | `RESPONSE` | zapis parametru |
| 0x06 | `LIST_SENSORS` | — | `STREAM` | pary (identyfikator czujnika, status) |
| 0x07 | `SAVE_CONFIG` | — | `RESPONSE` | zapis konfiguracji do pamięci nieulotnej |
| 0x08 | `LOAD_DEFAULTS` | — | `RESPONSE` | przywrócenie wartości domyślnych — **wymaga `0x5A`** |
| 0x09 | `GET_TIME` | — | `RESPONSE` | odczyt zegara, 7 B (pola binarne) |
| 0x0A | `SET_TIME` | — | `RESPONSE` | ustawienie zegara, 7 B (pola binarne) |
| 0x0B | `GET_STATUS` | — | `RESPONSE` | status podsystemów, dokładnie 7 B |
| 0x0C | `RESET` | — | `RESPONSE` | reset po odesłaniu potwierdzenia — **wymaga `0xA5`** |
| 0x0D | `ENTER_BOOTLOADER` | — | `RESPONSE` | wejście w bootloader — **wymaga `0xB0`** |
| 0x12 | `GET_CAPABILITIES` | — | `RESPONSE` | bitmapa `CAPABILITIES` (u32 LE) |
| 0x13 | `LIST_PARAMS` | — | `STREAM` | enumeracja parametrów |
| 0x14 | `LIST_CHANNELS` | — | `STREAM` | enumeracja nadawanych kanałów |
| 0x15 | `SET_TIME_SYNC` | adres źródła | **brak** | rozgłoszeniowa synchronizacja czasu |
| 0x16 | `GET_COUNTERS` | — | `STREAM` | liczniki diagnostyczne warstwy łącza |

Numery 0x0E–0x11 są wycofane — patrz [Numery wycofane](warstwy.md#numery-wycofane).

Od rewizji 2.1 każda komenda uniwersalna, której obecność zależy od zdolności
węzła, ma w `common.yaml` pole `capability:` — wskazuje bit `CAPABILITIES`,
który jej obecność deklaruje. Przypisanie jest daną, z której korzysta tester
zgodności; tabelę opisową zawiera [Profile](profile.md#bitmapa-capabilities).

### Szczegóły wybranych komend

#### `READ_AVG` (0x02)

Odpowiedź ma **5 bajtów** po bajcie statusu, według `read_avg_layout`:

```
[flags u8][value i32 LE]
```

Pole `flags` ma te same znaczenia co w telemetrii: `VALID`, liczba źródeł
w fuzji, `CLAMPED`, `RANGE_WARN`, `RANGE_ERR_DROPPED`. Host używa więc jednego
dekodera flag dla obu dróg do tej samej wielkości.

Układ jest **podzbiorem ładunku telemetrii**: odpada `seq` (licznik zgubionych
ramek rozgłaszanych nie ma sensu w odpowiedzi na żądanie) i `qual` (pole
nieużywane). Uzasadnienie i odrzucone warianty:
[ADR 0003](adr/0003-uklady-ladunkow.md).

!!! danger "Odpowiedź `RESPONSE` mieści najwyżej 7 bajtów danych"
    Bajt zerowy ramki zajmuje kod statusu. Układ dłuższy niż 7 B trzeba
    podzielić na `STREAM`. Ograniczenie zapisane jest jawnie
    (`response_max_data`), bo jego brak doprowadził do cichego obcięcia:
    firmware przekazywało 8 B ładunku telemetrii do funkcji wysyłającej, która
    skracała go do 7 — ostatnie pole przepadało bez żadnego sygnału.

#### `READ_SENSOR` (0x03)

Zwraca wszystkie wielkości raportowane przez jeden czujnik, rekordami po 6 B
(`record_layouts.sensor_reading`):

```
[qty u8][value i32 LE][reading_status u8]
```

Pole `reading_status` odnosi odczyt do limitów zakresu — patrz
[Status odczytu](status.md#status-odczytu-wzgledem-limitow).

!!! note "Czujnik obecny, lecz bez danych"
    Czujnik **obecny**, który nie ma w tej chwili żadnego odczytu, odpowiada
    `ERR_NOT_READY` zamiast strumienia. Dotyczy to detektora czekającego na
    zdarzenie (AS3935 nie ma odczytu do czasu wyładowania) oraz czujnika, który
    z założenia nie raportuje wielkości — PCF8574 ma w
    [rejestrze](rejestry.md#typy-czujnikow) puste `provides` i jest opisany jako
    „nie mierzy, źródło przerwań". Rozróżnienie „nie teraz" od „nigdy" host
    wyprowadza z rejestru.

#### `WRITE_PARAM` (0x05)

`ARG` przenosi identyfikator parametru, dane — wartość w typie właściwym dla
parametru. Zapis jest odrzucany kodem `ERR_READONLY`, gdy parametr ma flagę
kalibracyjną, a `CAL_LOCK` ma wartość 1.

#### `LOAD_DEFAULTS` (0x08)

Wymaga bajtu `0x5A` w danych. Komenda kasuje całą konfigurację wraz
z kalibracją, więc otrzymała tę samą klasę ochrony co `RESET`.

#### `SET_TIME` (0x0A) i `GET_TIME` (0x09)

Dane to **7 bajtów, każde pole binarnie** (`common.yaml: time_layout`):

| Bajt | Pole | Zakres |
|---|---|---|
| 0 | `SEC` | 0–59 |
| 1 | `MIN` | 0–59 |
| 2 | `HOUR` | 0–23 |
| 3 | `DAY` | 1–31 |
| 4 | `MONTH` | 1–12 |
| 5 | `YEAR` | 0–99, rok − 2000 |
| 6 | `WDAY` | 1–7 |

!!! warning "Sprostowanie wcześniejszej dokumentacji"
    Dokumentacja MPSWP sprzed ujednolicenia podawała dla `SET_TIME` format
    `unix u32`, a standard do rewizji 2.0 — „7 B BCD”. Oba węzły od początku
    przesyłają pola **binarnie**; na BCD przelicza dopiero sterownik
    MCP79410 po stronie węzła. Poprawiony został opis, nie ramka — tak samo
    jak przy polu `PROTO_VERSION` zdarzenia `BOOT`.

#### `GET_STATUS` (0x0B)

Odpowiedź ma **dokładnie 7 bajtów** po bajcie statusu, dzięki czemu mieści się
w jednej ramce CAN. Własność ta jest zamrożona: status musi być odczytywalny
jednym zapytaniem, bez składania segmentów. Rozszerzenia idą przez
`GET_STATUS_EXT`.

#### `LIST_PARAMS` (0x13)

Rekordy po 3 B na parametr (`record_layouts.param_entry`):

```
[id u8][typ u8][flagi u8]
```

Flagi: bit 0 — zapis dozwolony, bit 1 — przechowywany w pamięci nieulotnej,
bit 2 — parametr kalibracyjny. Nazwy i opisy nie są przesyłane; host pobiera je
z rejestru na podstawie `DEVICE_TYPE`. Komenda pozwala potwierdzić, że tablica
parametrów w węźle odpowiada tej, z którą zbudowano aplikację hosta.

#### `LIST_CHANNELS` (0x14)

Rekordy po 2 B na kanał (`record_layouts.channel_entry`):

```
[quantity_id u8][flagi u8]
```

Bit 0 oznacza kanał aktywny, to jest posiadający źródło danych. Ponieważ
identyfikator kanału jest globalnym identyfikatorem wielkości fizycznej, host
może na tej podstawie zdekodować telemetrię, nie znając typu urządzenia.

#### `SET_TIME_SYNC` (0x15)

Rozgłoszenie pod adres `0xFF`. Nadaje je host **albo węzeł wzorcowy czasu**
(zdolność `TIME_SOURCE`, od rewizji 2.1). `ARG` niesie adres źródła: `0xFE`
host, adres węzła — wzorzec, `0x00` — nadawca sprzed rewizji 2.1.

| Bajt | Pole | Typ | Od |
|---|---|---|---|
| 0–3 | `UNIX` | u32 | 2.0 |
| 4–5 | `MS` | u16 | 2.0 |
| 6 | `QUALITY` | u8: `FIX`, `PPS`, `HOLDOVER` | 2.1 |

Węzeł ustawia zegar i **nie odpowiada**. Odpowiedzi od wszystkich węzłów
jednocześnie zalałyby magistralę, a nadawca nie miałby jak ich rozróżnić.
Bez wspólnej osi czasu korelacja zapisów z wielu węzłów opierałaby się na
niezależnych zegarach RTC, które się rozchodzą.

Prefiks `UNIX` + `MS` jest zamrożony: węzły sprzed rewizji 2.1 czytają sekundy
z offsetu 0 przy długości od 4 B, a `ARG` pomijają. Reguły wyboru źródła,
holdover i synchronizację precyzyjną opisuje [Wspólna oś czasu](czas.md).

#### `GET_COUNTERS` (0x16)

Liczniki warstwy łącza umożliwiają ocenę jakości magistrali bez podpinania
analizatora. Brak ramek sam z siebie nie odróżnia ciszy od awarii — liczniki
tę różnicę pokazują. Układ opisuje [Status i diagnostyka](status.md#liczniki-diagnostyczne).

## Komendy powszechnej praktyki (`OBJ` 0x20–0x5F)

Opcjonalne. Węzeł, który je implementuje, musi zachować narzuconą semantykę,
a obecność zgłasza w `CAPABILITIES`.

| Opcode | Nazwa | Capability | Opis |
|---|---|---|---|
| 0x20 | `GET_STATUS_EXT` | `STATUS_EXT` | status rozszerzony, `STREAM` |
| 0x21 | `SELF_TEST` | `SELF_TEST` | wymuszenie autotestu; `ERR_BUSY` w trakcie operacji krytycznej |
| 0x22 | `CLEAR_COUNTERS` | `COUNTERS` | zerowanie liczników diagnostycznych |
| 0x23 | `CAL_POINT` | `CAL_POINT` | punkt kalibracji dwupunktowej toru, liczonej w węźle (od rewizji 2.2) |

### `CAL_POINT` (0x23, od rewizji 2.2)

Kalibracja toru pomiarowego liczona w węźle
([ADR 0010](adr/0010-kalibracja-w-wezle.md)). `ARG` to id wielkości toru
z sekcji `calibration_channels` w `device.yaml`.

| Kierunek | Bajty | Pola |
|---|---|---|
| żądanie | 5 | `POINT` u8 (0 = A, 1 = B), `REF` i32: wskazanie wzorca w jednostkach wielkości |
| odpowiedź OK | 4 albo 6 | `X` i32: średnia nominalna okna bez korekcji; opcjonalnie `SPREAD` u16: rozrzut okna |

Po punkcie B węzeł:

1. liczy `C1 = (REF_B − REF_A)/(X_B − X_A)` i `C0 = REF_A − C1·X_A`;
2. wpisuje C1, C0 i `CAL_DATE`, a dla każdego z nich nadaje
   `CONFIG_CHANGED`.

Zmiany są trwałe po `SAVE_CONFIG`.

Kolejność kontroli jest **normatywna**:

| Kolejność | Kod | Kiedy |
|---|---|---|
| 1 | `ERR_BAD_PARAM` | `ARG` spoza torów kalibrowanych, długość ≠ 5 B, `POINT` > 1 |
| 2 | `ERR_READONLY` | `CAL_LOCK` = 1 |
| 3 | `ERR_NOT_READY` | okno niepełne albo nasycone, punkt B bez A |
| 4 | `ERR_OUT_OF_RANGE` | punkty za blisko, współczynnik poza zakresem; nic nie jest zapisywane |

Konwencja współczynników toru:

- model `y = C1 · y_nom + C0`;
- C0 to f32 w jednostce SI wielkości;
- C1 to f32 bez wymiaru, zakres w 0,5–1,5 obejmujący 1,0;
- oba są parametrami urządzenia z flagą `calibration`, rw, nv.

Sekcja `calibration_channels` wiąże wielkość z parą parametrów, np.
`- { quantity: SUPPLY_VOLTAGE, c0: CAL_VIN_C0, c1: CAL_VIN_C1 }`, a generator
emituje z niej `mpc_cal_channels[]` i `CAL_CHANNELS`.

## Komendy specyficzne (`OBJ` 0x80–0xFF)

Definiowane w `device.yaml` konkretnego urządzenia. Host potrzebuje
`DEVICE_TYPE`, aby je zdekodować — co sygnalizuje sam ustawiony bit 7.

Przykłady z węzłów istniejących:

| Urządzenie | Opcode | Nazwa |
|---|---|---|
| MPSWP | 0x80 | `CALIB_ANTENNA` |
| MPCC | 0x80 | `GET_OUTPUT` |
| MPCC | 0x81 | `SET_OUTPUT` |
| MPCC | 0x82 | `SET_LED` |
| MPCC | 0x83 | `READ_ADC` |

## Parametry uniwersalne

Identyfikatory 0x01–0x0F są zamrożone co do numeru, typu i znaczenia. Węzeł
implementuje ten podzbiór, który go dotyczy; `NODE_ID` i `TELEMETRY_PERIOD` są
obowiązkowe zawsze. Parametry specyficzne zajmują 0x10–0xFF.

| Id | Nazwa | Typ | Zakres | Domyślnie | Jedn. | Opis |
|---|---|---|---|---|---|---|
| 0x01 | `NODE_ID` | u8 | 1–254 | 1 | — | adres węzła; zakres przydzielony typowi urządzenia |
| 0x02 | `TELEMETRY_PERIOD` | u16 | 100–60000 | 2000 | ms | okres rozgłaszania telemetrii |
| 0x03 | `MEASURE_PERIOD` | u16 | 100–60000 | 1000 | ms | okres cyklu pomiarowego |
| 0x04 | `CAN_TERMINATION` | u8 | 0–1 | 1 | — | rezystor terminujący 120 Ω na płytce |
| 0x05 | `CAN_SILENT` | u8 | 0–1 | 0 | — | tryb nasłuchu transceivera |
| 0x06 | `TELEMETRY_SYNTH` | u8 | 0–1 | 0 | — | wartości syntetyczne przy braku źródła |
| 0x07 | `LOW_POWER` | u8 | 0–1 | 1 | — | usypianie rdzenia między zdarzeniami |
| 0x08 | `IRQ_MODE` | u8 | 0–2 | 1 | — | obsługa przerwań: wyłączona / EXTI / odpytywanie |
| 0x09 | `CAL_LOCK` | u8 | 0–1 | **1** | — | blokada zapisu parametrów kalibracyjnych |
| 0x0A | `HEARTBEAT_PERIOD` | u16 | 1000–60000 | 10000 | ms | okres zdarzenia `HEARTBEAT` |
| 0x0B | `TIME_SYNC_PERIOD` | u16 | 0–3600 | 10 | s | okres nadawania `SET_TIME_SYNC` przez wzorzec czasu; 0 = wyłączony |
| 0x0C | `TIME_HOLDOVER` | u16 | 0–65535 | 600 | s | jak długo po utracie wzorca źródło nadaje z flagą `HOLDOVER` |
| 0x0D | `CAL_DATE` | u32 | 0–4294967295 | 0 | s | czas UNIX ostatniej kalibracji torów; kalibracyjny (od rewizji 2.2) |

Parametry 0x0B i 0x0C (od rewizji 2.1) są **obowiązkowe dla węzła z
`TIME_SOURCE` i niedozwolone dla innych** — pilnuje tego walidator ekosystemu.
Parametr 0x0D (od rewizji 2.2) jest **obowiązkowy dla węzła z `CAL_POINT`
i niedozwolony dla innych**. Węzeł wpisuje go przy punkcie B z RTC, a 0, gdy
zegar nie był ustawiany od startu. Identyfikatory 0x0E–0x0F pozostają
rezerwą warstwy uniwersalnej.

!!! note "`CAL_LOCK` jest domyślnie włączony"
    Metrologia węzła nie może zostać zmieniona jedną przypadkową ramką.
    Zdjęcie blokady jest świadomą, osobną czynnością operatora, a jej stan
    widać w fladze `CAL_LOCKED` statusu rozszerzonego.

!!! note "`TELEMETRY_SYNTH` wyłącznie do demonstracji"
    Wartość 1 sprawia, że kanał bez źródła nadaje dane syntetyczne zamiast
    zgłaszać brak danych. Ustawienie nie należy do instalacji pomiarowej.

Węzeł może zawęzić zakres parametru uniwersalnego przez
`universal_param_overrides` w swoim `device.yaml` — na przykład podnieść dolną
granicę `MEASURE_PERIOD`, gdy wymagają tego peryferia. Rozszerzenie zakresu
poza wartości warstwy wspólnej jest odrzucane przez walidator.
