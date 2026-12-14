# Profile i zgodność wsteczna

Profil określa zestaw reguł, według których host ma dekodować węzeł. Jest
zgłaszany w ramce identyfikacyjnej i rozpoznawalny nawet wtedy, gdy węzeł
pochodzi sprzed ujednolicenia.

| Profil | Pochodzenie | Długość odpowiedzi `GET_INFO` |
|---|---|---|
| 0 | MPCC przed ujednoliceniem | 4 B |
| 1 | MPSWP przed ujednoliceniem | 21 B |
| 2 | wspólna baza | 28 B |

### Rewizje w obrębie profilu 2

Rewizja standardu (`meta.revision` w `common.yaml`) zmienia wyłącznie
**dodatki**: pola dopisane na końcu układów i numery dotąd wolne. Nie jedzie
na magistrali — węzeł starszej rewizji rozpoznaje się po długości tych
układów, które urosły (znacznik `since` przy polu). Generator stempluje
rewizję w `protocol_gen` (`MPC_STANDARD_REVISION`), a manifest obrazu
w `releases/` wskazuje, wobec której rewizji obraz zbudowano.

| Rewizja | Zakres |
|---|---|
| 2.0 | stan po migracji MPSWP i MPCC |
| 2.1 | bootloader wyłącznie CAN ([ADR 0006](adr/0006-bootloader-wylacznie-can.md)); wspólna oś czasu i węzeł wzorcowy czasu ([ADR 0007](adr/0007-wspolna-os-czasu.md)); pole `capability:` przy komendach uniwersalnych; sprostowanie formatu `GET_TIME`/`SET_TIME` |

## Ramka identyfikacyjna

Odpowiednik polecenia 0 w HART. Przesyłana segmentowana (`STREAM`), w czterech
segmentach po najwyżej 7 bajtów.

| Offset | Pole | Typ | Uwagi |
|---|---|---|---|
| 0 | `PROTO_VERSION` | u8 | wersja układu identyfikatora |
| 1 | `FW_MAJOR` | u8 | |
| 2 | `FW_MINOR` | u8 | |
| 3 | `NODE` | u8 | bieżący adres węzła |
| 4 | `HW_MAJOR` | u8 | |
| 5 | `HW_MINOR` | u8 | |
| 6 | `BUILD_REVISION` | u16 | numer kolejny budowy |
| 8 | `BUILD_FLAGS` | u8 | bit 0 = build Debug |
| 9 | `UID` | 12 B | unikalny identyfikator układu, krótszy dopełniany zerami (STM32: 96-bitowy UID) |
| 21 | `DEVICE_TYPE` | u16 | rejestr typów urządzeń |
| 23 | `PROFILE_VERSION` | u8 | profil wspólnej bazy |
| 24 | `CAPABILITIES` | u32 | bitmapa obsługiwanych grup funkcji |

Offsety 0–20 są **zamrożone** i zgodne wstecz. Host profilu 0 odczytuje
bajty [0:3], host profilu 1 — [0:20], host profilu 2 — cały bufor. Nowe pola
dokłada się wyłącznie na końcu.

