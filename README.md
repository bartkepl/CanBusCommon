# CanBusCommon

Wspólny standard protokołu CAN dla rodziny węzłów pomiarowych i sterujących.
Jedno źródło prawdy dla warstwy, którą wszystkie węzły dzielą — w miejsce
niezależnych kopii w każdym projekcie. Standard opisuje to, co przesyłane jest
po magistrali, więc da się go zrealizować na dowolnym mikrokontrolerze.
Pierwsza realizacja (STM32L4, nienormatywna) leży w
[`platforms/st/stm32l4/`](platforms/st/stm32l4/).

Wpinane do repozytoriów urządzeń jako podmoduł `common/`.

## Dlaczego

Przed ujednoliceniem każdy projekt miał własny `protocol.yaml`, własny generator
i własną kopię kodeka hosta. Skutki były dokładnie takie, jakich można się
spodziewać:

- `OBJ = 0x02` oznaczało `HUM` na stacji pogodowej i `ADC0` na sterowniku
  zasilania — generyczny logger nie miał jak zdekodować wspólnej magistrali;
- opcode `0x0D` to `ENTER_BOOTLOADER` na jednym węźle i `GET_OUTPUT` na drugim;
- kod zdarzenia `0x0A` to `CALIB_DONE` albo `BUTTON`, zależnie od nadawcy —
  a zdarzenia są asynchroniczne, więc host mógł je odebrać, zanim w ogóle
  wiedział, z czym rozmawia;
- sam MPSWP miał **dwie różne numeracje tej samej wielkości** (`VOC_INDEX`
  = 0x04 jako kanał telemetrii, 0x07 jako wielkość w `READ_SENSOR`);
- kopia kodeka w loggerze rozjechała się o generację, mimo nagłówka
  „NIE EDYTOWAĆ RĘCZNIE".

## Model warstwowy (jak HART)

| Warstwa | Zakres `OBJ` | Znaczenie |
|---|---|---|
| **Universal** | 0x00–0x1F | obowiązkowe na każdym węźle, semantyka identyczna, zamrożone |
| **Common Practice** | 0x20–0x5F | opcjonalne, ale gdy są — semantyka narzucona; obecność w `CAPABILITIES` |
| *rezerwa* | 0x60–0x6F | na rozszerzenie warstwy uniwersalnej |
| **Bootloader** | 0x70–0x7F | **zamrożone** — BL v1.0 pracuje w zalanym module |
| **Device Specific** | 0x80–0xFF | dowolne per typ urządzenia; bit 7 sygnalizuje hostowi, że potrzebny jest `DEVICE_TYPE` |

## Zawartość

```
protocol/
  common.yaml              warstwa uniwersalna + powszechnej praktyki
  registry/
    quantities.yaml        wielkości fizyczne — id wielkości JEST id kanału telemetrii
    sensor_types.yaml      typy czujników (id jedzie w OBJ zdarzeń)
    device_types.yaml      DEVICE_TYPE, zakres adresów, node bootloadera
    node_addresses.yaml    plan adresacji, przydział egzemplarzy, detekcja konfliktu
    opcode_ranges.yaml     alokacja przestrzeni nazw (egzekwowana przez walidator)
  spec.py                  scalanie warstwy wspólnej ze specyfikacją urządzenia
  generate.py              generator protocol_gen.{h,c,py}
host/python/mpcan/         wspólna biblioteka hosta (frame, codec, profile, transport)
tools/
  validate_ecosystem.py    kontrola zgodności całej magistrali
  test_validator.py        test negatywny walidatora
  test_host_codec.py       test kontraktu generator <-> kodek
  conformance/             tester zgodności węzła (canconf)
examples/                  przykładowe device.yaml (wejście testów, gdy brak węzłów obok)
platforms/                 realizacje platformowe — NIENORMATYWNE (ADR 0012)
  st/stm32l4/
    bootloader/            źródła BL (wyłącznie CAN) + szablon bl_board.h
    firmware/              moduły aplikacji wsc_* + szablon wsc_port.h (ADR 0011)
    tools/test_firmware.py testy modułów (PC + kompilacja krzyżowa)
```

