# Stan prac

Dokument roboczy: bieżący etap, przyjęte ustalenia, następne kroki.
Aktualizowany na koniec każdej sesji roboczej.

**Ostatnia aktualizacja: 2026-09-20**

## Etapy

Kolejność zmieniona 2026-09-19: etap 4 wstrzymany, etap 5 pominięty na razie
(brak sprzętu), etap 6 wysunięty na bieżący. Uzasadnienie przy każdym etapie
niżej.

| Etap | Zakres | Stan |
|---|---|---|
| 0 | Domknięcie stanu wyjściowego, tagi `pre-profile2`, archiwum obrazów firmware | gotowe |
| 1 | Wspólna baza: rejestry, generator, walidator, bootloader, biblioteka hosta | gotowe (część dokumentacji do uzupełnienia) |
| 2 | Migracja pierwszego węzła na profil 2 (MPSWP) | gotowe, zweryfikowane na sprzęcie (fw 3.1 build 9, 36/36 kontroli) — **zaległość: grupa H, stabilność 24 h, odłożona** |
| 3 | Hosty: CanSensorHub, CanSensorLoggerPi | gotowe |
| 4 | Migracja MPCC na profil 2 (symbole/rejestry, handlery profilu 2, warstwa CAN, bootloader przez SWD) | **wstrzymane** — częściowo wykonane (zamiana symboli `WSC_`→`MPC_`, rejestracja czujnika AFE, poprawka indeksowania `s_seq`), reszta odłożona |
| 5 | CanGnssNode, CanGeigerProbe (nowe węzły, od zera na wspólnej bazie) | **pominięte na razie** — brak gotowego sprzętu/PCB |
| 6 | Przegląd dokumentacji i spójności całej rodziny projektów, upublicznienie | **bieżący etap** — zakres wg [`TODO.md`](../TODO.md) (audyt spójności dokumentacji, osobna sesja robocza, 2026-09-18); realizacja per repozytorium na sygnał |

## Zrealizowane