!!! danger "Długość odpowiedzi jest jedynym wyróżnikiem profilu"
    Profil rozpoznaje się po długości złożonego transferu. Wynikają z tego dwa
    wymagania implementacyjne, oba naruszone w pierwszej wersji migracji:

    1. **Węzeł musi wypełnić cały bufor.** Bajt niewypełniony trafia do hosta
       jako dana. Implementacja firmware zeruje bufor jawnie przed wypełnieniem.
    2. **Host nie może złożyć transferu niekompletnego.** Transfer 28-bajtowy,
       któremu zabrakło jednego segmentu, daje 21 bajtów — wartość
       nieodróżnialną od poprawnej odpowiedzi profilu 1. Węzeł profilu 2
       zostałby rozpoznany jako starszy, a host użyłby wobec niego niewłaściwej
       tablicy znaczeń.

    Obie sytuacje wystąpiły podczas weryfikacji i są opisane w
    [Walidacja](walidacja.md#usterki-wykryte-podczas-migracji).

## Bitmapa `CAPABILITIES`

Bitmapa u32 zgłaszana w ramce identyfikacyjnej i przez komendę
`GET_CAPABILITIES`. Pozwala hostowi generycznemu skonfigurować się bez
wkompilowanej wiedzy o typie urządzenia.

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 0 | `TELEMETRY` | nadaje cykliczną telemetrię |
| 1 | `SENSORS` | `READ_SENSOR` / `LIST_SENSORS` mają sens |
| 2 | `PARAMS_NV` | `SAVE_CONFIG` / `LOAD_DEFAULTS` |
| 3 | `RTC` | `GET_TIME` / `SET_TIME` |
| 4 | `BOOTLOADER` | `ENTER_BOOTLOADER` |
| 5 | `TIME_SYNC` | przyjmuje `SET_TIME_SYNC` |
| 6 | `LIST_PARAMS` | |
| 7 | `LIST_CHANNELS` | |
| 8 | `COUNTERS` | `GET_COUNTERS` / `CLEAR_COUNTERS` |
| 9 | `SELF_TEST` | |
| 10 | `CAL_LOCK` | blokada zapisu parametrów kalibracyjnych |
| 11 | `RANGE_LIMITS` | limity LPL/UPL/LTL/UTL i zdarzenie `SENSOR_RANGE` |
| 12 | `ADDR_CONFLICT_DETECT` | |
| 13 | `STATUS_EXT` | `GET_STATUS_EXT` |
| 14 | `SENSOR_FUSION` | ważona fuzja wielu czujników na kanał |
| 15 | `OUTPUTS` | sterowalne wyjścia |
| 16 | `DISPLAY` | lokalny wyświetlacz lub menu |
| 17 | `GNSS` | |
| 18 | `RADIOMETRY` | |
| 19 | `LIGHTNING` | |
| 20 | `TIME_SOURCE` | wzorzec czasu: nadaje `SET_TIME_SYNC` z własnym adresem w `ARG`; parametry `TIME_SYNC_PERIOD`, `TIME_HOLDOVER` (od 2.1) |
| 21 | `TIME_SYNC_PRECISE` | przyjmuje synchronizację precyzyjną `TIME_SYNC` / `TIME_FOLLOW_UP` — **provisional** (od 2.1) |
| 22 | `CAL_POINT` | kalibracja torów liczona w węźle: komenda `CAL_POINT` (0x23), parametr `CAL_DATE` (0x0D), `calibration_channels` (od 2.2) |

Przypisanie bitu do komend jest od rewizji 2.1 daną: pole `capability:` przy
wpisie komendy w `common.yaml`. Tester zgodności czyta je stamtąd, zamiast
utrzymywać własną tablicę.

## Mapy zgodności wstecznej

Dopóki na magistrali może pojawić się węzeł niemigrowany, host musi znać dawne
znaczenia numerów. Generator emituje je do tablic po stronie hosta, więc nie
wymagają ręcznego utrzymywania.

### Opcode'y

| Profil | Urządzenie | Numer | Dawna nazwa | Numer docelowy |
|---|---|---|---|---|
| 0 | MPCC | 0x0D | `GET_OUTPUT` | 0x80 |
| 0 | MPCC | 0x0E | `SET_OUTPUT` | 0x81 |
| 0 | MPCC | 0x0F | `SET_LED` | 0x82 |
| 0 | MPCC | 0x10 | `READ_ADC` | 0x83 |
| 0 | MPCC | 0x11 | `ENTER_BOOTLOADER` | 0x0D |
| 1 | MPSWP | 0x0E | `CALIB_ANTENNA` | 0x80 |

### Kody zdarzeń

| Profil | Urządzenie | Numer | Dawna nazwa | Numer docelowy |
|---|---|---|---|---|
| 1 | MPSWP | 0x02 | `LIGHTNING` | 0x80 |
| 1 | MPSWP | 0x03 | `STS31_ALERT` | 0x03 — uogólnione do `SENSOR_ALERT` |
| 1 | MPSWP | 0x0A | `CALIB_DONE` | 0x81 |
| 1 | MPSWP | 0x0B | `SENSOR_RANGE` | 0x0C |
| 0 | MPCC | 0x03 | `STS31_ALERT` | 0x03 |
| 0 | MPCC | 0x0A | `BUTTON` | 0x80 |
| 0 | MPCC | 0x0B | `OUTPUT_CHANGED` | 0x81 |

## Zakres obowiązku zgodności

Zgodność wsteczna protokołu aplikacyjnego jest pożądana, lecz nie jest
wymagana: aplikację każdego węzła da się wymienić.

**Wyjątkiem jest protokół bootloadera.** Każde narzędzie hosta komunikujące się
z bootloaderem musi zachować obsługę wersji 1.0, ponieważ ta wersja pracuje
w module zalanym. Wymóg dotyczy narzędzi, nie samego bootloadera — ten może być
rozwijany, co opisuje [Kontrakt bootloadera](bootloader.md).
