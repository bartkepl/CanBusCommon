# 0012. Podział repozytorium: standard i realizacje platformowe (`platforms/<producent>/<rodzina>/`)

**Stan:** przyjęta i zrealizowana (serie 1 i 2, 2026-12-15) · **Data:** 2026-12-14
**Dotyczy:** CanBusCommon, CanGnssNode, CanGeigerProbe, MPCC, MPSWP
**Zmienia:** ADR 0011 (umiejscowienie `firmware/`), ADR 0002 (umiejscowienie
źródeł bootloadera). ADR 0011 ma stan „zastąpiona w części dotyczącej
umiejscowienia”.

## Kontekst

Zasada operatora z 2026-12-14: CanBusCommon opisuje to, co przesyłane jest po
magistrali (warstwy powyżej 2). Standard ma się dać zrealizować na dowolnej
platformie (STM32, NXP, MSP430 i innych). Repozytorium ma zostać upublicznione.

W repozytorium jest też realizacja dla STM32L4:

- bootloader (`bootloader/`), który wymaga `main.h` z CubeMX;
- baza aplikacji `wsc_*` (`firmware/`, ADR 0011);
- `tools/test_firmware.py` i `docs/firmware.md`;
- akapity w dokumentach normatywnych: BTR, NART, MSI/LSE, bxCAN, CubeMX.

Z tej realizacji budują się węzły, w tym publiczne CanGnssNode
i CanGeigerProbe. Kontrakt i przykład realizacji leżą obok siebie bez
oznaczenia, co jest normatywne.

Granica jest już dziś czysta po stronie kodu. Generowany kod C
(`protocol_gen.*`) to C99 bez HAL. Generator, walidator, `mpcan` i canconf nie
zależą od platformy. Wyjątkiem jest kontrola walidatora `bl.h` względem
`bootloader_opcodes`.

Węzły korzystają z podmodułu `common/` w takich ścieżkach:

| Ścieżka | Kto korzysta |
|---|---|
| `protocol/`, `protocol/generate.py` | wszystkie węzły |
| `host/python/mpcan` | MPSWP, MPCC, CanSensorLoggerPi |
| `bootloader` | `.project` CanGnssNode_BL, CanGeigerProbe_BL, MPCC_BL |
| `firmware/Inc`, `firmware/Src` | `.project` CanGnssNode, CanGeigerProbe |
| URL `bootloader/README.md` | dokumentacja CanSensorHub (bez podmodułu) |

## Decyzja

1. **Korzeń repozytorium jest standardem**, a jego ścieżki się nie zmieniają:
   - `protocol/`, `host/` i `tools/` (walidator, canconf, testy kodeka);
   - `docs/` normatywne, `PROTOCOL_CORE.md`, `CONFORMANCE.md`.
2. **Realizacje platformowe leżą w `platforms/<producent>/<rodzina>/`** i są
   nienormatywne. Pierwszy poziom to producent, drugi to pełna nazwa rodziny
   lub architektury. Pełna nazwa daje ścieżkę jednoznaczną także poza
   kontekstem: w `.project`, w logu kompilacji, przy wyszukiwaniu.

   ```
   platforms/
   ├─ README.md          reguły, struktura katalogu realizacji
   ├─ st/
   │  ├─ stm32l4/        bootloader/, firmware/ (wsc_*), tests/, docs/
   │  ├─ stm32g4/        (w przyszłości)
   │  └─ stm32h7/
   ├─ ti/
   │  ├─ msp430/
   │  └─ mspm0/
   └─ nxp/
      └─ lpc/
   ```

   Kod wspólny kilku rodzin jednego producenta może trafić do
   `platforms/<producent>/common/`, ale dopiero gdy faktycznie jest co dzielić.
   Przykład: L4 ma bxCAN, a G4 i H7 mają FDCAN, więc `wsc_can` i tak będzie
   osobny.
3. **Zależność biegnie wyłącznie od platformy do standardu.**
   - Realizacja korzysta z generatora i `protocol_gen.h`.
   - Standard nie odwołuje się do platform. Wyjątki to odnośniki „przykłady
     realizacji” w dokumentacji i kontrola walidatora, czy każda realizacja
     w `platforms/*/*/` jest zgodna ze standardem (dziś `bl.h` względem
     `bootloader_opcodes`).