Standard to korzeń repozytorium bez `platforms/`. Realizacje w `platforms/`
korzystają ze standardu, nigdy odwrotnie. Przeniesienie z `bootloader/`
i `firmware/` (2026-12-15) opisuje [`CHANGELOG.md`](CHANGELOG.md).

Trzy karty referencyjne w korzeniu repozytorium — jednoekranowe zestawienia do
wglądu bez budowania strony dokumentacji, pochodne wobec YAML i `docs/`:

- [`PROTOCOL_CORE.md`](PROTOCOL_CORE.md) — układ identyfikatora, komendy
  i parametry warstwy uniwersalnej, kody statusu;
- [`ADDRESS_PLAN.md`](ADDRESS_PLAN.md) — zakresy adresów `NODE`, typy
  urządzeń, ewidencja egzemplarzy;
- [`CONFORMANCE.md`](CONFORMANCE.md) — lista kontrolna zgodności węzła,
  do odhaczenia przy przeglądzie nowej implementacji.

## Test zgodności

Standard opisuje, jak węzeł ma się zachowywać. [`tools/conformance/`](tools/conformance/)
sprawdza, czy faktycznie się tak zachowuje — **metodą czarnej skrzynki**, bez
znajomości typu urządzenia i bez jego `device.yaml`.

```bash
cd tools/conformance
python -m canconf run --port <port> --node 0x01   # badanie węzła
python -m canconf gui                           # to samo w oknie
```

Zakres sprawdzenia — 126 kontroli — wyprowadzany jest z `common.yaml` i rejestrów
w czasie działania, więc narzędzie obsługuje także węzły, które dopiero powstaną,
a dopisanie komendy do YAML-a rozszerza test bez zmiany kodu. Przebieg kończy się
raportem (HTML, JSON, Markdown) z werdyktem i listą rzeczy do poprawy.

Domyślny poziom nie zmienia stanu węzła; operacje nieodwracalne wymagają osobnej
zgody w wierszu poleceń. Szczegóły: [Tester zgodności](docs/conformance-tester.md),
[Manual testów](docs/conformance-tests.md).

## Użycie w projekcie urządzenia

```bash
git submodule add https://github.com/bartkepl/CanBusCommon.git common
```

Klonowanie projektu: `git clone --recursive`, albo `git submodule update --init`
w istniejącej kopii.

`protocol/device.yaml` w repozytorium urządzenia dokłada **wyłącznie** warstwę
device-specific. Kanały telemetrii i czujniki podaje się **nazwami** — numery
pochodzą z rejestrów, więc przypisanie błędnego identyfikatora jest niemożliwe,
a nie tylko wykrywalne.

```bash
python common/protocol/generate.py protocol/device.yaml       # wygeneruj kod
python common/protocol/generate.py --check protocol/device.yaml  # CI: czy aktualne
python common/tools/validate_ecosystem.py protocol/device.yaml   # zgodność
```

## Zasady nienaruszalne

1. **Numer raz użyty nie wraca w innym znaczeniu.** Na magistrali mogą
   jednocześnie pracować węzły w profilu 0, 1 i 2; host nie zawsze zdążył
   wykonać `GET_INFO`, zanim odbierze zdarzenie. Numer o dwóch znaczeniach jest
   wtedy nierozstrzygalny. Wycofane numery zostają w `retired_*` ze wskazaniem
   powodu.
2. **Zakres 0x70–0x7F należy do bootloadera.** Walidator nie przepuści opcode'u
   aplikacji, który by w niego wszedł.
3. **Żadna procedura aktualizacji aplikacji nie zapisuje obszaru bootloadera**
   (w realizacji STM32L4: strony flasha 0–7).
   To jedyna rzecz, która dzieli zalany moduł od nieodwracalnego bricka.
