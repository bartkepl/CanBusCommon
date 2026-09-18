# Plan adresacji — karta referencyjna

Jednoekranowe zestawienie przydziału adresów `NODE` i typów urządzeń, do
wglądu bez budowania strony dokumentacji. Uzasadnienie decyzji (dlaczego
MPSWP zajmuje zakres najwyższego priorytetu, dlaczego 16 adresów na typ):
[`docs/rejestry.md`](docs/rejestry.md#plan-adresacji).

Źródło prawdy: [`protocol/registry/node_addresses.yaml`](protocol/registry/node_addresses.yaml)
i [`protocol/registry/device_types.yaml`](protocol/registry/device_types.yaml).
Ten plik jest pochodną do szybkiego wglądu — przy rozbieżności rozstrzygają
rejestry.

## Adresy szczególne

| Adres | Znaczenie |
|---|---|
| `0x00` | nieskonfigurowany — nie nadaje telemetrii |
| `0xFE` | stanowisko hosta |
| `0xFF` | rozgłoszenie |

## Zakresy `NODE` (16 adresów na typ urządzenia)

| Zakres | `DEVICE_TYPE` | Urządzenie | Stan |
|---|---|---|---|
| `0x01`–`0x0F` | `0x0001` | MPSWP — stacja pogodowa | aktywny |
| `0x10`–`0x1F` | `0x0002` | MPCC — sterownik zasilania | aktywny |
| `0x20`–`0x2F` | `0x0003` | CanGnssNode — węzeł nawigacyjny | planowany |
| `0x30`–`0x3F` | `0x0004` | CanGeigerProbe — sonda radiometryczna | planowany |
| `0x40`–`0xBF` | — | wolne — przydział wyłącznie przez wpis w rejestrze | — |
| `0xC0`–`0xFD` | — | pula stanowiska testowego, bez gwarancji unikalności | — |

Adres bootloadera każdego typu jest wkompilowany w jego obraz i jest **stały**
— niezależny od `NODE_ID` skonfigurowanego w aplikacji:

| Typ | Adres bootloadera | Wersja bootloadera |
|---|---|---|
| MPSWP | `0x01` | 1.0 (zamrożony — moduł zalany) |
| MPCC | `0x10` | 1.0 (do przebudowy na wspólne źródła) |
| CanGnssNode | `0x20` | 1.1 (docelowo) |
| CanGeigerProbe | `0x30` | 1.1 (docelowo) |

## Egzemplarze zaewidencjonowane

| Adres | Etykieta | UID | Obudowa | Firmware |
|---|---|---|---|---|
| `0x01` | MPSWP #1 | `4F001C000A50305853353120` | zalana, nieotwieralna | 3.1 build 9, hw 1.2, profil 2 |

Pełna ewidencja z notatkami: sekcja `assignments` w
[`protocol/registry/node_addresses.yaml`](protocol/registry/node_addresses.yaml).

## Przydział nowego typu urządzenia

1. Wybrać wolny zakres 16 adresów w `0x40`–`0xBF`.
2. Dopisać wpis w `device_types.yaml` (nowy `DEVICE_TYPE`) i w `node_addresses.yaml`.
3. Niższy adres = wyższy priorytet arbitrażu — zakresy niższe rezerwować dla
   węzłów istotniejszych dla bezpieczeństwa.

Procedura pełna: [`docs/integracja.md`](docs/integracja.md#1-przydział-numerów-w-rejestrach).