4. **Dokumentacja ma dwie sekcje nawigacji:** „Standard” i „Realizacje
   (nienormatywne)” z podsekcjami producentów i rodzin. Dokumenty platformowe
   (`firmware.md`, `UPDATE_SEALED.md`) przechodzą do
   `platforms/st/stm32l4/docs/`.
5. **Przeniesienie przez `git mv`**, z zachowaniem historii plików:
   - w starych katalogach `bootloader/` i `firmware/` zostaje tylko
     `README.md` z informacją o nowej lokalizacji;
   - bez kopii przejściowych, bo wróciłby rozjazd kopii (powód ADR 0011);
   - bez dowiązań symbolicznych, bo Windows i STM32CubeIDE nie obsługują ich
     pewnie.
6. **Nowa platforma** zaczyna jako `platforms/<producent>/<rodzina>/`.
   Wydzielenie do osobnego repozytorium (np. `CanBusStm32`) jest dopuszczalne,
   gdy różni się opiekun, licencja albo rytm wydań; reguła z pkt 3 obowiązuje
   wtedy dalej. Czysta granica katalogu pozwala na wydzielenie z historią
   (`git filter-repo --subdirectory-filter platforms/st`).
7. **Kolejność realizacji w dwóch seriach:**
   - **Seria 1 (kod):** przeniesienie, stuby, `platforms/README.md`,
     nawigacja, ścieżki w `test_firmware.py` i walidatorze, `CHANGELOG.md`
     z tabelą „stara ścieżka → nowa”, wpis w STATUS „Węzły — co dalej”.
   - **Seria 2 (treść):** akapity STM32 z `integracja.md`, `czas.md`,
     `telemetria.md` oraz ADR 0008 i 0009 przechodzą do dokumentacji
     platformy. W standardzie zostaje wymaganie ogólne, np. tolerancja
     zegara ≥ 0,9 % wg ISO 11898-1, z odnośnikiem do przykładu.

## Konsekwencje

- **Bez zmian:** ramki, `base_hash`, kod generowany, `generate --check` węzłów
  oraz ścieżki `protocol/` i `host/python/mpcan`. Aplikacje Pythonowe (MPSWP,
  MPCC, CanSensorLoggerPi) niczego nie zmieniają.
- **Zmieniają się ścieżki** `common/bootloader` →
  `common/platforms/st/stm32l4/bootloader` i `common/firmware/{Inc,Src}` →
  `common/platforms/st/stm32l4/firmware/{Inc,Src}`.
  - Węzły przypięte do starszych commitów (MPSWP i MPCC `327196a`,
    CanSensorLoggerPi `2235910`, CanGnssNode i CanGeigerProbe `5bae98f`)
    budują się bez zmian.
  - Przy najbliższym podbiciu podmodułu węzeł poprawia 1–3 ścieżki
    w `.project`.
  - Węzeł, który podbije podmoduł bez poprawki, dostaje **głośny** błąd
    kompilacji albo linkera, a nie cichą zmianę zachowania.
- **Weryfikacja:**
  - w CanBusCommon: kompilacja krzyżowa bootloadera i `wsc_*` z nowych
    ścieżek daje identyczne pliki `.o`;
  - w węzłach: `app_len` i CRC obrazu przed i po zmianie ścieżek są
    identyczne.
- **Odnośniki URL** do `bootloader/README.md` (CanSensorHub) dalej działają
  dzięki stubowi.
- **Publikacja:**
  - Publiczne węzły budują się z jednego publicznego repozytorium.
  - Odbiorca widzi, co jest kontraktem, a co przykładem.
  - Kod ST nie jest dystrybuowany: `bl_*` i `wsc_*` tylko wołają HAL.
  - Kompilacja krzyżowa w testach może wskazywać publiczne STM32CubeL4
    (`WSC_HAL_PROJECT`) zamiast prywatnego MPCC.
- **Rewizja 2.3:** opisy w rejestrach z nazwami STM32 (`RCC_CSR`, `LSE`,
  `UID`, `mcu:`) poprawia osobno, bo ruszają `base_hash`.

## Rozważone i odrzucone

- **Osobne repozytorium `CanBusStm32` od razu.** Węzeł miałby dwa podmoduły do
  przypinania razem, a przy zagnieżdżeniu podwójne przypięcie standardu. Każda
  zmiana standardu wymagałaby wielu podbić. Wydzielenie zostaje możliwe
  później (pkt 6).
