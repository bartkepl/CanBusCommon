# 0003. Układy ładunków jako dane, nie proza

**Stan:** przyjęta · **Data:** 2026-09-20
**Dotyczy:** CanBusCommon, MPSWP, MPCC, CanSensorHub, CanSensorLoggerPi

## Kontekst

Badanie zgodności egzemplarza MPSWP #1 (firmware 3.2 build 10, `canconf` 1.0.0)
dało 81 PASS, 3 FAIL i 2 WARN. Sprawdzenie każdego ustalenia w kodzie firmware
pokazało, że **w trzech z czterech przypadków implementacja jest poprawna,
a brak leży w opisie standardu**. Tester zgłaszał naruszenie, bo standard nie
rozstrzygał — a dwie strony, które obie trzymają się niedopowiedzianego opisu,
mogą się rozejść i żadna nie łamie reguły.

Zgłoszenia opisuje [`docs/zgloszenia-zgodnosci.md`](../zgloszenia-zgodnosci.md).

Wspólnym mianownikiem trzech z nich było to samo: **układ bajtów na magistrali
istniał wyłącznie jako zdanie w polu `desc`.** Każdy odbiorca musiał go
sparsować z tekstu i każdy mógł policzyć inaczej.

| Objaw | Co się stało |
|---|---|
| `EVT-004` FAIL na `HEARTBEAT` | Opis wymienia sześć pól, z czego pierwsze ma szerokość `u16`. Węzeł wysyła 7 B, tester policzył sześć pól jako sześć bajtów. **Rację miał węzeł.** |
| `CHN-005` WARN na trzech kanałach | Standard nie określał układu odpowiedzi `READ_AVG` **wcale**. Węzeł odsyłał cały ośmiobajtowy ładunek telemetrii, obcinany po drodze do 7 B; host czytający wartość od offsetu 0 dostawał ją przesuniętą o dwa bajty. |
| `SEN-005` FAIL na dwóch czujnikach | Standard nie mówił, co `READ_SENSOR` ma zrobić dla czujnika obecnego, lecz bez danych. Węzeł odpowiadał `ERR_NOT_READY`, co jest zachowaniem zasadnym. |
| `STR-008` WARN | Segmenty `LIST_PARAMS` niosą 6 B zamiast 7. Rozwiązanie celowe — rekord ma 3 B, więc segment mieści dwa komplety — ale nigdzie nieudokumentowane. |

Ta sama klasa luki dotyczyła kodowania bajtu typu parametru w `LIST_PARAMS`:
jedzie na magistralę, a istniało wyłącznie jako **kolejność listy literałów
w `protocol/generate.py`**. Przestawienie ich tam zmieniałoby znaczenie bajtu
już wysłanego przez moduł zalany.

## Decyzja

**Każdy układ bajtów, który jedzie na magistralę, jest w `common.yaml` daną
maszynową — nigdy wyłącznie opisem słownym.** Proza pozostaje, ale wskazuje na
układ zamiast go powtarzać.

Wprowadzone sekcje, wzorem istniejących `status_layout`, `counters_layout`
i `info_layout`:

| Sekcja | Co opisuje |
|---|---|
| `event_payloads` | ładunki siedmiu zdarzeń uniwersalnych, pole po polu |
| `events_without_payload` | cztery zdarzenia, dla których standard mówi „brak danych" |
| `read_avg_layout` | odpowiedź `READ_AVG` |
| `record_layouts` | rekordy czterech transferów segmentowanych |
| `param_type_codes` | kodowanie bajtu typu parametru |
| `response_max_data` | ile bajtów mieści się w ramce `RESPONSE` |
| `stream_header.max_payload` | ile bajtów mieści się w segmencie |

Generator emituje je do `protocol_gen.{h,py}`, a tester czyta z tego samego
miejsca. Żadna ze stron nie powtarza tych liczb u siebie.

### Rozróżnienie, które okazało się istotne

Zdarzenie **nieobecne** w `event_payloads` znaczy „standard nie rozstrzyga",
a nie „dowolna długość". Zdarzenie wymienione w `events_without_payload` znaczy
„brak danych". Mylenie tych dwóch stanów było przyczyną zgłoszenia: odbiorca,
który nie odróżnia milczenia standardu od rozstrzygnięcia, orzeka o niezgodności
tam, gdzie nie ma podstaw.

### Układ odpowiedzi `READ_AVG`: `flags` + `value`, 5 B

Rozważane były trzy warianty. Przyjęty jest **podzbiorem ładunku telemetrii**:

| Pole | Decyzja | Powód |
|---|---|---|
| `flags` u8 | **zostaje** | to samo słownictwo co w telemetrii (`VALID`, liczba źródeł w fuzji, `CLAMPED`, `RANGE_WARN`, `RANGE_ERR_DROPPED`), więc host używa jednego dekodera flag dla obu dróg do tej samej wielkości |
| `value` i32 | **zostaje** | sedno odpowiedzi |
| `seq` u8 | **odpada** | licznik sekwencji służy wykrywaniu zgubionych ramek **rozgłaszanych**. W odpowiedzi na żądanie nie ma czego zgubić, a host śledzący go widziałby luki rosnące między odpytaniami i brałby je za błąd. Pole nie jest więc tylko bezużyteczne — jest mylące |
| `qual` u16 | **odpada** | opisane jako nieużywane (0). Jego zachowanie dawałoby 7 B, czyli ramkę wypełnioną co do bajtu, bez zapasu |

Odrzucony został też wariant `value` + `reading_status`: `reading_status` opisuje
**pojedynczy odczyt** względem limitów `LPL`/`UPL`/`LTL`/`UTL`, podczas gdy
`READ_AVG` zwraca wartość **kanału**, potencjalnie zfuzowaną z kilku czujników.
Dla wartości zfuzowanej nie istnieje jeden status odczytu — i właśnie dlatego
telemetria używa w tym miejscu flag agregowanych, a nie `reading_status`.
Wariant ten mieszałby dwie warstwy pojęciowe.

**5 B mieści się w 7 B z zapasem**, więc ciche obcięcie nie może się dla tej
komendy powtórzyć.

### `READ_SENSOR` czujnika obecnego bez danych: `ERR_NOT_READY`

Dopisana ścieżka: czujnik **obecny**, który nie ma w tej chwili żadnego odczytu,
odpowiada `ERR_NOT_READY` zamiast strumienia. Obejmuje to dwa przypadki, które
na magistrali wyglądają tak samo:

- detektor czekający na zdarzenie — AS3935 nie ma odczytu do czasu wyładowania;
- czujnik, który z założenia nie raportuje wielkości — PCF8574 ma w rejestrze
  puste `provides` i jest opisany wprost jako „nie mierzy, źródło przerwań".

Nie wprowadzono osobnego kodu dla drugiego przypadku. Zbiór kodów statusu jest
zamrożony, a `ERR_NOT_READY` znaczy dokładnie „dane niedostępne" — co jest
prawdą w obu sytuacjach. Rozróżnienie „nie teraz" od „nigdy" host wyprowadza
z rejestru, gdzie pusta lista `provides` mówi to wprost.

Czujnik pozostaje przedmiotem `READ_SENSOR`: wykluczanie go wymagałoby od hosta
wiedzy, której `LIST_SENSORS` nie niesie.

### Segment kończony na granicy rekordu

Transfer złożony z rekordów o stałym rozmiarze **wolno — i zaleca się —**
kończyć segment na granicy rekordu, zamiast wypełniać go do siedmiu bajtów:

| Rekord | Rekordów w segmencie | Wypełnienie |
|---|---|---|
| 2 B (`sensor_entry`, `channel_entry`) | 3 | 6 z 7 B |
| 3 B (`param_entry`) | 2 | 6 z 7 B |
| 6 B (`sensor_reading`) | 1 | 6 z 7 B |

Kosztem jest jeden segment więcej na każde sześć bajtów. Zyskiem — żaden rekord
nie jest dzielony między ramki, więc odbiorca składa transfer bez pamiętania
ogona z poprzedniego segmentu. Transfer bez struktury rekordowej (`GET_INFO`,
`GET_COUNTERS`, `GET_STATUS_EXT`) wypełnia segmenty do końca.

### Sprostowanie: bajt 1 zdarzenia `BOOT`

Opis podawał `fw_ver`. **Oba węzły wysyłają tam `MPC_PROTO_VERSION`** i robią
to od początku. Nazwa została doprowadzona do zgodności z magistralą, nie
odwrotnie: pole jest już w służbie w module zalanym, a opis był po prostu
błędny.

## Uzupełnienie z 2026-09-23: znaczenie zawartości, nie tylko układ

Pierwsze podejście uczyniło daną maszynową **offsety i rozmiary** pól, ale
**wartości** pól wyliczeniowych i bitmapowych zostawiło prozą w `desc`.
Generator emitował `MPC_EVT_CONFIG_CHANGED_OFF_SOURCE`, lecz nie emitował nazw
dla `0`, `1` i `2` — więc firmware obu węzłów musiał nazwać je u siebie
(`MPC_CFGSRC_CAN`, `MPC_CFGSRC_LOCAL`, `MPC_CFGSRC_AUTO`). To dokładnie to
powielenie, które ta decyzja miała usunąć, tyle że o jeden poziom niżej.

