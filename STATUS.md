# Stan prac — ujednolicenie protokołu CAN

> Punkt wznowienia. Aktualizować na koniec każdej sesji.
> **Ostatnia aktualizacja: 2026-09-16**

## Gdzie jesteśmy

| Faza | Zakres | Stan |
|---|---|---|
| 0 | Domknięcie stanu, tagi `pre-profile2`, archiwum obrazów | ✅ **gotowe** |
| 1 | Wspólna baza: rejestry, generator, walidator, bootloader, biblioteka hosta | ✅ **gotowe** (zostaje część dokumentacji) |
| 2 | Migracja MPCC (poligon) | 🟡 `device.yaml` gotowy; **firmware nietknięty** |
| 3 | Hosty: CanSensorHub, LoggerPi, apki PC | ⬜ nie zaczęte |
| 4 | CanGnssNode, CanGeigerProbe | ⬜ nie zaczęte |
| 5 | Aktualizacja zalanego MPSWP przez CAN | ⬜ nie zaczęte |
| 6 | Dokumentacja końcowa + upublicznienie repo | ⬜ nie zaczęte |

## Co jest gotowe i zweryfikowane

**Repozytorium** `github.com/bartkepl/CanBusCommon` — prywatne, gałąź `main`.
Wpięte jako podmoduł `common/` w MPCC. URL podany jako publiczny, więc
upublicznienie nie będzie wymagać zmian w projektach.

**Faza 0.** Tagi `pre-profile2` w pięciu repozytoriach. MPSWP: software na
`main`, hardware na `hw/pcb-2026-09`. Usunięte ryzyko krytyczne — obrazy
firmware zalanego modułu były poza kontrolą wersji; teraz w `MPSWP/releases/`
z manifestami. **Obraz wycofania potwierdzony** odczytem `GET_INFO`
(proto 1, fw 2.7, build 7, hw 1.2, Release), UID `4F001C000A50305853353120`.

**Faza 1.**

| Element | Weryfikacja |
|---|---|
| 6 rejestrów + `common.yaml` | — |
| `spec.py` — scalanie common + device | działa w układzie podmodułu i warsztatowym |
| `generate.py` → `protocol_gen.{h,c,py}` | tryb `--check` dla CI |
| `validate_ecosystem.py` | **55 kontroli** |
| `test_validator.py` | **14/14 naruszeń wykrytych** |
| `bootloader/` — wspólne źródła | preprocesor arm-none-eabi, ścieżki v1.0 i v1.1 |
| `host/python/mpcan/` | **40/40 kontroli kontraktu** |

## Ustalenia, których nie wolno zgubić

**Bootloader zamrożony.** BL v1.0 pracuje w zalanym MPSWP. Kontrakt:
opcode'y 0x70–0x78, blok **512 B** (stara dokumentacja mówiła 256 — nieprawda),
CRC32 zlib + CRC16 CCITT-FALSE, magic `0xB00710AD`, `BL_NODE_ID` 0x01, knock
250 ms, `HELLO` bez UID. Zajmuje 13 548 B z 16 384.

**Aktualizacja aplikacji MPSWP jest bezpieczna** — trzy niezależne drogi
odzysku. Jedyny brick to zapis stron 0–7; żadna procedura ich nie tyka.
Pełna procedura: [`docs/UPDATE_SEALED.md`](docs/UPDATE_SEALED.md).

**Numery 0x0E–0x11 spalone.** Nowe komendy uniwersalne od 0x12. Powód: 0x11 to
`ENTER_BOOTLOADER` w MPCC profilu 0 z guardem `0xB0`; `SET_TIME_SYNC` na tym
numerze trafiałby w guard co ~256 synchronizacja. `0x0D` = `ENTER_BOOTLOADER`
przyjęte z MPSWP i zamrożone dla wszystkich.

**Telemetria zalanego MPSWP bez zmian** — kanały 0x01–0x06 zachowane.

**Błąd knock w bootloaderze MPCC.** Wersja MPCC odpowiadała na opcode'y
aplikacyjne i liczyła je jako knock → ~1/5 startów aplikacja nie wstawała.
MPSWP to naprawił, poprawka nigdy nie wróciła. Wspólne źródło bierze wersję
z MPSWP. **MPCC wymaga przebudowy i wgrania bootloadera przez SWD.**

**Zmienia się w MPCC:** opcode'y 0x0D–0x10 → 0x80–0x83, zdarzenia 0x0A/0x0B →
0x80/0x81, kanały ADC0–6 z 0x02–0x08 → 0x20–0x26, VDDA 0x09 → 0x0B,
prefiks `WSC_` → `MPC_`.

## Następny krok — Faza 2 (MPCC)

MPCC jest poligonem: wszystko sprawdzamy tam, zanim dotkniemy zalanego MPSWP.

1. **Rename `WSC_` → `MPC_`** w firmware MPCC (mechanicznie, ~20 plików).
2. **Regeneracja** `protocol_gen.{h,c,py}` z `device.yaml`; usunięcie starego
   `protocol/protocol.yaml` i `protocol/generate.py`.
3. **Dostosowanie firmware** do zmian: nowe kanały telemetrii, `s_seq[16]` →
   `s_seq[256]` (id kanałów przekraczają 16), `GET_INFO` v2 (28 B),
   `GET_CAPABILITIES`, `CAL_LOCK`, guard na `LOAD_DEFAULTS`.
4. **Bootloader MPCC** na wspólne źródła + `bl_board.h`; przebudowa i wgranie
   przez SWD (naprawia błąd knock).
5. **Aplikacja PC MPCC** na `mpcan`.
6. Kompilacja, test na sprzęcie, archiwizacja obrazu w `releases/`.

Pozostała dokumentacja (`PROTOCOL_CORE.md`, `ADDRESS_PLAN.md`,
`CONFORMANCE.md`) — do dopisania przy Fazie 6.

## Polecenia

```bash
python tools/validate_ecosystem.py            # cała magistrala
python tools/test_validator.py                # test negatywny walidatora
python tools/test_host_codec.py               # kontrakt generator <-> kodek
python protocol/generate.py <device.yaml>     # generacja
python protocol/generate.py --check <...>     # CI: czy pliki aktualne
```

## Otwarte

- `CanSensorHub` nie ma remote'a na GitHubie.
- `__pycache__` jest śledzony w MPCC — do dodania w `.gitignore`.
- Podmoduł `common/` wpięty tylko w MPCC; pozostałe repozytoria przy swoich fazach.
- Repo prywatne — upublicznić na koniec (Faza 6).