- **Osobne repozytorium tylko dla `wsc_*`** (wariant 1 ze STATUS z 2026-12-14).
  Dzieli realizację STM32 na dwa miejsca: bootloader tu, baza aplikacji tam.
  Ta decyzja go zastępuje.
- **Płaskie `platforms/stm32/`.** Nie mieści kolejnych rodzin (G4, H7) ani
  producentów, u których nazwa rodziny nie jest nazwą grupy (TI: MSP430,
  MSPM0).
- **Kopie przejściowe w starych ścieżkach.** Rozjazd kopii.
- **Dowiązania symboliczne.** Windows i STM32CubeIDE.
- **Stan bez zmian.** Przy publikacji miesza kontrakt z realizacją
  i utrwala kod platformy w standardzie.

## Realizacja

**Seria 1 (2026-12-15).**

- `bootloader/`, `firmware/` i `tools/test_firmware.py` przeniesione przez
  `git mv` do `platforms/st/stm32l4/`.
- W starych katalogach zostały stuby `README.md`.
- Nowe pliki: `platforms/README.md`, `platforms/st/stm32l4/README.md`,
  `CHANGELOG.md` (tabela ścieżek).
- Walidator sprawdza `platforms/*/*/bootloader/bl.h`.
- Ścieżki w README, w odnośnikach dokumentacji i w nagłówkach źródeł
  poprawione mechanicznie.
- Weryfikacja: 15 obiektów (12 `wsc_*`, 3 bootloadera) skompilowanych
  z nowych ścieżek jest bajtowo identycznych z poprzednimi.
- Wyjątek: komentarze w `protocol/common.yaml` dalej wspominają
  `bootloader/bl.h`. Ich edycja zmieniłaby `base_hash`, więc poprawka idzie
  do rewizji 2.3.

**Seria 2 (2026-12-15).**

- **Odstępstwo od pkt 4.** Dokumentacja platformy jest w
  `docs/platforms/st/stm32l4/`, a nie w `platforms/st/stm32l4/docs/`.
  MkDocs buduje tylko strony z `docs_dir`, a ścieżka odwzorowuje ten sam
  podział `<producent>/<rodzina>`.
- **Nowe strony:**
  - `index.md`: przegląd i tabela „wymaganie standardu → realizacja STM32L4”
    (retransmisja, kolejność FIFO, układ bitu, znacznik SOF, tryb „sam”,
    przyczyna resetu, flaga wzorca zegara, UID, wejście w bootloader,
    jednostka zapisu), wskazówki wzorca czasu, `archive_release.py`;
  - `integracja.md`: CubeMX, `bl_board.h`, ścieżki;
  - `bootloader.md`: pliki, mapa pamięci, znacznik SRAM2, wywołanie,
    konfiguracja CAN.
- **Przeniesione przez `git mv`:** `firmware.md` i `UPDATE_SEALED.md`.
  Stare adresy zostały jako strony-odsyłacze (`not_in_nav`), bo linkują do
  nich inne repozytoria.
- **Dokumenty normatywne przeredagowane:**
  - wymagania opisane przez zachowanie na linii, a szczegóły STM32 jako
    przykład z odnośnikiem;
  - zmienione dokumenty: `index.md`, `integracja.md` §5–6 (dopisane też
    wymaganie ADR 0013), `bootloader.md` (sam kontrakt), `czas.md`,
    `telemetria.md` (znaczenie bitów przyczyny resetu i flagi `LSE`),
    `profile.md` (`UID`), `status.md` (`LSE_ACTIVE`), `walidacja.md`,
    `CONFORMANCE.md`, teksty katalogu canconf.
- **Nawigacja:** dwie sekcje: „Standard” i „Realizacje (nienormatywne) →
  STM32L4”.
- **Bez zmian:**
  - ADR 0001–0011 i 0013 jako zapis historyczny decyzji; szczegóły STM32
    w ich uzasadnieniach zostają;
  - `tools/archive_release.py` zostaje w `tools/`, bo wołają go procedury
    wydań węzłów (`common/tools/archive_release.py`); krok `objcopy` jest
    opisany jako zależny od toolchainu;
  - nazwy pól na linii (`LSE`, `LSE_ACTIVE`, bity `BOOT`) i opisy
    w `protocol/` zmieni dopiero rewizja 2.3, bo ruszają `base_hash`.