Rozróżnienie przebiegało przy tym nie wzdłuż rodzaju informacji, lecz wzdłuż
tego, gdzie akurat została zapisana: `status_sys_flags`, `telemetry_flags`
i `capabilities` **były** danymi i generator emitował ich nazwy, a identyczne
w naturze bitmapy wewnątrz ładunków zdarzeń — nie.

**Zasada obowiązuje więc także zawartość pól.** Pole wyliczeniowe dostaje
`values:`, pole bitmapowe `bits:`, wzorem istniejących sekcji flag. Generator
emituje dla nich nazwy do `protocol_gen.{h,py}`.

| Pole | Postać |
|---|---|
| `BOOT.RESET_CAUSE` | `bits:` — siedem bitów `RCC_CSR` |
| `HEARTBEAT.FLAGS` | `bits:` — pięć flag diagnostycznych |
| `CONFIG_CHANGED.SOURCE` | `values:` — `CAN` / `LOCAL` / `AUTO` |
| `BOOT.POST_MASK` | `bits: device_specific` |
| `SENSOR_IRQ.LINES` | `bits: device_specific` |

Dwa ostatnie **świadomie nie dostają nazw w warstwie wspólnej**. Który bit
maski POST odpowiada któremu testowi i która linia ekspandera co znaczy — zależy
od peryferiów i okablowania konkretnego urządzenia. Nadanie im nazw tutaj
byłoby wymyśleniem danych, których ta warstwa nie posiada; znacznik
`device_specific` mówi to wprost, zamiast milczeć.

Test własny testera pilnuje, żeby proza nie wróciła: zgłasza pole, którego opis
wylicza bity albo wartości słownie, a które nie ma ich jako danych. Przy
wprowadzaniu tej zmiany strażnik od razu wskazał `BOOT.POST_MASK`, pominięty
przy pierwszym przeglądzie.

## Konsekwencje

**Dla warstwy wspólnej.** `base_hash` zmienia się kolejno:

| Krok | `base_hash` |
|---|---|
| przed decyzją | `10363e131dd3a0b0` |
| układy bajtów (2026-09-20) | `6be300217e79206b` |
| wartości pól (2026-09-23) | `b1ec71e207e367e3` |

Raporty zgodności sprzed tej zmiany opisują inny standard
i nie są porównywalne wprost z późniejszymi — po to `base_hash` jest w nich
stemplowany.

**Dla testera.** Kontrole `EVT-004`, `SEN-005`, `CHN-003`, `STR-008`, `PAR-001`,
`SEN-001` i `CHN-001` przestały mieć własne kopie rozmiarów i offsetów —
wszystkie czytają je z `common.yaml`. `STR-008` ocenia teraz **każdy** zebrany
transfer, nie tylko najdłuższy: rodzaj wypełnienia zależy od struktury
transferu, a nie od jego długości, więc ocenianie samego najdłuższego
przegapiało rozcięcie rekordu, gdy najdłuższym okazywał się `GET_INFO`.

**Dla węzłów.** `protocol_gen.h` zyskuje `MPC_EVT_*_LEN`, `MPC_EVT_*_OFF_*`,
`MPC_READ_AVG_OFF_*`, `MPC_REC_*_PER_SEG` i `MPC_RESPONSE_MAX_DATA`. Firmware
może przestać powtarzać te liczby u siebie. Wymaga to **regeneracji
`protocol_gen` w obu repozytoriach** — do czasu regeneracji
`generate.py --check` zgłasza pliki jako nieaktualne, co jest stanem poprawnym,
nie usterką.

Zmiana układu `READ_AVG` jest **przełamująca dla firmware obu węzłów**:
odpowiedź skraca się z 7 B (obciętych z 8) do 5 B, a wartość przesuwa z offsetu
2 na 1. Żaden host w ekosystemie jej dotąd nie dekodował — procedura odbiorcza
sprawdza sam kod statusu, a rejestrator korzysta z telemetrii rozgłaszanej —
więc zmiana nie łamie niczego, co działa. Gdyby poczekać, łamałaby.

**Poza zakresem tej decyzji.** Poprawka `CHN-004` (`READ_AVG` nieznanego kanału
zwraca `OK` zamiast `ERR_BAD_PARAM`) jest usterką firmware niezależną od
standardu i prowadzona jest osobnym torem w repozytoriach węzłów.

## Zakres niezweryfikowany

Zmiany sprawdzono na węźle wzorcowym wbudowanym w tester (114 kontroli, werdykt
ZGODNY) oraz zestawem 36 wstrzykiwanych usterek, w tym czterema odwzorowującymi
zgłoszenia z tego badania. **Nie sprawdzono ich na sprzęcie** — wymaga to
regeneracji `protocol_gen` i przebudowy firmware obu węzłów, co należy do ich
repozytoriów.
