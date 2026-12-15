# Tester zgodności

Program, który sprawdza, czy węzeł faktycznie zachowuje się tak, jak opisuje
[wspólna baza protokołu](warstwy.md). Bada go metodą **czarnej skrzynki**: nie
zna jego typu, nie ma jego `device.yaml` i nie potrzebuje ich.

Odpowiednik testu warstwy łącza z HART: narzędzie odpytuje urządzenie, którego
nie zna, sprawdza kompletność i poprawność odpowiedzi i wystawia protokół
badania.

!!! info "Gdzie co jest"
    Program: [`tools/conformance/`](https://github.com/bartkepl/CanBusCommon/tree/main/tools/conformance).
    Procedura badania i spis kontroli: [Manual testów](conformance-tests.md).
    Lista kontrolna do przeglądu ręcznego: [`CONFORMANCE.md`](https://github.com/bartkepl/CanBusCommon/blob/main/CONFORMANCE.md).

## Dlaczego czarna skrzynka

Węzeł zgodny ze wspólną bazą jest z definicji obsługiwalny przez hosta, który
nie wie, z czym rozmawia — na tym polega cała wartość warstwy uniwersalnej
i rejestrów globalnych. Tester jest więc zbudowany dokładnie tak jak taki host:
dostaje adres węzła i nic poza tym.

Wynika z tego własność, na której zależy najbardziej: **narzędzie obsługuje
węzły, których jeszcze nie ma**. Nowy typ urządzenia nie wymaga dopisania
czegokolwiek do testera, o ile trzyma się warstwy uniwersalnej. A jeżeli się jej
nie trzyma — to właśnie jest wynik badania.

## Czego tester nie bada

Zakresem jest **protokół aplikacyjny**: warstwa uniwersalna, powszechna praktyka
i to, co da się o warstwie specyficznej powiedzieć bez znajomości typu
urządzenia. Poza zakresem pozostają:

- **protokół bootloadera** (`OBJ` 0x70–0x7F). Tester sprawdza jedynie, czy
  *aplikacja* poprawnie odrzuca te numery (`DIS-003`) i czy wejście
  w bootloader jest chronione bajtem zabezpieczającym (`ERR-003`, `ERR-004`).
  Samego [kontraktu bootloadera](bootloader.md) nie weryfikuje — wymagałoby to
  skasowania pamięci węzła, a narzędzie flashujące i tak przechodzi przez
  własną ścieżkę;
- **komendy i zdarzenia specyficzne dla urządzenia** (`OBJ` ≥ 0x80, kody
  zdarzeń z zakresu device-specific). Tester nie wie, co robią, więc komend nie
  wysyła, a ładunków zdarzeń nie ocenia. Sprawdza natomiast, że numery
  **wycofane** i **nieprzydzielone** są odrzucane, oraz że numery własne
  mieszczą się w przydzielonym zakresie;
- **poprawność metrologiczna** odczytów. Tester weryfikuje spójność i format,
  nie to, czy zmierzona temperatura jest prawdziwa.

Osobno wymienione są wymagania z `CONFORMANCE.md`, których metoda czarnej
skrzynki nie rozstrzyga — raport wypisuje je w każdym przebiegu.

!!! note "Dlaczego warstwa specyficzna zostaje poza zakresem — rozstrzygnięcie"
    Od 2026-09-23 układy ładunków zdarzeń własnych są w `device.yaml` daną
    maszynową ([ADR 0005](adr/0005-ladunki-po-stronie-urzadzenia.md)), więc
    kontrola stała się technicznie możliwa. **Nie zostaje wprowadzona.**

    Tester bada zgodność ze **wspólnym drzewem** `CanBusCommon` — z tym, co
    obowiązuje każdy węzeł magistrali. Warstwa specyficzna z definicji dotyczy
    jednego urządzenia, więc jej sprawdzanie nie odpowiadałoby na pytanie, na
    które tester odpowiada.

    Rozstrzygnięcie wynika wprost z celu narzędzia: ma być możliwe zbadanie
    węzła, **który dopiero powstanie**, bez zmiany testera i bez dostarczania mu
    czegokolwiek poza samym węzłem. Wczytywanie `device.yaml` badanego
    urządzenia odwróciłoby tę własność — tester musiałby najpierw zdobyć
    specyfikację, a więc przestałby badać czarną skrzynkę.

    Poprawność warstwy specyficznej pozostaje zatem w gestii repozytorium
    urządzenia: pilnuje jej walidator ekosystemu, który czyta `device.yaml`
    i sprawdza spójność układów, numerów i zakresów.

## Skąd tester wie, czego wymagać

Nie ma wkompilowanej tablicy komend. Wszystko wczytuje w czasie działania:

```
protocol/common.yaml          warstwa uniwersalna i powszechnej praktyki
protocol/registry/*.yaml      wielkości, czujniki, typy urządzeń, adresy, zakresy
host/python/mpcan/universal   kodek zbudowany z powyższych
```

Powód jest ten sam, dla którego w ogóle powstało CanBusCommon: trzy kopie kodeka
zdążyły się rozjechać mimo nagłówka „NIE EDYTOWAĆ RĘCZNIE”. Tester
z wkompilowaną tablicą byłby czwartą kopią — i w dodatku taką, która **orzeka
o zgodności**, więc jej rozjazd ze standardem produkowałby fałszywe werdykty
w obie strony.

Skutki praktyczne:

- dopisanie komendy, wielkości albo czujnika do YAML-a rozszerza zakres testu
  **bez zmiany kodu testera**;
- każdy raport niesie `base_hash` warstwy wspólnej, według której powstał —
  dwa raporty z różnym skrótem opisują różne standardy i nie są porównywalne
  wprost.

Z YAML-a pochodzą także **układy bajtów**, których tester do 2026-09-20 nie
miał skąd wziąć i powtarzał u siebie jako stałe: ładunki zdarzeń
(`event_payloads`), odpowiedź `READ_AVG` (`read_avg_layout`), rekordy transferów
segmentowanych (`record_layouts`) i kodowanie bajtu typu parametru
(`param_type_codes`). Zmiana wynikła z badania, w którym tester zgłosił
naruszenie na węźle, który miał rację — policzył sześć pól `HEARTBEAT` jako
sześć bajtów, pomijając szerokość `uptime_s`. Decyzja:
[ADR 0003](adr/0003-uklady-ladunkow.md).

!!! warning "Co wciąż nie pochodzi z YAML-a"
    Przypisanie bitów `CAPABILITIES` do komend pochodzi
    z [dokumentacji](profile.md#bitmapa-capabilities), a nie z pola w YAML-u.
    Domknięciem byłoby pole `capability:` przy wpisach `universal_opcodes`.

    Numery bitów w bajcie flag parametru (`param_entry.FLAGS`) są w YAML-u
    opisane prozą w polu `desc`, nie jako dane — ostatnia pozostałość tej klasy
    w testerze.

## Instalacja

```bash
pip install -r tools/conformance/requirements.txt
```

`PyYAML` jest wymagany. `python-can` jest potrzebny do adaptera slcan i do
zapisów w formatach binarnych — węzeł wzorcowy i odczyt zapisów tekstowych
działają bez niego. Okno programu wymaga `tkinter` (na Raspberry Pi OS:
`sudo apt install python3-tk`); wiersz poleceń działa bez niego.

## Użycie

```bash
cd tools/conformance

python -m canconf ports                         # porty widoczne w systemie
python -m canconf scan --port <port>              # kto odpowiada na magistrali
python -m canconf run  --port <port> --node 0x01  # badanie
python -m canconf gui                           # to samo w oknie
```

Przebieg na żywo pokazuje odhaczaną listę kontrolną; każde `FAIL` i `WARN`
pojawia się od razu, nie dopiero w raporcie:

```
canconf 1.3.1 — tester zgodnosci CanBusCommon
standard : common.yaml base_hash bcdd836c933aa769, profil 2
tor      : slcan <port> @ 500 kbit/s
wezel    : 0x01
zakres   : readonly — odczyt (bez zmiany stanu)

[1/12] Ramka identyfikacyjna i profil .... PASS 13
[2/12] Komendy uniwersalne .............. PASS 14 SKIP 1
[3/12] Parametry konfiguracyjne ......... PASS 11
...

WYNIK: ZGODNY   PASS 87 FAIL 0 WARN 0 INFO 7 SKIP 20
```

### Bez sprzętu

W program wbudowany jest **węzeł wzorcowy** — implementacja odniesienia zgodna
ze standardem, zbudowana z tych samych rejestrów co tester. Pozwala poznać
narzędzie i raport bez podłączania czegokolwiek:

```bash
python -m canconf run --transport sim                  # węzeł zgodny
python -m canconf run --transport sim --fault tlm_seq  # z usterką
python -m canconf selftest --fault ?                   # lista usterek
```

### Z zapisu ruchu

Transport `replay` odtwarza nagraną sesję. Jest **pasywny** — nie nadaje — więc
runner sam obniża poziom do `passive` i wykonuje wyłącznie kontrole telemetrii,
zdarzeń i ciągłości liczników.

```bash
python -m canconf run --transport replay --file ruch.asc --node 0x01
```

Odtwarzanie idzie w czasie rzeczywistym, bo inaczej pomiar okresu telemetrii
mierzyłby szybkość dysku. Mnożnik `--speed` przyspiesza, ale wtedy pomiary
czasowe są wyłączane — przyspieszony zapis nie jest już świadectwem o czasach.

## Tory komunikacji

| Tor | Opis |
|---|---|
| `slcan` | adapter Lawicel na porcie szeregowym — WeAct USB2CANFDV1 i zgodne |
| `replay` | odtwarzanie zapisu (`.asc`, `.blf`, `.csv`, `.log`, `.trc`, `candump -L`) |
| `sim` | węzeł wzorcowy w tym samym procesie, z opcjonalną usterką |

Prędkość: dziewięć wartości nazwanych protokołu Lawicel (10, 20, 50, 100, 125,
250, 500, 800 kbit/s i 1 Mbit/s). Prędkość spoza tej listy adapter przyjmie
tylko jako parę rejestrów BTR, zależną od jego kwarcu — trzeba ją podać wprost
przez `--btr`, a tester jej nie wylicza. Wyliczona błędnie dałaby połączenie,
które pozornie działa i gubi ramki, co jest gorsze od odmowy.

## Poziomy ingerencji

Sedno bezpieczeństwa narzędzia. Każda kontrola deklaruje najniższy poziom, na
którym wolno ją wykonać; uruchomienie na niższym kończy się pominięciem
**z podanym powodem**, nie cichym przemilczeniem.

| Poziom | Zakres |
|---|---|
| `passive` | wyłącznie nasłuch, **ani jedna nadana ramka**. Jedyny poziom dopuszczalny wobec węzła pracującego w instalacji pomiarowej bez zgody jej operatora |
| `readonly` | komendy odczytu oraz sondy, które na węźle **zgodnym** nie zmieniają jego stanu |
| `write` | zapisy z przywróceniem wartości pierwotnej, zerowanie liczników, autotest |
| `full` | operacje, po których węzeł sam nie wraca do stanu wyjściowego |

Poziom przypisany kontroli wynika nie z tego, co robi na węźle **zgodnym** —
tam wszystkie są nieszkodliwe — lecz z tego, **co się stanie, gdy węzeł okaże
się niezgodny i mimo wszystko ją wykona**:

| Skutek na węźle niezgodnym | Poziom | Przykład |
|---|---|---|
| cofa się sam | `readonly` | `RESET` bez bajtu zabezpieczającego → restart |
| cofa się zdjęciem zasilania | `readonly` | `ENTER_BOOTLOADER` bez bajtu → bootloader |
| cofa je tester | `write` | zapis parametru → przywrócenie wartości |
| **nie cofa się niczym** | `write`/`full` + osobna zgoda | `LOAD_DEFAULTS` → utrata kalibracji |

!!! danger "Zgody są przyznawane pojedynczo"
    Poziom `full` **sam z siebie nie wystarcza** do żadnej operacji
    nieodwracalnej. Każda wymaga własnej flagi: `--allow-reset`,
    `--allow-save-config`, `--allow-set-time`, `--allow-load-defaults`,
    `--allow-retired`, `--allow-self-test`, `--allow-clear-counters`.
    Zgoda na reset nie jest zgodą na zapis do pamięci nieulotnej, a żadna z nich
    nie jest zgodą na ustawienie zegara **wszystkim węzłom magistrali**
    rozgłoszeniowym `SET_TIME_SYNC`.

## Bajt zabezpieczający jako sonda

Metoda, na której opiera się rozpoznanie możliwości węzła nieznanego typu.

Tester ustala obecność komendy, wysyłając ją z **pustym ładunkiem**:

| Odpowiedź | Wniosek |
|---|---|
| `ERR_UNKNOWN_CMD` | komendy nie ma |
| cokolwiek innego | komenda **jest** — i właśnie odmówiła wykonania |
| brak odpowiedzi | nierozstrzygnięte |

Komenda chroniona bajtem zabezpieczającym, wywołana bez niego, **musi**
odpowiedzieć `ERR_BAD_PARAM`. Ta odpowiedź dowodzi, że komenda istnieje — nie
wykonując jej. Obecność resetu stwierdza się więc nie resetując, obecność
wejścia w bootloader — nie wchodząc w bootloader, a obecność przywrócenia
ustawień fabrycznych — nie kasując kalibracji.

Bajt zabezpieczający, wprowadzony jako ochrona przed przypadkowym wykonaniem,
okazuje się przy okazji jedynym bezpiecznym sposobem zapytania węzła „czy
umiesz to zrobić”.

## Czasy

**Standard nie określa dopuszczalnych czasów odpowiedzi.** Tester ich więc nie
ocenia: mierzy je i podaje rozkład (`min`, mediana, `p95`, `max`, liczba
próbek), zestawiony z nominalnym czasem nadania ramki na magistrali — wielkością
wynikającą z samej ramki, nie z żadnego wymagania.

Wynik czasowy nie ma werdyktu `PASS`/`FAIL`, tylko `INFO`. Liczba wzięta z sufitu
byłaby gorsza niż brak liczby: raz wpisana do raportu zaczęłaby żyć jako
wymaganie.

Mierzone jest: czas odpowiedzi jednoramkowej, czas domknięcia transferu
segmentowanego, odstęp między segmentami, okres telemetrii i `HEARTBEAT`
(zestawione z parametrami `TELEMETRY_PERIOD` i `HEARTBEAT_PERIOD`) oraz liczba
przekroczeń limitu oczekiwania.

!!! note "Gdyby progi miały powstać"
    Właściwą drogą jest zmierzenie rozkładu na węźle znanym-dobrym, wyprowadzenie
    progu z pomiaru i z czasu ramki na magistrali, i dopisanie go do
    `common.yaml` jako wymagania. Raporty JSON z kolejnych przebiegów są do tego
    gotowym materiałem.

## Raport

Przebieg zapisuje cztery pliki, nazwane datą, typem urządzenia i adresem węzła.

| Plik | Do czego |
|---|---|
| `.html` | przegląd przy stanowisku, wydruk, archiwum przy dokumentacji węzła |
| `.json` | bramka w CI, porównanie przebiegów między sobą |
| `.md` | wklejenie w zgłoszenie albo opis zmiany |
| `.frames.txt` | pełny zapis ruchu z przebiegu |

Werdykt końcowy:

| Werdykt | Znaczenie | Kod wyjścia |
|---|---|---|
| **ZGODNY** | wszystkie wykonane kontrole pozytywne | 0 |
| **ZGODNY Z ZASTRZEŻENIAMI** | żadne wymaganie nienaruszone, ale coś wymaga decyzji | 0 (1 z `--strict`) |
| **NIEZGODNY** | co najmniej jedno wymaganie naruszone | 1 |
| **NIEROZSTRZYGNIĘTY** | brak łączności albo przerwanie | 2 |

Raport zawsze wymienia osobno wymagania, **których metoda czarnej skrzynki nie
rozstrzyga**. Bez tej sekcji brak pozycji `FAIL` czytałoby się jako komplet
zgodności, podczas gdy część wymagań z `CONFORMANCE.md` po prostu nie ma
obserwowalnego objawu na magistrali.

## Czy tester w ogóle coś wykrywa

Pytanie, którego raport sam o sobie nie zadaje. **Narzędzie, którego nikt nie
widział odrzucającego błędnego wejścia, zawsze przepuszcza** — tę samą zasadę
realizuje w tym repozytorium [`test_validator.py`](walidacja.md) wobec
walidatora ekosystemu.

```bash
python -m canconf selftest
```

Sprawdza kolejno:

1. węzeł wzorcowy **bez** usterki kończy się werdyktem ZGODNY — fałszywy alarm
   na węźle poprawnym jest równie groźny jak przeoczenie, bo tester przestaje
   być czytany;
2. dla każdej z **32 wstrzykiwanych usterek** przebieg kończy się werdyktem
   NIEZGODNY, a wśród wyników ujemnych jest **ta kontrola**, która za daną
   usterkę odpowiada;
3. wykrycie przez **inną** kontrolę jest liczone jako niepowodzenie — znaczy
   bowiem, że kontrola właściwa jest potencjalnie martwa;
4. spójność katalogu: każdy emitowany identyfikator ma wpis, kodowanie bajtu
   typu parametru zgadza się z generatorem.

## W ciągłej integracji

```yaml
- name: Test wlasny testera zgodnosci
  run: |
    pip install -r tools/conformance/requirements.txt
    cd tools/conformance && python -m canconf selftest --plain

- name: Manual testow aktualny wobec katalogu
  run: |
    cd tools/conformance
    python -m canconf catalog --check ../../docs/conformance-tests.md
```

Na stanowisku ze sprzętem dochodzi właściwy przebieg:

```bash
python -m canconf run --port <port> --node 0x01 --plain --out reports/
```

## Architektura

```
standard.py    model standardu wczytany z YAML-a; jedyne miejsce ustawiające
               ścieżkę do wspólnej bazy
catalog.py     katalog kontroli — źródło dla programu I dla manuala testów
session.py     jedyne miejsce dotykające magistrali; ciągły nasłuch,
               składanie transferów, pomiar czasów, zbieranie dowodów
context.py     narzędzia suit: sondowanie, werdykty, pilnowanie poziomów
runner.py      kolejność suit, okno obserwacji, złożenie wyniku
suites/        kontrole — jedna grupa na plik
transports/    slcan, odtwarzanie zapisu, węzeł wzorcowy
report/        HTML, JSON, Markdown
cli.py         wiersz poleceń
gui.py         okno — nakładka na to samo jądro, bez ani jednej reguły własnej
```

Suita kontrolna nie widzi transportu ani ramek surowych: dostaje żądanie wraz
z tym, co na nie przyszło, i z pomiarem czasu. Dlatego ta sama suita działa na
adapterze, na zapisie i na symulatorze, a kontrola opisuje **wymaganie**, nie
obsługę magistrali.

Kontrola, która rzuci wyjątkiem, nie przerywa przebiegu — zamienia się w wynik
`FAIL` z treścią wyjątku. Raport z pozostałych kontroli i jednym błędem
narzędzia jest wart więcej niż komunikat o wyjątku i żaden raport, zwłaszcza gdy
węzeł stoi na stanowisku podłączony na chwilę.
