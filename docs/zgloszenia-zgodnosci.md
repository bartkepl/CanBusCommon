# Zgłoszenia z badania zgodności — standard i tester

Pozycje do rozstrzygnięcia **po stronie warstwy wspólnej i testera**,
wyodrębnione z badania węzła MPSWP. Poprawki po stronie firmware węzłów są
prowadzone osobno i wymienione na końcu wyłącznie jako zależność.

**Źródło:** `canconf` 1.0.0, egzemplarz MPSWP #1, badania 2026-09-20:
firmware 3.2 build 10 (81 PASS, 3 FAIL, 2 WARN) oraz 3.3 build 11 na poziomie
`full` (97 PASS, 1 FAIL, 2 WARN). Raport:
`MPSWP/releases/raport-app-v3.2-build10/`.

!!! success "Stan: rozstrzygnięte po stronie warstwy wspólnej i testera"
    `Z1`–`Z5` domknięte 2026-09-20, `Z6` i `Z7` — 2026-09-23; kroki objęte
    [ADR 0003](adr/0003-uklady-ladunkow.md). `base_hash` warstwy wspólnej
    zmienia się z `10363e131dd3a0b0` na `b1ec71e207e367e3` (dwa kroki —
    tabela w ADR).

    | Poz. | Rozstrzygnięcie |
    |---|---|
    | Z1 | `read_avg_layout` = `flags u8` + `value i32`, 5 B. Odrzucone warianty i powód w ADR |
    | Z2 | `event_payloads` — układy siedmiu zdarzeń jako dane; `events_without_payload` dla czterech pozostałych |
    | Z3 | `ERR_NOT_READY` dopisane jako poprawna odpowiedź `READ_SENSOR`; `SEN-005` ją przyjmuje |
    | Z4 | Kończenie segmentu na granicy rekordu udokumentowane; `STR-008` raportuje to jako informację |
    | Z5 | `TLM-005` znosi nieciągłość licznika następującą po zdarzeniu `BOOT` — usterka samego testera, bez zmian w standardzie |
    | Z6 | Wartości pól wyliczeniowych i bitmapowych jako dane (`values:` / `bits:`); generator emituje ich nazwy. Rozszerzenie ADR 0003, nie nowy ADR |
    | Z7 | Strona urządzenia: `device_event_payloads`, `device_events_without_payload` i `universal_event_field_bits` w `device.yaml` — [ADR 0005](adr/0005-ladunki-po-stronie-urzadzenia.md) |

    Regeneracja `protocol_gen` w obu węzłach **wykonana 2026-09-23**; wraz
    z nią zniknęły lokalne kopie nazw. Pozostaje budowa i wgranie obrazów.

Każde ustalenie zostało sprawdzone w kodzie firmware przed zakwalifikowaniem.
W trzech z czterech przypadków **implementacja jest poprawna, a braki leżą
w opisie standardu** — tester zgłasza naruszenie, bo standard nie rozstrzyga.

---

## Z1 — `common.yaml` nie określa układu odpowiedzi `READ_AVG`

**Kontrola:** `CHN-005` (WARN) · **Rodzaj:** luka w standardzie
**Blokuje:** poprawkę firmware w obu węzłach

### Obserwacja

| Kanał | `READ_AVG` | Telemetria |
|---|---|---|
| `0x01` TEMP | 165 089 024 | 2520 |
| `0x02` HUM | 323 159 808 | 4892 |
| `0x03` PRESS | −1 960 442 624 | 101 161 |

Różnica to przesunięcie o dwa bajty: `0x09D80000` wobec `0x000009D8`.

### Ustalenie

Firmware odsyła **cały ośmiobajtowy ładunek telemetrii** (`seq`, `flags`,
`value` pod offsetem 2, `qual`), a odbiorca czyta wartość od offsetu 0.

```c
case MPC_REQ_READ_AVG: {
    uint8_t d[8];
    fill_channel_telemetry(d, arg, 0);
    send_response(op, arg, MPC_OK, d, 8);   /* send_response obcina do 7 B */
```

Dochodzi ciche obcięcie: `send_response()` ogranicza ładunek do 7 B, bo bajt
zerowy zajmuje kod statusu. Przekazywane jest 8 B, wysyłane 7 — pole `qual`
przepada bez sygnału.

Opis w `common.yaml` podaje wyłącznie znaczenie argumentu:

```yaml
- { name: READ_AVG, value: 0x02, arg: quantity, response: RESPONSE,
    desc: "Odczyt biezacej wartosci kanalu (ARG = id wielkosci z rejestru)." }
```

