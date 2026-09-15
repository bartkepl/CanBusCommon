# Stan prac — ujednolicenie protokołu CAN

> Punkt wznowienia. Aktualizować na koniec każdej sesji.
> **Ostatnia aktualizacja: 2026-09-15**

## Gdzie jesteśmy

| Faza | Zakres | Stan |
|---|---|---|
| 0 | Domknięcie stanu, tagi `pre-profile2`, archiwum obrazów | ✅ **gotowe, wypchnięte** |
| 1 | Wspólna baza: rejestry, `common.yaml`, walidator, generator | 🟡 **rdzeń gotowy** — brakuje bootloadera, biblioteki hosta, dokumentacji |
| 2 | Migracja MPCC (poligon) | 🟡 `device.yaml` gotowy i zwalidowany; firmware **nietknięty** |
| 3 | Hosty: CanSensorHub, LoggerPi, apki PC | ⬜ nie zaczęte |
| 4 | CanGnssNode, CanGeigerProbe | ⬜ nie zaczęte |
| 5 | Aktualizacja zalanego MPSWP przez CAN | ⬜ nie zaczęte |
| 6 | Dokumentacja + push wszystkiego | ⬜ nie zaczęte |

## Co jest zrobione i zweryfikowane

**Faza 0.** Wszystkie repozytoria mają tag `pre-profile2` na GitHubie. MPSWP:
software na `main` (filtr IQM/DMA + BME680 + fw 2.7), hardware na
`hw/pcb-2026-09`.

Usunięte **ryzyko krytyczne**: `.gitignore` wykluczał `firmware/**/Release/` —
obraz firmware zalanego MPSWP istniał tylko jako nieśledzony plik lokalny.
Teraz `MPSWP/releases/` z obrazami app + BL i manifestami.

**Obraz wycofania potwierdzony** (2026-09-15): `GET_INFO` z żywego węzła zgodny
z manifestem w każdym polu — proto 1, fw 2.7, build 7, hw 1.2, Release.
UID egzemplarza: `4F001C000A50305853353120`.

**Faza 1 — rdzeń.** Repozytorium `CanBusCommon`:

- `protocol/common.yaml` — warstwa uniwersalna + powszechnej praktyki
- `protocol/registry/` — 5 rejestrów: wielkości fizyczne, typy czujników,
  typy urządzeń, adresy węzłów, zakresy przestrzeni nazw
- `protocol/spec.py` — wspólny loader (scalanie common + device)
- `protocol/generate.py` — generator `protocol_gen.{h,c,py}`, tryb `--check` dla CI
- `tools/validate_ecosystem.py` — 55 kontroli
- `tools/test_validator.py` — test negatywny, 14 naruszeń, wszystkie wykrywane

**Faza 2 — częściowo.** `MPCC/protocol/device.yaml` przechodzi walidację
(55/55). Generator na nim uruchomiony, wyjście zweryfikowane. **Wygenerowane
pliki celowo cofnięte** — firmware MPCC używa prefiksu `WSC_`, a generator
emituje `MPC_`; dopóki firmware nie jest zmigrowany, repo zostaje budowalne.

## Ustalenia, których nie wolno zgubić

**Bootloader jest zamrożony.** BL v1.0 pracuje w zalanym MPSWP, nie da się go
przeprogramować. Kontrakt w `MPSWP/releases/bootloader-v1.0/MANIFEST.txt`:
opcode'y 0x70–0x78, blok 512 B (nie 256 — stara dokumentacja kłamie), CRC32
zlib + CRC16 CCITT-FALSE, magic `0xB00710AD`, `BL_NODE_ID` 0x01, okno knock
250 ms, `HELLO` bez UID. Zajmuje 13 548 B z 16 384 → ~2,8 KB zapasu.

**Aktualizacja aplikacji MPSWP jest bezpieczna** — trzy niezależne drogi
odzysku (magic w SRAM2 / knock 250 ms / niepoprawna CRC). Jedyny scenariusz
bricka to zapis stron flasha 0–7. Żadna procedura ich nie tyka.

**Numery 0x0E–0x11 są spalone.** Nowe komendy uniwersalne zaczynają się od
0x12. Powód: 0x11 to `ENTER_BOOTLOADER` w MPCC profilu 0 z guardem `0xB0`;
`SET_TIME_SYNC` na tym numerze trafiałby w guard co ~256 synchronizacja.
`0x0D` = `ENTER_BOOTLOADER` jest przyjęte z MPSWP i zamrożone dla wszystkich.

**Telemetria zalanego MPSWP nie wymaga zmian** — kanały 0x01–0x06 zachowane
w globalnym rejestrze wielkości.

**Zmienia się w MPCC:** opcode'y 0x0D–0x10 → 0x80–0x83, zdarzenia 0x0A/0x0B →
0x80/0x81, kanały ADC0–6 z 0x02–0x08 → 0x20–0x26, VDDA 0x09 → 0x0B.

## Następny krok

Faza 1 do domknięcia:

1. **Wspólny bootloader** — wydzielić `bl_core/flash/can/uart` z MPSWP_BL do
   `bootloader/`, zostawić per projekt tylko `bl_board.h` (piny, `BL_NODE_ID`,
   `DEVICE_TYPE`). Protokół wire zamrożony na v1.0; v1.1 tylko dla nowych
   węzłów, przez wypełnienie wolnych bajtów `HELLO` [3], [6], [7].
2. **`host/python/mpcan/`** — wspólny kodek (frame, codec, składanie STREAM,
   obsługa profili 0/1/2). Zastępuje trzy rozjechane kopie.
3. **Dokumentacja** — `PROTOCOL_CORE.md`, `ADDRESS_PLAN.md`, `CONFORMANCE.md`,
   `BOOTLOADER.md`, `UPDATE_SEALED.md` (procedura dla zalanego modułu; krok 1 =
   `BL_OP_VERIFY` z `app_len=54520`, `crc32=0x8EDCF727` jako kontrola bajtowa
   tuż przed nadpisaniem).
4. **Podmoduł** — wpiąć `CanBusCommon` jako `common/` w repozytoriach urządzeń;
   dla LoggerPi dopisać `--recursive` do `scripts/install.sh`.

Potem Faza 2: rename `WSC_` → `MPC_` w firmware MPCC, regeneracja, kompilacja,
test na sprzęcie.

## Polecenia

```bash
python tools/validate_ecosystem.py                      # cała magistrala
python tools/validate_ecosystem.py ../MPCC/protocol/device.yaml
python tools/test_validator.py                          # test negatywny
python protocol/generate.py ../MPCC/protocol/device.yaml
python protocol/generate.py --check ...                 # CI: czy aktualne
```

## Otwarte decyzje

- Repozytorium `CanBusCommon` nie ma jeszcze remote na GitHubie — do założenia
  przed wpięciem jako podmoduł.
- `CanSensorHub` nie ma remote'a w ogóle.
- `__pycache__` jest śledzony w MPCC — do dodania w `.gitignore` przy okazji.
