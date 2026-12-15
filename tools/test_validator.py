#!/usr/bin/env python3
"""
Test negatywny walidatora ekosystemu.

Walidator, ktorego nikt nie widzial odrzucajacego bledna specyfikacje, jest
bezwartosciowy — zawsze przepuszcza. Ten test bierze POPRAWNA specyfikacje
urzadzenia, wprowadza do niej po jednym naruszeniu i sprawdza, ze kazde
zostalo wykryte.

Uruchomienie:
    python tools/test_validator.py [sciezka/do/device.yaml]

Domyslnie uzywa przykladowej specyfikacji examples/CanGeigerProbe/protocol/
device.yaml (kopia publicznej specyfikacji sondy) — repozytorium wspolne
wystarcza samo. Mutacje sa dobrane do tej specyfikacji.
Kod wyjscia: 0 = kazde naruszenie wykryte, 1 = cos przeszlo niezauwazone.
"""
from __future__ import annotations

import pathlib
import shutil
import subprocess
import sys
import tempfile

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
VALIDATOR = ROOT / "tools" / "validate_ecosystem.py"

# Kazde naruszenie opisuje realny blad, ktory moglby trafic na magistrale.
# (etykieta, podmiana w tekscie device.yaml, oczekiwany fragment komunikatu)
MUTATIONS: list[tuple[str, str, str, str]] = [
    ("Opcode device-specific w zakresie uniwersalnym",
     "{ name: RESET_DOSE,      value: 0x80", "{ name: RESET_DOSE,      value: 0x05",
     "device-specific"),
    ("Opcode device-specific w zarezerwowanym zakresie BOOTLOADERA",
     "{ name: READ_RAW_COUNTS, value: 0x81", "{ name: READ_RAW_COUNTS, value: 0x72",
     "device-specific"),
    ("Duplikat kanalu telemetrii",
     "  - TUBE_HV         # 0x43", "  - CPM",
     "Kanaly telemetrii sa unikalne"),
    ("Kanal telemetrii spoza globalnego rejestru wielkosci",
     "  - TUBE_HV         # 0x43", "  - KANAL_NIEISTNIEJACY",
     "wczytac"),
    # Podmieniamy sama nazwe, zostawiajac komentarz — inaczej zepsulibysmy
    # skladnie YAML i test sprawdzalby cos innego niz zamierzone.
    ("Czujnik spoza globalnego rejestru typow czujnikow",
     "  - HV_MONITOR    ", "  - HV_NIEISTNIEJACY    ",
     "wczytac"),
    ("Domyslny adres wezla poza przydzielonym zakresem",
     "node_default: 0x30", "node_default: 0x42",
     "przydzielonym zakresie"),
    ("ENTER_BOOTLOADER przeniesiony z zamrozonego 0x0D",
     "enter_bootloader_opcode: 0x0D", "enter_bootloader_opcode: 0x11",
     "ENTER_BOOTLOADER"),
    ("Adres bootloadera niezgodny z rejestrem",
     "bootloader_node: 0x30", "bootloader_node: 0x31",
     "bootloadera"),
    ("Parametr device-specific w zakresie uniwersalnym",
     "{ id: 0x10, name: TUBE_TYPE", "{ id: 0x02, name: TUBE_TYPE",
     "device-specific"),
    # Zgloszenie CanGeigerProbe 2026-12-13: granica spoza typu trafia do
    # tablicy C po cichu jako inna liczba i parametr przestaje dac sie zapisac.
    ("Granica parametru spoza zakresu typu",
     "name: TUBE_TYPE, type: u8, access: rw, storage: nv, min: 0, max: 1,",
     "name: TUBE_TYPE, type: u8, access: rw, storage: nv, min: 0, max: 300,",
     "mieszcza sie w typie"),
    ("Wartosc domyslna parametru poza [min, max]",
     "name: TUBE_TYPE, type: u8, access: rw, storage: nv, min: 0, max: 1, default: 0,",
     "name: TUBE_TYPE, type: u8, access: rw, storage: nv, min: 0, max: 1, default: 2,",
     "min <= default <= max"),
    # Rewizja 2.2 (ADR 0010): kalibracja w wezle.
    ("Zdolnosc CAL_POINT bez torow kalibrowanych",
     "calibration_channels:\n  - { quantity: SUPPLY_VOLTAGE,",
     "calibration_channels: []\nusuniete:\n  - { quantity: SUPPLY_VOLTAGE,",
     "calibration_channels"),
    ("Parametr CAL_DATE bez zdolnosci CAL_POINT",
     "    - CAL_POINT\n", "",
     "wymaga zdolnosci CAL_POINT"),
    ("Zdarzenie device-specific kolidujace z uniwersalnym",
     "{ name: DOSE_ALARM, value: 0x80", "{ name: DOSE_ALARM, value: 0x07",
     "device-specific"),
    ("Niezarejestrowany DEVICE_TYPE",
     "device_type: 0x0004", "device_type: 0x00FF",
     "rejestrze"),
    ("Nadpisanie parametru POSZERZA zakres uniwersalny (max)",
     "    max: 63", "    max: 255",
     "zaweza"),
    ("Nadpisanie parametru POSZERZA zakres uniwersalny (min)",
     "    min: 48", "    min: 0",
     "zaweza"),
    ("Nadpisanie zmienia zamrozony typ parametru",
     "    default: 48", "    type: u16\n    default: 48",
     "zaweza"),

    # --- uklady ladunkow zdarzen (od 2026-09-23) --------------------------
    ("Pole odeslane przez warstwe wspolna bez bitow w device.yaml",
     "  BOOT.POST_MASK:", "  BOOT.POST_MASK_LITEROWKA:",
     "odeslane przez warstwe wspolna"),
    ("Bity opisane dla pola, ktorego warstwa wspolna nie odsyla",
     "  BOOT.POST_MASK:",
     "  HEARTBEAT.FLAGS:\n    - { name: X, bit: 0 }\n  BOOT.POST_MASK:",
     "wylacznie pola odeslane"),
    ("Bit poza szerokoscia pola",
     "{ name: CLOCK, bit: 3,", "{ name: CLOCK, bit: 9,",
     "poza polem"),
    ("Powtorzony numer bitu",
     "{ name: CPU,   bit: 2,", "{ name: CPU,   bit: 1,",
     "powtorzone bity"),
    ("Zdarzenie wlasne bez opisanego ladunku",
     "  DOSE_ALARM:\n", "  DOSE_ALARM_LITEROWKA:\n",
     "ma opisany ladunek"),
    ("Dziura w offsetach ladunku",
     "{ name: VALUE, offset: 2,", "{ name: VALUE, offset: 3,",
     "ciagle od zera"),
    ("Ladunek zdarzenia dluzszy niz ramka CAN",
     "{ name: HV_MEAS, offset: 1, ctype: u16,",
     "{ name: HV_MEAS, offset: 1, ctype: u8, len: 9,",
     "ramce CAN"),
    # YAML 1.1 czyta gole ON/OFF/YES/NO jako wartosci logiczne. Pulapka
    # zadzialala naprawde przy pierwszym podejsciu do tej sekcji: generator
    # wyemitowal MPC_EVT_OUTPUT_CHANGED_STATE_True.
    ("Nazwa wartosci odczytana przez YAML jako logiczna",
     "{ name: CLEARED,  value: 0,", "{ name: NO,  value: 0,",
     "sa lancuchami"),

    # --- wspolna os czasu (rewizja 2.1, ADR 0007) -------------------------
    ("Wzorzec czasu bez parametrow TIME_SYNC_PERIOD i TIME_HOLDOVER",
     "    - TELEMETRY\n", "    - TELEMETRY\n    - TIME_SOURCE\n",
     "warunkowane zdolnoscia"),
    ("Parametr wzorca czasu na wezle, ktory wzorcem nie jest",
     "    - MEASURE_PERIOD\n", "    - MEASURE_PERIOD\n    - TIME_SYNC_PERIOD\n",
     "warunkowane zdolnoscia"),
    ("Synchronizacja precyzyjna bez zgrubnej",
     "    - TIME_SYNC\n", "    - TIME_SYNC_PRECISE\n",
     "TIME_SYNC_PRECISE deklarowane wraz z TIME_SYNC"),
]

