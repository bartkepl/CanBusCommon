#!/usr/bin/env python3
"""
Test negatywny walidatora ekosystemu.

Walidator, ktorego nikt nie widzial odrzucajacego bledna specyfikacje, jest
bezwartosciowy — zawsze przepuszcza. Ten test bierze POPRAWNA specyfikacje
urzadzenia, wprowadza do niej po jednym naruszeniu i sprawdza, ze kazde
zostalo wykryte.

Uruchomienie:
    python tools/test_validator.py [sciezka/do/device.yaml]

Domyslnie uzywa MPCC/protocol/device.yaml obok repozytorium wspolnego.
Kod wyjscia: 0 = kazde naruszenie wykryte, 1 = cos przeszlo niezauwazone.
"""
from __future__ import annotations

import pathlib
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
     "{ name: GET_OUTPUT, value: 0x80", "{ name: GET_OUTPUT, value: 0x05",
     "device-specific"),
    ("Opcode device-specific w zarezerwowanym zakresie BOOTLOADERA",
     "{ name: SET_LED,    value: 0x82", "{ name: SET_LED,    value: 0x72",
     "device-specific"),
    ("Duplikat kanalu telemetrii",
     "  - VOLTAGE_CH1   # 0x21", "  - VOLTAGE_CH0",
     "Kanaly telemetrii sa unikalne"),
    ("Kanal telemetrii spoza globalnego rejestru wielkosci",
     "  - VOLTAGE_CH1   # 0x21", "  - KANAL_NIEISTNIEJACY",
     "wczytac"),
    # Podmieniamy sama nazwe, zostawiajac komentarz — inaczej zepsulibysmy
    # skladnie YAML i test sprawdzalby cos innego niz zamierzone.
    ("Czujnik spoza globalnego rejestru typow czujnikow",
     "  - STS31_CPU  ", "  - STS31_NIEISTNIEJACY  ",
     "wczytac"),
    ("Domyslny adres wezla poza przydzielonym zakresem",
     "node_default: 0x10", "node_default: 0x42",
     "przydzielonym zakresie"),
    ("ENTER_BOOTLOADER przeniesiony z zamrozonego 0x0D",
     "enter_bootloader_opcode: 0x0D", "enter_bootloader_opcode: 0x11",
     "ENTER_BOOTLOADER"),
    ("Adres bootloadera niezgodny z rejestrem",
     "bootloader_node: 0x10", "bootloader_node: 0x11",
     "bootloadera"),
    ("Parametr device-specific w zakresie uniwersalnym",
     "{ id: 0x10, name: EN_STS31", "{ id: 0x02, name: EN_STS31",
     "device-specific"),
    ("Zdarzenie device-specific kolidujace z uniwersalnym",
     "{ name: BUTTON,         value: 0x80", "{ name: BUTTON,         value: 0x07",
     "device-specific"),
    ("Niezarejestrowany DEVICE_TYPE",
     "device_type: 0x0002", "device_type: 0x00FF",
     "rejestrze"),
    ("Nadpisanie parametru POSZERZA zakres uniwersalny (max)",
     "    max: 31", "    max: 255",
     "zaweza"),
    ("Nadpisanie parametru POSZERZA zakres uniwersalny (min)",
     "    min: 16", "    min: 0",
     "zaweza"),
    ("Nadpisanie zmienia zamrozony typ parametru",
     "    default: 16", "    default: 16\n    type: u16",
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
     "  BUTTON:", "  BUTTON_LITEROWKA:",
     "ma opisany ladunek"),
    ("Dziura w offsetach ladunku",
     "{ name: SOURCE,    offset: 2,", "{ name: SOURCE,    offset: 3,",
     "ciagle od zera"),
    ("Ladunek zdarzenia dluzszy niz ramka CAN",
     "{ name: SOURCE,    offset: 2, ctype: u8,",
     "{ name: SOURCE,    offset: 2, ctype: u8, len: 9,",
     "ramce CAN"),
    # YAML 1.1 czyta gole ON/OFF/YES/NO jako wartosci logiczne. Pulapka
    # zadzialala naprawde przy pierwszym podejsciu do tej sekcji: generator
    # wyemitowal MPC_EVT_OUTPUT_CHANGED_STATE_True.
    ("Nazwa wartosci odczytana przez YAML jako logiczna",
     '{ name: "OFF", value: 0 }', "{ name: OFF, value: 0 }",
     "sa lancuchami"),
]


def run_validator(path: pathlib.Path) -> tuple[int, str]:
    proc = subprocess.run(
        [sys.executable, str(VALIDATOR), str(path)],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    return proc.returncode, proc.stdout + proc.stderr


def main() -> int:
    device = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT.parent / "MPCC" / "protocol" / "device.yaml"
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

    print("\n" + "=" * 72)
    if missed:
        print(f" WYNIK: {len(missed)} z {len(MUTATIONS)} naruszen NIE zostalo wykrytych:")
        for m in missed:
            print(f"   - {m}")
        print("=" * 72)
        return 1
    print(f" WYNIK: wszystkie {len(MUTATIONS)} naruszen wykryte — walidator dziala")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
