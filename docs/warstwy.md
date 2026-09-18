# Model warstwowy

Podział przestrzeni nazw protokołu jest wzorowany na HART, gdzie polecenia
dzielą się na uniwersalne, powszechnej praktyki i specyficzne dla urządzenia.
Wzorzec rozwiązuje ten sam problem, który występuje tutaj: wiele różnych
urządzeń na jednej magistrali, obsługiwanych przez jednego hosta.

## Trzy warstwy

| Warstwa | Zakres `OBJ` | Charakter |
|---|---|---|
| **Universal** | 0x00–0x1F | obowiązkowe na każdym węźle, semantyka identyczna, zamrożone |
| **Common Practice** | 0x20–0x5F | opcjonalne; gdy zaimplementowane — semantyka narzucona, obecność zgłaszana w `CAPABILITIES` |
| *rezerwa* | 0x60–0x6F | na rozszerzenie warstwy uniwersalnej |
| **Bootloader** | 0x70–0x7F | zamrożone, poza zasięgiem aplikacji |
| **Device Specific** | 0x80–0xFF | dowolne per typ urządzenia |

Bit 7 ustawiony w polu `OBJ` jest dla hosta sygnałem, że do zdekodowania ramki
konieczna jest znajomość `DEVICE_TYPE`. Rozróżnienie jest czytelne bez tablic:
host, który nie zna typu urządzenia, wie z samego numeru, że nie powinien
zgadywać znaczenia.

!!! info "Co z tego wynika praktycznie"
    Host generyczny — na przykład rejestrator danych — obsługuje pełny zakres
    warstwy uniwersalnej i tyle warstwy powszechnej praktyki, ile węzeł zgłosi
    w `CAPABILITIES`. Nie potrzebuje do tego żadnej tablicy konkretnego
    urządzenia. Warstwa specyficzna pozostaje dla niego nieprzezroczysta, co
    jest stanem poprawnym, a nie brakiem.

## Podział pozostałych pól 8-bitowych

Ta sama zasada obowiązuje dla wszystkich ośmiobitowych przestrzeni nazw
protokołu — nie tylko dla opcode'ów.

| Pole | Universal | Common Practice | Device Specific |
|---|---|---|---|
| `OBJ` przy `REQUEST` (opcode) | 0x00–0x1F | 0x20–0x5F | 0x80–0xFF |
| `ARG` przy `EVENT` (kod zdarzenia) | 0x01–0x1F | 0x20–0x5F | 0x80–0xFF |
| id parametru | 0x01–0x0F | — | 0x10–0xFF |
| id kanału telemetrii | rejestr globalny wielkości — bez podziału na warstwy |

Identyfikatory parametrów specyficznych mogą się powtarzać pomiędzy różnymi
typami urządzeń: parametr zawsze adresuje się do konkretnego węzła, a węzeł
zna swój typ. Identyfikatory wielkości fizycznych — nie mogą, ponieważ
telemetria jest rozgłaszana i odbierana przez hosta, który nadawcy nie musi
znać.

## Numery wycofane

Numer, który w przeszłości miał znaczenie, nie wraca do użycia w innym
znaczeniu. Uzasadnienie jest operacyjne: na magistrali mogą jednocześnie
pracować węzły migrowane i niemigrowane, a host nie zawsze zdąży wykonać
`GET_INFO`, zanim wyśle komendę lub odbierze zdarzenie.

### Opcode'y wycofane

| Numer | Dawne znaczenie | Powód wycofania |
|---|---|---|
| 0x0E | `CALIB_ANTENNA` (MPSWP, profil 1) / `SET_OUTPUT` (MPCC, profil 0) | dwa różne znaczenia historyczne |
| 0x0F | `SET_LED` (MPCC, profil 0) | znaczenie historyczne |
| 0x10 | `READ_ADC` (MPCC, profil 0) | znaczenie historyczne |
| 0x11 | `ENTER_BOOTLOADER` z bajtem zabezpieczającym `0xB0` (MPCC, profil 0) | najgroźniejszy do ponownego użycia |

Numer 0x11 zasługuje na osobne omówienie. Komenda `SET_TIME_SYNC` była
pierwotnie zaprojektowana pod tym numerem. Jest rozgłaszana pod adresem
`0xFF`, a jej ładunek rozpoczyna młodszy bajt uniksowego znacznika czasu.
Węzeł niemigrowany odczytałby taką ramkę jako `ENTER_BOOTLOADER` i sprawdził
bajt zabezpieczający — trafienie następowałoby średnio raz na 256
synchronizacji. Przy synchronizacji cyklicznej nie jest to ryzyko, lecz
pewność. Nowe komendy uniwersalne zaczynają się zatem od 0x12.

Koszt wycofania to cztery numery z trzydziestu dwóch. Pozostaje on zasadny
także po pełnej migracji floty, ponieważ archiwalne obrazy firmware mogą
zostać ponownie wgrane jako obraz wycofania.

### Kody zdarzeń wycofane

| Numer | Dawne znaczenie |
|---|---|
| 0x02 | `LIGHTNING` (MPSWP, profil 1) — zdarzenie specyficzne w przestrzeni uniwersalnej |
| 0x0A | `CALIB_DONE` (MPSWP) / `BUTTON` (MPCC) |
| 0x0B | `SENSOR_RANGE` (MPSWP) / `OUTPUT_CHANGED` (MPCC) |

Zdarzenia są groźniejsze od opcode'ów, ponieważ nie mają bajtu
zabezpieczającego, który mógłby rozstrzygnąć niezgodność. Dlatego zdarzenie
`SENSOR_RANGE`, mimo awansu do warstwy uniwersalnej, otrzymuje numer 0x0C,
a nie pozostaje na 0x0B.

## Numer przyjęty

Wartość 0x0D oznacza `ENTER_BOOTLOADER` w całym ekosystemie. Nie jest to
ponowne użycie numeru wycofanego, lecz świadome przyjęcie znaczenia
pochodzącego z MPSWP, wpisanego w bootloader modułu zalanego.

Bajt zabezpieczający rozstrzyga niezgodność w obu kierunkach:

| Kierunek | Zachowanie |
|---|---|
| host profilu 2 → węzeł MPCC profilu 0 | 0x0D odczytane jako `GET_OUTPUT` — odczyt bez skutków ubocznych |
| host profilu 0 → węzeł MPCC profilu 2 | `GET_OUTPUT` nie niesie `0xB0`, więc `ENTER_BOOTLOADER` odrzuca ramkę z `ERR_BAD_PARAM` |

Żaden kierunek nie prowadzi do niezamierzonego wejścia w tryb programowania.