4. **Znaczenie istniejącego pola się nie zmienia** — pola dokłada się na końcu.
   Dzięki temu `GET_INFO` urósł z 4 B do 28 B bez łamania starych hostów.

## Profile i zgodność wsteczna

Profil węzła rozpoznaje się po długości odpowiedzi `GET_INFO`:

| Długość | Profil | Co to jest |
|---|---|---|
| 4 B | 0 | MPCC sprzed ujednolicenia |
| 21 B | 1 | MPSWP sprzed ujednolicenia (egzemplarz zalany) |
| 28 B | 2 | pełna zgodność z tą bazą |

W obrębie profilu 2 standard ma **rewizje** (`meta.revision`, obecnie
**2.3**). Rewizja zmienia wyłącznie dodatki — pola dopisane na końcu i numery
dotąd wolne — więc węzeł starszej rewizji działa na magistrali bez zmian.
Rewizja 2.1: bootloader wyłącznie CAN ([ADR 0006](docs/adr/0006-bootloader-wylacznie-can.md))
oraz wspólna oś czasu z węzłem wzorcowym czasu
([ADR 0007](docs/adr/0007-wspolna-os-czasu.md), [`docs/czas.md`](docs/czas.md)).
Rewizja 2.2: kalibracja torów liczona w węźle — komenda `CAL_POINT` (0x23),
parametr `CAL_DATE` (0x0D), sekcja `calibration_channels`
([ADR 0010](docs/adr/0010-kalibracja-w-wezle.md)).
Rewizja 2.3: opisy pól bez nazw jednej platformy i skrót `base_hash` liczony
z treści, nie z bajtów plików ([ADR 0012](docs/adr/0012-standard-i-realizacje-platformowe.md),
[`CHANGELOG.md`](CHANGELOG.md)).

Hosty obsługują wszystkie trzy. `legacy_opcode_map` i `legacy_event_map`
w `common.yaml` mówią, co dany numer znaczył w starszym profilu — bez tego
`0x0E` z niezmigrowanego MPSWP zostałby pokazany jako komenda, której ten węzeł
w ogóle nie zna.

## Weryfikacja

Specyfikacja — czy opis jest spójny:

```bash
python tools/validate_ecosystem.py    # zgodność przestrzeni nazw i adresów
python tools/test_validator.py        # czy walidator faktycznie odrzuca błędy
python tools/test_host_codec.py       # kontrakt generator <-> kodek
python platforms/st/stm32l4/tools/test_firmware.py   # realizacja STM32L4: testy na PC + kompilacja krzyżowa
```

Węzeł — czy firmware faktycznie zachowuje się tak, jak opisuje standard:

```bash
cd tools/conformance
python -m canconf run --port <port> --node 0x01   # badanie węzła
python -m canconf gui                           # to samo w oknie
python -m canconf selftest                      # czy tester wykrywa niezgodność
```

Test negatywny walidatora istnieje, bo **narzędzie, którego nikt nie widział
odrzucającego błędne wejście, zawsze przepuszcza**. Walidator dostaje 39 naruszeń
i musi wykryć każde *z właściwego powodu* — wykrycie „przy okazji" innej reguły
jest raportowane osobno, bo oznacza potencjalnie martwą regułę. Tester zgodności
działa tak samo: `canconf selftest` wstrzykuje w węzeł wzorcowy 46 usterek
i sprawdza, że każdą wykryła **ta kontrola**, która za nią odpowiada.

## Zgłoszenia i zmiany

Błędy, problemy i propozycje rozwoju standardu: [`CONTRIBUTING.md`](CONTRIBUTING.md).

## Dokumentacja

Dokumentacja: **https://bartkepl.github.io/CanBusCommon/** — budowana
z katalogu `docs/` przez [Zensical](https://zensical.org) i publikowana
po każdej zmianie na `main`. Lokalnie:

```bash
pip install zensical
zensical serve -f mkdocs.yml     # podgląd lokalny
zensical build -f mkdocs.yml     # statyczna strona w site/
```

## Licencja

[MIT](LICENSE).