# Naruszenia WARSTWY WSPOLNEJ. Walidator czyta common.yaml i bl.h z wlasnego
# repozytorium, wiec mutacja dzieje sie na kopii tego repozytorium w katalogu
# tymczasowym: (etykieta, plik wzgledem korzenia, podmiana, oczekiwany komunikat).
COMMON_MUTATIONS: list[tuple[str, str, str, str, str]] = [
    ("SET_TIME_SYNC: sekundy przestaja byc u32 pod offsetem 0",
     "protocol/common.yaml",
     "{ name: UNIX,    offset: 0, ctype: u32, desc: \"Sekundy UTC",
     "{ name: UNIX,    offset: 0, ctype: i32, desc: \"Sekundy UTC",
     "zamrozony prefiks"),
    ("Pole starsze za polem dopisanym w nowszej rewizji",
     "protocol/common.yaml",
     "{ name: UNIX,    offset: 0, ctype: u32,",
     "{ name: UNIX,    offset: 0, ctype: u32, since: \"2.1\",",
     "dopisane wylacznie na koncu"),
    ("Uklad zegara GET_TIME/SET_TIME dluzszy niz 7 B",
     "protocol/common.yaml",
     "{ name: WDAY,  offset: 6, ctype: u8,",
     "{ name: WDAY,  offset: 6, ctype: u16,",
     "ma 7 B"),
    ("Minimalna dlugosc SET_TIME_SYNC niezgodna z wezlami sprzed 2.1",
     "protocol/common.yaml",
     "legacy_min_len: 4 ", "legacy_min_len: 6 ",
     "legacy_min_len"),
    ("Wycofany opcode bootloadera przywrocony do sluzby w standardzie",
     "protocol/common.yaml",
     "{ value: 0x78, name: PROG_BLOCK, status: retired,",
     "{ value: 0x78, name: PROG_BLOCK, status: in_service,",
     "zgodny z bootloader_opcodes"),
    ("Wycofany opcode bootloadera wraca do zrodel bl.h",
     "platforms/st/stm32l4/bootloader/bl.h",
     "    BL_OP_GO         = 0x76u,",
     "    BL_OP_GO         = 0x76u,\n    BL_OP_PROG_BLOCK = 0x78u,",
     "zgodny z bootloader_opcodes"),
    ("Zdarzenie powszechnej praktyki w zakresie uniwersalnym",
     "protocol/common.yaml",
     "{ name: TIME_SYNC,      value: 0x20,", "{ name: TIME_SYNC,      value: 0x10,",
     "Zdarzenia powszechnej praktyki w"),
    ("Zdarzenie warstwy wspolnej bez ukladu ladunku",
     "protocol/common.yaml",
     "  TIME_FOLLOW_UP:\n", "  TIME_FOLLOW_UP_LITEROWKA:\n",
     "rozstrzygniety uklad ladunku"),
    ("Pole obowiazkowe za polem opcjonalnym",
     "protocol/common.yaml",
     "  - { name: POINT, offset: 0, ctype: u8,",
     "  - { name: POINT, offset: 0, ctype: u8, optional: true,",
     "Pola opcjonalne"),
    ("Pole 'capability' wskazuje nieistniejaca zdolnosc",
     "protocol/common.yaml",
     "capability: TIME_SYNC, layout: time_sync_layout",
     "capability: TIME_SYNK, layout: time_sync_layout",
     "wskazuje zdefiniowana"),
]