Rozbieżność przetrwała, ponieważ **żaden host w ekosystemie nie dekoduje tej
wartości**: procedura odbiorcza sprawdza sam kod statusu, a rejestrator
korzysta z telemetrii rozgłaszanej. Usterka czekała na pierwszego hosta, który
by odpowiedzi zaufał.

### Do rozstrzygnięcia

| Wariant | Zawartość | Uwagi |
|---|---|---|
| A | `value i32` + `reading_status u8` | 5 B, mieści się bez obcięcia; traci liczbę źródeł |
| B | ładunek telemetryczny bez `qual` | 6 B; zachowuje `seq` i `flags`, czyli liczbę źródeł w fuzji |

Wariant B zachowuje ciągłość z obecnym zachowaniem firmware i pozwala hostowi
odróżnić wartość z fuzji siedmiu czujników od pojedynczego odczytu. Wariant A
jest oszczędniejszy i usuwa źródło obcięcia u podstaw.

Po rozstrzygnięciu: dopisać układ jako **pole strukturalne**, nie prozę,
i zgłosić decyzję do planów obu węzłów.

---

## Z2 — układy ładunków zdarzeń istnieją tylko jako proza

**Kontrola:** `EVT-004` (FAIL) · **Rodzaj:** luka w standardzie + usterka testera

### Obserwacja

Tester oczekuje ładunku `HEARTBEAT` o długości 6 B, węzeł wysyła 7 B.

### Ustalenie

**Węzeł ma rację.** Opis w `common.yaml` wymienia `[uptime_s u16, busoff u8,
i2c_err u8, can_drop u8, czujniki u8, flagi u8]`, co daje 2 + 5 × 1 = **7 B**.
Firmware wysyła dokładnie tyle. Tester policzył sześć pól jako sześć bajtów,
pomijając szerokość `uptime_s`.

Przyczyna leży w standardzie, nie w narzędziu: **układy ładunków zdarzeń żyją
w `common.yaml` jako proza w polu `desc`**, nie jako dane maszynowe. Każdy
odbiorca musi je parsować z tekstu i każdy może policzyć inaczej.

### Proponowane domknięcie

Nadać zdarzeniom strukturalny opis ładunku, wzorem istniejących `info_layout`,
`status_layout` i `counters_layout`, i wyprowadzić z niego zarówno generator,
jak i tester. Dotyczy wszystkich zdarzeń uniwersalnych z ładunkiem: `BOOT`,
`HEARTBEAT`, `SENSOR_IRQ`, `CRITICAL_ALARM`, `SENSOR_RANGE`, `ADDR_CONFLICT`,
`CONFIG_CHANGED`.

