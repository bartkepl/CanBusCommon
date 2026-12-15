# CanBusCommon

Wspólna baza protokołu CAN dla węzłów pomiarowych i sterujących. Standard
opisuje to, co przesyłane jest po magistrali, niezależnie od platformy;
węzły rodziny pracują na STM32L4, a ich wspólne źródła są
[przykładem realizacji](platforms/st/stm32l4/index.md).
Repozytorium jest **jedynym źródłem prawdy** dla tej części
protokołu, którą wszystkie węzły dzielą, i jest wpinane do repozytoriów
urządzeń jako podmoduł `common/`.

<div class="grid cards" markdown>

-   :material-file-tree: __Jedno źródło prawdy__

    Rejestry wielkości, czujników, typów urządzeń i adresów. Identyfikator
    nadany raz znaczy to samo na każdym węźle magistrali.

-   :material-layers-triple: __Model warstwowy jak w HART__

    Komendy uniwersalne, powszechnej praktyki i specyficzne dla urządzenia,
    w rozłącznych zakresach numerów.

-   :material-cog-sync: __Kod generowany__

    `protocol_gen.{h,c,py}` powstaje z opisu YAML. Firmware i host korzystają
    z tych samych stałych, wyprowadzonych z jednego pliku.

-   :material-shield-check: __Walidacja całej magistrali__

    Walidator sprawdza nie tylko pojedyncze urządzenie, lecz także spójność
    znaczeń pomiędzy wszystkimi węzłami.

-   :material-clipboard-check: __Test zgodności węzła__

    [Tester](conformance-tester.md) bada firmware metodą czarnej skrzynki — bez
    znajomości typu urządzenia, więc obsługuje także węzły, które dopiero
    powstaną.

</div>

## Problem, który rozwiązuje

Przed ujednoliceniem każdy projekt miał własny plik opisu protokołu, własny
generator i własną kopię kodeka hosta. Skutki były systematyczne:

| Objaw | Konsekwencja |
|---|---|
| `OBJ = 0x02` oznaczało `HUM` na stacji pogodowej i `ADC0` na sterowniku zasilania | rejestrator generyczny nie miał jak zdekodować wspólnej magistrali |
| opcode `0x0D` to `ENTER_BOOTLOADER` na jednym węźle i `GET_OUTPUT` na drugim | ta sama ramka znaczyła co innego zależnie od adresata |
| kod zdarzenia `0x0A` to `CALIB_DONE` albo `BUTTON` | zdarzenia są asynchroniczne — host mógł je odebrać, zanim ustalił, z czym rozmawia |
| `VOC_INDEX` miał numer `0x04` jako kanał telemetrii i `0x07` jako wielkość | niespójność **wewnątrz jednego** urządzenia |
| kopia kodeka w rejestratorze rozeszła się o całą generację protokołu | mimo nagłówka zabraniającego ręcznej edycji |

Wspólnym mianownikiem jest brak jednego miejsca, w którym numer zostaje nadany.
Repozytorium takie miejsce ustanawia.

## Zawartość

| Katalog | Zawartość |
|---|---|
| [`protocol/common.yaml`](komendy.md) | warstwa uniwersalna i powszechnej praktyki |
| [`protocol/registry/`](rejestry.md) | pięć rejestrów globalnych: wielkości, czujniki, typy urządzeń, adresy, zakresy numerów |
| [`protocol/spec.py`](generator.md#specpy-scalanie) | scalanie warstwy wspólnej ze specyfikacją urządzenia |
| [`protocol/generate.py`](generator.md) | emisja `protocol_gen.{h,c,py}` |
| [`tools/`](walidacja.md) | walidator ekosystemu, testy negatywne, kontrakt kodeka, archiwizacja obrazów |
| [`platforms/`](platforms/st/stm32l4/index.md) | realizacje platformowe (nienormatywne): STM32L4 — bootloader, moduły `wsc_*` |
| [`host/python/mpcan/`](host-python.md) | biblioteka hosta: ramka, transport, kodek, rozpoznawanie profilu |
| [`tools/conformance/`](conformance-tester.md) | tester zgodności węzła: 126 kontroli, raport HTML/JSON/Markdown |

## Miejsce w systemie

```mermaid
flowchart TB
    subgraph COMMON["CanBusCommon (podmoduł common/)"]
        REG[Rejestry globalne]
        CY[common.yaml]
        GEN[generate.py]
        MPCAN[mpcan — biblioteka hosta]
        BL[Źródła bootloadera]
    end

    REG --> GEN
    CY --> GEN
    DY1[MPSWP/protocol/device.yaml] --> GEN
    DY2[MPCC/protocol/device.yaml] --> GEN

    GEN --> FW1[MPSWP: protocol_gen.h/.c]
    GEN --> FW2[MPCC: protocol_gen.h/.c]
    GEN --> PY1[Aplikacje PC: protocol_gen.py]

    MPCAN --> HOST1[CanSensorLoggerPi]
    MPCAN --> HOST2[Aplikacje PC węzłów]
    BL --> BLFW[Bootloader każdego węzła]
```

Węzeł opisuje **wyłącznie to, czym różni się** od bazy: typ urządzenia, zestaw
czujników, kanały telemetrii, parametry i komendy specyficzne. Wszystko
pozostałe dziedziczy przez klucz `extends` w swoim `device.yaml`.

## Zasady nienaruszalne

Trzy reguły obowiązują bez wyjątku i są egzekwowane przez walidator:

1. **Numer raz wycofany nigdy nie wraca do użycia.** Na magistrali mogą
   jednocześnie pracować węzły w różnych profilach; numer o dwóch znaczeniach
   jest niejednoznaczny w sposób nierozstrzygalny.
2. **Zakres `OBJ` 0x70–0x7F należy do bootloadera i jest zamrożony.**
   Bootloader wersji 1.0 pracuje w module zalanym, którego nie da się
   przeprogramować przez SWD.
3. **Znaczenie istniejącego pola nie zmienia się.** Pola dokłada się wyłącznie
   na końcu układu.

## Stan

| Element | Stan |
|---|---|
| Rejestry i warstwa wspólna | kompletne |
| Generator `protocol_gen.{h,c,py}` | kompletny, z trybem `--check` dla CI |
| Walidator ekosystemu | 215 kontroli przy czterech węzłach (MPSWP, MPCC, CanGnssNode, CanGeigerProbe) i kopii w hoście C#; bez repozytoriów węzłów obok sprawdza przykład z `examples/` |
| Test negatywny walidatora | 39 z 39 naruszeń wykrywanych (29 w specyfikacji urządzenia, 10 w warstwie wspólnej) |
| Kontrakt generator ↔ kodek | 62 kontrole |
| Biblioteka hosta `mpcan` | kompletna, z warstwą niezależną od typu urządzenia |
| Tester zgodności `canconf` | 126 kontroli, test własny: 46 usterek |
| Realizacja STM32L4 | bootloader (v1.1, zgodny z v1.0, wyłącznie CAN) i moduły aplikacji `wsc_*` |

Węzły na profilu 2 zweryfikowane na sprzęcie: **MPSWP** (firmware 3.4)
i **MPCC** (firmware 0.2). **CanGnssNode** i **CanGeigerProbe** są w budowie.