def run_validator(path: pathlib.Path, validator: pathlib.Path = VALIDATOR) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(validator), str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    device = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT / "examples" / "CanGeigerProbe" / "protocol" / "device.yaml"
    if not device.is_file():
        print(f"Brak wzorcowej specyfikacji: {device}")
        return 1

    source = device.read_text(encoding="utf-8")

    print("=" * 72)
    print(" Test negatywny walidatora — czy wykrywa wprowadzone naruszenia")
    print("=" * 72)
    print(f"\nSpecyfikacja wzorcowa: {device}")

    rc, _ = run_validator(device)
    if rc != 0:
        print("\nBLAD: wzorcowa specyfikacja NIE przechodzi walidacji.")
        print("Test negatywny nie ma sensu, dopoki punkt wyjscia jest niepoprawny.")
        return 1
    print("Punkt wyjscia przechodzi walidacje — mozna wprowadzac naruszenia.\n")

    missed: list[str] = []
    with tempfile.TemporaryDirectory() as tmp:
        probe = pathlib.Path(tmp) / "device.yaml"
        for label, old, new, expect in MUTATIONS:
            if old not in source:
                print(f"  [POMIN] {label}")
                print(f"          wzorzec nieobecny w specyfikacji: {old!r}")
                missed.append(label + " (wzorzec nieobecny)")
                continue

            probe.write_text(source.replace(old, new, 1), encoding="utf-8")
            rc, out = run_validator(probe)

            if rc == 0:
                print(f"  [PRZEOCZONE] {label}")
                missed.append(label)
            elif expect.lower() not in out.lower():
                # Wykryte, ale z innego powodu niz zamierzony — regula, ktora
                # miala tego pilnowac, moze byc martwa.
                print(f"  [ INNY ] {label}")
                print(f"          odrzucone, ale bez komunikatu o {expect!r}")
                missed.append(label + " (wykryte z innego powodu)")
            else:
                print(f"  [WYKRYTE] {label}")

    # --- naruszenia warstwy wspolnej, na kopii repozytorium ----------------
    print("\nNaruszenia warstwy wspolnej (kopia repozytorium w katalogu tymczasowym)")
    with tempfile.TemporaryDirectory() as tmp:
        kopia = pathlib.Path(tmp) / "CanBusCommon"
        for sub in ("protocol", "platforms/st/stm32l4/bootloader"):
            shutil.copytree(ROOT / sub, kopia / sub,
                            ignore=shutil.ignore_patterns("__pycache__"))
        (kopia / "tools").mkdir()
        shutil.copy2(VALIDATOR, kopia / "tools" / VALIDATOR.name)
        oryginaly = {rel: (kopia / rel).read_text(encoding="utf-8")
                     for rel in {m[1] for m in COMMON_MUTATIONS}}

        rc, out = run_validator(device, kopia / "tools" / VALIDATOR.name)
        if rc != 0:
            print("  BLAD: niezmieniona kopia warstwy wspolnej nie przechodzi walidacji")
            missed.append("kopia warstwy wspolnej (punkt wyjscia)")
        for label, rel, old, new, expect in COMMON_MUTATIONS:
            src = oryginaly[rel]
            if old not in src:
                print(f"  [POMIN] {label}")
                print(f"          wzorzec nieobecny w {rel}: {old!r}")
                missed.append(label + " (wzorzec nieobecny)")
                continue
            (kopia / rel).write_text(src.replace(old, new, 1), encoding="utf-8")
            rc, out = run_validator(device, kopia / "tools" / VALIDATOR.name)
            (kopia / rel).write_text(src, encoding="utf-8")
            if rc == 0:
                print(f"  [PRZEOCZONE] {label}")
                missed.append(label)
            elif expect.lower() not in out.lower():
                print(f"  [ INNY ] {label}")
                print(f"          odrzucone, ale bez komunikatu o {expect!r}")
                missed.append(label + " (wykryte z innego powodu)")
            else:
                print(f"  [WYKRYTE] {label}")

    total = len(MUTATIONS) + len(COMMON_MUTATIONS)
    print("\n" + "=" * 72)
    if missed:
        print(f" WYNIK: {len(missed)} z {total} naruszen NIE zostalo wykrytych:")
        for m in missed:
            print(f"   - {m}")
        print("=" * 72)
        return 1
    print(f" WYNIK: wszystkie {total} naruszen wykryte — walidator dziala")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