Ta sama klasa luki dotyczy kodowania bajtu typu parametru w `LIST_PARAMS` —
odnotowana osobno w [`STATUS.md`](https://github.com/bartkepl/CanBusCommon/blob/main/STATUS.md).

---

## Z3 — `READ_SENSOR` czujnika obecnego, lecz bez danych

**Kontrola:** `SEN-005` (FAIL) · **Rodzaj:** luka w standardzie + usterka testera

### Obserwacja

Czujniki `0x0A` (AS3935) i `0x0B` (PCF8574) odpowiadają
`RESPONSE status=0x08` (`ERR_NOT_READY`) bez danych, zamiast strumieniem
rekordów sześciobajtowych.

### Ustalenie

**Zachowanie firmware jest zasadne.** Detektor wyładowań nie ma odczytu do
czasu wyładowania, a ekspander wejść-wyjść nie mierzy niczego z założenia —
`registry/sensor_types.yaml` opisuje go wprost jako „nie mierzy, źródło
przerwań". Kod `ERR_NOT_READY` znaczy dokładnie „dane jeszcze niedostępne".

**Standard nie mówi, co `READ_SENSOR` ma zrobić dla czujnika obecnego, lecz
bez danych** — i to jest luka. Tester przyjmuje, że odpowiedzią zawsze jest
strumień.

### Proponowane domknięcie

Dopisać tę ścieżkę do opisu `READ_SENSOR` w `common.yaml` i uzupełnić kontrolę
`SEN-005` tak, by przyjmowała `ERR_NOT_READY` jako wynik poprawny.

Do rozważenia przy okazji: czy czujnik, który z założenia nie raportuje
wielkości (`PCF8574`), powinien w ogóle podlegać `READ_SENSOR`, czy wystarczy
mu obecność w `LIST_SENSORS`.

---

## Z4 — segmenty pośrednie krótsze niż siedem bajtów

**Kontrola:** `STR-008` (WARN) · **Rodzaj:** zachowanie zamierzone, do udokumentowania

### Ustalenie

Segmenty `LIST_PARAMS` niosą po 6 B zamiast 7 B. Jest to rozwiązanie celowe:
rekord parametru ma 3 B, więc segment mieści dwa komplety, a siedmiobajtowy
rozcinałby rekord na granicy ramki. Podobnie `READ_SENSOR` z rekordami po 6 B.

Koszt to jeden segment więcej na każde sześć bajtów; zysk — brak rekordów
dzielonych między ramki, co upraszcza odbiorcę.

### Proponowane domknięcie

Udokumentować jako rozwiązanie zamierzone w opisie transferu segmentowanego,
a w testerze złagodzić `STR-008` do informacji przy transferach, których
rekord nie dzieli siedmiu bajtów bez reszty.

---

## Z5 — `TLM-005` zgłasza reset zadany przez sam tester

**Kontrola:** `TLM-005` (FAIL) · **Rodzaj:** usterka testera
**Zgłoszone z:** badanie MPSWP 3.3 build 11, poziom ingerencji `full`

### Obserwacja

Sześć kanałów telemetrii jednocześnie przeskakuje `29 → 0` w chwili 15,3 s.
Tester orzeka naruszenie i podaje przyczynę: „przeskok albo cofnięcie wskazuje
na licznik indeksowany identyfikatorem wielkości zamiast pozycją kanału".

### Ustalenie — rozpoznanie jest błędne

Zapis ramek pokazuje, co wydarzyło się wcześniej:

```
12690.44 ms  TX  0x08010C00 [1] A5    RESET z bajtem zabezpieczajacym 0xA5
12692.87 ms  RX  0x09010C00 [1] 00    RESPONSE OK
13197.00 ms  RX  0x01010001 [6] 28 01 00 00 03 00    EVENT BOOT
15267.04 ms  RX  0x10010100 [8] 00 0F E4 09 ...      telemetria, seq = 0
```

**Tester sam zresetował węzeł** — na poziomie `full` wykonuje operacje
nieodwracalne. Węzeł wykonał reset, zgłosił `BOOT` z przyczyną `0x28`
(bity `SOFT` i `PIN`) i wznowił telemetrię od `seq` = 0. Zachowanie jest
poprawne; licznik sekwencji **ma** startować od zera po restarcie.

Podana diagnoza jest ponadto niemożliwa: licznik indeksowany identyfikatorem
wielkości dawałby zapis poza tablicą i nieregularne zachowanie poszczególnych
kanałów, a nie **równoczesne** wyzerowanie wszystkich sześciu. Synchroniczność
jest tu dowodem, że przyczyną był restart węzła, a nie indeksowanie.

### Proponowane domknięcie

`TLM-005` powinna znosić nieciągłość licznika następującą po zdarzeniu `BOOT`
— albo po `RESET`, który tester sam wysłał. Bez tego każde badanie na poziomie
`full` będzie kończyć się tym samym fałszywym zgłoszeniem, a przy okazji
kierować diagnozę na nieistniejącą usterkę indeksowania.

---

## Z6 — wartości wyliczeniowe pól nadal jako proza

**Rodzaj:** luka w standardzie · **Zgłoszone z:** implementacja `CONFIG_CHANGED` w obu węzłach

### Obserwacja

ADR 0003 uczynił **offsety i rozmiary** pól daną maszynową. Wartości pól
wyliczeniowych pozostały jednak prozą:

```yaml
CONFIG_CHANGED:
  - { name: PARAM_ID, offset: 0, ctype: u8 }
  - { name: SOURCE,   offset: 1, ctype: u8, desc: "0 = CAN, 1 = menu lokalne, 2 = automatyka" }
```

Generator emituje `MPC_EVT_CONFIG_CHANGED_OFF_SOURCE`, ale **nie emituje nazw
dla 0, 1 i 2**. Firmware obu węzłów musiał nazwać je u siebie
(`MPC_CFGSRC_CAN`, `MPC_CFGSRC_LOCAL`, `MPC_CFGSRC_AUTO` w `wsc_app.h`) —
czyli dokładnie powielenie, które ADR 0003 miał wyeliminować, tyle że o jeden
poziom niżej.

### Zakres

Sprawdzone wystąpienia tej samej postaci:

| Miejsce | Wartości opisane prozą |
|---|---|
| `event_payloads.CONFIG_CHANGED.SOURCE` | 0 / 1 / 2 |
| `event_payloads.BOOT.RESET_CAUSE` | bitmapa siedmiu bitów w `desc` |
| `event_payloads.HEARTBEAT.FLAGS` | bitmapa pięciu bitów w `desc` |
| `event_payloads.SENSOR_IRQ.LINES` | bitmapa linii |

Dla porównania `status_sys_flags`, `status_err_flags`, `telemetry_flags`
i `capabilities` **są** danymi maszynowymi i generator emituje ich nazwy.
Rozróżnienie przebiega więc nie wzdłuż rodzaju informacji, lecz wzdłuż tego,
gdzie akurat została zapisana.

### Proponowane domknięcie

Rozszerzyć zasadę ADR 0003 z układu bajtów na **znaczenie ich zawartości**:
pole wyliczeniowe albo bitmapowe w ładunku dostaje listę wartości jako dane,
wzorem istniejących sekcji flag, a generator emituje dla nich nazwy.

Do rozważenia, czy wprowadzać to jako ADR 0004, czy jako rozszerzenie 0003 —
jest to ta sama zasada, tyle że niedociągnięta do końca przy pierwszym podejściu.

### Stan w węzłach — domknięty 2026-09-23

Oba węzły trzymały te trzy nazwy lokalnie (`MPC_CFGSRC_*` w `wsc_app.h`), więc
zmiana wartości w `common.yaml` rozeszłaby się po cichu — generator tych
stałych nie znał. Po regeneracji korzystają z
`MPC_EVT_CONFIG_CHANGED_SOURCE_{CAN,LOCAL,AUTO}`, a lokalne definicje zostały
usunięte. Regeneracja wniosła 17 nowych stałych do nagłówka każdego węzła
i **nie zmieniła ani jednej wartości istniejącej** poza samym `base_hash` —
układ bajtów na magistrali pozostaje ten sam.

---

## Z7 — ładunki zdarzeń własnych i bity pól odesłanych

**Rodzaj:** luka w standardzie · **Zgłoszone z:** domknięcie `Z6`
**Stan:** rozstrzygnięte 2026-09-23 — [ADR 0005](adr/0005-ladunki-po-stronie-urzadzenia.md)

### Obserwacja

`Z6` uczyniło daną maszynową znaczenie pól warstwy wspólnej i zatrzymało się na
jej granicy. Po stronie urządzenia zostały trzy rzeczy:

- ładunki `device_events` opisane prozą w polu `desc`, bez `offset` i `ctype`;
- pola oznaczone `bits: device_specific` odsyłane do `device.yaml`, w którym
  nie było ich czym zapisać — odesłanie bez adresu;
- bity autotestu startowego jako `WSC_ST_*` w `wsc_selftest.h`, osobno
  w każdym węźle, identyczne w obu i niczym niepowiązane.

### Co pokazał przegląd

Opis zdarzenia `LIGHTNING` w `MPSWP/protocol/device.yaml` podawał energię jako
`u32`, czyli ładunek pięciobajtowy. Firmware wysyła **cztery bajty** — energia
AS3935 jest 24-bitowa. Rozbieżność przetrwała od powstania zdarzenia, ponieważ
walidator nie miał czego sprawdzić, a tester zgodności nie bada zdarzeń
device-specific.

Wyszła też różnica między węzłami w polu `SENSOR_IRQ.LINES`: MPSWP wysyła bajt
**zanegowany** (1 = zgłoszone), MPCC — **surowy** bajt portu ekspandera.
Różnica jest dopuszczalna, bo pole jest device-specific, lecz przed tą zmianą
nie była nigdzie zapisana. Teraz stoi w `device.yaml` obu węzłów.

### Rozstrzygnięcie

`device.yaml` opisuje układy swoich ładunków tym samym kształtem, którego
warstwa wspólna używa dla własnych. Walidator egzekwuje obecność i spójność;
każda kontrola ma przypadek w teście negatywnym. Szczegóły i warianty odrzucone:
[ADR 0005](adr/0005-ladunki-po-stronie-urzadzenia.md).

---

## Zależność po stronie węzłów — wykonana

Poprawki firmware wynikające z tych zgłoszeń, wspólne dla MPSWP i MPCC:

| Kontrola | Zakres | Stan |
|---|---|---|
| `CHN-004` | `READ_AVG` nieznanego kanału zwracał `OK` zamiast `ERR_BAD_PARAM` — usterka niezależna od standardu | MPSWP 3.3 build 11, MPCC 0.2 build 2 |
| `CHN-005` | układ odpowiedzi wg `read_avg_layout`, usunięcie cichego obcięcia — wymagało rozstrzygnięcia `Z1` | MPSWP 3.3 build 11, MPCC 0.2 build 2 |
| `WR-007` | brak zdarzenia `CONFIG_CHANGED` po zapisie parametru | MPSWP 3.4 build 12, MPCC 0.2 build 2 |
| `SEN-005` | rekord `READ_SENSOR` krótszy o bajt `READING_STATUS` — dotyczyło wyłącznie MPCC | MPCC 0.2 build 3 |

Wszystkie potwierdzone badaniem na sprzęcie: MPSWP 3.4 build 12 i MPCC 0.2
build 3 kończą przebieg bez pozycji FAIL.
