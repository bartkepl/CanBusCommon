# Manual testów zgodności

Procedura badania węzła [testerem zgodności](conformance-tester.md) wraz ze
spisem wykonywanych kontroli. Dokument opisuje **co się bada, w jakiej
kolejności, czym to grozi i jak czytać wynik**.

Relacja do pozostałych dokumentów:

| Dokument | Rola |
|---|---|
| [`CONFORMANCE.md`](https://github.com/bartkepl/CanBusCommon/blob/main/CONFORMANCE.md) | lista kontrolna do odhaczenia **przez człowieka** podczas przeglądu implementacji |
| ten manual | procedura badania **automatycznego** i spis kontroli |
| [Tester zgodności](conformance-tester.md) | opis samego programu: instalacja, opcje, architektura |

Obie listy się uzupełniają i żadna nie zastępuje drugiej. Sekcja
[Poza zasięgiem](#poza-zasiegiem-testu-automatycznego) wymienia wprost te
pozycje `CONFORMANCE.md`, których metoda czarnej skrzynki nie rozstrzyga.

---

## Przed badaniem

### Czego potrzeba

- węzeł podłączony do magistrali, zasilony, z poprawną terminacją;
- adapter CAN na porcie szeregowym (slcan) ustawiony na **prędkość magistrali**
  — domyślnie 500 kbit/s;
- adres badanego węzła. Jeśli nieznany: `python -m canconf scan --port <port>`.

### Decyzja pierwsza: gdzie stoi węzeł

To rozstrzyga poziom ingerencji i jest **jedyną decyzją, której narzędzie nie
podejmie za operatora**.

!!! danger "Węzeł pracujący w instalacji pomiarowej"
    Dopuszczalny jest wyłącznie poziom `passive`. Nie nadaje ani jednej ramki,
    więc nie wpływa na nic — ale też nie rozstrzygnie niczego poza telemetrią,
    zdarzeniami i ciągłością liczników sekwencji.

    ```bash
    python -m canconf run --port <port> --node 0x01 --level passive --observe 120
    ```

    Na tym poziomie warto wydłużyć okno obserwacji: `HEARTBEAT` o okresie 10 s
    daje w oknie 30 s dwa, może trzy zdarzenia — za mało, by cokolwiek
    powiedzieć o stabilności.

!!! success "Węzeł na stanowisku"
    Domyślny `readonly` wykonuje 105 ze 126 kontroli i nie zmienia stanu węzła
    zgodnego ze standardem. To jest poziom, na którym badanie ma sens przy
    przeglądzie nowego firmware.

### Decyzja druga: jak daleko posunąć się z niezgodnym

Poziom kontroli wynika nie z tego, co robi na węźle **zgodnym** — tam wszystkie
są nieszkodliwe — lecz z tego, co się stanie, gdy węzeł okaże się niezgodny
i mimo wszystko wykona to, co powinien odrzucić.

| Skutek na węźle niezgodnym | Poziom | Przykład |
|---|---|---|
| cofa się sam | `readonly` | `RESET` bez bajtu zabezpieczającego |
| cofa się zdjęciem zasilania | `readonly` | `ENTER_BOOTLOADER` bez bajtu |
| cofa je tester | `write` | zapis parametru z przywróceniem |
| **nie cofa się niczym** | osobna zgoda | `LOAD_DEFAULTS` → utrata kalibracji |

Ostatni wiersz jest powodem, dla którego sonda `LOAD_DEFAULTS` **nie** należy do
poziomu `readonly`, choć formalnie jest takim samym sprawdzeniem bajtu
zabezpieczającego co `RESET`. Zasilanie przywróci węzeł po niechcianym
restarcie; nie przywróci skasowanej kalibracji.

---

## Przebieg badania

### 1. Rozpoznanie

```bash
python -m canconf scan --port <port>
```

```
  0x01  28 B, profil 2, fw 3.1, typ 0x0001 MPSWP, UID 4F001C000A50305853353120
```

Sprawdź, czy adres i typ zgadzają się z
[planem adresacji](rejestry.md#plan-adresacji). UID identyfikuje **fizyczny
egzemplarz** niezależnie od `NODE_ID` — zanotuj go, bo trafia do raportu
i pozwala później stwierdzić, którą płytkę badano.

### 2. Przebieg zasadniczy

```bash
python -m canconf run --port <port> --node 0x01 --out reports/
```

Trwa zwykle 40–60 s, z czego większość to okno obserwacji. Telemetria
i zdarzenia zbierane są przez **cały** przebieg — okno na końcu tylko uzupełnia
materiał do zadanej długości, więc wydłużanie części czynnej nie wydłuża
całości.

### 3. Przebieg rozszerzony (opcjonalnie)

Po przeglądzie wyniku z poziomu `readonly`, na węźle na stanowisku:

```bash
python -m canconf run --port <port> --node 0x01 --level write \
    --allow-clear-counters --allow-self-test
```

A przy odbiorze końcowym, gdy węzeł nie jest jeszcze w instalacji:

```bash
python -m canconf run --port <port> --node 0x01 --level full \
    --allow-all --observe 60
```

`--allow-all` **nie obejmuje** `--allow-load-defaults`. Tę zgodę przyznaje się
świadomie i osobno, mając gotową procedurę rekalibracji.

### 4. Odczyt raportu

Otwórz plik `.html`. Kolejność czytania odpowiada kolejności sekcji:

1. **Werdykt** i liczniki — rozstrzygnięcie;
2. **Do poprawy** — każda pozycja `FAIL` z uzasadnieniem, oczekiwaniem,
   obserwacją, odsyłaczem do standardu i ramkami dowodowymi;
3. **Do rozważenia** — `WARN`: zachowania dopuszczalne, lecz wymagające decyzji
   przed wdrożeniem;
4. **Czasy** — dane porównawcze, bez werdyktu;
5. **Poza zasięgiem** — czego badanie nie rozstrzygnęło.

---

## Jak czytać wyniki

### Werdykty pojedynczych kontroli

| Werdykt | Znaczenie |
|---|---|
| **PASS** | wymaganie spełnione |
| **FAIL** | wymaganie naruszone — węzeł **nie jest** zgodny |
| **WARN** | zachowanie dopuszczalne przez standard, ale wątpliwe w instalacji docelowej (build Debug, `TELEMETRY_SYNTH=1`, adres z puli testowej) |
| **SKIP** | kontrola **nie została wykonana** — brak capability, za niski poziom, brak danych. **Nie jest to wynik pozytywny** |
| **INFO** | pomiar bez kryterium (czasy, mapa obsługiwanych komend) |

!!! warning "SKIP nie znaczy „w porządku”"
    Każdy `SKIP` ma podany powód i warto go przeczytać. „Komenda
    `GET_COUNTERS` nieobsługiwana przez węzeł” to informacja o możliwościach
    węzła. „Poziom ingerencji `readonly` nie obejmuje…” to informacja o tym, że
    badanie było węższe, niż mogło być.

### Werdykt końcowy

| Werdykt | Kiedy | Kod wyjścia |
|---|---|---|
| **ZGODNY** | zero `FAIL`, zero `WARN` | 0 |
| **ZGODNY Z ZASTRZEŻENIAMI** | zero `FAIL`, co najmniej jedno `WARN` | 0 (1 z `--strict`) |
| **NIEZGODNY** | co najmniej jedno `FAIL` | 1 |
| **NIEROZSTRZYGNIĘTY** | brak łączności albo przerwanie | 2 |

### Czasy nie mają werdyktu

Standard nie określa dopuszczalnych czasów odpowiedzi, więc tester ich **nie
ocenia**. Podaje rozkład zestawiony z nominalnym czasem nadania ramki na
magistrali — dla odniesienia, nie jako kryterium. Wynik służy do porównania
węzłów między sobą i kolejnych wersji firmware tego samego węzła; raporty JSON
są do tego gotowym materiałem.

---

## Sytuacje szczególne

### Węzeł nie odpowiada

Przebieg kończy się werdyktem NIEROZSTRZYGNIĘTY i przerwaniem po suicie
identyfikacyjnej — dalsze kontrole nie miałyby podstawy. Kolejność sprawdzania:
prędkość magistrali, terminacja (120 Ω na obu końcach), zasilanie węzła, adres.
`python -m canconf scan` przemiata cały zakres i nie wymaga znajomości adresu.

### Węzeł przestał odpowiadać w trakcie

Kontrola `ERR-005` wykonywana po sondach bajtów zabezpieczających wykryje to
i powie wprost. Prawdopodobna przyczyna: węzeł zresetował się albo zatrzymał
w bootloaderze, bo **nie sprawdza bajtu zabezpieczającego** — co samo w sobie
jest wynikiem badania. Zdejmij i podaj zasilanie; jeśli węzeł wróci, powtórz
przebieg na poziomie `passive`, żeby nie powtarzać sond.

### Ramka identyfikacyjna ma 21 bajtów

Dwa różne stany, nieodróżnialne z samej ramki:

- węzeł jest **rzeczywiście profilu 1** (sprzed ujednolicenia);
- węzeł jest profilu 2, ale **transfer zgubił segment** albo ramka jest
  za krótka — 28 bajtów bez jednego segmentu daje dokładnie 21.

Tester rozstrzyga to inaczej: komendy uniwersalne o numerach powyżej wycofanych
(`GET_CAPABILITIES`, `LIST_PARAMS`, `LIST_CHANNELS`, `SET_TIME_SYNC`,
`GET_COUNTERS`) pojawiły się dopiero we wspólnej bazie. Jeżeli węzeł je
obsługuje, a ramka jest krótka — to błąd, nie starszy profil, i `ID-003` zgłasza
`FAIL`. Gdy węzeł żadnej z nich nie obsługuje, kontrola jest pomijana. Jeśli
mimo to wiadomo, że węzeł **miał** być profilu 2:

```bash
python -m canconf run ... --expect-profile 2
```

### Węzeł zgłasza konflikt adresów

`ADR-004` zgłosi `FAIL`, a raport wyjaśni brak telemetrii: węzeł, który wykrył
konflikt, **wstrzymuje telemetrię**, lecz nadal odpowiada na żądania — właśnie
po to, by dało się go przeadresować. Adresu nie zmienia sam.

### Na magistrali są inne węzły

To normalny stan i tester go uwzględnia: filtruje ruch po adresie, a adresy obce
wymienia w raporcie jako informację o otoczeniu, w którym wykonano badanie.
Kontrola `ADR-001` sprawdza natomiast, czy badany węzeł **nie odpowiada** na
cudzy adres.

---

## Poziomy a zakres badania

| Poziom | Kontrole osiągalne | Zmienia stan węzła zgodnego |
|---|---|---|
| `passive` | 22 | nie — nie nadaje ani jednej ramki |
| `readonly` | 105 | nie |
| `write` | 118 | tak, z przywróceniem i weryfikacją przywrócenia |
| `full` | 126 | tak, nieodwracalnie |

Zapisy na poziomie `write` idą do pamięci **ulotnej**: tester nie wykonuje
`SAVE_CONFIG`, więc zdjęcie zasilania przywraca stan poprzedni nawet wtedy, gdy
przywrócenie zawiodło. Sama weryfikacja przywrócenia jest osobną kontrolą
(`WR-006`) — narzędzie, które twierdzi, że przywróciło stan, a tego nie
sprawdza, zostawia po sobie węzeł w stanie nieznanym.

---

## Spis kontroli

<!-- CANCONF:KATALOG:START -->
!!! info "Sekcja generowana"
    Spis poniżej powstaje z `tools/conformance/canconf/catalog.py`, tego
    samego, z którego korzysta program. Odświeżenie:
    `python -m canconf catalog --update docs/conformance-tests.md`.

### ID — Ramka identyfikacyjna i profil

#### `ID-001` GET_INFO odpowiada, a transfer jest kompletny

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedzią jest transfer STREAM złożony ze wszystkich segmentów.

Ramka identyfikacyjna jest jedyną drogą, którą host poznaje węzeł. Bez niej każda dalsza interpretacja ramek jest zgadywaniem.

Źródło wymagania: `common.yaml: universal_opcodes/GET_INFO`, `docs/profile.md`

#### `ID-002` Długość ramki identyfikacyjnej odpowiada znanemu profilowi

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Długość złożonego transferu wynosi 4, 21 albo 28 bajtów.

Profil rozpoznaje się po długości transferu. Długość spoza zbioru {4, 21, 28} nie daje się przypisać do żadnej tablicy znaczeń.

Źródło wymagania: `docs/profile.md#ramka-identyfikacyjna`

#### `ID-003` Węzeł profilu 2 zwraca 28 bajtów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Gdy węzeł zgłasza profil 2 albo obsługuje komendy wprowadzone we wspólnej bazie, transfer ma dokładnie 28 bajtów.

Transfer 28-bajtowy, któremu zabrakło segmentu, daje 21 bajtów — wartość nieodróżnialną od poprawnej odpowiedzi profilu 1. Węzeł profilu 2 zostałby wtedy uznany za starszy, a host użyłby wobec niego niewłaściwej tablicy znaczeń.

Źródło wymagania: `CONFORMANCE.md`, `docs/profile.md`

#### `ID-004` PROTO_VERSION zgodne z wersją układu identyfikatora

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bajt 0 ramki równa się meta.proto_version ze wspólnej bazy.

Różna wersja układu identyfikatora oznacza, że pola FUNC, NODE, OBJ i ARG mogą znaczyć co innego — dekodowanie całego ruchu byłoby błędne.

Źródło wymagania: `common.yaml: meta.proto_version`, `common.yaml: info_layout`

#### `ID-005` PROFILE_VERSION zgodne z długością transferu

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** PROFILE_VERSION równe 2 wtedy i tylko wtedy, gdy transfer ma 28 bajtów.

Dwa niezależne źródła tej samej informacji. Rozbieżność oznacza, że jedno z nich kłamie, a host nie ma jak rozstrzygnąć które.

Źródło wymagania: `docs/profile.md`

#### `ID-006` Pole NODE równa się adresowi, pod którym węzeł odpowiedział

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bajt 3 ramki równa się adresowi z zapytania.

Węzeł zgłaszający inny adres niż ten, pod którym odpowiada, rozjeżdża ewidencję egzemplarzy i uniemożliwia wykrycie konfliktu adresów.

Źródło wymagania: `common.yaml: info_layout/NODE`

#### `ID-007` DEVICE_TYPE występuje w rejestrze typów urządzeń

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Wartość z offsetu 21 jest zarejestrowana i nie jest 0x0000 ani 0xFFFF.

DEVICE_TYPE jest kluczem, po którym host wybiera tablice parametrów, opcode'ów i zdarzeń specyficznych dla urządzenia. Numer spoza rejestru sprawia, że host nie ma czego wybrać.

Źródło wymagania: `registry/device_types.yaml`, `CONFORMANCE.md`

#### `ID-008` Adres węzła mieści się w zakresie przydzielonym jego typowi

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Adres należy do przedziału przypisanego zgłoszonemu DEVICE_TYPE.

Zakresy adresów są rozłączne per typ urządzenia. Węzeł poza swoim zakresem prędzej czy później zderzy się z innym typem.

Źródło wymagania: `registry/node_addresses.yaml`, `ADDRESS_PLAN.md`

#### `ID-009` UID jest niezerowy i nie składa się z samych 0xFF

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Dwanaście bajtów UID nie jest w całości zerami ani w całości 0xFF.

UID identyfikuje fizyczny egzemplarz niezależnie od NODE_ID — to jedyny pewny sposób sprawdzenia, że flashujemy właściwą płytkę. Same zera albo same jedynki oznaczają, że pole nie zostało wypełnione.

Źródło wymagania: `common.yaml: info_layout/UID`, `CONFORMANCE.md`

#### `ID-010` Dwa kolejne odczyty GET_INFO zwracają identyczne dane

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Oba transfery dają bajt w bajt ten sam bufor.

Bufor niewyzerowany przed wypełnieniem przenosi na magistralę zawartość przypadkową, która zmienia się między wywołaniami. Powtórzony odczyt ujawnia to bez zaglądania do kodu.

Źródło wymagania: `CONFORMANCE.md`, `docs/walidacja.md#usterki-wykryte-podczas-migracji`

#### `ID-011` Ramka identyfikacyjna nadana jako poprawny ciąg segmentów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Indeksy segmentów tworzą ciąg od zera, ostatni ma ustawiony bit 7.

28 bajtów nie mieści się w jednej ramce CAN, więc GET_INFO jest zawsze próbką jakości segmentacji na danym węźle.

Źródło wymagania: `docs/telemetria.md#stream-transfery-segmentowane`

#### `ID-012` Obraz nie jest zbudowany w konfiguracji Debug

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bit 0 pola BUILD_FLAGS jest wyzerowany.

Build Debug nie jest przeznaczony do zastosowań docelowych. Standard go nie zakazuje, ale zgłasza flagą, żeby dało się to zauważyć.

Źródło wymagania: `common.yaml: info_build_flags`

#### `ID-013` Adres węzła nie pochodzi z puli stanowiska testowego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Adres leży poza przedziałem 0xC0–0xFD.

Pula 0xC0–0xFD nie daje gwarancji unikalności. Węzeł instalacji docelowej z takim adresem jest bombą z opóźnionym zapłonem.

Źródło wymagania: `registry/node_addresses.yaml`, `ADDRESS_PLAN.md`


### CAP — Bitmapa CAPABILITIES

#### `CAP-001` GET_CAPABILITIES zwraca bitmapę u32

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedź niesie 4 bajty po bajcie statusu.

Host generyczny konfiguruje się wyłącznie na podstawie tej bitmapy.

Źródło wymagania: `common.yaml: universal_opcodes/GET_CAPABILITIES`

#### `CAP-002` CAPABILITIES z GET_INFO równe odpowiedzi GET_CAPABILITIES

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Obie wartości u32 są identyczne.

Ta sama informacja jest dostępna dwiema drogami. Rozbieżność znaczy, że jedna z nich pochodzi z nieaktualnego miejsca w kodzie.

Źródło wymagania: `docs/profile.md#bitmapa-capabilities`

#### `CAP-003` Bitmapa nie ustawia bitów spoza zdefiniowanego zakresu

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Ustawione są wyłącznie bity zdefiniowane w common.yaml.

Bit spoza zakresu oznacza albo pomyłkę, albo węzeł nowszy od standardu, według którego go badamy. Obie sytuacje host musi zauważyć.

Źródło wymagania: `common.yaml: capabilities`

#### `CAP-010` Zadeklarowane capability ma pokrycie w komendach

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Dla każdego zgłoszonego bitu odpowiadająca mu komenda nie zwraca ERR_UNKNOWN_CMD.

CAPABILITIES zgłaszające więcej, niż węzeł potrafi, jest gorsze od niezgłaszania niczego: host generyczny buduje na tej deklaracji swoją konfigurację i dowiaduje się o kłamstwie dopiero przy użyciu.

Źródło wymagania: `CONFORMANCE.md`, `docs/profile.md#bitmapa-capabilities`

#### `CAP-011` Komenda obecna jest zgłoszona w CAPABILITIES

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każda komenda, która odpowiada inaczej niż ERR_UNKNOWN_CMD, ma ustawiony swój bit capability.

Druga połowa tego samego wymagania: CAPABILITIES ma zgłaszać dokładnie to, co zaimplementowane. Funkcja działająca, lecz niezgłoszona, jest dla hosta generycznego nieistniejąca.

Źródło wymagania: `CONFORMANCE.md`


### CMD — Komendy uniwersalne

#### `CMD-001` PING odpowiada statusem OK

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedź RESPONSE z bajtem statusu 0x00.

Najprostsza komenda protokołu i podstawa detekcji obecności węzła.

Źródło wymagania: `common.yaml: universal_opcodes/PING`

#### `CMD-002` Odpowiedź niesie poprawne pola identyfikatora

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** FUNC równe RESPONSE, NODE równe adresowi węzła, OBJ i ARG powtarzają żądanie.

Host dopasowuje odpowiedź do żądania po polach OBJ i ARG. Węzeł, który ich nie odsyła, uniemożliwia zrównoleglenie zapytań i myli odpowiedzi między sobą.

Źródło wymagania: `common.yaml: id_layout`, `docs/model.md`

#### `CMD-003` Mapa obsługiwanych komend uniwersalnych

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium — mapa trafia do raportu.

Skan całego zakresu 0x00–0x1F pustym ładunkiem daje obraz tego, co węzeł faktycznie obsługuje, bez wiedzy o jego typie. Pusty ładunek jest bezpieczny: komendy chronione bajtem zabezpieczającym odrzucają go, a komendy zapisu odrzucają brak danych.

Źródło wymagania: `registry/opcode_ranges.yaml`

#### `CMD-004` Komendy obowiązkowe są obecne

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żadna z komend obowiązkowych nie zwraca ERR_UNKNOWN_CMD.

PING, GET_INFO, GET_STATUS, READ_PARAM i GET_CAPABILITIES muszą działać na każdym węźle — na nich opiera się host, który nie zna typu urządzenia.

Źródło wymagania: `CONFORMANCE.md`, `docs/komendy.md`

#### `CMD-005` GET_STATUS zwraca dokładnie 7 bajtów w jednej ramce

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** RESPONSE o DLC 8: bajt statusu i dokładnie 7 bajtów układu.

Własność zamrożona: status musi być odczytywalny jednym zapytaniem, bez składania segmentów. Rozszerzenia idą przez GET_STATUS_EXT.

Źródło wymagania: `CONFORMANCE.md`, `docs/status.md`, `common.yaml: status_layout`

#### `CMD-006` Status jest wewnętrznie spójny

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** NHEALTHY nie przekracza liczby bitów PRESENT; flagi SENSORS_OK i NO_SENSORS zgadzają się z NHEALTHY; SENSOR_FAULT zgadza się z bitmapą FAULT; PRESENT i FAULT nie wskazują tego samego czujnika.

Bitmapy i licznik opisują ten sam stan z trzech stron. Sprzeczność między nimi wykrywa błąd w firmware bez wiedzy o tym, jakie czujniki węzeł w ogóle ma.

Źródło wymagania: `docs/status.md`, `common.yaml: status_layout`

#### `CMD-007` Flaga CAN_OK jest ustawiona

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bit 2 pola SYS jest ustawiony.

Węzeł właśnie odpowiedział przez CAN. Zgłoszenie CAN_OK równego zeru w tej sytuacji oznacza, że flaga nie jest podtrzymywana.

Źródło wymagania: `common.yaml: status_sys_flags`

#### `CMD-008` Nieprzydzielony opcode uniwersalny zwraca ERR_UNKNOWN_CMD

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Opcode z wolnej części zakresu 0x00–0x1F daje status 0x01.

Reakcja na komendę nieznaną musi być jawna. Milczenie jest nie do odróżnienia od utraty ramki, a OK — od wykonania czegoś.

Źródło wymagania: `common.yaml: status_codes`, `registry/opcode_ranges.yaml`

#### `CMD-009` Nieprzydzielony opcode powszechnej praktyki zwraca ERR_UNKNOWN_CMD

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Opcode z wolnej części zakresu 0x20–0x5F daje status 0x01.

Jak wyżej, dla zakresu 0x20–0x5F.

Źródło wymagania: `registry/opcode_ranges.yaml`

#### `CMD-010` GET_STATUS_EXT zwraca układ o właściwej długości

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Transfer ma długość status_ext_layout (13 B w rewizji 2.1). Długość bazowa sprzed rewizji, w której dopisano pola (10 B), daje ostrzeżenie: to wcześniejsza rewizja, nie uszkodzenie.

Status rozszerzony niesie czas pracy i licznik uruchomień — bez nich nie da się odróżnić węzła stabilnego od takiego, który cyklicznie się restartuje.

Źródło wymagania: `common.yaml: status_ext_layout`, `docs/status.md`

#### `CMD-011` GET_COUNTERS zwraca układ o właściwej długości

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Transfer ma 16 bajtów zgodnie z counters_layout.

Liczniki warstwy łącza pozwalają ocenić jakość magistrali bez analizatora. Brak ramek sam z siebie nie odróżnia ciszy od awarii.

Źródło wymagania: `common.yaml: counters_layout`, `docs/status.md#liczniki-diagnostyczne`

#### `CMD-012` Licznik ramek odebranych rośnie

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** RX_FRAMES z drugiego odczytu jest większy niż z pierwszego.

Tester właśnie wysłał do węzła kilkanaście ramek. Licznik, który stoi, nie jest prowadzony — a wtedy zero w nim nic nie znaczy.

Źródło wymagania: `docs/status.md#liczniki-diagnostyczne`

#### `CMD-013` Licznik ramek porzuconych przy nadawaniu wynosi zero

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** TX_DROPPED równa się zero.

Niezerowy TX_DROPPED oznacza, że węzeł porzuca ramki przy pełnej kolejce nadawczej zamiast czekać na miejsce. To właśnie ta usterka powodowała gubienie segmentów transferów.

Źródło wymagania: `CONFORMANCE.md`, `docs/walidacja.md#usterki-wykryte-podczas-migracji`

#### `CMD-014` GET_TIME zwraca 7 bajtów zegara

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedź niesie 7 bajtów po bajcie statusu.

Wspólna oś czasu jest podstawą korelacji zapisów z wielu węzłów.

Źródło wymagania: `docs/komendy.md#set_time-0x0a-i-get_time-0x09`

#### `CMD-015` Flaga CAL_LOCKED zgadza się z parametrem CAL_LOCK

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bit CAL_LOCKED w ERR2 odpowiada wartości parametru 0x09.

Stan blokady kalibracji widać dwiema drogami. Rozbieżność oznacza, że operator może być przekonany o blokadzie, której nie ma.

Źródło wymagania: `common.yaml: status_err2_flags`, `common.yaml: universal_params/CAL_LOCK`

#### `CMD-016` Stan synchronizacji czasu spójny z flagą TIME_UNSYNCED

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** TIME_SOURCE = 0xFF i TIME_AGE_S = 0xFFFF dokładnie wtedy, gdy ustawiona jest flaga ERR2.TIME_UNSYNCED. Węzeł wcześniejszej rewizji jest pomijany.

Od rewizji 2.1 status rozszerzony podaje źródło i wiek ostatniej synchronizacji. Węzeł, który po regeneracji protocol_gen nie wypełni nowych pól, nada tam zera — czyli „zsynchronizowany przed chwilą przez nieokreślonego nadawcę”, choć nie był zsynchronizowany wcale.

Źródło wymagania: `common.yaml: status_ext_layout`, `common.yaml: time_sync`, `docs/czas.md`, `docs/adr/0007-wspolna-os-czasu.md`


### PAR — Parametry konfiguracyjne

#### `PAR-001` LIST_PARAMS zwraca całkowitą liczbę rekordów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Długość transferu jest wielokrotnością rozmiaru rekordu param_entry.

Rozmiar rekordu pochodzi z record_layouts, nie ze stałej w narzędziu. Długość niepodzielna przez ten rozmiar oznacza ucięty albo nadmiarowy wpis, a wtedy cały dalszy rozbiór jest przesunięty.

Źródło wymagania: `common.yaml: record_layouts/param_entry`, `docs/komendy.md#list_params-0x13`

#### `PAR-002` Identyfikatory parametrów są unikalne i niezerowe

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żaden identyfikator nie powtarza się i żaden nie równa się 0x00.

Identyfikator 0x00 jest niedozwolony, a duplikat czyni adresowanie parametru niejednoznacznym.

Źródło wymagania: `registry/opcode_ranges.yaml: param_ids`

#### `PAR-003` Parametry obowiązkowe są zadeklarowane

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Lista zawiera identyfikatory 0x01 i 0x02.

NODE_ID i TELEMETRY_PERIOD są obowiązkowe na każdym węźle — bez nich nie da się węzła przeadresować ani ustawić tempa telemetrii.

Źródło wymagania: `common.yaml: universal_params`, `docs/komendy.md#parametry-uniwersalne`

#### `PAR-004` Typy parametrów uniwersalnych zgodne ze standardem

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Typ zgłoszony w LIST_PARAMS zgadza się z typem ze wspólnej bazy.

Typ parametru jest zamrożony razem z jego numerem. Zapis u16 tam, gdzie host spodziewa się u8, przenosi śmieci do drugiego bajtu.

Źródło wymagania: `common.yaml: universal_params`

#### `PAR-005` Identyfikatory leżą we właściwych zakresach warstw

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Parametry o numerach 0x01–0x0F są parametrami uniwersalnymi ze wspólnej bazy, reszta ma numery od 0x10 wzwyż.

Parametr specyficzny dla urządzenia w zakresie uniwersalnym przesłania parametr o narzuconym znaczeniu.

Źródło wymagania: `registry/opcode_ranges.yaml: param_ids`

#### `PAR-006` READ_PARAM odpowiada dla każdego zadeklarowanego parametru

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każdy identyfikator z listy daje odpowiedź o statusie OK.

Parametr wymieniony w LIST_PARAMS, którego nie da się odczytać, jest deklaracją bez pokrycia.

Źródło wymagania: `docs/komendy.md`

#### `PAR-007` Długość odpowiedzi READ_PARAM zgodna z typem

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Liczba bajtów danych odpowiada rozmiarowi zgłoszonego typu.

Host rozbiera wartość według typu z LIST_PARAMS. Krótsza odpowiedź daje wartość złożoną z przypadkowych bajtów.

Źródło wymagania: `common.yaml: universal_params`

#### `PAR-008` Wartości parametrów uniwersalnych mieszczą się w zakresie

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każda odczytana wartość mieści się w przedziale min–max ze standardu.

Zakres jest częścią zamrożonego kontraktu. Wartość poza nim oznacza, że walidacja zapisu nie działa albo pamięć nieulotna jest uszkodzona.

Źródło wymagania: `common.yaml: universal_params`

#### `PAR-009` READ_PARAM nieistniejącego parametru zwraca ERR_BAD_PARAM

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Identyfikator 0x00 oraz identyfikator spoza listy dają status 0x02.

Odpowiedź OK na parametr, którego nie ma, podsuwa hostowi wartość wziętą znikąd.

Źródło wymagania: `common.yaml: status_codes`

#### `PAR-010` NODE_ID zgadza się z adresem, pod którym węzeł odpowiada

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odczytany parametr 0x01 równa się adresowi węzła.

Trzecie źródło tej samej informacji, obok pola NODE ramki identyfikacyjnej i adresu w identyfikatorze ramki.

Źródło wymagania: `common.yaml: universal_params/NODE_ID`

#### `PAR-011` Telemetria syntetyczna jest wyłączona

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Parametr 0x06 ma wartość 0 albo nie jest zaimplementowany.

Wartość 1 sprawia, że kanał bez źródła nadaje dane wymyślone zamiast zgłaszać brak danych. Ustawienie nie należy do instalacji pomiarowej, a odczyty z takiego przebiegu nie są świadectwem o czujnikach.

Źródło wymagania: `common.yaml: universal_params/TELEMETRY_SYNTH`


### SEN — Czujniki

#### `SEN-001` LIST_SENSORS zwraca całkowitą liczbę rekordów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Długość transferu jest wielokrotnością rozmiaru rekordu sensor_entry.

Rekord to identyfikator i status. Rozmiar pochodzi z record_layouts; długość niepodzielna przez niego przesuwa rozbiór całej listy.

Źródło wymagania: `common.yaml: record_layouts/sensor_entry`, `docs/komendy.md`

#### `SEN-002` Identyfikatory czujników pochodzą z rejestru globalnego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każdy identyfikator jest zarejestrowany, żaden nie równa się 0x00 i żaden się nie powtarza.

Identyfikator czujnika jedzie w polu OBJ zdarzeń. Zdarzenia są asynchroniczne, więc host może odebrać SENSOR_FAULT zanim pozna typ węzła — numer musi znaczyć to samo u każdego nadawcy.

Źródło wymagania: `registry/sensor_types.yaml`, `CONFORMANCE.md`

#### `SEN-003` Status czujnika należy do zbioru zdefiniowanego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Status każdego czujnika mieści się w zakresie 0x00–0x03.

Rozróżnienie ABSENT i DISABLED jest operacyjne: pierwszy stan wskazuje usterkę instalacji, drugi decyzję konfiguracyjną.

Źródło wymagania: `common.yaml: sensor_status_codes`

#### `SEN-004` Bitmapy PRESENT i FAULT zgodne z listą czujników

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bit na pozycji i w bitmapie PRESENT odpowiada statusowi i-tego czujnika z listy; analogicznie FAULT.

Bitmapy są indeksowane pozycją na własnej liście czujników węzła. Rozjazd między listą a bitmapą pokazuje hostowi awarię niewłaściwego czujnika.

Źródło wymagania: `docs/status.md`, `host/python/mpcan/universal.py: sensor_order_from_list`

#### `SEN-005` READ_SENSOR zwraca rekordy odczytów albo zgłasza brak danych

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedzią jest transfer o długości będącej wielokrotnością rozmiaru rekordu sensor_reading albo ERR_NOT_READY.

Rekord odczytu opisuje wielkość, wartość i status względem limitów. Czujnik OBECNY, który nie ma w tej chwili żadnego odczytu, odpowiada ERR_NOT_READY zamiast strumienia — dotyczy to detektora czekającego na zdarzenie oraz czujnika, który z założenia nie raportuje wielkości (puste „provides” w rejestrze, jak ekspander wejść). Standard tej ścieżki nie przewidywał do 2026-09-20, więc zachowanie zasadne było zgłaszane jako naruszenie.

Źródło wymagania: `common.yaml: record_layouts/sensor_reading`, `docs/adr/0003-uklady-ladunkow.md`

#### `SEN-006` Wielkości zwracane przez czujnik zgodne z rejestrem

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każda zwrócona wielkość jest zarejestrowana i występuje w polu „provides” tego czujnika.

Rejestr podaje, co dany typ czujnika mierzy. Wielkość spoza tej listy oznacza albo błędny identyfikator czujnika, albo błędny identyfikator wielkości — jedno i drugie psuje generycznego rejestratora.

Źródło wymagania: `registry/sensor_types.yaml`, `registry/quantities.yaml`

#### `SEN-007` Status odczytu należy do zbioru zdefiniowanego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każdy status odczytu mieści się w zakresie 0x00–0x04.

Status odnosi odczyt do limitów zakresu. Wartość spoza zbioru nie daje się przypisać do żadnej klasy wiarygodności.

Źródło wymagania: `common.yaml: reading_status_codes`, `docs/status.md`

#### `SEN-008` READ_SENSOR czujnika nieobecnego zwraca ERR_SENSOR_ABSENT

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Dla czujnika o statusie ABSENT odpowiedzią jest status 0x04.

Czujnik zgłoszony na liście jako nieobecny nie może jednocześnie zwracać odczytów.

Źródło wymagania: `common.yaml: status_codes`

#### `SEN-009` READ_SENSOR nieznanego czujnika jest odrzucany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedzią jest ERR_SENSOR_ABSENT albo ERR_BAD_PARAM.

Identyfikator spoza listy węzła musi zostać odrzucony jawnym kodem.

Źródło wymagania: `common.yaml: status_codes`

#### `SEN-010` Status odczytu inny niż OK wymaga capability RANGE_LIMITS

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Status różny od OK występuje tylko przy zgłoszonym RANGE_LIMITS.

Limity zakresu to funkcja opcjonalna. Węzeł, który jej nie zgłasza, a mimo to rozróżnia stany zakresu, wprowadza hosta w błąd co do tego, czego może się po nim spodziewać.

Źródło wymagania: `common.yaml: capabilities/RANGE_LIMITS`


### CHN — Kanały telemetrii

#### `CHN-001` LIST_CHANNELS zwraca całkowitą liczbę rekordów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Długość transferu jest wielokrotnością rozmiaru rekordu channel_entry.

Rekord to identyfikator wielkości i flagi. Rozmiar pochodzi z record_layouts.

Źródło wymagania: `common.yaml: record_layouts/channel_entry`, `docs/komendy.md#list_channels-0x14`

#### `CHN-002` Identyfikatory kanałów pochodzą z rejestru wielkości

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każdy kanał jest zarejestrowaną wielkością, żaden nie równa się 0x00 i żaden się nie powtarza.

Identyfikator kanału JEST identyfikatorem wielkości fizycznej. To jedyna własność, dzięki której generyczny rejestrator dekoduje telemetrię nie wiedząc, z czym rozmawia.

Źródło wymagania: `registry/quantities.yaml`, `CONFORMANCE.md`

#### `CHN-003` READ_AVG odpowiada układem read_avg_layout dla kanału aktywnego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedź ma status OK i długość zgodną z read_avg_layout.

Kanał zgłoszony jako aktywny ma źródło danych, więc odczyt bieżącej wartości musi być możliwy. Do 2026-09-20 standard nie określał układu tej odpowiedzi wcale: węzły odsyłały cały ładunek telemetrii, obcinany po drodze do siedmiu bajtów, a host czytający wartość od offsetu 0 dostawał ją przesuniętą o dwa bajty. Obie strony były „zgodne ze standardem”, bo standard milczał.

Źródło wymagania: `common.yaml: read_avg_layout`, `docs/adr/0003-uklady-ladunkow.md`

#### `CHN-004` READ_AVG nieznanego kanału jest odrzucany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Odpowiedzią jest ERR_BAD_PARAM albo ERR_SENSOR_ABSENT.

Kanał spoza listy węzła musi zostać odrzucony jawnym kodem, nie wartością domyślną.

Źródło wymagania: `common.yaml: status_codes`

#### `CHN-005` READ_AVG zgadza się z telemetrią nadaną wokół odczytu

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** READ_AVG jest równy ramce telemetrii nadanej tuż przed odczytem albo tuż po nim (kontrola ostrzegawcza).

Dwie drogi do tej samej wielkości. Wartość READ_AVG porównuje się z ramkami telemetrii kanału nadanymi tuż przed odczytem i tuż po nim, a nie z ostatnią ramką sesji — wielkość zmienna w czasie po kilku minutach ma już inną wartość. Brak równości z obiema ramkami oznacza, że telemetria i odczyt na żądanie sięgają do różnych źródeł.

Źródło wymagania: `docs/telemetria.md`


### ERR — Kody błędów i bajty zabezpieczające

#### `ERR-001` RESET bez bajtu zabezpieczającego jest odrzucany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żądanie z pustym ładunkiem daje ERR_BAD_PARAM, a węzeł nie restartuje się.

Bajt zabezpieczający jest jedyną rzeczą, która dzieli przypadkową ramkę od resetu węzła w instalacji pomiarowej.

Źródło wymagania: `CONFORMANCE.md`, `common.yaml: universal_opcodes/RESET`

#### `ERR-002` RESET z błędnym bajtem zabezpieczającym jest odrzucany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żądanie z bajtem innym niż 0xA5 daje ERR_BAD_PARAM.

Sprawdzenie samej obecności danych nie wystarczy — liczy się wartość.

Źródło wymagania: `CONFORMANCE.md`

#### `ERR-003` ENTER_BOOTLOADER bez bajtu zabezpieczającego jest odrzucany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żądanie z pustym ładunkiem daje ERR_BAD_PARAM, a węzeł nadal odpowiada.

Numer 0x0D znaczy GET_OUTPUT w profilu 0. Bajt zabezpieczający rozstrzyga niezgodność w obu kierunkach i nie może być pominięty.

Źródło wymagania: `CONFORMANCE.md`, `docs/warstwy.md#numer-przyjety`

#### `ERR-004` ENTER_BOOTLOADER z błędnym bajtem jest odrzucany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żądanie z bajtem innym niż 0xB0 daje ERR_BAD_PARAM.

Jak wyżej, dla wartości innej niż 0xB0.

Źródło wymagania: `CONFORMANCE.md`

#### `ERR-005` Węzeł odpowiada po sondach bajtów zabezpieczających

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** PING po zakończeniu sond daje OK, a w międzyczasie nie przyszło zdarzenie BOOT.

Kontrola domykająca: gdyby któraś sonda przeszła mimo braku bajtu zabezpieczającego, węzeł właśnie by się zresetował albo wszedł w bootloader. Milczenie po sondach jest wynikiem badania, nie awarią testu.

Źródło wymagania: `CONFORMANCE.md`

#### `ERR-006` Kody statusu należą do zbioru zdefiniowanego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każdy zaobserwowany bajt statusu mieści się w zakresie 0x00–0x08.

Kod spoza zbioru host pokazuje jako liczbę, bo nie ma jak go zinterpretować.

Źródło wymagania: `common.yaml: status_codes`

#### `ERR-007` Kod ERR_CRC nie jest używany

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żaden zaobserwowany bajt statusu nie równa się 0x09.

Numer 0x09 jest zarezerwowany i nieużywany: klasyczny CAN ma własne CRC-15 ze sprzętową retransmisją, więc CRC aplikacyjne byłoby redundantne. Użycie tego numeru do czego innego zamknie drogę jego ewentualnemu przyszłemu znaczeniu.

Źródło wymagania: `common.yaml: status_codes/ERR_CRC`

#### `ERR-008` LOAD_DEFAULTS bez bajtu zabezpieczającego jest odrzucany

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Żądanie z pustym ładunkiem daje ERR_BAD_PARAM.

Komenda kasuje całą konfigurację wraz z kalibracją, więc ma tę samą klasę ochrony co RESET. Sonda należy do poziomu zapisu, a nie odczytu, bo skutek jej przejścia na węźle niezgodnym jest nieodwracalny: zasilanie nie przywróci skasowanej kalibracji.

Źródło wymagania: `CONFORMANCE.md`, `common.yaml: universal_opcodes/LOAD_DEFAULTS`


### STR — Transport segmentowany

#### `STR-001` Indeksy segmentów tworzą ciąg od zera bez luk i powtórzeń

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Zebrane indeksy to dokładnie 0..N-1, każdy raz.

Transfer jest kompletny dopiero wtedy, gdy zebrane zostały wszystkie indeksy od zera. Luka oznacza zgubiony segment.

Źródło wymagania: `docs/telemetria.md#stream-transfery-segmentowane`

#### `STR-002` Dokładnie jeden segment ma ustawiony znacznik końca

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Bit 7 nagłówka występuje w jednym segmencie transferu.

Znacznik końca wyznacza liczbę segmentów. Dwa znaczniki albo żaden czynią liczbę segmentów nieokreśloną.

Źródło wymagania: `common.yaml: stream_header`

#### `STR-003` Segment końcowy ma najwyższy indeks

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Indeks segmentu ze znacznikiem końca równa się N-1.

Znacznik końca na segmencie o niższym indeksie uciąłby transfer.

Źródło wymagania: `common.yaml: stream_header`

#### `STR-004` Ładunek segmentu nie przekracza siedmiu bajtów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Każdy segment ma najwyżej 8 bajtów danych.

Bajt zerowy ramki zajmuje nagłówek segmentu, zostaje siedem.

Źródło wymagania: `docs/telemetria.md`

#### `STR-005` Segmenty docierają w kolejności nadania

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Kolejność odbioru odpowiada kolejności indeksów (kontrola ostrzegawcza).

Przy jednakowych identyfikatorach — a takie mają wszystkie segmenty jednego transferu — kontroler z kilkoma skrzynkami nadawczymi nadaje według numeru skrzynki, nie momentu zgłoszenia, dopóki nie włączy się trybu FIFO (STM32 bxCAN: TransmitFifoPriority). Odbiór w kolejności 0, 1, 3, 2 jest objawem tego ustawienia. Host musi to znieść, ale nadawca ma nadawać po kolei.

Źródło wymagania: `CONFORMANCE.md`, `docs/telemetria.md#wymagania-wobec-nadawcy`

#### `STR-006` Powtarzane transfery nie gubią segmentów

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Seria powtórzonych transferów kończy się bez ani jednego transferu niekompletnego.

Segmenty są kolejkowane szybciej, niż magistrala zdąży je wysłać. Nadawca, który porzuca nadmiar zamiast czekać na miejsce w kolejce, gubi segmenty dopiero pod obciążeniem — pojedynczy transfer tego nie pokaże. Przypadek historyczny: LIST_PARAMS nadawał 39 segmentów, docierało 35.

Źródło wymagania: `CONFORMANCE.md`, `docs/walidacja.md#usterki-wykryte-podczas-migracji`

#### `STR-007` Po zakończeniu transferu nie przychodzą dodatkowe segmenty

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** W oknie po domknięciu transferu nie ma segmentów o tym samym identyfikatorze.

Segment po znaczniku końca trafia do następnego transferu tej samej komendy i psuje go.

Źródło wymagania: `docs/telemetria.md`

#### `STR-008` Segmenty pośrednie są wypełnione zgodnie z rodzajem transferu

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Segment pośredni niesie tyle bajtów, ile wynika z rozmiaru rekordu, a przy transferze bez rekordów — pełne 7 bajtów.

Transfer bez struktury rekordowej wypełnia segment do końca. Transfer złożony z rekordów o stałym rozmiarze wolno — i zaleca się — kończyć na granicy rekordu, żeby żaden rekord nie był dzielony między ramki: przy rekordzie 3 B segment niesie dwa komplety, czyli 6 z 7 bajtów. Kosztem jest jeden segment więcej na każde sześć bajtów, zyskiem — odbiorca składający transfer bez pamiętania ogona z poprzedniej ramki. Kontrola raportuje to jako informację, nie zastrzeżenie.

Źródło wymagania: `common.yaml: stream_header`, `docs/telemetria.md`, `docs/adr/0003-uklady-ladunkow.md`


### ADR — Adresacja

#### `ADR-001` Węzeł nie odpowiada na żądanie adresowane do innego węzła

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Żądanie pod adres nieużywany nie wywołuje odpowiedzi od badanego węzła.

Węzeł odpowiadający na cudzy adres zalewa magistralę i uniemożliwia jednoznaczne przypisanie odpowiedzi do nadawcy.

Źródło wymagania: `common.yaml: id_layout/NODE`, `docs/model.md`

#### `ADR-002` Na jedno żądanie przychodzi dokładnie jedna odpowiedź

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Liczba odpowiedzi RESPONSE na pojedyncze PING wynosi jeden.

Dwa węzły o tym samym adresie to cicha korupcja danych: odpowiedzi mieszają się nierozróżnialnie. Podwójna odpowiedź na PING jest pierwszym objawem.

Źródło wymagania: `registry/node_addresses.yaml#wykrywanie-konfliktu-adresow`

#### `ADR-003` Ramka identyfikacyjna nie zmienia UID między odczytami

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Kolejne odczyty GET_INFO zwracają ten sam UID.

Różne UID w kolejnych odpowiedziach spod jednego adresu oznaczają dwa fizyczne egzemplarze o tym samym NODE_ID.

Źródło wymagania: `registry/node_addresses.yaml`

#### `ADR-004` Węzeł nie zgłasza konfliktu adresów

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** W oknie obserwacji nie ma zdarzenia ADDR_CONFLICT ani flagi ADDR_CONFLICT w statusie rozszerzonym.

Węzeł, który wykrył konflikt, wstrzymuje telemetrię. Stan ten musi być widoczny w raporcie, bo tłumaczy brak danych.

Źródło wymagania: `common.yaml: universal_events/ADDR_CONFLICT`


### TLM — Telemetria

#### `TLM-001` Węzeł zgłaszający capability TELEMETRY nadaje telemetrię

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** W oknie obserwacji odebrano co najmniej jedną ramkę TELEMETRY z adresu badanego węzła.

Deklaracja bez pokrycia. Rejestrator zbudowany na tej bitmapie czekałby na dane, które nie przyjdą.

Źródło wymagania: `common.yaml: capabilities/TELEMETRY`

#### `TLM-002` Identyfikator kanału pochodzi z rejestru wielkości

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Każdy zaobserwowany kanał jest zarejestrowaną wielkością fizyczną.

Kanał o numerze nadanym lokalnie jest dla generycznego rejestratora nierozszyfrowywalny — a telemetria jest rozgłaszana, więc odbiorca nie musi znać nadawcy.

Źródło wymagania: `registry/quantities.yaml`, `CONFORMANCE.md`

#### `TLM-003` Zbiór nadawanych kanałów zgodny z LIST_CHANNELS

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Każdy nadawany kanał występuje w LIST_CHANNELS.

Enumeracja kanałów ma pozwolić hostowi przygotować się na to, co przyjdzie. Kanał nadawany, a niezgłoszony, omija te przygotowania.

Źródło wymagania: `docs/komendy.md#list_channels-0x14`

#### `TLM-004` Ładunek telemetrii ma osiem bajtów

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Każda ramka TELEMETRY niesie dokładnie 8 bajtów.

Układ ładunku jest stały: licznik, flagi, wartość i miara jakości. Krótsza ramka zmusza odbiorcę do domyślania się brakujących pól.

Źródło wymagania: `common.yaml: telemetry_payload`

#### `TLM-005` Licznik sekwencji rośnie o jeden w obrębie kanału

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Kolejne ramki kanału mają licznik rosnący o 1 modulo 256, poza zerowaniem następującym po restarcie węzła.

Licznik prowadzony osobno dla każdego kanału pozwala wykryć zgubione ramki. Przeskok albo cofnięcie w trakcie sesji oznacza ramki gubione przez węzeł albo licznik indeksowany identyfikatorem wielkości zamiast pozycją kanału. Dwa wyjątki są zachowaniem poprawnym i kontrola je pomija z opisem: **restart węzła** (nieciągłość po zdarzeniu `BOOT` — restart zeruje licznik na każdym kanale; bez tego badanie na poziomie „pełny”, gdzie tester sam wysyła `RESET`, kończyło się fałszywym zgłoszeniem) oraz **zaległości sprzed sesji** (paczka ramek na początku obserwacji, o odstępach dużo krótszych od okresu, a po niej luka — ramki porzucone, gdy węzeł był sam na magistrali, ADR 0013).

Źródło wymagania: `docs/telemetria.md`, `CONFORMANCE.md`

#### `TLM-006` Flagi zakresu wymagają capability RANGE_LIMITS

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Flagi RANGE_WARN i RANGE_ERR_DROPPED występują tylko przy zgłoszonym RANGE_LIMITS.

Jak SEN-010, po stronie telemetrii.

Źródło wymagania: `common.yaml: telemetry_flags`, `common.yaml: capabilities/RANGE_LIMITS`

#### `TLM-007` Liczba źródeł jest niezerowa przy ważnej wartości

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Przy VALID równym 1 liczba źródeł jest większa od zera (kontrola ostrzegawcza).

Pole czyni fuzję czujników przezroczystą: wartość z siedmiu źródeł jest odróżnialna od wartości z jednego. Zero źródeł przy ustawionej fladze VALID jest sprzecznością.

Źródło wymagania: `common.yaml: telemetry_source_count`

#### `TLM-008` Węzeł bez capability TELEMETRY nie nadaje telemetrii

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Brak ramek TELEMETRY z adresu węzła, który nie zgłosił capability.

Odwrotność TLM-001. Ruch niezgłoszony w bitmapie jest dla hosta generycznego zaskoczeniem.

Źródło wymagania: `common.yaml: capabilities/TELEMETRY`


### EVT — Zdarzenia

#### `EVT-001` Żaden kod zdarzenia nie należy do wycofanych

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Żaden zaobserwowany kod nie równa się 0x02, 0x0A ani 0x0B.

Zdarzenia są groźniejsze od opcode'ów: nie mają bajtu zabezpieczającego, który mógłby rozstrzygnąć niezgodność, a host może je odebrać zanim zdąży zidentyfikować nadawcę.

Źródło wymagania: `common.yaml: retired_events`, `docs/warstwy.md#kody-zdarzen-wycofane`

#### `EVT-002` Kody zdarzeń należą do warstwy uniwersalnej albo specyficznej

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Każdy kod jest zdefiniowanym zdarzeniem uniwersalnym albo leży w zakresie 0x20–0xFF.

Kod 0x00 jest niedozwolony, a kod z nieprzydzielonej części zakresu uniwersalnego jest dla hosta nieinterpretowalny.

Źródło wymagania: `registry/opcode_ranges.yaml: event_codes`

#### `EVT-003` Źródło zdarzenia to SYSTEM albo czujnik z rejestru

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Źródło równa się 0x00 albo jest zarejestrowanym identyfikatorem czujnika.

Pole OBJ zdarzenia niesie identyfikator czujnika. Numer spoza rejestru wskazuje na czujnik, którego host nie umie nazwać.

Źródło wymagania: `common.yaml: event_sources`, `registry/sensor_types.yaml`

#### `EVT-004` Długość ładunku zdarzenia zgodna z układem ze standardu

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Ładunek ma długość wynikającą z układu w common.yaml. Zdarzenie, którego standard nie rozstrzyga, nie jest sprawdzane. Rozbieżność zdarzenia o statusie provisional (synchronizacja precyzyjna) daje ostrzeżenie, nie niezgodność.

Układy ładunków są częścią kontraktu, a krótszy ładunek zmusza hosta do interpretacji brakujących pól jako zer. Do 2026-09-20 układy istniały wyłącznie jako proza w polu „desc”: każdy odbiorca parsował je z tekstu i każdy mógł policzyć inaczej. Tester policzył sześć pól HEARTBEAT jako sześć bajtów, pomijając szerokość uptime_s, i zgłosił naruszenie na węźle, który miał rację. Długość bierze się teraz z event_payloads.

Źródło wymagania: `common.yaml: event_payloads`, `docs/telemetria.md#zdarzenia`, `docs/adr/0003-uklady-ladunkow.md`

#### `EVT-005` Zdarzenie HEARTBEAT jest nadawane

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** W oknie obserwacji odebrano HEARTBEAT, gdy węzeł deklaruje parametr HEARTBEAT_PERIOD.

Host uznaje węzeł za utracony po braku zdarzenia przez trzy okresy. Węzeł, który zadeklarował parametr okresu, a nie nadaje, będzie cyklicznie znikał z widoku hosta.

Źródło wymagania: `common.yaml: universal_events/HEARTBEAT`, `common.yaml: universal_params/HEARTBEAT_PERIOD`

#### `EVT-006` Zdarzenie CRITICAL_ALARM zgodne z flagą CRITICAL statusu

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Ładunek zdarzenia zgadza się z bajtami SYS i ERR odczytanymi z GET_STATUS.

Zdarzenie jest wyzwalane narastającym zboczem tej samej flagi, którą widać w GET_STATUS. Rozbieżność oznacza dwa niezależne źródła prawdy o stanie krytycznym.

Źródło wymagania: `common.yaml: universal_events/CRITICAL_ALARM`, `docs/status.md`


### SYN — Wspólna oś czasu

#### `SYN-001` Wzorzec czasu nadaje SET_TIME_SYNC ze swoim adresem w ARG

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** W oknie obserwacji co najmniej półtora razy dłuższym od TIME_SYNC_PERIOD odebrano SET_TIME_SYNC z ARG równym adresowi węzła. Okres 0 (wzorzec wyłączony) pomija kontrolę.

Wzorzec czasu (TIME_SOURCE) rozgłasza czas bez pośrednictwa hosta. Adres w ARG daje każdemu źródłu osobny identyfikator — dwa źródła nadające jednocześnie rozstrzyga zwykły arbitraż, zamiast kolizji ramek o tym samym ID — i mówi odbiorcom, od kogo mają czas.

Źródło wymagania: `common.yaml: universal_opcodes/SET_TIME_SYNC`, `common.yaml: time_sync`, `common.yaml: universal_params/TIME_SYNC_PERIOD`, `docs/czas.md`

#### `SYN-002` Rozgłoszenie wzorca czasu ma układ time_sync_layout

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Każda ramka wzorca ma 7 B, pole MS mieści się w 0–999, a QUALITY nie ustawia bitów zarezerwowanych.

Wzorzec rewizji 2.1 nadaje pełny układ: bez bajtu QUALITY odbiorcy nie mają według czego wybrać lepszego z dwóch źródeł.

Źródło wymagania: `common.yaml: time_sync_layout`, `docs/czas.md`

#### `SYN-003` Węzeł bez TIME_SOURCE nie podaje się za źródło czasu

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Żadne rozgłoszenie SET_TIME_SYNC nie niesie w ARG adresu węzła, który nie deklaruje TIME_SOURCE.

Host generyczny rozpoznaje wzorzec czasu po bicie CAPABILITIES. Węzeł, który nadaje czas bez deklaracji, wymyka się regule wyboru źródła i konfiguracji przez TIME_SYNC_PERIOD.

Źródło wymagania: `common.yaml: capabilities/TIME_SOURCE`

#### `SYN-004` Pary TIME_SYNC i TIME_FOLLOW_UP są kompletne

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Każde TIME_FOLLOW_UP ma poprzedzające TIME_SYNC o tym samym SEQ, nie później niż follow_up_window_ms, a USEC < 1 000 000.

Synchronizacja precyzyjna jest dwufazowa: odbiorca zapisuje chwilę początku ramki TIME_SYNC, a czas wzorcowy tej chwili dostaje w TIME_FOLLOW_UP o tym samym SEQ. Zdarzenia mają status provisional, więc rozbieżność jest ostrzeżeniem.

Źródło wymagania: `common.yaml: common_practice_events`, `common.yaml: event_payloads`, `docs/czas.md#poziom-2-synchronizacja-precyzyjna`

#### `SYN-005` Zdarzenia synchronizacji nadaje wyłącznie wzorzec czasu

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Węzeł nadający TIME_SYNC albo TIME_FOLLOW_UP deklaruje TIME_SOURCE.

Odbiorcy synchronizacji precyzyjnej przyjmują czas od nadawcy zdarzeń TIME_SYNC. Nadawca bez deklaracji TIME_SOURCE jest dla hosta niewidoczny jako wzorzec.

Źródło wymagania: `common.yaml: common_practice_events`


### TIM — Czasy

#### `TIM-001` Czas odpowiedzi jednoramkowej

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium zgodności.

Standard nie określa dopuszczalnego czasu odpowiedzi, więc tester go nie ocenia. Rozkład jest raportowany jako dana porównawcza: między węzłami i między wersjami firmware tego samego węzła.

#### `TIM-002` Czas domknięcia transferu segmentowanego

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium zgodności.

Jak wyżej, dla odpowiedzi wieloramkowych — tu dokłada się czas kolejkowania segmentów.

#### `TIM-003` Odstęp między segmentami transferu

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium zgodności.

Odstęp dużo większy od czasu ramki na magistrali wskazuje na kolejkowanie w pętli głównej zamiast w przerwaniu.

#### `TIM-004` Okres nadawania telemetrii

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium zgodności.

Zmierzony okres zestawiony z wartością parametru TELEMETRY_PERIOD. Standard nie podaje tolerancji, więc wynik jest raportowany, a nie oceniany. Odstępy obejmujące zdarzenie `BOOT` są pomijane: po restarcie odmierzanie zaczyna się od zera, więc taki odstęp jest sumą resztki sprzed restartu i czasu rozruchu, a nie okresem nadawania.

Źródło wymagania: `common.yaml: universal_params/TELEMETRY_PERIOD`

#### `TIM-005` Okres zdarzenia HEARTBEAT

**Poziom:** pasywny &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium zgodności.

Jak wyżej, dla zdarzenia diagnostycznego. Pominięcie odstępów obejmujących restart ma tu największe znaczenie: przy okresie 10 s w oknie 30 s mieszczą się dwa, może trzy zdarzenia, a przebieg na poziomie „pełny” sam zadaje `RESET` — jeden skażony odstęp byłby całą medianą. Gdy po odrzuceniu nie zostaje żaden odstęp, kontrola mówi to wprost, zamiast podawać liczbę bez pokrycia.

Źródło wymagania: `common.yaml: universal_params/HEARTBEAT_PERIOD`

#### `TIM-006` Liczba przekroczeń limitu oczekiwania

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** Pomiar bez kryterium zgodności.

Limit oczekiwania jest ustawieniem testera, nie wymaganiem standardu. Jego przekroczenia są jednak istotne: pokazują, ile razy węzeł nie odpowiedział w czasie, który tester uznał za rozsądny.


### WR — Zapisy z przywróceniem

#### `WR-001` Zapis wartości poza zakresem jest odrzucany

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** WRITE_PARAM wartością spoza min–max daje ERR_OUT_OF_RANGE.

Zakres parametru uniwersalnego jest częścią zamrożonego kontraktu. Firmware, które go nie egzekwuje, da się wprowadzić w stan nieopisany przez standard jedną ramką.

Źródło wymagania: `common.yaml: universal_params`, `common.yaml: status_codes/ERR_OUT_OF_RANGE`

#### `WR-002` Wartość parametru nie zmieniła się po odrzuconym zapisie

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Odczyt po odrzuconym zapisie zwraca wartość sprzed próby.

Odrzucenie ma być całkowite. Zapis częściowo wykonany, a potem zgłaszany jako błąd, jest gorszy od obu czystych wyników.

#### `WR-003` Zapis parametru kalibracyjnego przy założonej blokadzie jest odrzucany

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Przy CAL_LOCK równym 1 zapis parametru z flagą kalibracyjną daje ERR_READONLY.

Metrologia węzła nie może zostać zmieniona jedną przypadkową ramką. Zdjęcie blokady jest świadomą, osobną czynnością operatora. Tester zapisuje wartość właśnie odczytaną, więc nawet przejście zapisu nie zmienia nastawy.

Źródło wymagania: `CONFORMANCE.md`, `common.yaml: universal_params/CAL_LOCK`

#### `WR-004` Zapis parametru tylko do odczytu jest odrzucany

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Zapis parametru bez flagi zapisu daje ERR_READONLY.

Flaga dostępu z LIST_PARAMS ma być egzekwowana, a nie tylko zgłaszana.

Źródło wymagania: `docs/komendy.md#list_params-0x13`

#### `WR-005` Zapis wartości dopuszczalnej jest przyjmowany i widoczny w odczycie

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** WRITE_PARAM wartością z zakresu daje OK, a READ_PARAM ją potwierdza.

Sprawdzenie drogi pozytywnej: bez niego kontrole odrzuceń można by zaliczyć, odrzucając wszystko.

Źródło wymagania: `common.yaml: universal_opcodes/WRITE_PARAM`

#### `WR-006` Wartość pierwotna została przywrócona

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Po zakończeniu zapisów każdy zmieniony parametr ma wartość sprzed testu.

Tester ma zostawić węzeł w stanie, w jakim go zastał. Kontrola jest częścią raportu, żeby było widać, że przywrócenie się powiodło — a nie tylko że zostało podjęte.

#### `WR-007` Zapis parametru zgłasza zdarzenie CONFIG_CHANGED

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Po udanym zapisie przychodzi zdarzenie z identyfikatorem parametru (kontrola ostrzegawcza).

Zdarzenie pozwala drugiemu hostowi zauważyć zmianę dokonaną nie przez niego. Bez niego dwa stanowiska rozjeżdżają się po cichu.

Źródło wymagania: `common.yaml: universal_events/CONFIG_CHANGED`

#### `WR-008` CLEAR_COUNTERS zeruje liczniki diagnostyczne

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Po komendzie liczniki nadawania i odbioru są bliskie zera.

Licznik, którego nie da się wyzerować, traci wartość diagnostyczną: nie da się odnieść zliczeń do konkretnego przedziału czasu.

Źródło wymagania: `common.yaml: common_practice_opcodes/CLEAR_COUNTERS`

#### `WR-009` SELF_TEST odpowiada wynikiem albo zgłoszeniem zajętości

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Odpowiedzią jest OK z maską wyników albo ERR_BUSY.

Autotest może chwilowo wstrzymać pomiary, więc węzeł ma prawo odmówić w trakcie operacji krytycznej — ale musi odpowiedzieć.

Źródło wymagania: `common.yaml: common_practice_opcodes/SELF_TEST`

#### `WR-010` Zapis bieżącej wartości parametru urządzenia jest przyjmowany

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Dla każdego zapisywalnego parametru o id ≥ 0x10 (kalibracyjnych tylko przy CAL_LOCK = 0) zapis wartości bieżącej daje OK, a odczyt jej nie zmienia.

Wartość, którą węzeł sam podał, mieści się w jego granicach. Odmowa oznacza błędnie porównywane granice — typowo u32 z granicą powyżej INT32_MAX porównany ze znakiem, przez co parametru nie da się ustawić żadną wartością. Tester zapisuje wartość właśnie odczytaną, więc nastawy się nie zmieniają.

Źródło wymagania: `docs/integracja.md#6-aplikacja-firmware`, `common.yaml: universal_opcodes/WRITE_PARAM`


### CAL — Kalibracja torów (CAL_POINT, rewizja 2.2)

#### `CAL-001` Węzeł z CAL_POINT ma parametr CAL_DATE

**Poziom:** odczyt &nbsp;&nbsp; **Kryterium:** LIST_PARAMS zawiera 0x0D typu u32, zapisywalny, z flagą kalibracyjną.

Data ostatniej kalibracji jest dla hosta generycznego jedynym śladem, czy i kiedy tor kalibrowano. Bez wspólnego numeru każdy węzeł chowa ją pod innym identyfikatorem.

Źródło wymagania: `common.yaml: universal_params/CAL_DATE`, `docs/adr/0010-kalibracja-w-wezle.md`

#### `CAL-002` CAL_POINT przy CAL_LOCK = 1 jest odrzucany

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Dla wszystkich kanałów z LIST_CHANNELS punkt A daje ERR_READONLY (tor kalibrowany) albo ERR_BAD_PARAM (pozostałe), co najmniej raz ERR_READONLY.

Kalibracja zmienia metrologię węzła tak samo jak zapis współczynnika, więc podlega tej samej blokadzie. Tester wysyła tylko punkt A, który niczego nie zapisuje.

Źródło wymagania: `common.yaml: common_practice_opcodes/CAL_POINT`, `common.yaml: universal_params/CAL_LOCK`

#### `CAL-003` CAL_POINT dla wielkości spoza torów daje ERR_BAD_PARAM

**Poziom:** zapis &nbsp;&nbsp; **Kryterium:** Punkt A z ARG 0x00 (wielkość zarezerwowana) daje ERR_BAD_PARAM.

Kolejność kontroli jest normatywna: błędny argument rozpoznaje się przed blokadą. Dzięki temu host odróżnia „nie ten tor” od „zablokowane” niezależnie od stanu CAL_LOCK.

Źródło wymagania: `common.yaml: common_practice_opcodes/CAL_POINT`

#### `CAL-004` Punkt B bez punktu A jest odrzucany

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Punkt B pierwszego toru kalibrowanego daje ERR_NOT_READY, a parametry kalibracyjne się nie zmieniają.

Punkt B bez A policzyłby współczynniki z przypadkowej pary. Kontrola wymaga CAL_LOCK = 0 ustawionego przez operatora; tester robi migawkę parametrów kalibracyjnych i przywraca je po próbie.

Źródło wymagania: `common.yaml: common_practice_opcodes/CAL_POINT`


### DIS — Operacje nieodwracalne

#### `DIS-001` Węzeł nie odpowiada na rozgłoszeniowe SET_TIME_SYNC

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Po rozgłoszeniu pod adres 0xFF nie przychodzi żadna odpowiedź.

Odpowiedzi od wszystkich węzłów jednocześnie zalałyby magistralę, a nadawca nie miałby jak ich rozróżnić.

Źródło wymagania: `CONFORMANCE.md`, `common.yaml: universal_opcodes/SET_TIME_SYNC`

#### `DIS-002` Opcode wycofany zwraca ERR_UNKNOWN_CMD

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Każdy z opcode'ów 0x0E, 0x0F, 0x10, 0x11 daje status 0x01.

Numery 0x0E–0x11 miały w profilach 0 i 1 inne znaczenia. Węzeł profilu 2, który nadal na nie reaguje, przeniósł starą semantykę do nowego profilu. Kontrola jest wykonywana WYŁĄCZNIE wobec węzła, który zgłosił profil 2 — na węźle profilu 0 numer 0x11 to ENTER_BOOTLOADER, a 0x0E to SET_OUTPUT.

Źródło wymagania: `common.yaml: retired_opcodes`, `docs/warstwy.md#numery-wycofane`

#### `DIS-003` Opcode z zakresu bootloadera zwraca ERR_UNKNOWN_CMD

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Opcode z zakresu bootloadera daje status 0x01 od działającej aplikacji.

Zakres 0x70–0x7F należy do bootloadera i jest poza zasięgiem aplikacji. Aplikacja odpowiadająca na te numery może zostać pomylona z bootloaderem przez narzędzie flashujące.

Źródło wymagania: `registry/opcode_ranges.yaml`, `docs/bootloader.md`

#### `DIS-004` SET_TIME ustawia zegar, a GET_TIME to potwierdza

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Po zapisie odczyt zwraca ustawioną chwilę z dokładnością do sekundy.

Kontrola drogi pozytywnej dla zegara. Zmienia stan węzła nieodwracalnie w tym sensie, że poprzedniego wskazania nie da się odtworzyć.

Źródło wymagania: `docs/komendy.md#set_time-0x0a-i-get_time-0x09`

#### `DIS-005` SAVE_CONFIG kończy się powodzeniem

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Odpowiedzią jest status OK.

Zapis do pamięci nieulotnej. Nieodwracalny, bo nadpisuje poprzednią zawartość obszaru konfiguracji.

Źródło wymagania: `common.yaml: universal_opcodes/SAVE_CONFIG`

#### `DIS-006` RESET z bajtem zabezpieczającym restartuje węzeł

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** Po żądaniu przychodzi OK, potem zdarzenie BOOT, a następnie węzeł odpowiada na PING.

Kontrola drogi pozytywnej: węzeł ma odesłać potwierdzenie PRZED restartem, a po restarcie zgłosić zdarzenie BOOT i wrócić do odpowiadania.

Źródło wymagania: `common.yaml: universal_opcodes/RESET`

#### `DIS-007` Po synchronizacji od hosta węzeł podaje hosta jako źródło

**Poziom:** pelny &nbsp;&nbsp; **Kryterium:** GET_STATUS_EXT po rozgłoszeniu podaje TIME_SOURCE 0xFE i TIME_AGE_S nie większe niż 5 s. Pomijane, gdy na magistrali nadaje inne źródło czasu albo węzeł jest wcześniejszej rewizji.

Rozgłoszenie z DIS-001 niesie w ARG adres hosta (0xFE). Węzeł rewizji 2.1 odnotowuje źródło i chwilę synchronizacji — inaczej host nie ma jak stwierdzić, od kogo i kiedy węzeł ma czas. Węzeł, który pomija ARG, zapisze tu 0x00.

Źródło wymagania: `common.yaml: universal_opcodes/SET_TIME_SYNC`, `common.yaml: status_ext_layout`, `docs/czas.md`


**Razem 126 kontroli.**

### Polityka sondowania komend

Obecność komendy ustala się, wysyłając ją z **pustym ładunkiem** i patrząc na kod odpowiedzi. Poziom przypisany komendzie wynika z tego, co się stanie, gdy węzeł okaże się niezgodny i sondę mimo wszystko wykona.

| Komenda | Poziom | Dlaczego tak |
|---|---|---|
| `0x00` PING | odczyt | odczyt bez skutkow ubocznych |
| `0x01` GET_INFO | odczyt | odczyt bez skutkow ubocznych |
| `0x02` READ_AVG | odczyt | odczyt bez skutkow ubocznych |
| `0x03` READ_SENSOR | odczyt | odczyt bez skutkow ubocznych |
| `0x04` READ_PARAM | odczyt | odczyt bez skutkow ubocznych |
| `0x05` WRITE_PARAM | odczyt | pusty ladunek nie niesie wartosci do zapisania — wezel musi odrzucic |
| `0x06` LIST_SENSORS | odczyt | odczyt bez skutkow ubocznych |
| `0x07` SAVE_CONFIG | pelny | brak bajtu zabezpieczajacego: sonda JEST wykonaniem zapisu do pamieci nieulotnej |
| `0x08` LOAD_DEFAULTS | zapis | brak bajtu 0x5A wymusza odmowe, ale skutek ewentualnego wykonania — utrata kalibracji — jest nieodwracalny |
| `0x09` GET_TIME | odczyt | odczyt bez skutkow ubocznych |
| `0x0A` SET_TIME | odczyt | pusty ladunek nie niesie chwili do ustawienia — wezel musi odrzucic |
| `0x0B` GET_STATUS | odczyt | odczyt bez skutkow ubocznych |
| `0x0C` RESET | odczyt | brak bajtu 0xA5 wymusza odmowe; skutek ewentualnego wykonania (restart) cofa sie sam |
| `0x0D` ENTER_BOOTLOADER | odczyt | brak bajtu 0xB0 wymusza odmowe; skutek ewentualnego wykonania (bootloader) cofa sie zdjeciem zasilania |
| `0x12` GET_CAPABILITIES | odczyt | odczyt bez skutkow ubocznych |
| `0x13` LIST_PARAMS | odczyt | odczyt bez skutkow ubocznych |
| `0x14` LIST_CHANNELS | odczyt | odczyt bez skutkow ubocznych |
| `0x15` SET_TIME_SYNC | pelny | komenda rozgloszeniowa bez odpowiedzi — obecnosci nie da sie ustalic sonda, a wyslanie ustawia zegar wszystkim wezlom magistrali |
| `0x16` GET_COUNTERS | odczyt | odczyt bez skutkow ubocznych |
| `0x20` GET_STATUS_EXT | odczyt | odczyt bez skutkow ubocznych |
| `0x21` SELF_TEST | zapis | brak bajtu zabezpieczajacego: sonda JEST uruchomieniem autotestu, ktory moze wstrzymac pomiary |
| `0x22` CLEAR_COUNTERS | zapis | brak bajtu zabezpieczajacego: sonda JEST wyzerowaniem licznikow |
| `0x23` CAL_POINT | odczyt | pusty ladunek (wymagane 5 B) — wezel musi odrzucic kodem ERR_BAD_PARAM, zanim sprawdzi cokolwiek innego (rewizja 2.2) |

### Pokrycie bitów CAPABILITIES

Kontrole `CAP-010` i `CAP-011` zestawiają każdy bit bitmapy z tym, co węzeł faktycznie robi. Poniżej — czym każdy bit jest rozstrzygany.

| Bit | Capability | Rozstrzygane przez |
|---|---|---|
| 0 | `TELEMETRY` | obserwację: ramki TELEMETRY z adresu wezla |
| 1 | `SENSORS` | komendy `READ_SENSOR`, `LIST_SENSORS` |
| 2 | `PARAMS_NV` | komendy `LOAD_DEFAULTS` (nierozstrzygalne w ogólności: SAVE_CONFIG nie ma bajtu zabezpieczajacego, wiec sondy nie da sie wykonac bez zapisu; LOAD_DEFAULTS sonduje sie dopiero na poziomie zapisu) |
| 3 | `RTC` | komendy `GET_TIME`, `SET_TIME` |
| 4 | `BOOTLOADER` | komendy `ENTER_BOOTLOADER` |
| 5 | `TIME_SYNC` | —nierozstrzygalne: komenda rozgloszeniowa bez odpowiedzi — brak obserwowalnego objawu obslugi |
| 6 | `LIST_PARAMS` | komendy `LIST_PARAMS` |
| 7 | `LIST_CHANNELS` | komendy `LIST_CHANNELS` |
| 8 | `COUNTERS` | komendy `GET_COUNTERS`, `CLEAR_COUNTERS` |
| 9 | `SELF_TEST` | komendy `SELF_TEST` |
| 10 | `CAL_LOCK` | parametry `0x09` |
| 11 | `RANGE_LIMITS` | obserwację: status odczytu rozny od OK albo flagi zakresu w telemetrii (nierozstrzygalne w ogólności: brak objawu nie dowodzi braku funkcji — wszystkie odczyty moga byc w zakresie) |
| 12 | `ADDR_CONFLICT_DETECT` | —nierozstrzygalne: objawem jest zdarzenie ADDR_CONFLICT, ktorego wywolanie wymagaloby drugiego wezla o tym samym adresie |
| 13 | `STATUS_EXT` | komendy `GET_STATUS_EXT` |
| 14 | `SENSOR_FUSION` | obserwację: liczba zrodel > 1 w ladunku telemetrii (nierozstrzygalne w ogólności: wezel z jednym czujnikiem na kanal nie da objawu) |
| 15 | `OUTPUTS` | —nierozstrzygalne: funkcja device-specific |
| 16 | `DISPLAY` | —nierozstrzygalne: funkcja device-specific |
| 17 | `GNSS` | —nierozstrzygalne: funkcja device-specific |
| 18 | `RADIOMETRY` | —nierozstrzygalne: funkcja device-specific |
| 19 | `LIGHTNING` | —nierozstrzygalne: funkcja device-specific |
| 20 | `TIME_SOURCE` | parametry `0x0B` |
| 21 | `TIME_SYNC_PRECISE` | —nierozstrzygalne: odbior synchronizacji precyzyjnej nie ma objawu na magistrali; zdolnosc ma status provisional |
| 22 | `CAL_POINT` | komendy `CAL_POINT` |

### Poza zasięgiem testu automatycznego

Wymagania z [`CONFORMANCE.md`](https://github.com/bartkepl/CanBusCommon/blob/main/CONFORMANCE.md), których metoda czarnej skrzynki nie rozstrzyga. Raport wymienia je osobno, żeby brak pozycji FAIL nie był czytany jako komplet zgodności.

| Wymaganie | Dlaczego poza zasięgiem | Czym sprawdzić |
|---|---|---|
| Bufor ramki identyfikacyjnej jawnie wyzerowany przed wypełnieniem | ID-010 wykrywa tylko tę postać usterki, która daje zmienną zawartość. Bufor z trwałymi śmieciami o stałej wartości przejdzie kontrolę. | przegląd kodu firmware |
| Nadawanie segmentu czeka na miejsce w kolejce zamiast porzucać ramkę | STR-006 i CMD-013 wykrywają skutek pod obciążeniem, ale brak objawu przy lekkim ruchu nie dowodzi, że oczekiwanie jest zaimplementowane. | przegląd kodu firmware |
| Tryb FIFO skrzynek nadawczych włączony w sterowniku CAN (STM32: TransmitFifoPriority) | STR-005 obserwuje skutek, nie ustawienie. Poprawna kolejność może wynikać z tego, że użyta była jedna skrzynka nadawcza. | przegląd konfiguracji peryferium |
| Asembler transferów po stronie HOSTA znosi kolejność inną niż nadana i nie skleja transferu niekompletnego | Wymaganie dotyczy oprogramowania hosta, nie badanego węzła. Tester weryfikuje własny asembler testem własnym. | test jednostkowy hosta |
| Licznik sekwencji telemetrii indeksowany pozycją kanału, nie identyfikatorem wielkości | TLM-005 wykrywa skutek (przeskok licznika) tylko wtedy, gdy numeracja kanałów sięga poza rozmiar tablicy w firmware. | przegląd kodu firmware |
| Numer wersji firmware podnoszony przed każdą budową | Wymaganie procesowe. Tester odczytuje wersję i stempluje nią raport, ale nie ma jak sprawdzić, czy dwa różne obrazy nie zgłaszają tej samej. | porównanie raportów archiwalnych |
| Długość obrazu aplikacji jest wielokrotnością 8 B; narzędzie flashujące odrzuca obraz niezgodny z DEVICE_TYPE przed skasowaniem pamięci | Wymagania dotyczą narzędzia flashującego i obrazu firmware, nie zachowania węzła na magistrali. | przegląd narzędzia flashującego |
| Każdy czujnik zadeklarowany w device.yaml ma pokrycie w sterownikach firmware | SEN-002 i SEN-006 porównują odpowiedź węzła z rejestrem globalnym, ale device.yaml badanego węzła nie jest testerowi znany — z założenia, bo tester ma działać wobec węzła nieznanego typu. | python tools/validate_ecosystem.py protocol/device.yaml |

<!-- CANCONF:KATALOG:KONIEC -->