**Repozytorium** `github.com/bartkepl/CanBusCommon`, gałąź `main`, wpięte jako
podmoduł `common/` w MPSWP, MPCC i CanSensorLoggerPi. Adres podmodułu wskazuje
URL publiczny, więc zmiana widoczności repozytorium nie wymusi modyfikacji
w projektach zależnych. CanSensorHub (C#/.NET) nie korzysta z podmodułu —
warstwa protokołu jest tam reimplementowana w `CanSensorHub.Core.Protocol`.

**Etap 0.** Tagi `pre-profile2` w pięciu repozytoriach. MPSWP: oprogramowanie na
`main`, zmiany sprzętowe na `hw/pcb-2026-09`. Obrazy firmware zalanego modułu
objęte kontrolą wersji (`MPSWP/releases/`) wraz z manifestami; wcześniej
istniały wyłącznie jako nieśledzone pliki lokalne. Zgodność obrazu wycofania
z modułem potwierdzona odczytem `GET_INFO`: proto 1, fw 2.7, build 7, hw 1.2,
konfiguracja Release. UID egzemplarza `4F001C000A50305853353120`.

**Etap 1.**

| Element | Weryfikacja |
|---|---|
| 5 rejestrów + `common.yaml` | — |
| `spec.py` — scalanie warstwy wspólnej ze specyfikacją urządzenia | układ podmodułu i warsztatowy |
| `generate.py` → `protocol_gen.{h,c,py}` | tryb `--check` dla CI |
| `validate_ecosystem.py` | 55 kontroli |
| `test_validator.py` | 14 z 14 naruszeń wykrytych |
| `bootloader/` — wspólne źródła | preprocesor arm-none-eabi, ścieżki v1.0 i v1.1 |
| `host/python/mpcan/` | 43 z 43 kontroli kontraktu |

**Etap 2 — MPSWP na profilu 2.** Węzłem pilotażowym jest stacja pogodowa
(uzasadnienie w sekcji poniżej). Zakres wykonany:

- `protocol/device.yaml` zastępuje zniesione `protocol.yaml` i `generate.py`;
- prefiks symboli protokołu `WSC_` → `MPC_` (485 wystąpień w 20 plikach);
  symbole modułów firmware zachowują dotychczasowy prefiks, ponieważ nie należą
  do warstwy protokołu;
- `GET_INFO` rozszerzone do 28 B, `LOAD_DEFAULTS` z bajtem zabezpieczającym,
  egzekwowanie `CAL_LOCK`, komendy `GET_CAPABILITIES`, `LIST_PARAMS`,
  `LIST_CHANNELS`, `SET_TIME_SYNC`, `GET_COUNTERS`;
- liczniki CAN rozdzielone według przyczyny odrzucenia ramki;
- aplikacja PC przeniesiona na bibliotekę `mpcan`; `frame.py` i `transport.py`
  sprowadzone do re-eksportów;
- narzędzie flashujące odczytuje typ urządzenia z odpowiedzi `HELLO`
  bootloadera v1.1 wzwyż i odmawia wgrania obrazu przeznaczonego dla innego
  typu węzła.

| Weryfikacja | Wynik |
|---|---|
| Kompilacja firmware | 29 jednostek, zero ostrzeżeń |
| Nierozwiązane symbole aplikacji | brak (kontrola na plikach obiektowych) |
| Testy aplikacji PC | 25 z 25 |
| Zgodność ekosystemu (MPSWP + MPCC) | 82 kontrole |
| Kontrakt generator ↔ kodek | 43 z 43 |

**Obraz do wgrania powstaje wyłącznie w STM32CubeIDE.** Lokalny toolchain
(binutils 10.3.1) nie przetwarza skryptu linkera generowanego przez nowszą
wersję CubeIDE — zgłasza błąd przy sekcji `.ARM.extab`. Kompilacja lokalna służy
zatem wyłącznie kontroli poprawności źródeł; artefaktów z niej nie należy
traktować jako obrazu produkcyjnego.

## Ograniczenia zmian w węzłach

Zakres swobody różni się między węzłami i wyznacza kolejność prac.

| Węzeł | Aplikacja | Bootloader | Droga wgrania |
|---|---|---|---|
| MPSWP | dowolne zmiany | zmiana możliwa, wysokie ryzyko | CAN (aplikacja), BOOT0 + fabryczny bootloader ST (bootloader) |
| MPCC | dowolne zmiany | dowolne zmiany | SWD |
| Pozostałe | dowolne zmiany | dowolne zmiany | SWD |

MPSWP pracuje w obudowie zalanej, ale ma sprawny bootloader CAN, więc wymiana
aplikacji jest operacją rutynową. Pin BOOT0 jest wyprowadzony, co umożliwia
wgranie nowego bootloadera przez fabryczny bootloader STM32 — ścieżkę tę należy
traktować jako ostateczność ze względu na ryzyko.

**Wymóg wiążący:** każde narzędzie hosta komunikujące się z bootloaderem musi
zachować wsparcie dla wersji 1.0, obecnej w MPSWP. Wymóg dotyczy narzędzi, nie
samego bootloadera — ten może być rozwijany.

MPCC nie osiągnął jeszcze wersji 1.0. Nie przeprowadzono testów toru ADC ani
pozostałych podsystemów; projekt był świadomie odkładany na rzecz MPSWP.

Zgodność wsteczna protokołu aplikacyjnego jest pożądana, lecz nie jest wymagana.
Wyjątkiem pozostaje protokół bootloadera MPSWP.

## Wybór węzła do migracji pilotażowej

Oba warianty są dopuszczalne; różnią się rodzajem ryzyka, nie jego wielkością.

| Kryterium | MPSWP | MPCC |
|---|---|---|
| Czas iteracji | wolniejszy (CAN) | szybszy (SWD) |
| Dojrzałość sprzętu | zweryfikowany, czujniki działają | tor ADC nietestowany |
| Wartość diagnostyczna wyniku | anomalia wskazuje na zmianę protokołu | anomalia może pochodzić ze sprzętu lub z protokołu |

**Decyzja: migracja aplikacji na MPSWP.** Sprzęt jest zweryfikowany,
a telemetria porównywalna z danymi historycznymi, więc każda rozbieżność po
migracji wskazuje na zmianę protokołu. Migracja MPCC łączyłaby zmianę protokołu
z uruchamianiem nieprzetestowanego toru pomiarowego, co utrudnia rozdzielenie
przyczyn błędu.

Prace nad bootloaderem prowadzone są równolegle na MPCC: dostęp przez SWD, a
jego bootloader i tak wymaga przebudowy ze względu na usterkę okna „knock".

## Ustalenia projektowe

**Protokół bootloadera v1.0 — zakres zamrożony w narzędziach.** Opcode'y
0x70–0x78, blok 512 B, CRC32 zlib oraz CRC16 CCITT-FALSE, magic `0xB00710AD`,
`BL_NODE_ID` 0x01, okno „knock" 250 ms, odpowiedź `HELLO` bez UID. Obraz zajmuje
13 548 B z 16 384 B slotu.

**Aktualizacja aplikacji przez CAN nie może zablokować węzła.** Bootloader ma
trzy niezależne drogi wejścia w tryb programowania; jedynym nieodwracalnym
działaniem jest zapis stron flasha 0–7, którego żadna procedura nie wykonuje.
Procedura: [`docs/UPDATE_SEALED.md`](docs/UPDATE_SEALED.md).

**Numery opcode'ów 0x0E–0x11 pozostają wycofane.** Nowe komendy uniwersalne
zaczynają się od 0x12. Numer 0x11 oznaczał `ENTER_BOOTLOADER` z bajtem guard
`0xB0`; komenda `SET_TIME_SYNC` umieszczona pod tym numerem trafiałaby w guard
średnio raz na 256 synchronizacji, ponieważ jest nadawana broadcastem, a jej
ładunek rozpoczyna młodszy bajt uniksowego znacznika czasu. Wycofanie kosztuje
cztery numery z trzydziestu dwóch i pozostaje zasadne także po pełnej migracji
floty: archiwalne obrazy firmware mogą zostać ponownie wgrane jako obraz
wycofania.

**Wartość 0x0D oznacza `ENTER_BOOTLOADER` w całym ekosystemie.** Wynika
z bootloadera MPSWP. Bajt guard rozstrzyga niezgodność w obu kierunkach, więc
przyjęcie tej wartości nie prowadzi do niezamierzonego wejścia w bootloader.

**Identyfikatory kanałów telemetrii MPSWP (0x01–0x06) pozostają niezmienione.**
Podstawą jest ciągłość danych historycznych w plikach CSV loggera, nie
niemożność zmiany firmware.

**Usterka okna „knock" w bootloaderze MPCC.** Wersja MPCC odpowiadała na
opcode'y aplikacyjne i zaliczała je jako „knock", przez co część startów
kończyła się pozostaniem w trybie programowania zamiast uruchomieniem
aplikacji. Wersja MPSWP zawiera poprawkę, która nie została przeniesiona.
Wspólne źródło bazuje na wersji poprawionej. MPCC wymaga przebudowy i wgrania
bootloadera przez SWD.

## Zakres zmian w MPCC względem stanu wyjściowego

Opcode'y 0x0D–0x10 → 0x80–0x83. Zdarzenia 0x0A i 0x0B → 0x80 i 0x81. Kanały
telemetrii ADC0–ADC6 z 0x02–0x08 → 0x20–0x26. `VDDA` z 0x09 → 0x0B. Prefiks
symboli `WSC_` → `MPC_`.

## Następne kroki

**Etap 2 — zamknięty**, poza grupą H. Firmware 3.1 build 9 wgrany i
zweryfikowany na sprzęcie (36/36 kontroli grup C–G, procedura
[`MPSWP/docs/TEST_PROFILE2.md`](https://github.com/bartkepl/MPSWP/blob/main/docs/TEST_PROFILE2.md)).
Zaległość odłożona świadomie: grupa H (praca ciągła 24 h, liczniki po dobie,
test odłączenia magistrali) — do wykonania później, nie w ramach etapu 6.

**Etap 4 — MPCC — wstrzymany.** Wykonano zamianę symboli i rejestracji
(commit `firmware/MPCC`), nie wykonano: handlerów profilu 2 (`GET_INFO` 28 B,
`GET_CAPABILITIES`, `LIST_PARAMS`, `LIST_CHANNELS`, `SET_TIME_SYNC`,
`GET_COUNTERS`), warstwy CAN (`wsc_can_send_wait`, `TransmitFifoPriority`),
przebudowy bootloadera na wspólne źródła (usuwa usterkę okna „knock") i wgrania
przez SWD. Specyfikacja `MPCC/protocol/device.yaml` jest gotowa od etapu 1;
wznowienie nie wymaga ponownej analizy, tylko kontynuacji. Powód wstrzymania:
zmiana priorytetu na etap 6.

**Etap 5 — CanGnssNode, CanGeigerProbe — pominięty.** Powód: brak gotowego
sprzętu/PCB dla obu węzłów w chwili podjęcia decyzji (2026-09-19). Rejestry
(`device_types.yaml`, `node_addresses.yaml`) mają już przydzielone zakresy
adresów (0x20–0x2F, 0x30–0x3F) i typy urządzeń (0x0003, 0x0004) — przydział
numerów nie czeka na sprzęt i nie wymaga rewizji przy wznowieniu.

**Etap 6 — bieżący.** Przegląd dokumentacji i spójności całej rodziny
projektów. Zakres i lista pozycji: [`TODO.md`](../TODO.md) w korzeniu
`CANbusSensors/` — wynik audytu przeprowadzonego w osobnej sesji roboczej
2026-09-18, obejmujący wszystkie repozytoria rodziny (poza
`MSPSC_M12ConnAdapter`, jeszcze bez repozytorium git). Realizacja pozycji
następuje repozytorium po repozytorium, na sygnał — ten dokument nie powiela
listy, żeby nie powstały dwa niezależnie aktualizowane źródła tego samego
stanu.

Poza pozycjami z `TODO.md`: karty referencyjne `PROTOCOL_CORE.md`,
`ADDRESS_PLAN.md` i `CONFORMANCE.md` (zapowiedziane w tym dokumencie) oraz
`LICENSE` (MIT) — dodane 2026-09-19. `LICENSE` w pozostałych repozytoriach bez
niego (CanSensorHub, CanGeigerProbe, ControlPanelV3S) — jako warunek wstępny
upublicznienia — pozostaje w `TODO.md`, do wykonania per repozytorium.

## Polecenia weryfikacyjne

Specyfikacja — czy opis jest spójny:

```bash
python tools/validate_ecosystem.py            # zgodność całej magistrali
python tools/test_validator.py                # test negatywny walidatora
python tools/test_host_codec.py               # kontrakt generator ↔ kodek
python protocol/generate.py <device.yaml>     # generacja
python protocol/generate.py --check <...>     # CI: aktualność plików
```

Węzeł — czy firmware zachowuje się zgodnie z opisem:

```bash
cd tools/conformance
python -m canconf run --port COM5 --node 0x01     # badanie węzła
python -m canconf selftest                        # czy tester wykrywa niezgodność
python -m canconf catalog --check ../../docs/conformance-tests.md
```

## Tester zgodności (2026-09-20)

`tools/conformance/` — badanie węzła metodą czarnej skrzynki, bez znajomości
jego typu. Zakres sprawdzenia wyprowadzany z `common.yaml` i rejestrów
w czasie działania, więc obsługuje także węzły, które dopiero powstaną;
raport stempluje `base_hash` warstwy wspólnej.

| Element | Stan |
|---|---|
| 114 kontroli w 14 grupach, z identyfikatorami stałymi | gotowe |
| Cztery poziomy ingerencji; operacje nieodwracalne za osobną zgodą | gotowe |
| Tory: slcan (dowolny COM), odtwarzanie zapisu, węzeł wzorcowy | gotowe |
| Raport HTML / JSON / Markdown + zapis ramek | gotowe |
| CLI z widokiem na żywo i GUI (Tkinter) nad wspólnym jądrem | gotowe |
| Test własny: 32 wstrzykiwane usterki | 32/32 wykryte **właściwą** kontrolą |
| Dokumentacja: [`docs/conformance-tester.md`](docs/conformance-tester.md), [manual testów](docs/conformance-tests.md) | gotowe |

Czasy odpowiedzi są **mierzone i raportowane, nie oceniane** — standard nie
określa dla nich wymagań, a liczba wzięta z sufitu zaczęłaby żyć jako kryterium.
Raporty JSON z kolejnych przebiegów są materiałem, z którego progi dałoby się
kiedyś wyprowadzić.

## Uzgodnienie CAPABILITIES z implementacją

Zagadnienie międzyrepozytoryjne, wykryte 2026-09-20 podczas rozpisywania etapu 4.
Oba istniejące węzły deklarują w `CAPABILITIES` cztery zdolności, których
firmware nie implementuje:

| Zdolność | Element | MPCC | MPSWP | Podstawa w kodzie obu węzłów |
|---|---|---|---|---|
| `SELF_TEST` | komenda `0x21` | deklaruje | deklaruje | `wsc_selftest_post()`, `wsc_selftest_fail()` — są |
| `STATUS_EXT` | komenda `0x20` | deklaruje | deklaruje | `wsc_safety_boot_count()`, `wsc_safety_last_fault()` — są |
| `COUNTERS` → `CLEAR_COUNTERS` | komenda `0x22` | deklaruje | deklaruje | liczniki warstwy CAN — są |
| `ADDR_CONFLICT_DETECT` | zdarzenie `0x0D` + logika startowa | deklaruje | deklaruje | brak — jedyna realnie nowa logika |

MPSWP ma autotest POST i okresowy, lecz **nie komendę** `SELF_TEST`; bit
zdolności odnosi się do komendy, nie do mechanizmu wewnętrznego. Rozróżnienie
łatwo przeoczyć.

**Dlaczego to usterka, a nie nieścisłość opisu.** Host generyczny konfiguruje się
na podstawie bitmapy i wykrywa rozbieżność dopiero przy użyciu komendy,
otrzymując `ERR_UNKNOWN_CMD`. Deklaracja ponad stan jest zatem gorsza od
niezgłoszenia zdolności. Tester zgodności bada to kontrolami `CAP-010`
i `CAP-011`; przy obecnym firmware **oba węzły ich nie przechodzą**.

Odstępstwo nie powoduje dziś awarii, ponieważ żaden host nie rozgałęzia się
jeszcze na bitmapie: w CanSensorHub metoda `Supports()` jest zdefiniowana, lecz
nigdzie nie wywoływana, a rejestrator dekoduje ramkę identyfikacyjną bez
podejmowania decyzji na jej podstawie. Jest to usterka utajona — ujawni ją
pierwszy host, który zacznie bitmapie ufać, czyli dokładnie ten scenariusz, dla
którego bitmapa powstała.

**Zakres prac w trzech repozytoriach:**

| Repozytorium | Zakres | Stan |
|---|---|---|
| MPCC | dopisać cztery obsługi — [`docs/PLAN_MIGRACJI_PROFIL2.md`](https://github.com/bartkepl/MPCC/blob/main/docs/PLAN_MIGRACJI_PROFIL2.md), pozycje B, D8, D9 | wariant przyjęty |
| MPSWP | dopisać te same cztery obsługi — ten sam kod, dwa węzły | wariant przyjęty 2026-09-20 |
| CanSensorHub | maska zdolności jest zapisaną na sztywno kopią (`MpswpCapabilities.Mask`), z której korzysta symulator — musi wejść **w tym samym commicie** co zmiana `device.yaml` | wynika z powyższych |

CanSensorLoggerPi nie wymaga zmian.

**Rozstrzygnięcie: dopisać obsługi w obu węzłach.** Uzasadnienie i odrzucony
wariant: [ADR 0001](docs/adr/0001-capabilities-odpowiada-implementacji.md).

Przesądziły dwa ustalenia. Trzy z czterech obsług są opakowaniami na funkcje już
obecne i działające w obu modułach, więc różnica nakładu między wariantami jest
mniejsza, niż zakładano. Zdjęcie bitu `ADDR_CONFLICT_DETECT` wymagałoby ponadto
zmiany w specyfikacji wspólnej — `registry/node_addresses.yaml` określa
wykrywanie konfliktu adresu jako **obowiązkowe** — czyli dopasowania standardu
do implementacji zamiast odwrotnie.

Kolejność: MPCC jest poligonem, bo ma dostęp przez SWD. Wgranie do zalanego
MPSWP następuje osobnym cyklem dopiero po weryfikacji na MPCC.

**Dług konstrukcyjny wskazany przy okazji.** Zbiór zdolności istnieje
w czterech miejscach: `device.yaml` → `protocol_gen.h` → stała w C# → symulator.
Powielenie tej samej klasy doprowadziło wcześniej do rozjechania
`protocol_gen.py` w rejestratorze o całą generację protokołu. Domknięciem
byłoby wyprowadzenie maski po stronie C# z tego samego źródła co reszta, a nie
przepisywanie jej ręcznie.

## Zagadnienia otwarte

- Katalog `__pycache__` nadal śledzony w MPCC (potwierdzone 2026-09-19,
  20 plików) — do wyłączenia w `.gitignore`; drobne, poza zakresem `TODO.md`.
- Repozytorium prywatne do czasu zakończenia etapu 6.
- **Luka w standardzie:** `common.yaml` nie określa układu odpowiedzi
  `READ_AVG`. Firmware odsyła cały ładunek telemetryczny (wartość pod offsetem
  2), a odbiorca czyta od offsetu 0 — rozbieżność wykryta badaniem `canconf`
  na MPSWP 3.2 build 10 (kontrola `CHN-005`). Przetrwała, bo żaden host nie
  dekoduje tej wartości: procedura odbiorcza sprawdza sam status, a rejestrator
  korzysta z telemetrii rozgłaszanej. Do rozstrzygnięcia: sama wartość `i32`
  ze statusem odczytu czy ładunek telemetryczny bez `qual`.
- **Luka w standardzie:** układy ładunków zdarzeń (`universal_events`) istnieją
  wyłącznie jako proza w polu `desc`, nie jako dane maszynowe. Tester policzył
  `HEARTBEAT` na 6 B zamiast 7 B, pomijając szerokość `uptime_s` (u16) —
  kontrola `EVT-004`, gdzie racja jest po stronie firmware. Domknięciem byłby
  strukturalny opis ładunku, wzorem `info_layout` i `counters_layout`, z którego
  wyprowadza się i generator, i tester. Ta sama klasa luki co kodowanie bajtu
  typu parametru w `LIST_PARAMS`.
- **Luka w standardzie:** opis `READ_SENSOR` nie mówi, jak ma odpowiedzieć
  czujnik obecny, lecz bez danych. MPSWP zwraca `ERR_NOT_READY` dla AS3935
  (brak wyładowania) i PCF8574 (ekspander, z założenia nie mierzy); tester
  traktuje to jako naruszenie (`SEN-005`), choć kod statusu znaczy dokładnie
  „dane jeszcze niedostępne".
- Segmenty pośrednie krótsze niż 7 B (`STR-008`) są rozwiązaniem zamierzonym —
  rekordy `LIST_PARAMS` po 3 B i `READ_SENSOR` po 6 B nie są dzielone między
  ramki. Do udokumentowania, żeby kolejne badanie nie zgłaszało tego ponownie.
- **Luka w standardzie:** kodowanie bajtu typu parametru w `LIST_PARAMS`
  (`u8`=0, `u16`=1, `u32`=2, `i16`=3, `i32`=4, `f32`=5) jedzie na magistralę,
  ale istnieje wyłącznie jako kolejność listy w `protocol/generate.py` — nie ma
  go w `common.yaml`. Przestawienie tam literałów zmieniłoby znaczenie bajtu
  wysłanego przez zalany moduł. Do przeniesienia do `common.yaml`.
- **Luka w standardzie:** przypisanie bitów `CAPABILITIES` do komend jest tylko
  w `docs/profile.md`; naturalnym domknięciem byłoby pole `capability:` przy
  wpisach `universal_opcodes`.
- Sprostowanie do rozważenia: `docs/komendy.md` podaje dla `GET_TIME`/`SET_TIME`
  format „7 B BCD”, a `host/python/mpcan/codec.py` opisuje te pola jako binarne
  („sterownik RTC konwertuje na BCD po swojej stronie”). Tester nie rozstrzyga
  formatu — sprawdza wyłącznie długość 7 B.

## Etap 3 — CanSensorHub (wykonane)

Repozytorium `github.com/bartkepl/CanSensorHub`. Praca nie była wcześniej objęta
kontrolą wersji — repozytorium istniało bez żadnego commita.

Aplikacja jest **warunkiem wstępnym** aktualizacji firmware: wgrywanie odbywa się
przez jej narzędzie bootloadera, a po starcie węzła to ona dekoduje ramkę
identyfikacyjną i telemetrię profilu 2.

| Element | Zakres |
|---|---|
| `Core/Protocol/DeviceIdentity.cs` | dekodowanie ramki identyfikacyjnej 4/21/28 B, rozpoznawanie profilu, bitmapa `DeviceCapability`, wspólne bajty zabezpieczające |
| `Modules.Mpswp` | przenumerowanie na profil 2, komendy uniwersalne 0x12–0x16, parametry `CAL_LOCK` i `HEARTBEAT_PERIOD` |
| `Core/Bootloader` | odczyt typu urządzenia z odpowiedzi `HELLO` wersji 1.1 |
| narzędzie bootloadera | odmowa wgrania obrazu przeznaczonego dla innego typu węzła, **przed** skasowaniem pamięci |
| widok urządzenia | niezgodność typu urządzenia traktowana poważniej niż różnica wersji |

Kompilacja całego rozwiązania: 0 błędów, 0 ostrzeżeń.

Kolejność wynikająca z zależności: CanSensorHub musi zostać zbudowany i
uruchomiony **przed** wgraniem firmware profilu 2 (finalnie 3.1 build 9) do stacji pogodowej.

## Etap 3 — hosty (wykonane)

**CanSensorHub** obsługuje profil 2 i jest warunkiem wstępnym aktualizacji
firmware: wgrywanie odbywa się przez jego narzędzie bootloadera, a po starcie
węzła to ono dekoduje ramkę identyfikacyjną i telemetrię.

**CanSensorLoggerPi** przeniesiony na podmoduł i bibliotekę `mpcan`. Usunięta
własna kopia `protocol_gen.py`, która pochodziła ze starszej generacji protokołu
niż repozytorium źródłowe — to ona była bezpośrednią przyczyną przejścia na
podmoduł.

Rejestrator korzysta z warstwy **niezależnej od typu urządzenia**
(`mpcan.universal`). Identyfikator kanału telemetrii jest identyfikatorem
wielkości fizycznej z rejestru globalnego, więc ten sam numer oznacza tę samą
wielkość na każdym węźle. Rejestrator nie zawiera zatem tablic żadnego
konkretnego urządzenia i obsługuje dowolny węzeł magistrali, także przyszły —
jest to praktyczny efekt ujednolicenia rejestrów.

Ciągłość zapisów zachowana: rejestr globalny nazywa kanał `0x06` jako `IAQ`
zamiast `IAQ_BME`, a wielkość `0x0D` jako `LIGHTNING_DIST` zamiast `LIGHTNING`.
Identyfikatory kanałów zachowano właśnie po to, by nie zrywać ciągłości danych
historycznych, a zmiana nagłówka kolumny zerwałaby ją tak samo skutecznie —
warstwa zapisu odwzorowuje więc nazwy na historyczne.

## Usterki wykryte podczas migracji i weryfikacji

Migracja pierwszego węzła ujawniła cztery defekty, z których żaden nie ujawniał
się wcześniej, ponieważ dotychczasowe transfery segmentowane były krótsze.

1. **Firmware gubił segmenty odpowiedzi wieloramkowej.** Kolejka nadawcza
   przepełniała się, bo segmenty są kolejkowane szybciej, niż magistrala zdąży
   je wysłać. `LIST_PARAMS` wysyłał 39 segmentów, docierało 35.
2. **Kolejność nadawania była przestawiona.** `TransmitFifoPriority` wyłączone:
   przy jednakowych identyfikatorach bxCAN nadaje według numeru skrzynki, nie
   kolejności zgłoszenia. Zaobserwowano odbiór w kolejności 0, 1, 3, 2.
3. **Oba asemblery hosta** (`mpcan` i CanSensorHub) finalizowały transfer na
   segmencie końcowym i sklejały niekompletny wynik w krótszy bufor bez sygnału
   błędu. Przy ramce identyfikacyjnej dawało to 21 bajtów — nieodróżnialne od
   profilu 1, więc węzeł profilu 2 byłby rozpoznany jako starszy.
4. **Narzędzie archiwizujące** nadpisywało artefakty, pozostawiając manifest
   opisujący obraz, którego w katalogu już nie było.

Defekt trzeci był najpoważniejszy: zamieniał błąd transmisji w dane wyglądające
na poprawne. Wszystkie cztery są naprawione i pokryte testami.

## Dokumentacja

Trzy serwisy dokumentacji w jednym układzie (MkDocs Material, język polski,
katalog `docs/`, budowa w trybie `--strict` bez ostrzeżeń):

| Repozytorium | Zakres |
|---|---|
| CanBusCommon | 13 stron: model warstwowy, identyfikator, profile, komendy, telemetria, status, rejestry, generator, walidacja, biblioteka hosta, bootloader, integracja nowego węzła |
| MPSWP | zapis migracji na profil 2, procedura odbiorcza w nawigacji, poprawki stron zdezaktualizowanych przez migrację |
| CanSensorHub | architektura, warstwa protokołu, narzędzie bootloadera, dodawanie modułu, budowanie |

Wybrano MkDocs Material, ponieważ buduje strony MPSWP od początku projektu
i jest zainstalowany w środowisku. Zensical rozważono jako następcę; treść jest
zwykłym Markdownem w układzie katalogów zgodnym z MkDocs, więc zmiana
generatora nie wymaga przepisywania stron.

**Wszystkie pozycje `TODO.md` dotyczące CanBusCommon zamknięte 2026-09-19:**
`LICENSE` (MIT), rozbieżności liczbowe w tym dokumencie (5 rejestrów nie 6,
43 kontrole kontraktu nie 40), zduplikowany akapit i nieaktualne wpisy
w „Zagadnienia otwarte” (usunięte przy zmianie kolejności planu), adnotacja
„zarezerwowane” przy opcode'zie `0x77` w `docs/bootloader.md`, karty
referencyjne `PROTOCOL_CORE.md`/`ADDRESS_PLAN.md`/`CONFORMANCE.md`. Te ostatnie
celowo nie powielają treści stron `docs/` — są jednoekranowymi wyciągami
z odsyłaczem do pełnego omówienia, żeby nie powstało drugie, niezależnie
aktualizowane źródło tych samych tabel.

Pozostaje do etapu 6: przegląd pozostałych repozytoriów wg `TODO.md`
przed upublicznieniem.
