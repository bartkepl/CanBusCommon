# Zmiany

Dziennik zmian, które dotykają węzłów i hostów. Szczegóły i uzasadnienia
są w rejestrze decyzji (`docs/adr/`).

## 2026-12-16 — dokumentacja: wyłącznie opis techniczny

Bez zmian w standardzie, `base_hash` i kodzie.

- Przebieg aktualizacji aplikacji przez bootloader (kroki 1–7, obsługa
  odpowiedzi `BL_OP_PROG_END`, adresowanie przy wielu węzłach) jest teraz
  częścią [kontraktu bootloadera](docs/bootloader.md#przebieg-aktualizacji-aplikacji).
  Numeracja kroków się nie zmieniła. Odwołania „krok 5” w narzędziach hostów
  pozostają ważne.
- Usunięte strony o charakterze roboczym: procedura dla jednego egzemplarza
  (`docs/platforms/st/stm32l4/UPDATE_SEALED.md`, pod starymi adresami
  zostały odsyłacze do sekcji wyżej) i zapis zgłoszeń z badań zgodności
  (`docs/zgloszenia-zgodnosci.md`). Rozstrzygnięcia tych zgłoszeń opisuje
  [ADR 0003](docs/adr/0003-uklady-ladunkow.md).
- Strona dokumentacji budowana przez [Zensical](https://zensical.org)
  (zamiast MkDocs, z tym samym `mkdocs.yml`) i publikowana na
  [GitHub Pages](https://bartkepl.github.io/CanBusCommon/) po każdej zmianie
  na `main` (`.github/workflows/docs.yml`). Adresy stron i kotwic bez zmian.

## 2026-12-15 — rewizja 2.3: standard niezależny od platformy, skrót z treści

**Na magistrali nic się nie zmienia**: numery, układy ładunków, wartości bitów
i identyfikatory pól są te same. Węzeł z kodem rewizji 2.0–2.2 pracuje dalej
bez zmian. Zmienia się `base_hash`: `3a7233327025a3c7` → `bcdd836c933aa769`.

Zmiany:

- `base_hash` jest liczony z **treści** plików (kanoniczny JSON danych po
  wczytaniu YAML), a nie z ich bajtów. Komentarze, wcięcia i końce linii
  przestają go zmieniać. Zmiana danych, także pola `desc`, nadal go zmienia,
  bo `desc` trafia do komentarzy kodu generowanego. Opis:
  [`docs/generator.md`](docs/generator.md).
- Opisy pól bez nazw jednej platformy: `ENTER_BOOTLOADER`, zdarzenie
  `TIME_SYNC`, `BOOT.RESET_CAUSE` (opis każdego bitu), `HEARTBEAT.I2C_ERR`,
  flaga `LSE`, `LSE_ACTIVE`, `WDT_RESET`, `UID`. Nazwy STM32 zostały jako
  przykład realizacji. Identyfikatory (`LSE`, `I2C_ERR`, `IWDG` …) bez
  zmian, bo używa ich kod generowany węzłów.
- Rejestry: czujnik `MCU` ma `part: "MCU (wewnetrzny)"` zamiast
  `STM32L432KCU6`; `repo: null` dla MPSWP i MPCC (repozytoria prywatne);
  poprawiona ścieżka `docs/bootloader.md` w opisie MPSWP.
- `meta.revision` = `"2.3"`.

Geometria pamięci bootloadera (strona 2 KB, adres aplikacji) **nie** trafiła
do rejestru typów urządzeń: normatywna jest ramka `PROG_DATA` (8 B danych)
i wynikająca z niej długość obrazu będąca wielokrotnością 8 B; strona
i adresy należą do realizacji
([`docs/platforms/st/stm32l4/bootloader.md`](docs/platforms/st/stm32l4/bootloader.md)).

Narzędzia (bez wpływu na węzły):

- `examples/CanGeigerProbe/protocol/device.yaml` — kopia publicznej
  specyfikacji sondy. Jest domyślnym wejściem `tools/test_validator.py`
  i `tools/test_host_codec.py`. Walidator sprawdza ją, gdy obok nie ma
  repozytoriów węzłów. Repozytorium wystarcza samo, także w CI
  (`.github/workflows/check.yml`).
- Test kodeka bierze wartość `NODE_ID` z zakresu węzła zamiast stałej MPCC.

Co zrobić w węźle przy podbiciu podmodułu `common/` (MPSWP, MPCC,
CanGnssNode, CanGeigerProbe):

1. `python common/protocol/generate.py protocol/device.yaml` — zmieniają się
   tylko komentarze i stała `*_COMMON_BASE_HASH`;
2. `python common/protocol/generate.py --check protocol/device.yaml`
   i `python common/tools/validate_ecosystem.py protocol/device.yaml`;
3. przebudowa obrazu z nowym `build_revision`. Wgranie jest potrzebne
   tylko wtedy, gdy obraz ma raportować nowy skrót. Zachowanie się nie
   zmienia, więc MPSWP może zostać przy obecnym obrazie.

Hosty: CanSensorLoggerPi (podmoduł `common/`, `mpcan`) — podbić podmoduł.
CanSensorHub — bez zmian w kodzie: kopia C# zawiera zdolności, a nie skrót.
Kontrola walidatora „Kopie w hoście C#” przechodzi.

## 2026-12-15 — dokumentacja: standard i realizacje (ADR 0012, seria 2)

Strony realizacji STM32L4 są w `docs/platforms/st/stm32l4/`. Stare adresy
zostały jako odsyłacze.

| Stara strona | Nowa strona |
|---|---|
| `docs/firmware.md` | `docs/platforms/st/stm32l4/firmware.md` |
| `docs/UPDATE_SEALED.md` | `docs/platforms/st/stm32l4/UPDATE_SEALED.md` |
| — | `docs/platforms/st/stm32l4/index.md` (mapowanie wymagań), `integracja.md`, `bootloader.md` |

Dokumenty normatywne opisują wymagania przez zachowanie na magistrali,
a szczegóły STM32 (rejestry, CubeMX, mapa pamięci) podają jako przykład.
Treść wymagań się nie zmieniła. Doszło tylko wymaganie ADR 0013
w `integracja.md` §6. Węzły nie muszą nic robić.

## 2026-12-15 — podział na standard i realizacje platformowe (ADR 0012, seria 1)

Realizacja STM32L4 przeniesiona do `platforms/st/stm32l4/`. Standard
(ramki, `base_hash`, kod generowany) **bez zmian**. Obiekty skompilowane
z nowych ścieżek są bajtowo identyczne z poprzednimi.

| Stara ścieżka | Nowa ścieżka |
|---|---|
| `bootloader/` | `platforms/st/stm32l4/bootloader/` |
| `firmware/` (`Inc/`, `Src/`, `tests/`, `wsc_port.h.template`) | `platforms/st/stm32l4/firmware/` |
| `tools/test_firmware.py` | `platforms/st/stm32l4/tools/test_firmware.py` |

Bez zmian: `protocol/`, `host/python/mpcan`, `tools/` (walidator, canconf,
testy kodeka i walidatora).

Co zrobić w węźle przy podbiciu podmodułu `common/`:

- **CanGnssNode, CanGeigerProbe:** w `.project` aplikacji folder połączony
  `common/firmware/Src` → `common/platforms/st/stm32l4/firmware/Src`
  i ścieżka nagłówków `common/firmware/Inc` →
  `common/platforms/st/stm32l4/firmware/Inc`. W `.project` bootloadera
  `common/bootloader` → `common/platforms/st/stm32l4/bootloader`.
- **MPCC:** `.project` bootloadera jak wyżej.
- **MPSWP, CanSensorLoggerPi, aplikacje w Pythonie:** nic.
- **Kontrola:** `app_len` i CRC obrazu przed zmianą ścieżek i po niej są
  identyczne.

W starych `bootloader/` i `firmware/` zostały tylko pliki `README.md`
z informacją o przeniesieniu. Węzeł, który podbije podmoduł bez poprawki
ścieżek, dostanie błąd kompilacji, a nie cichą zmianę zachowania.

## Wcześniej — rewizje profilu 2

Szczegóły i uzasadnienia: rejestr decyzji (`docs/adr/`).

| Rewizja | Data | Zakres | `base_hash` przy wydaniu |
|---|---|---|---|
| 2.2 | 2026-12-14 | granice parametrów u32 w polu int32; taktowanie bitu CAN z tolerancją zegara ≥ 0,9 % ([ADR 0009](docs/adr/0009-taktowanie-bitu-can.md)); `CAL_POINT` (0x23), zdolność `CAL_POINT`, `CAL_DATE` (0x0D), `calibration_channels` ([ADR 0010](docs/adr/0010-kalibracja-w-wezle.md)); wspólna baza firmware ([ADR 0011](docs/adr/0011-wspolna-baza-firmware.md)). Uzupełnienie bez zmiany skrótu: węzeł bez potwierdzeń ([ADR 0013](docs/adr/0013-wezel-bez-potwierdzen.md)) | `3a7233327025a3c7` |
| 2.1 | 2026-11-15 | bootloader wyłącznie CAN, 0x78 wycofany ([ADR 0006](docs/adr/0006-bootloader-wylacznie-can.md)); wspólna oś czasu i węzeł wzorcowy czasu ([ADR 0007](docs/adr/0007-wspolna-os-czasu.md)); retransmisja CAN obowiązkowa ([ADR 0008](docs/adr/0008-retransmisja-can.md)) | `79a78ff44adb3130` |
| 2.0 | 2026-09 | profil 2: `GET_INFO` 28 B, model warstwowy, rejestry, `CAPABILITIES` ([ADR 0001](docs/adr/0001-capabilities-odpowiada-implementacji.md)–[0005](docs/adr/0005-ladunki-po-stronie-urzadzenia.md)) | — |

Do rewizji 2.2 `base_hash` liczono z surowych bajtów plików, więc wartość
zależała też od końców linii w kopii roboczej.
