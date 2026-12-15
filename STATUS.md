# Stan prac

Dokument roboczy: bieżący etap, przyjęte ustalenia, następne kroki.
Aktualizowany na koniec każdej sesji roboczej.

**Ostatnia aktualizacja: 2026-12-15**

## Etapy

Kolejność zmieniona 2026-09-19: etap 4 wstrzymany, etap 5 pominięty na razie
(brak sprzętu), etap 6 wysunięty na bieżący. Etap 4 wznowiony i domknięty
2026-09-22 — przerwa okazała się krótsza, niż zakładano, ponieważ specyfikacja
`MPCC/protocol/device.yaml` była gotowa od etapu 1 i wznowienie nie wymagało
ponownej analizy. Uzasadnienie przy każdym etapie niżej.

| Etap | Zakres | Stan |
|---|---|---|
| 0 | Domknięcie stanu wyjściowego, tagi `pre-profile2`, archiwum obrazów firmware | gotowe |
| 1 | Wspólna baza: rejestry, generator, walidator, bootloader, biblioteka hosta | gotowe (część dokumentacji do uzupełnienia) |
| 2 | Migracja pierwszego węzła na profil 2 (MPSWP) | gotowe, zweryfikowane na sprzęcie (fw 3.4 build 13, badanie zgodności: 99 PASS, 0 FAIL, 1 WARN); grupa H (stabilność 24 h) wykonana 2026-10-03/04 na 3.4 build 15 |
| 3 | Hosty: CanSensorHub, CanSensorLoggerPi | gotowe |
| 4 | Migracja MPCC na profil 2 (symbole/rejestry, handlery profilu 2, warstwa CAN, bootloader przez SWD) | gotowe, zweryfikowane na sprzęcie (fw 0.2 build 4, badanie zgodności: 99 PASS, 0 FAIL, 1 WARN) — bez zaległości; dalsze prace w warstwie specyficznej: [Prace po etapie 4](#prace-po-etapie-4) |
| 5 | CanGnssNode, CanGeigerProbe (nowe węzły, od zera na wspólnej bazie) | **pominięte na razie** — projekty PCB gotowe do zamówienia (2026-09-26), węzły czekają na płytki |
| 6 | Przegląd dokumentacji i spójności całej rodziny projektów, upublicznienie | **bieżący etap** — zakres wg `TODO.md` (katalog nadrzędny rodziny, poza repozytorium) (audyt spójności dokumentacji, osobna sesja robocza, 2026-09-18); realizacja per repozytorium na sygnał |
| R2.1 | Rewizja 2.1 standardu: bootloader wyłącznie CAN, wspólna oś czasu i węzeł wzorcowy czasu | **warstwa wspólna gotowa** (2026-11-15) — węzły według [Rewizja 2.1](#rewizja-21-standardu-2026-11-15) |
| R2.2 | Rewizja 2.2: granice u32, taktowanie bitu CAN, `CAL_POINT`/`CAL_DATE` wspólne, wspólna baza firmware `firmware/` | **warstwa wspólna gotowa** (2026-12-14) — węzły według [Rewizja 2.2](#rewizja-22-standardu-2026-12-14) |
| R2.3 | Rewizja 2.3: opisy pól bez nazw jednej platformy, `base_hash` z treści | **warstwa wspólna gotowa** (2026-12-15) — węzły według [Rewizja 2.3](#rewizja-23-i-gotowość-do-publikacji-2026-12-15) |
| P | Standard niezależny od platformy, podział na standard i `platforms/<producent>/<rodzina>/`, publikacja repozytorium | **gotowe do publikacji** (2026-12-15): [ADR 0012](docs/adr/0012-standard-i-realizacje-platformowe.md) zrealizowana, rewizja 2.3, testy samodzielne, CI; **repozytorium publiczne od 2026-12-15**, pierwszy przebieg CI zielony |

## Odłożone: standard niezależny od platformy i publikacja repozytorium (2026-12-14)

Analiza z 2026-12-14, **odłożona decyzją operatora**. Nic nie zostało
zmienione. Zasada operatora: CanBusCommon opisuje to, co przesyłane jest po
magistrali (warstwy powyżej 2), tak żeby standard dał się zrealizować na
dowolnej platformie (STM32, NXP, MSP430). Narzędzia (generator, walidator,
`mpcan`, canconf) należą do repozytorium. Bootloader STM32L4 zostaje jako
**przykład realizacji (nienormatywny)**. Normatywny jest protokół bootloadera
na linii. Warunek: zmiany nie mogą zepsuć istniejącego ekosystemu.

### Stan wyjściowy, który ogranicza zmiany

- CanGnssNode i CanGeigerProbe (publiczne) budują się z `common/firmware`
  (podmoduł na `5bae98f`):
  - foldery połączone `Core/WscInc` i `Core/WscSrc` oraz własny `wsc_port.h`;
  - wydania `app-v0.2-build4` (CanGnssNode) i `app-v0.0-build7`
    (CanGeigerProbe);
  - CanGnssNode (commit `7f2267f`, ADR 0007 węzła) uznał tę zależność za
    tymczasową, ograniczoną do tych trzech miejsc.
- MPSWP, MPCC i CanSensorLoggerPi wskazują starsze commity (`327196a`,
  `2235910`) i nie dotyczą ich zmiany z tej sekcji.
- CanBusCommon jest **prywatny**, a publiczne CanGnssNode, CanGeigerProbe
  i CanSensorHub mają go jako podmoduł. Z zewnątrz tych węzłów nie da się
  zbudować, więc publikacja jest pilna niezależnie od reszty.
- (do rewizji 2.2) `base_hash` liczy się z **surowych bajtów** `common.yaml` i wszystkich
  plików `registry/`, także z komentarzy i `desc`. Każda edycja tych plików
  daje nieaktualne `generate --check` w węzłach po podbiciu (kod bez zmian,
  wystarcza regeneracja).

### ADR 0012: serie 1 i 2 zrealizowane (2026-12-15)

**Seria 2 (dokumentacja).**

- Strony realizacji są w `docs/platforms/st/stm32l4/`: przegląd z tabelą
  mapowania wymagań, integracja, bootloader, baza firmware, aktualizacja
  modułu zalanego.
- Dokumenty normatywne są przeredagowane: wymagania opisane przez
  zachowanie na linii, STM32 jako przykład.
- Nawigacja ma dwie sekcje: „Standard” i „Realizacje”.
- Z listy „Niezależność od platformy w treści standardu” niżej zostały
  tylko zmiany ruszające `base_hash` (rewizja 2.3).

**Seria 1 (kod).**

- Realizacja STM32L4 jest w `platforms/st/stm32l4/` (bootloader, `wsc_*`,
  `test_firmware.py`), a w starych `bootloader/` i `firmware/` zostały
  stuby README.
- Obiekty są bajtowo identyczne.
- Ścieżki opisuje [`CHANGELOG.md`](CHANGELOG.md).
- Węzły przy podbiciu `common/` poprawiają ścieżki w `.project`:
  CanGnssNode, CanGeigerProbe (aplikacja i BL), MPCC (BL).
- Czeka publikacja repozytorium.

### Wybrany kierunek: ADR 0012 (2026-12-14, przyjęta 2026-12-15)

Operator wybrał kierunek, ale **nie przyjął go jeszcze do realizacji**.
Szczegóły są w
[ADR 0012](docs/adr/0012-standard-i-realizacje-platformowe.md).

- Jedno repozytorium. Standard zostaje w korzeniu: `protocol/`, `host/`,
  `tools/`, `docs/` normatywne; ścieżki bez zmian.
- Realizacje nienormatywne leżą w `platforms/<producent>/<rodzina>/`,
  np. `platforms/st/stm32l4/` (bootloader, `wsc_*`, testy, dokumentacja),
  później `st/stm32g4`, `ti/msp430`, `ti/mspm0`, `nxp/lpc`.
- Zależność biegnie tylko od platformy do standardu.
- Przeniesienie przez `git mv` ze stubami README w starych katalogach, bez
  kopii i dowiązań. Węzły przypięte do starych commitów działają, a przy
  podbiciu poprawiają 1–3 ścieżki w `.project`.
- `base_hash` i ramki bez zmian.
- Dwie serie: najpierw kod, potem treść dokumentów normatywnych.

Ten kierunek **zastępuje wariant 1 z tabeli niżej** (osobne repozytorium
tylko dla `wsc_*`). Tabela zostaje jako zapis rozważanych możliwości.
Pozostałe punkty sekcji (treść standardu, rewizja 2.3, publikacja) są nadal
aktualne.

### Wspólna baza firmware `wsc_*` (ADR 0011) poza standard — możliwości rozważane wcześniej

Z rewizji 2.2 poza zakres wychodzi tylko część D:

- `firmware/`, `tools/test_firmware.py`, `docs/firmware.md`, ADR 0011;
- odnośnik w `docs/integracja.md` §6, wpisy w README i `mkdocs.yml`.

Pozostaje, bo jest platformowo neutralne:

- A: granice u32 i WR-010;
- B: wymaganie tolerancji zegara z ADR 0009;
- C: ADR 0010 i tablica `mpc_cal_channels[]` z polem `scale`.

Możliwości:

| Wariant | Opis | Uwagi |
|---|---|---|
| **1 (zalecany)** | Osobne publiczne repozytorium (roboczo `CanNodeBase-STM32L4`) z historią plików (`git filter-repo --path firmware/ …`). CanBusCommon w nim jako podmoduł, tylko dla generatora w testach | zależność baza → standard, nigdy odwrotnie |
| 2 | Katalog przykładu realizacji w CanBusCommon, obok bootloadera | najtańsze, ale baza aplikacji to nie kontrakt na linii, więc zasada operatora jest naruszona |
| 3 | Kopie w węzłach (stan sprzed ADR 0011) | wraca rozjazd kopii, który był powodem zgłoszenia |

Kolejność bez psucia ekosystemu (wariant 1):

1. Nowe repozytorium, w którym testy przechodzą na miejscu.
2. W CanBusCommon:
   - ADR 0012 (szkic niżej), a ADR 0011 dostaje stan „zastąpiona”;
   - `firmware/` **zamrożony**, z banerem;
   - w `integracja.md` odnośnik do nowego repozytorium;
   - w `bootloader/README.md` dopisek „przykład realizacji”;
   - dopisek do zamkniętego zgłoszenia CanGnssNode.

   `base_hash` się nie zmienia.
3. CanGnssNode i CanGeigerProbe przełączają trzy miejsca (robią to sesje
   węzłów). Kontrola: `app_len` i CRC obrazu przed i po są identyczne.
4. Usunięcie `firmware/`, `test_firmware.py` i `docs/firmware.md`
   z CanBusCommon, dopiero gdy podmoduły obu węzłów wskazują nowe
   repozytorium. Węzły przypięte do starszych commitów działają zawsze.

Szkic **ADR 0012 „Wspólna baza firmware poza standardem”** (proponowana):

- moduły `wsc_*` przechodzą do osobnego repozytorium;
- ADR 0011 zostaje zastąpiona;
- okres przejściowy z zamrożonym `firmware/`;
- bootloader pozostaje nienormatywnym przykładem realizacji;
- ramki, `base_hash` i kod generowany bez zmian.

### Niezależność od platformy w treści standardu

**Wykonane**: część dokumentacyjna w serii 2 ADR 0012, część ruszająca
`base_hash` w rewizji 2.3 (2026-12-15). Geometria Flash bootloadera została
przy realizacji (uzasadnienie w sekcji rewizji 2.3).

Tylko dokumentacja, bez wpływu na `base_hash`:

- `docs/index.md`: wstęp „węzły STM32L432KCU6” zastąpić opisem rodziny
  jako przykładu realizacji;
- `CONFORMANCE.md`, `docs/integracja.md` §5/§6, ADR 0008/0009: wymagania
  sformułować ogólnie (retransmisja, tolerancja zegara wg ISO 11898-1,
  punkt próbkowania), a `NART`, BTR, MSI/LSE, CubeMX i `.ioc` podać jako
  przykład STM32;
- `docs/czas.md` (bxCAN TTCM, „Dla STM32L432”), `docs/telemetria.md`
  (bxCAN, `TransmitFifoPriority`), `docs/walidacja.md` i
  `tools/archive_release.py` (`arm-none-eabi-objcopy`): oznaczyć jako
  przykład realizacji.

Zmiany ruszające `base_hash` warto zrobić razem, w najbliższej rewizji
protokołu (2.3). Wartości bitów i identyfikatory zostają, bo działa na nich
zalany MPSWP.

- Opisy pól na linii z nazwami STM32 zastąpić semantyką ogólną:
  - `BOOT.RESET_CAUSE` „Bitmapa RCC_CSR” (`LPWR`, `WWDG`, `IWDG`, `OBL`);
  - flaga HEARTBEAT `LSE` i `LSE_ACTIVE` w STATUS („zewnętrzny wzorzec
    zegara”);
  - `I2C_ERR` („błędy lokalnej magistrali czujników”);
  - `UID` „96-bit UID STM32” („unikalny identyfikator układu, do 12 B,
    dopełniany zerami”);
  - `ENTER_BOOTLOADER` („magic w SRAM2”);
  - `mcu:` w `device_types.yaml` i czujnik `MCU` w `sensor_types.yaml`.

  Odwzorowanie na rejestry MCU przechodzi do przykładu realizacji.
  Ewentualne aliasy identyfikatorów tylko dodatkowo, bez usuwania starych
  nazw.
- Geometria Flash bootloadera (wyrównanie 8 B, strona 2 KB, adres
  aplikacji) to cechy STM32L4. Jednostka zapisu i wyrównanie mają być
  parametrem typu urządzenia w rejestrze; MPSWP BL v1.0 = 8 B, więc pozostaje
  zgodny. Normatywna jest ramka: 8 B danych, CRC32, kolejność kroków.
- Do rozważenia: `base_hash` liczony z treści semantycznej, bez
  komentarzy i `desc`. Zmienia skrót jeden raz, a potem poprawki opisów nie
  ruszają `--check` w węzłach.

### Publikacja repozytorium

**Wykonane 2026-12-15** — [Rewizja 2.3 i gotowość do publikacji](#rewizja-23-i-gotowość-do-publikacji-2026-12-15).
Lista poniżej zostaje jako zapis ustaleń.

Ustalenia operatora:

- e-mail autora w historii jest publiczny, więc historia zostaje bez
  przepisywania;
- język dokumentacji zostaje (głównie polski), przepisanie później;
- część węzłów jest już publiczna.

Skan drzewa i historii (klucze, hasła, tokeny, ścieżki lokalne, IP) nic
nie znalazł.

Do zrobienia przed albo zaraz po zmianie widoczności:

1. **Testy samodzielne.** `tools/test_validator.py` i
   `tools/test_host_codec.py` czytają `../MPCC/protocol/device.yaml`
   (prywatne):
   - dodać `examples/devices/` z 1–2 przykładowymi `device.yaml` jako
     domyślne wejście, z MPCC jako opcją;
   - `firmware/tests/protocol/device.yaml` odejdzie z bazą `wsc_*`;
   - `validate_ecosystem.py` bez repozytoriów obok pomija te części
     z komunikatem.
2. **Martwe odnośniki publicznie:**
   - `repo:` MPSWP i CanSensorLoggerPi (prywatne) w `device_types.yaml`
     (rusza `base_hash`, do rewizji 2.3);
   - `../TODO.md` w tabeli etapów;
   - `MPSWP/releases/...` w `docs/zgloszenia-zgodnosci.md`.
3. **Obieg wewnętrzny.** Wzmianki o `.local/zgloszenia` są w README
   (sekcja zgłoszeń), w ADR 0011 i w `docs/firmware.md`. Obieg zostaje,
   ale opis z publicznego README trafia do `CONTRIBUTING.md` (issues
   i skrzynka sesji).
4. **Porządek dokumentów:**
   - `CHANGELOG.md` rewizji 2.0 / 2.1 / 2.2 jako punkt wejścia;
   - `STATUS.md` zostaje jako dziennik;
   - `docs/zgloszenia-zgodnosci.md` i `docs/UPDATE_SEALED.md` (procedura
     dla egzemplarza MPSWP #1 z UID) do sekcji „Historia/egzemplarze” albo
     do MPSWP;
   - ewidencja egzemplarzy (`assignments` z UID w `node_addresses.yaml`)
     może zostać, bo UID nie jest tajny.
5. **Drobne:** `COM5` w przykładach canconf zastąpić `<port>`.
6. **CI (GitHub Actions), opcjonalnie:**
   - walidator na `examples/`;
   - test negatywny walidatora;
   - kontrakt kodeka;
   - `canconf selftest`;
   - `mkdocs build --strict`.
7. **Kolejność:** zmiana widoczności CanBusCommon jest pilna, bo publiczne
   węzły go potrzebują. Można ją zrobić po kroku 2 wydzielenia `wsc_*`,
   a porządki dokumentów dokończyć później.

### Otwarte pytania do operatora

- ~~Kiedy rewizja 2.3~~ — rozstrzygnięte 2026-12-15: rewizja 2.3 wykonana,
  [sekcja niżej](#rewizja-23-i-gotowość-do-publikacji-2026-12-15).

## Rewizja 2.3 i gotowość do publikacji (2026-12-15)

Polecenie operatora 2026-12-15: dokończyć migrację do gotowości do
upublicznienia, z podbiciem wersji i zmianą `base_hash`. Węzły i hosty
zostaną zaktualizowane.

**Rewizja 2.3** (szczegóły i instrukcja dla węzłów:
[`CHANGELOG.md`](CHANGELOG.md)):

- na magistrali bez zmian;
- `base_hash` `3a7233327025a3c7` → `bcdd836c933aa769`, od teraz liczony
  z treści (kanoniczny JSON), więc komentarze go nie ruszają (sprawdzone);
- opisy pól z nazwami STM32 przeredagowane ogólnie, STM32 jako przykład;
  identyfikatory bez zmian;
- czujnik `MCU` bez numeru części, `repo: null` dla MPSWP i MPCC;
- geometria pamięci bootloadera pozostaje cechą realizacji, nie parametrem
  rejestru: normatywna jest ramka 8 B i długość obrazu wielokrotnością 8 B.
  Nikt nie zużywa takiego parametru, a MPSWP BL v1.0 i tak go nie zmieni.

**Publikacja — lista z 2026-12-14 wykonana:**

| Punkt | Wykonanie |
|---|---|
| Testy samodzielne | `examples/CanGeigerProbe/protocol/device.yaml`; 29 mutacji walidatora przepisanych na tę specyfikację; test kodeka domyślnie na niej, MPCC jako argument; walidator bez węzłów obok sprawdza `examples/` |
| Martwe odnośniki | `repo:` prywatnych węzłów = `null`; `../TODO.md` jako tekst; odnośniki do prywatnych MPCC/MPSWP w `CONFORMANCE.md` i tym dokumencie jako tekst z dopiskiem |
| Obieg wewnętrzny | [`CONTRIBUTING.md`](CONTRIBUTING.md): issues + skrzynka `.local/zgloszenia/`; README odsyła do niego |
| Porządek dokumentów | `CHANGELOG.md` z historią rewizji 2.0–2.3; liczby w README i `docs/index.md` zaktualizowane; README bez „opartych na STM32L432KCU6” |
| `COM5` | `<port>` w dokumentach (w kodzie zostaje jako przykład w pomocy) |
| CI | `.github/workflows/check.yml`: walidator, test negatywny, kodek, testy PC realizacji STM32L4, `canconf selftest` + katalog, `mkdocs --strict` |

Weryfikacja (2026-12-15): walidator 215/215 (cztery węzły i kopia C#),
na samodzielnym klonie 91/91 na przykładzie; test negatywny 39/39;
kodek 62/62 (przykład i MPCC); `test_firmware` wszystko przeszło
(kompilacja krzyżowa pominięta bez HAL na samodzielnym klonie);
`canconf selftest` 46/46, katalog aktualny; `mkdocs --strict` czysto.

Repozytorium przestawione na publiczne 2026-12-15 (polecenie operatora); przebieg CI na `f3755b8` zielony.
Pierwszy przebieg CI pokaże się dopiero po niej, a na prywatnym
repozytorium zużywa minuty konta.

### Węzły — co dalej (rewizja 2.3)

Każdy węzeł przy najbliższym podbiciu `common/`:

- regeneruje kod (`generate.py`), co zmienia tylko komentarze i stałą
  skrótu;
- poprawia ścieżki `platforms/st/stm32l4/` (ADR 0012, seria 1).

Zachowanie się nie zmienia. MPSWP nie wymaga wgrania nowego obrazu.
CanSensorLoggerPi podbija podmoduł. CanSensorHub bez zmian.

## Rewizja 2.2 standardu (2026-12-14)

Rewizja wywołana czterema zgłoszeniami w lokalnej skrzynce
(`.local/zgloszenia/`, 2026-12-13): dwa od CanGeigerProbe i dwa od
CanGnssNode. Plan zaakceptował operator 2026-12-13. Operator rozszerzył
zakres o propozycje (C, D) pod warunkiem, że węzły z oprogramowaniem
wcześniejszych rewizji działają bez zmian. Zgłoszenie CanSensorLoggerPi
(adres bramy w `CanTransport`) jest poza zakresem i zostaje w skrzynce.

| Decyzja | Zapis | Commit |
|---|---|---|
| Granice u32 > `INT32_MAX`: literał `(int32_t)0x…u` w generatorze; walidator sprawdza zakres typu i `min ≤ default ≤ max`, ostrzega o granicach u32 > `INT32_MAX`; wymaganie porównania w dziedzinie typu; kontrola WR-010 | [`docs/integracja.md`](docs/integracja.md) §6, `CONFORMANCE.md` | `d88c38e` |
| Taktowanie bitu CAN z tolerancją zegara ≥ 0,9 % (BS1 5 / BS2 2 / SJW 2 przy 4 MHz), wymuszone w `bl_can_setup()` | [ADR 0009](docs/adr/0009-taktowanie-bitu-can.md) | `2037e86` |
| `CAL_POINT` 0x23 (zdolność bit 22), `CAL_DATE` 0x0D, sekcja `calibration_channels`, pola opcjonalne układów (`_LEN_MIN`); kontrole CAL-001…004 | [ADR 0010](docs/adr/0010-kalibracja-w-wezle.md) | `b0bde71` |
| Wspólna baza firmware: moduły `wsc_*` w `firmware/`, `wsc_port.h`, `wsc_timesync`, `wsc_cal`; `tools/test_firmware.py` | [ADR 0011](docs/adr/0011-wspolna-baza-firmware.md), [`docs/firmware.md`](docs/firmware.md) | `96d3662` |

`base_hash`: `46c5b193bd6273b0` → `3a7233327025a3c7`. `profile_version`
bez zmian (2). Tester zgodności 1.2.0. `generate --check` w węzłach zgłosi
nieaktualne pliki do czasu regeneracji, czego należy się spodziewać.

| Weryfikacja warstwy wspólnej | Wynik |
|---|---|
| Walidator ekosystemu | 211 kontroli, 0 błędów; 3 ostrzeżenia (u32 > `INT32_MAX` w CanGeigerProbe i CanGnssNode, `DeviceCapability` bez `CalPoint`) |
| Test negatywny walidatora | 39 z 39 naruszeń |
| Kontrakt generator ↔ kodek | 62 z 62 |
| Tester zgodności 1.2.0 — selftest | węzeł wzorcowy ZGODNY; 46 z 46 usterek właściwą kontrolą; 126 kontroli w katalogu |
| `tools/test_firmware.py` | testy na PC 39 z 39; 12 modułów skompilowanych krzyżowo bez ostrzeżeń |
| Bootloader: `bl_can.c`, `bl_core.c`, `bl_flash.c`, `-Wall -Wextra` | 0 błędów, 0 ostrzeżeń |
| `protocol_gen.c` CanGeigerProbe (kopia w scratchpadzie), arm-gcc | literał `(int32_t)0xEE6B2800u`, bez ostrzeżeń |
| `mkdocs build --strict` | bez ostrzeżeń |

**Na sprzęcie nie sprawdzono niczego**: BTR, `firmware/` i `CAL_POINT`
potwierdzą dopiero przebudowane węzły.

### Węzły — co dalej (rewizja 2.2)

Węzły rewizji 2.0 i 2.1 **działają bez zmian**:

- nie deklarują `CAL_POINT`, więc host nie wysyła im tej komendy;
- `CAL_POINT` 0x83/0x85 i `CAL_DATE` 0x38 urządzeń pozostają poprawne jako
  komendy i parametry urządzenia;
- BTR jest konfiguracją peryferium, a nie protokołem.

Zmiany w węzłach należą do ich repozytoriów (zakres tej serii: tylko
CanBusCommon).

| Węzeł | Zakres |
|---|---|
| MPCC | `wsc_config_set()`: porównanie w dziedzinie typu (lub przejście na `common/firmware`); bootloader: podbitka podmodułu i przebudowa (BTR z ADR 0009); aplikacja przy pracy bez LSE: ten sam układ bitu |
| MPSWP | aplikacja: jak MPCC; bootloader v1.0 **bez zmian** (ADR 0002), zostaje układ 87,5 % i tolerancja 0,48 % |
| CanGeigerProbe | `CAL_POINT` 0x83 → wspólne 0x23, `CAL_DATE` 0x38 → 0x0D, zdolność `CAL_POINT`, sekcja `calibration_channels`; `node_cal` → `wsc_cal`; walidator ostrzega o `ALARM_DOSE` i `CAL_DATE` (u32 > `INT32_MAX`), więc trzeba sprawdzić kopię `wsc_config.c`; bootloader z BTR z ADR 0009 |
| CanGnssNode | `CAL_POINT` 0x85 → 0x23, `CAL_DATE` 0x38 → 0x0D, `calibration_channels`; `node_timesync` → `wsc_timesync`; kopie `wsc_*` → `common/firmware` |
| CanSensorHub | `DeviceCapability.CalPoint = 1u << 22` (walidator ostrzega, a zgłosi błąd, gdy pierwszy węzeł zadeklaruje zdolność); obsługa `CAL_POINT` w GUI kalibracji. Objaw „PROG_END” przy programowaniu przez bootloader to prawdopodobnie ten sam mechanizm co w ADR 0009 (tolerancja 0,48 % zegara MSI) |

### Uzupełnienie: węzeł bez potwierdzeń (ADR 0013, 2026-12-15)

Zgłoszenie CanGeigerProbe z 2026-12-14. Sonda sama na magistrali pobierała
ponad 12 mA zamiast 3 mA, a po powrocie hosta oddała telemetrię sprzed ok.
30 s. Rozstrzygnięcie zaakceptował operator 2026-12-15.

- **Standard (ADR 0013, zmienia „Skutki” ADR 0008):**
  - przy braku ACK w stanie error-passive węzeł porzuca zaległe ramki
    autonomiczne (`TX_DROPPED`);
  - nadaje najwyżej jedną sondę na `HEARTBEAT_PERIOD`, zalecana jest ramka
    HEARTBEAT;
  - wraca do pracy po ramce potwierdzonej albo odebranej;
  - SEQ rośnie dalej.

  Reguła jest wymagana od aplikacji każdego węzła, także MPSWP. Bootloader
  jest zwolniony. Bez zmian `base_hash` i ramek.
- **`firmware/wsc_can`:**
  - tryb „sam na magistrali”;
  - API `wsc_can_alone()`, `wsc_can_take_back()`,
    `wsc_can_set_probe_period()`, `wsc_can_alone_count()`;
  - makra `WSC_CAN_ALONE_*` z wartościami domyślnymi, więc stare
    `wsc_port.h` się kompilują;
  - test na PC z atrapą HAL (`firmware/tests/can`, 19 sprawdzeń)
    w `tools/test_firmware.py`.
- **canconf 1.3.0:**
  - `TLM-005` pomija z opisem zaległości sprzed sesji (paczka ramek na
    początku obserwacji);
  - nowy komunikat bez sugestii o błędzie indeksowania;
  - warunek symulatora `tlm_backlog` w teście własnym (wymagany werdykt
    ZGODNY).
- **`CONFORMANCE.md`:** pozycja przeglądu ręcznego. Kontrolę automatyczną
  (listen-only) odłożono.
- **Nietestowane na sprzęcie.** Pomiar prądu i pierwszych ramek po
  podłączeniu hosta robią sesje węzłów.

| Węzeł | Zakres |
|---|---|
| CanGeigerProbe, CanGnssNode | podbicie `common/` do nowego `wsc_can`. W aplikacji: `wsc_can_set_probe_period(HEARTBEAT_PERIOD)` przy starcie i zmianie parametru, a po `wsc_can_take_back()` natychmiastowy HEARTBEAT. Telemetrię można wstrzymać przy `wsc_can_alone()`, ale SEQ ma rosnąć dalej |
| MPCC | ta sama reguła w aplikacji (własny transport albo przejście na `common/firmware`) |
| MPSWP | ta sama reguła w aplikacji przy najbliższym wydaniu; bootloader bez zmian |

### Poprawki testera: canconf 1.3.1 (2026-12-15)

Dwa zgłoszenia błędów testera. Standard i węzły bez zmian.

- **CAL-002** (CanGnssNode): sprawdza **wszystkie** kanały z `LIST_CHANNELS`,
  a nie tylko 8 pierwszych. Tory kalibrowane 0x12/0x13 stały na pozycjach
  13–14 i dawały fałszywy FAIL.
- **CHN-005** (CanGeigerProbe): READ_AVG jest porównywany z ramkami telemetrii
  tuż przed odczytem i tuż po nim, a nie z ostatnią ramką sesji (wielkość
  zmienna w czasie dawała WARN). Nowy warunek symulatora `tlm_drift`
  w teście własnym.

## Rewizja 2.1 standardu (2026-11-15)

Rewizja wywołana notatkami z repozytoriów nowych węzłów (`NOTATKA_BOOTLOADER_UART.md`,
`NOTATKA_SYNC_CZASU_WEZEL.md`). Analiza, szkic planu i akceptacja operatora
2026-11-15.

| Decyzja | Zapis |
|---|---|
| Transport UART bootloadera usunięty, opcode 0x78 wycofany, status opcode'ów bootloadera jako dana | [ADR 0006](docs/adr/0006-bootloader-wylacznie-can.md) |
| Wspólna oś czasu: `SET_TIME_SYNC` także od węzła z `TIME_SOURCE`, adres źródła w `ARG`, reguła wyboru źródła; synchronizacja precyzyjna zarezerwowana (provisional) | [ADR 0007](docs/adr/0007-wspolna-os-czasu.md), [`docs/czas.md`](docs/czas.md) |
| Pole `capability:` przy komendach uniwersalnych; sprostowanie formatu `GET_TIME`/`SET_TIME` (binarnie, nie BCD); `meta.revision` | ADR 0007, „Uzupełnienia tej samej rewizji” |
| Automatyczna retransmisja CAN obowiązkowa (aplikacja i bootloader), wymuszona we wspólnych źródłach bootloadera — uzupełnienie z pierwszego zgłoszenia lokalnej skrzynki (CanGnssNode) | [ADR 0008](docs/adr/0008-retransmisja-can.md) |

`base_hash`: `301cf58e6f433c83` → `79a78ff44adb3130`. `profile_version`
bez zmian (2).

| Weryfikacja warstwy wspólnej | Wynik |
|---|---|
| Walidator ekosystemu (MPSWP + MPCC + kopia C#) | 124 kontrole, 0 błędów |
| Test negatywny walidatora | 34 z 34 naruszeń (9 nowych w warstwie wspólnej, na kopii repozytorium) |
| Kontrakt generator ↔ kodek | 57 z 57 |
| Tester zgodności 1.1.0 — selftest | węzeł wzorcowy ZGODNY; 42 z 42 usterek właściwą kontrolą |
| Bootloader: `arm-none-eabi-gcc -Wall -Wextra`, HAL UART wyłączony | 0 błędów, 0 ostrzeżeń |
| CanSensorHub.Core.Tests | 127 z 127 |
| `mkdocs build --strict` | bez ostrzeżeń |

**Na sprzęcie nie sprawdzono niczego** — to należy do repozytoriów węzłów.

### Węzły — co dalej

Węzły rewizji 2.0 **działają bez zmian**: przyjmują `SET_TIME_SYNC` od wzorca
(czytają 4 B, pomijają `ARG`), zdarzenia synchronizacji pomijają. Aktualizacja
„przy okazji”:

| Węzeł | Zakres | Uwaga |
|---|---|---|
| MPCC (pierwszy, SWD) | podbitka podmodułu; `MPCC_BL/main.c` → `bl_core_run(&hcan1)`, USART1 z `.ioc` bootloadera, `AutoRetransmission = ENABLE` w `.ioc` bootloadera (wspólne źródła i tak wymuszają), przebudowa i archiwum bootloadera; aplikacja: `AutoRetransmission = ENABLE` (ADR 0008), regeneracja `protocol_gen`, pola `TIME_SOURCE`/`TIME_AGE_S`, bit `TIME_SYNCED`, zapamiętanie `ARG`, reguła wyboru źródła, zapis RTC odłożony do pełnej sekundy według `MS`; `milpsucan` bez UART | **sama regeneracja nie wystarcza** — `GET_STATUS_EXT` wyszedłby z zerami w nowych polach (`CMD-016`) |
| MPSWP (po MPCC, przez CAN) | ten sam zakres aplikacji, w tym `AutoRetransmission = ENABLE`; aplikacja PC bez UART | bootloader **bez zmian** (ADR 0002) — zostaje z `NART = 1`; transfer bloku ma CRC16 i ponowienie po stronie hosta (ADR 0008) |
| CanGeigerProbe | od pierwszej budowy na 2.1: bootloader bez zaślepki UART (ADR 0001 sondy zastąpiony); odbiorca poziomu 1 | poziom 2 opcjonalnie, po zatwierdzeniu |
| CanGnssNode | wzorzec czasu — `CanGnssNode/docs/WYMAGANIA_CZAS_2.1.md`; PA1 `GPS_PPS` w `.ioc` ustawiony jako `GPIO_Output` — do zmiany na wejście przechwytywania timera | płytki w drodze |
| CanSensorHub | bity 20/21 w `DeviceCapability` — **wykonane**; host nadający czas stosuje regułę wyboru źródła | — |

**Rejestry orientacji i ruchu dla CanGnssNode** (wielkości 0x60–0x69:
`ACCEL_*`, `MAG_*`, `PITCH`, `ROLL`, `HEADING_MAG`, `MOTION_STATE`; czujniki
0x21 `FXOS8700CQ`, 0x22 `LSM303AGR`, 0x23 `ORIENTATION`) — zatwierdzone przez
operatora 2026-11-15, po rewizji 2.1. `base_hash` `79a78ff44adb3130` →
`46c5b193bd6273b0`. Same rejestry, bez zmian w rdzeniu standardu.

Notatki źródłowe (`NOTATKA_BOOTLOADER_UART.md`, `NOTATKA_SYNC_CZASU_WEZEL.md`)
usunięte 2026-11-15 z decyzji operatora — każdy ich punkt rozstrzygają ADR 0006
i ADR 0007. Treść notatki UART pozostaje w historii repozytorium (commit
`88bb060`); notatka o synchronizacji czasu nie była śledzona, a jej propozycje
streszcza kontekst ADR 0007.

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

**Etap 4 — MPCC na profilu 2.** Drugi węzeł magistrali, przeniesiony na tę samą
bazę. Plan i stan pozycji: `MPCC/docs/PLAN_MIGRACJI_PROFIL2.md` (repozytorium prywatne).
Zakres wykonany:

- porządki w repozytorium: usunięty `docs/BOOTLOADER_CAN_UART_PLAN.md`
  sprzeczny z `firmware/MPCC_BL/PROTOCOL.md` w parametrach bezpieczeństwa
  aktualizacji, 678 śledzonych artefaktów budowy, brakujący `.gitignore`;
- handlery profilu 2 w komplecie: `GET_INFO` 28 B z jawnie zerowanym buforem,
  `LOAD_DEFAULTS` z bajtem zabezpieczającym, egzekwowanie `CAL_LOCK`, komendy
  uniwersalne 0x12–0x16 oraz powszechnej praktyki 0x20–0x22;
- wykrywanie konfliktu adresu: `PING` na własny adres przed pierwszą
  telemetrią, okno 250 ms, zdarzenie `ADDR_CONFLICT`, wstrzymanie telemetrii;
- warstwa CAN: `wsc_can_send_wait()`, rozdzielone liczniki,
  `TransmitFifoPriority` włączone w `main.c` **oraz** w `.ioc`;
- bootloader przebudowany na wspólne źródła (usuwa usterkę okna „knock"),
  wersja wire 1.1, wgrany przez SWD;
- hosty: moduł `Modules.Mpcc` w CanSensorHub na profilu 2, `app/milpsucan`
  na bibliotece `mpcan`.

| Weryfikacja | Wynik |
|---|---|
| Zgodność ekosystemu | 55 kontroli |
| Badanie zgodności węzła (`canconf`, poziom `full`) | 0.2 build 2: 98 PASS, 1 FAIL · 0.2 build 3: **99 PASS, 0 FAIL**, 1 WARN |
| Moduł MPCC w CanSensorHub | kompilacja bez ostrzeżeń, testy 111/111 |

Archiwum obrazów: `MPCC/releases/` — `app-v0.2-build2` i `bootloader-v1.1`,
wraz z manifestami i zasadami archiwizacji. MPCC ma dostęp przez SWD, więc
utrata obrazu nie odcina drogi przywrócenia; archiwizuje się go dlatego, że
jest **jedynym opisem tego, co pracowało w węźle podczas danego badania**.

**Jedyna pozycja FAIL — `SEN-005` — okazała się usterką sięgającą poza werdykt
testera.** Węzeł wysyłał rekordy `READ_SENSOR` po 5 B zamiast 6 B opisanych
w `record_layouts.sensor_reading`, bez bajtu `READING_STATUS`. Odbiorca iteruje
po strumieniu stałym krokiem wynikającym z układu rekordu, więc
`mpcan.decode_sensor_stream` na ładunku 5 B nie wykonywał ani jednego obrotu
pętli (odczyt przepadał bez sygnału), a na 15 B sklejał dwa rekordy
z sąsiednich, z przesuniętymi wartościami. Dotyczyło GUI i rejestratora
w `app/milpsucan`. Poprawione w firmware i w module MPCC CanSensorHub;
podniesienie do 0.2 build 3, zbudowane i wgrane 2026-09-23. Powtórne badanie
potwierdziło poprawkę: `SEN-005` przechodzi, a **werdykt zmienił się dokładnie
u tej jednej kontroli** — pozostałe 113 dały ten sam wynik, co jest właściwą
cechą poprawki o zamierzonym zakresie. Opis:
`MPCC/docs/poprawki-zgodnosci.md` (repozytorium prywatne).

Pozostałe zgłoszenia raportu nie są usterkami węzła. Warta odnotowania
zbieżność: mediana odpowiedzi jednoramkowej 50,54 ms wobec 50,57 ms na MPSWP
i identyczny okres telemetrii 2001 ms — warstwa protokołu zachowuje się w obu
węzłach tak samo, mimo że tor pomiarowy ADC w MPCC pozostaje nieuruchomiony.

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

Prace nad bootloaderem prowadzone były równolegle na MPCC: dostęp przez SWD, a
jego bootloader i tak wymagał przebudowy ze względu na usterkę okna „knock".

Rozstrzygnięcie potwierdziło się. Migracja MPCC, wykonana po zamknięciu
etapu 2, przebiegła na gotowym i sprawdzonym zestawie rozwiązań: jedyna pozycja
FAIL jej badania (`SEN-005`) dotyczy układu rekordu, a nie warstwy protokołu,
i żadna anomalia nie wymagała rozstrzygania między przyczyną protokołową
a sprzętową.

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
Wspólne źródło bazuje na wersji poprawionej. MPCC został przebudowany na wspólne
źródła i wgrany przez SWD 2026-09-20 — bootloader wersji wire 1.1, archiwum
`MPCC/releases/bootloader-v1.1/`. Usterka nie występuje już w żadnym węźle
magistrali.

## Zakres zmian w MPCC względem stanu wyjściowego

Opcode'y 0x0D–0x10 → 0x80–0x83. Zdarzenia 0x0A i 0x0B → 0x80 i 0x81. Kanały
telemetrii ADC0–ADC6 z 0x02–0x08 → 0x20–0x26. `VDDA` z 0x09 → 0x0B. Prefiks
symboli `WSC_` → `MPC_`.

## Następne kroki

**Etap 2 — zamknięty, bez zaległości.** Firmware 3.1 build 9 wgrany i
zweryfikowany na sprzęcie (36/36 kontroli grup C–G, procedura
`MPSWP/docs/TEST_PROFILE2.md` (repozytorium prywatne)).
Kolejne obrazy: 3.2 build 10 (domknięcie zakresu `CAPABILITIES`), 3.3 build 11
(poprawki `CHN-004`/`CHN-005`, układy ładunków z ADR 0003) i 3.4 build 12
(zdarzenie `CONFIG_CHANGED` po zapisie parametru), zbadany 2026-09-23:
99 PASS, 0 FAIL, 1 WARN. Po nim 3.4 build 13 (regeneracja po `Z6` i `Z7`)
3.4 build 14 (pełna rozdzielczość przeliczeń wewnętrznego ADC) i **3.4 build 15**
(licznik `TX_DROPPED`) — sekcja [Prace po etapie 4](#prace-po-etapie-4).

Między build 11 a 12 zmieniły się dwa werdykty, lecz tylko jeden za sprawą
firmware: `WR-007` (WARN → PASS) to zasługa obrazu, a `TLM-005` (FAIL → PASS)
— zasługa poprawki testera z 2026-09-22. Rozróżnienie odnotowane wprost, żeby
przyszły przegląd nie przypisał firmware zasługi, której nie ma.

Grupa H (praca ciągła 24 h, liczniki po dobie, test odłączenia magistrali)
wykonana 2026-10-03/04 na 3.4 build 15, z danych rejestratora CanSensorLoggerPi:
brak resetów, `TX_DROPPED`, `RX_DROPPED`, `BUSOFF` i `I2C_ERR` równe 0 przez
całą dobę, różnice między czujnikami zgodne z dobą sprzed migracji. Test
odłączenia objął odłączenie adaptera rejestratora na ok. 3 min; odtworzenie
węzła po bus-off nie zostało sprawdzone, bo na magistrali pozostał MPCC
potwierdzający ramki. Szczegóły w `TEST_PROFILE2.md`, grupa H.

Wymuszenie odczytu poza zakresem (`SEN-010`, `TLM-006`) pominięto: limity są
wkompilowane w firmware, a instalacja nie pozwala fizycznie przekroczyć żadnego
z nich. Ścieżkę zdarzenia `SENSOR_RANGE` potwierdza samoistny przypadek
z 2026-09-16 (pojedynczy odczyt ciśnienia 756,5 hPa, poniżej granicy
podstawowej, i powrót do statusu OK sekundę później).

Pozostałe weryfikacje zaplanowane po etapie 4 pominięto z decyzji
2026-10-04: badanie na poziomie `full` obrazów MPSWP 3.4 build 15 i MPCC 0.3
build 6 (bazą odniesienia pozostają przebiegi `full` MPSWP 3.4 build 13
i MPCC 0.2 build 4), sprawdzenie kalibracji wejść MPCC do 11,5 V oraz
rozstrzyganie `CHN-005` osobnym pomiarem — różnice w badaniu build 15 (0,02 °C,
0,5 %RH, 4 Pa) odpowiadają upływowi czasu między odczytami.

**Etap 4 — MPCC — zamknięty, bez zaległości.** Firmware 0.2 build 3 wgrany
przez SWD i zbadany testerem zgodności: 99 PASS, 0 FAIL, 1 WARN; po regeneracji
0.2 build 4 z tym samym wynikiem. Bootloader przebudowany na wspólne źródła
i wgrany. Obrazy zarchiwizowane wraz z manifestami. Obrazy 0.3 należą do
warstwy specyficznej — sekcja [Prace po etapie 4](#prace-po-etapie-4).

Jedyne pozostałe zastrzeżenie, `CHN-005`, jest do obserwacji: `READ_AVG` różni
się od ostatniej telemetrii o 0,1–0,3 °C, co odpowiada upływowi czasu między
pomiarami.

Raportowany okres `HEARTBEAT` (18 406 ms przy nastawie 10 000 ms) **nie jest
odchyłką węzła** — to usterka kontroli `TIM-005`, poprawiona 2026-09-23
(zagadnienia otwarte niżej).

**Etap 5 — CanGnssNode, CanGeigerProbe — pominięty.** Powód: brak gotowego
sprzętu/PCB dla obu węzłów w chwili podjęcia decyzji (2026-09-19). Rejestry
(`device_types.yaml`, `node_addresses.yaml`) mają już przydzielone zakresy
adresów (0x20–0x2F, 0x30–0x3F) i typy urządzeń (0x0003, 0x0004) — przydział
numerów nie czeka na sprzęt i nie wymaga rewizji przy wznowieniu. Projekty PCB
obu węzłów są od 2026-09-26 gotowe do zamówienia; etap pozostaje wstrzymany do
dostawy i montażu płytek.

**Etap 6 — bieżący.** Przegląd dokumentacji i spójności całej rodziny
projektów. Zakres i lista pozycji: `TODO.md` (katalog nadrzędny rodziny, poza repozytorium) w korzeniu
`CANbusSensors/` — wynik audytu przeprowadzonego w osobnej sesji roboczej
2026-09-18, obejmujący wszystkie repozytoria rodziny (poza
`MSPSC_M12ConnAdapter`, jeszcze bez repozytorium git). Realizacja pozycji
następuje repozytorium po repozytorium, na sygnał — ten dokument nie powiela
listy, żeby nie powstały dwa niezależnie aktualizowane źródła tego samego
stanu.

Zamknięte repozytoria: **CanBusCommon** (2026-09-19), **MPSWP** (2026-09-23),
**MPCC** (2026-09-23; część pozycji odpadła wraz z usunięciem
`docs/BOOTLOADER_CAN_UART_PLAN.md` w grupie A planu migracji) oraz
**CanGnssNode** i **PiCanHat** (pozycje wykonane przy innych pracach,
potwierdzone 2026-10-03). Otwarte pozostają: CanGeigerProbe, CanSensorHub,
CanSensorLoggerPi, ControlPanelV3s/CanSensorHub-Firmware i ControlPanelV3S.

Poza pozycjami z `TODO.md`: karty referencyjne `PROTOCOL_CORE.md`,
`ADDRESS_PLAN.md` i `CONFORMANCE.md` (zapowiedziane w tym dokumencie) oraz
`LICENSE` (MIT) — dodane 2026-09-19. Plik `LICENSE` jest także
w CanSensorHub, CanGeigerProbe i ControlPanelV3S; w CanGeigerProbe brakuje
jeszcze odsyłacza do niego w README (`TODO.md`).

## Regeneracja po Z6 (2026-09-23)

Domknięcie `Z6` zmieniło `base_hash` z `6be300217e79206b` na
`b1ec71e207e367e3`, więc oba węzły wymagały regeneracji. Wykonana tego samego
dnia, wraz z podniesieniem wskaźnika podmodułu `common/` na `33bed49`.

**Rdzeń protokołu pozostaje nietknięty.** Porównanie plików generowanych przed
regeneracją i po niej daje w obu węzłach ten sam wynik: jedyną **zmienioną**
wartością jest sam `base_hash`. Wszystkie długości, offsety i listy pól są
identyczne co do bajtu; nagłówek każdego węzła urósł o 17 nowych stałych
(`MPC_EVT_BOOT_RESET_CAUSE_*`, `MPC_EVT_HEARTBEAT_FLAGS_*`,
`MPC_EVT_CONFIG_CHANGED_SOURCE_*`). Na magistrali nie zmienia się nic —
zmiana dotyczy opisu, nie ramek.

| Węzeł | Przed | Po | Stan obrazu |
|---|---|---|---|
| MPSWP | 3.4 build 12 | **3.4 build 13** | wgrany i zbadany 2026-09-23 |
| MPCC | 0.2 build 3 | **0.2 build 4** | wgrany i zbadany 2026-09-23 |

Oba obrazy objęły zarazem `Z6` i `Z7`, żeby nie powstał obraz pośredni
z połową domknięcia. Wynik badania jest na obu węzłach identyczny: **99 PASS,
0 FAIL, 1 WARN, 7 SKIP, 7 INFO**, przy stemplu `b1ec71e207e367e3`.

Względem poprzednich obrazów zmienił się werdykt jednej kontroli — `TIM-005`
z INFO na SKIP. Nie jest to regres: jedyny zebrany odstęp między zdarzeniami
`HEARTBEAT` obejmował `RESET` zadany przez sam tester, więc poprawka z 2026-09-23
odrzuca go zamiast wliczać do mediany. Wcześniejsze przebiegi podawały w tym
miejscu 11–18 s przy nastawie 10 s, czyli liczbę bez pokrycia.

Podniesiono **wyłącznie numer budowy**, nie wersję firmware. Konwencja
`device.yaml` wiąże `fw_version_minor` ze zmianą zgodną w zachowaniu węzła,
a tu zachowanie jest identyczne co do bajtu — zmieniły się nazwy stałych
w źródłach, nie to, co węzeł nadaje. Numer budowy rośnie, bo źródła są inne:
znikły lokalne `MPC_CFGSRC_*`, a ich miejsce zajęły stałe generowane. Raporty
zgodności sprzed regeneracji noszą stempel `6be300217e79206b`, późniejsze —
`b1ec71e207e367e3`; przebiegów o różnych stemplach nie porównuje się wprost.

Weryfikacja regeneracji: kontrola składni wszystkich jednostek obu firmware bez
błędów i ostrzeżeń, walidator ekosystemu 82/82, testy aplikacji PC MPSWP 25/25.

## Prace po etapie 4

Prace z okresu 2026-09-24 – 2026-10-03 dotyczą warstwy specyficznej węzłów
i hostów. Warstwa wspólna pozostała bez zmian, więc obowiązuje `base_hash`
`b1ec71e207e367e3`, a raporty zgodności z tego okresu są wprost porównywalne
z raportami MPSWP 3.4 build 13 i MPCC 0.2 build 4.

**Tor wewnętrznego ADC.** Oba węzły liczą temperaturę MCU, VBAT, a MPCC także
napięcia wejść AFE, ratiometrycznie względem VREFINT, w arytmetyce 64-bit,
z filtrem IQM zachowującym 5 bitów ułamkowych. Pełna skala po oversamplingu
wynosi 16380. Rozdzielczość publikowanych wartości ogranicza jednostka
wielkości w protokole (0,01 °C, 1 mV), a nie tor pomiarowy.

| Węzeł | Obraz | Zakres |
|---|---|---|
| MPCC | 0.3 build 5 | ADC1 na DMA z oversamplingiem 16× i filtrem IQM, zegar ADC z PLLSAI1R |
| MPCC | 0.3 build 6 | pełna rozdzielczość przeliczeń |
| MPSWP | 3.4 build 14 | te same poprawki przeliczeń w dotychczasowej architekturze akwizycji |

Wszystkie trzy obrazy wgrano i zbadano 2026-09-25 na poziomie `readonly`:
0 FAIL, czasy odpowiedzi bez zmian. Zakres zmian opisują manifesty w katalogach
`releases/` obu repozytoriów.

**Wejścia AFE MPCC.** Diody Zenera BZX585-B3V3 przy pinach ADC (D18–D24)
nieliniowo zaniżały odczyt od ok. 1,4 V na pinie i zostały usunięte z płytki —
ADR 0001 MPCC (repozytorium prywatne),
schemat na gałęzi `hw/pcb-2026-10`. Wejścia egzemplarza prototypowego są
skalibrowane narzędziem `MpccAfeCal` z CanSensorHub: błąd ≤ 0,9 mV w kanałach
0–3 (do 4,8 V) i ≤ 4,8 mV w kanałach 4–6 (0–12 V).

**CanSensorHub.** Powłoka narzędzi serwisowych (`IHubTool`), biblioteka
przyrządów pomiarowych (VISA, HP 34401A, Agilent 34970A z kartą 34907A)
i narzędzie kalibracji wejść MPCC; decyzje w rejestrze ADR 0001–0006
repozytorium. Wykresy modułów MPSWP i MPCC mają stały kolor na czujnik
i legendę przełączającą krzywe; moduł MPCC pokazuje ramkę `GET_INFO`.

**CanSensorLoggerPi.** Rejestrator obsługuje wiele węzłów w jednym procesie:
wykrywanie przez `GET_INFO` (rozgłoszeniowo, cyklicznie i na żądanie z panelu),
rejestr znanych węzłów `data/nodes.json`, plik dzienny na węzeł i widok panelu
dedykowany typowi urządzenia. Niekompletny transfer `STREAM` jest odrzucany
i odnotowywany zdarzeniem `STREAM_INCOMPLETE`. Decyzje: ADR 0001–0002
repozytorium. Wdrożony na Raspberry Pi 2026-10-03; rejestrator sam wykrył oba
węzły magistrali (MPSWP `0x01`, MPCC `0x10`).

Pierwsza wersja wysyłała wszystkie zapytania cyklu odpytywania naraz, a ich
odpowiedzi wieloramkowe gubiły segmenty: docierało 4–48 % odpowiedzi
`READ_SENSOR`. Liczniki `GET_COUNTERS` obu węzłów pokazują `TX_DROPPED` = 0,
więc segmenty ginęły po stronie odbiornika (adapter slcan, USB), a `RX_DROPPED`
(55 w MPCC, 220 w MPSWP) — że serie zapytań przepełniały bufor odbiorczy węzłów.
Od wersji z jednym zapytaniem w locie na magistrali (ADR 0003 rejestratora)
docierają wszystkie odpowiedzi, a liczniki strat nie rosną. Doba pomiarowa
2026-10-03/04 wykazała jeszcze przeplot odpowiedzi na rozgłoszeniowe
`GET_INFO`: cykliczne odświeżenie identyfikacji idzie od 2026-10-04 do każdego
węzła osobno (ADR 0004 rejestratora). Kasowanie danych dnia z panelu usuwa
plik dnia zamiast wierszy.

**Usterka MPSWP 3.4 build 14, poprawiona w 3.4 build 15:** odpowiedź
`GET_COUNTERS` podawała w polu `TX_DROPPED` sumę strat nadawczych
i odbiorczych (`wsc_can_dropped()` zamiast `wsc_can_tx_dropped()`
w `wsc_app.c`); MPCC wypełnia pole poprawnie. Uzasadnienie:
ADR 0001 MPSWP (repozytorium prywatne).
Build 15 wgrany i sprawdzony 2026-10-03 (`GET_INFO`, liczniki); bez badania
`canconf`, bo zmiana nie dotyczy warstwy wspólnej.

## Polecenia weryfikacyjne

Specyfikacja — czy opis jest spójny:

```bash
python tools/validate_ecosystem.py            # zgodność całej magistrali
python tools/test_validator.py                # test negatywny walidatora
python tools/test_host_codec.py               # kontrakt generator ↔ kodek
python platforms/st/stm32l4/tools/test_firmware.py                 # moduły firmware/: PC + kompilacja krzyżowa
python protocol/generate.py <device.yaml>     # generacja
python protocol/generate.py --check <...>     # CI: aktualność plików
```

Węzeł — czy firmware zachowuje się zgodnie z opisem:

```bash
cd tools/conformance
python -m canconf run --port <port> --node 0x01   # badanie węzła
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

**Przebiegi na żywym sprzęcie.** Tester został użyty na dwóch różnych typach
urządzeń, bez wiedzy o typie wpisanej w niego samego:

| Węzeł | Obraz | Data | Wynik |
|---|---|---|---|
| MPSWP `0x01` | 3.2 build 10 | 2026-09-20 | 81 PASS, 3 FAIL, 2 WARN |
| MPSWP `0x01` | 3.3 build 11 | 2026-09-20 | 97 PASS, 1 FAIL, 2 WARN |
| MPSWP `0x01` | 3.4 build 12 | 2026-09-23 | 99 PASS, 0 FAIL, 1 WARN |
| MPCC `0x10` | 0.2 build 2 | 2026-09-22 | 98 PASS, 1 FAIL, 1 WARN |
| MPCC `0x10` | 0.2 build 3 | 2026-09-23 | 99 PASS, 0 FAIL, 1 WARN |
| MPSWP `0x01` | 3.4 build 13 | 2026-09-23 | 99 PASS, 0 FAIL, 1 WARN, 7 SKIP |
| MPCC `0x10` | 0.2 build 4 | 2026-09-23 | 99 PASS, 0 FAIL, 1 WARN, 7 SKIP |
| MPCC `0x10` | 0.3 build 5 | 2026-09-25 | 84 PASS, 0 FAIL, 1 WARN (poziom `readonly`) |
| MPCC `0x10` | 0.3 build 6 | 2026-09-25 | 84 PASS, 0 FAIL, 1 WARN, 21 SKIP (poziom `readonly`) |
| MPSWP `0x01` | 3.4 build 14 | 2026-09-25 | 84 PASS, 0 FAIL, 1 WARN, 21 SKIP (poziom `readonly`) |

Z siedmiu zgłoszeń pierwszego przebiegu **trzy okazały się usterkami testera lub
lukami w standardzie**, nie węzła — proporcja wysoka, lecz zgodna z tym, czego
należy oczekiwać przy pierwszym uruchomieniu narzędzia na rzeczywistym sprzęcie.
Rozstrzygnięcia: [`docs/zgloszenia-zgodnosci.md`](docs/zgloszenia-zgodnosci.md).

Poprawka testera z 2026-09-22: `TLM-005` znosi zerowanie licznika sekwencji
następujące po zdarzeniu `BOOT`, czyli po restarcie zadanym przez sam tester.
Dotąd przebieg na poziomie `full` kończył się werdyktem NIEZGODNY z powodu
działania, które tester sam wywołał.

**Oba węzły magistrali są bez pozycji FAIL**: ostatnio zbadane obrazy —
MPSWP 3.4 build 15 (2026-10-04, `readonly`: 84 PASS, 0 FAIL, 1 WARN, wynik
identyczny z build 14) i MPCC 0.3 build 6 — kończą badanie werdyktem ZGODNY
Z ZASTRZEŻENIAMI, z jednym i tym samym zastrzeżeniem `CHN-005`. W badaniu
build 15 mediana czasu odpowiedzi jednoramkowej wyniosła 2,9 ms wobec ok.
50,5 ms w badaniach build 13 i 14 przy tym samym torze; firmware w tym
zakresie się nie zmienił, więc przyczyny należy szukać w torze pomiarowym
lub w ruchu na magistrali w chwili badania.
Ostatnie przebiegi na poziomie `full` dotyczą MPSWP 3.4 build 13 i MPCC 0.2
build 4.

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

Odstępstwo nie powodowało awarii, ponieważ żaden host nie rozgałęział się na
bitmapie: w CanSensorHub metoda `Supports()` była zdefiniowana, lecz nigdzie nie
wywoływana, a rejestrator dekodował ramkę identyfikacyjną bez podejmowania
decyzji na jej podstawie. Była to usterka utajona — ujawniłby ją pierwszy host,
który zacząłby bitmapie ufać, czyli dokładnie ten scenariusz, dla którego
bitmapa powstała.

**Zakres prac w trzech repozytoriach — wykonany:**

| Repozytorium | Zakres | Stan |
|---|---|---|
| MPCC | cztery obsługi — `docs/PLAN_MIGRACJI_PROFIL2.md` (repozytorium prywatne), pozycje B, D8, D9 | **wykonane** w fw 0.2 build 2 |
| MPSWP | te same cztery obsługi — ten sam kod, dwa węzły | **wykonane** w fw 3.2 build 10 |
| CanSensorHub | maska zdolności jest zapisaną na sztywno kopią (`MpswpCapabilities.Mask`, od migracji MPCC także `MpccCapabilities.Mask`) | **wykonane** wraz ze zmianą `device.yaml` |

CanSensorLoggerPi nie wymagał zmian.

**Potwierdzone badaniem.** Kontrole `CAP-010` i `CAP-011` przechodzą na obu
węzłach: grupa CAP daje 5 PASS w raporcie MPSWP 3.3 build 11 i w raporcie
MPCC 0.2 build 2. Wcześniejsze zdanie tego dokumentu, że „przy obecnym firmware
oba węzły ich nie przechodzą", opisywało stan sprzed tych obrazów.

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
przepisywanie jej ręcznie. Migracja MPCC dodała **piątą kopię**
(`MpccCapabilities.Mask`) i drugą utrzymywaną ręcznie; dług rozpisany
w [ADR 0004](docs/adr/0004-powielenie-maski-zdolnosci.md), w stanie
**propozycja — do akceptacji**.

## Zagadnienia otwarte

- Repozytorium prywatne do czasu zakończenia etapu 6.
- **canconf wskazuje moduł odpowiedzialny za FAIL** (zgłoszenie CanGnssNode,
  wspólna baza firmware, punkt 3) — odłożone. Wymaga mapy kontrola → moduł
  `wsc_*` w katalogu testera; ma sens dopiero, gdy węzły przejdą na
  `common/firmware`.
- **Licznik nieudanych nadań** (ADR 0008, punkt 4) — pole dopisane na końcu
  `counters_layout`, liczące zakończenia nadania z `TXOK = 0`. Odłożone do
  przyszłej rewizji. Do tego czasu węzeł może liczyć `TX_FRAMES` przy
  zakończeniu nadania z `TXOK = 1` zamiast przy zleceniu.
- **Hipoteza do sprawdzenia po aktualizacji MPSWP i MPCC:** część
  niekompletnych transferów `STREAM` w rejestratorze może wynikać z wyłączonej
  retransmisji w węzłach, nie z odbiornika (adapter slcan, USB). Po włączeniu
  retransmisji porównać liczbę zdarzeń `STREAM_INCOMPLETE` na dobę.
- ~~Katalog `__pycache__` nadal śledzony w MPCC (20 plików).~~
  **Domknięte** — repozytorium MPCC nie śledzi już żadnego takiego pliku.
- ~~**Zgłoszenia z badania zgodności MPSWP 3.2 build 10** — pięć pozycji po
  stronie standardu i testera; `READ_AVG` blokuje poprawkę firmware w obu
  węzłach.~~ **Domknięte** — `Z1`–`Z5` rozstrzygnięte
  ([`docs/zgloszenia-zgodnosci.md`](docs/zgloszenia-zgodnosci.md),
  [ADR 0003](docs/adr/0003-uklady-ladunkow.md)), a wynikające z nich poprawki
  firmware weszły w MPSWP 3.3 build 11 i w MPCC 0.2 build 2. `READ_AVG` nie
  blokuje już niczego.
- ~~**Usterka testera — `TIM-005` mierzy okres zdarzeń w poprzek resetu.**~~
  **Poprawione 2026-09-23** — `TIM-004` i `TIM-005` pomijają odstępy obejmujące
  zdarzenie `BOOT` i wykazują liczbę pominiętych; gdy nie zostaje żaden odstęp,
  kontrola zgłasza to zamiast podawać medianę bez pokrycia. Pierwotny opis:
  Kontrola liczy odstęp między kolejnymi zdarzeniami `HEARTBEAT` bez względu na
  to, czy leży między nimi `BOOT`. Przebieg na poziomie `full` sam zadaje
  `RESET`, więc jeden z odstępów zawsze obejmuje restart, po którym licznik
  okresu startuje od zera — a przy dwóch zdarzeniach w oknie obserwacji ten
  jeden odstęp jest całą medianą.

  | Przebieg | Raport | Okres faktyczny od `BOOT` |
  |---|---|---|
  | MPSWP 3.3 build 11 | 11 061 ms | 9,82 s |
  | MPSWP 3.4 build 12 | 17 970 ms | 9,83 s |
  | MPCC 0.2 build 2 | 13 138 ms | 9,80 s |
  | MPCC 0.2 build 3 | 18 406 ms | 9,80 s |

  Nastawa `HEARTBEAT_PERIOD` wynosi we wszystkich przypadkach 10 000 ms, więc
  **oba węzły są poprawne**. Jest to ta sama klasa defektu, co naprawiona
  w `TLM-005` 2026-09-22: tester zgłasza skutek działania, które sam wywołał.
  Poprawka objęła licznik sekwencji telemetrii i nie sięgnęła pomiaru okresu
  zdarzeń — `TIM-005` nie zna `BOOT` jako granicy, przez którą nie wolno liczyć
  odstępu. Naturalnym domknięciem jest ta sama zasada w obu miejscach: żadna
  kontrola nie liczy wielkości ciągłej w poprzek restartu.

- ~~**Luka w standardzie — `Z6`:** wartości pól wyliczeniowych i bitmapowych
  w ładunkach zdarzeń istnieją wyłącznie jako proza w polu `desc`.~~
  **Domknięte 2026-09-23** — `bits:` i `values:` jako dane w `common.yaml`,
  generator emituje dla nich nazwy, a strażnik w teście własnym nie dopuszcza
  nawrotu do prozy (od razu wskazał `BOOT.POST_MASK`, pominięty przy pierwszym
  przeglądzie zgłoszenia). `base_hash` `6be300217e79206b` →
  `b1ec71e207e367e3`. Oba węzły zregenerowane tego samego dnia; lokalne
  `MPC_CFGSRC_*` usunięte.

- ~~**Wartości pól w `device.yaml` pozostają prozą — strona węzła `Z6` nie jest
  domknięta.**~~ **Domknięte 2026-09-23** jako `Z7`
  ([ADR 0005](docs/adr/0005-ladunki-po-stronie-urzadzenia.md)). `device.yaml`
  opisuje układy swoich ładunków tym samym kształtem co warstwa wspólna;
  walidator egzekwuje obecność i spójność, a każda z ośmiu nowych kontroli ma
  przypadek w teście negatywnym. Bity autotestu w obu węzłach są teraz aliasami
  stałych generowanych. Przegląd ujawnił przy okazji, że opis `LIGHTNING`
  w MPSWP podawał ładunek pięciobajtowy, podczas gdy firmware wysyła cztery
  bajty — poprawiono opis, nie ramkę.

- ~~**[ADR 0004] w stanie „propozycja — do akceptacji":** powielenie maski
  zdolności po stronie C#.~~ **Rozstrzygnięte 2026-09-23** — przyjęty wariant C:
  kopia zostaje, lecz jej rozejście się wykrywa walidator ekosystemu (sekcja
  „Kopie w hoście C#"). Sprawdzane są numery bitów wyliczenia `DeviceCapability`
  wobec warstwy wspólnej oraz zbiór zdolności każdej maski wobec `device.yaml`
  jej węzła; obie kontrole potwierdzone wstrzyknięciem rozbieżności.

  Wariantu „generować C#" nie da się zastosować z powodu topologii, nie
  nakładu: maska pochodzi z `device.yaml` **każdego węzła**, więc publiczny
  CanSensorHub musiałby wpiąć prywatne repozytoria urządzeń. Upublicznienie
  `CanBusCommon` przeniosłoby do części publicznej samo wyliczenie
  `DeviceCapability` — i wtedy warto je generować — lecz nie maski per-węzeł,
  bo tych w warstwie wspólnej nie ma i być nie może.

- **Granica kontroli z ADR 0004.** Działa w drzewie roboczym ze wszystkimi
  repozytoriami rodziny, czyli tam, gdzie zmienia się `device.yaml`.
  W budowie CI samego CanSensorHub nie zadziała i nie da się tego naprawić bez
  udostępnienia prywatnych specyfikacji publicznemu przebiegowi.

- ~~**Tester nie bada zdarzeń device-specific.**~~ **Rozstrzygnięte
  2026-09-23: pozostaje poza zakresem, celowo.** Tester bada zgodność ze
  wspólnym drzewem `CanBusCommon` — z tym, co obowiązuje każdy węzeł
  magistrali. Warstwa specyficzna dotyczy jednego urządzenia, więc jej badanie
  nie odpowiadałoby na pytanie, na które tester odpowiada. Przesądza cel
  narzędzia: zbadanie węzła, który dopiero powstanie, bez zmiany testera
  i bez dostarczania mu czegokolwiek poza samym węzłem — wczytywanie
  `device.yaml` odwróciłoby tę własność. Poprawności warstwy specyficznej
  pilnuje walidator ekosystemu. Zapisane w
  [`docs/conformance-tester.md`](docs/conformance-tester.md)
  i [ADR 0005](docs/adr/0005-ladunki-po-stronie-urzadzenia.md).
- ~~Nieaktualny fragment w [`docs/zgloszenia-zgodnosci.md`](docs/zgloszenia-zgodnosci.md):
  sekcja „Zależność po stronie węzłów" opisuje `CHN-004` i `CHN-005` jako
  poprawki oczekujące.~~ **Domknięte 2026-09-23** — sekcja „Zależność po
  stronie węzłów — wykonana" podaje obraz, w którym każda poprawka weszła do
  każdego węzła.
- ~~**Luka w standardzie:** kodowanie bajtu typu parametru w `LIST_PARAMS`
  istnieje wyłącznie jako kolejność listy w `protocol/generate.py`.~~
  **Domknięte 2026-09-20** — przeniesione do `common.yaml` jako
  `param_type_codes`, generator i tester czytają stamtąd
  ([ADR 0003](docs/adr/0003-uklady-ladunkow.md)).
- ~~**Luka w standardzie:** przypisanie bitów `CAPABILITIES` do komend jest tylko
  w `docs/profile.md`.~~ **Domknięte 2026-11-15** (rewizja 2.1) — pole
  `capability:` przy wpisach `universal_opcodes`; tester wyprowadza z niego
  pokrycie zdolności zamiast tablicy pisanej z ręki.
- ~~Sprostowanie do rozważenia: format `GET_TIME`/`SET_TIME` („7 B BCD” wobec
  pól binarnych).~~ **Rozstrzygnięte 2026-11-15** (rewizja 2.1) — oba węzły
  przesyłają pola binarnie (`wsc_mcp79410.c`: `bcd2bin`/`bin2bcd` po stronie
  sterownika). Poprawiony opis, układ jako dana `time_layout`.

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
