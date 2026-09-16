#!/usr/bin/env python3
"""
Archiwizacja obrazu firmware wraz z wartościami wymaganymi przez bootloader.

Narzędzie przygotowuje katalog wydania: obraz binarny, Intel HEX, plik ELF oraz
szkic manifestu z długością i sumą CRC32 gotowymi do komendy BL_OP_VERIFY.

Obraz binarny wytwarzany jest z wypełnieniem przerw wartością 0xFF i dopełnieniem
do wielokrotności ośmiu bajtów. Oba kroki są konieczne:

  * bootloader programuje pamięć doubleword'ami i odrzuca długości niebędące
    wielokrotnością ośmiu zarówno w PROG_START, jak i w VERIFY;

  * między sekcjami obrazu występują przerwy wyrównujące. Format Intel HEX nie
    zawiera dla nich rekordów, a narzędzia hosta wypełniają luki wartością 0xFF;
    objcopy domyślnie wypełnia je zerami. Bez jawnego --gap-fill ten sam firmware
    dawałby różną zawartość pamięci i różną sumę CRC zależnie od tego, który plik
    wskazano narzędziu flashującemu.

Wartość 0xFF odpowiada zawartości skasowanej pamięci, dzięki czemu zawartość
flasha po zaprogramowaniu jest identyczna z obrazem, nad którym policzono CRC.

Użycie:
    python tools/archive_release.py <plik.elf> --out <katalog-wydania>
    python tools/archive_release.py <plik.elf> --out <...> --check-only
"""
from __future__ import annotations

import argparse
import hashlib
import pathlib
import re
import shutil
import subprocess
import sys
import zlib

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

APP_BASE = 0x08004000
NVM_BASE = 0x0803F800
APP_MAX = NVM_BASE - APP_BASE
DOUBLEWORD = 8
BLOCK_SIZE = 512
GAP_FILL = 0xFF


def find_objcopy() -> str:
    for name in ("arm-none-eabi-objcopy",):
        found = shutil.which(name)
        if found:
            return found
    for candidate in (
        r"C:\Program Files (x86)\Proteus_Toolchain_Pakage\bin\arm-none-eabi-objcopy.exe",
    ):
        if pathlib.Path(candidate).is_file():
            return candidate
    raise SystemExit(
        "Nie znaleziono arm-none-eabi-objcopy. Dodaj katalog toolchaina do PATH."
    )


def pad_to_doubleword(data: bytes) -> bytes:
    remainder = len(data) % DOUBLEWORD
    if remainder == 0:
        return data
    return data + bytes([GAP_FILL]) * (DOUBLEWORD - remainder)


def parse_intel_hex(path: pathlib.Path) -> tuple[int, bytes]:
    """Odtwarza obraz z pliku Intel HEX. Luki wypełnia tak, jak robią to hosty."""
    memory: dict[int, int] = {}
    base = 0
    for line in path.read_text().splitlines():
        if not line.startswith(":"):
            continue
        record = bytes.fromhex(line[1:])
        count, offset, rtype = record[0], int.from_bytes(record[1:3], "big"), record[3]
        payload = record[4:4 + count]
        if rtype == 0x04:
            base = int.from_bytes(payload, "big") << 16
        elif rtype == 0x02:
            base = int.from_bytes(payload, "big") << 4
        elif rtype == 0x00:
            for i, value in enumerate(payload):
                memory[base + offset + i] = value
    if not memory:
        raise SystemExit(f"{path}: brak rekordów danych.")
    low, high = min(memory), max(memory)
    image = bytes(memory.get(a, GAP_FILL) for a in range(low, high + 1))
    return low, image


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("elf", type=pathlib.Path, help="plik ELF z katalogu Release")
    ap.add_argument("--out", type=pathlib.Path, required=True,
                    help="katalog wydania, np. releases/app-v3.0-build8")
    ap.add_argument("--check-only", action="store_true",
                    help="tylko wylicz i sprawdź, bez zapisywania katalogu wydania")
    args = ap.parse_args()

    if not args.elf.is_file():
        raise SystemExit(f"Brak pliku: {args.elf}")

    print("=" * 72)
    print(" Archiwizacja obrazu firmware")
    print("=" * 72)
    print(f"\nŹródło: {args.elf}")

    objcopy = find_objcopy()
    work_bin = args.elf.with_suffix(".bin")
    subprocess.run([objcopy, "-O", "binary", "--gap-fill", hex(GAP_FILL),
                    str(args.elf), str(work_bin)], check=True)

    raw = work_bin.read_bytes()
    image = pad_to_doubleword(raw)
    padding = len(image) - len(raw)

    problems: list[str] = []

    # Kontrola krzyżowa z plikiem HEX: obie postacie muszą opisywać tę samą
    # zawartość pamięci, inaczej wynik flashowania zależałby od wyboru formatu.
    hex_path = args.elf.with_suffix(".hex")
    if hex_path.is_file():
        low, hex_image = parse_intel_hex(hex_path)
        hex_image = pad_to_doubleword(hex_image)
        if low != APP_BASE:
            problems.append(f"Plik HEX zaczyna się pod 0x{low:08X}, oczekiwano 0x{APP_BASE:08X}.")
        if hex_image != image:
            problems.append("Obrazy odtworzone z .bin i z .hex różnią się zawartością.")
        else:
            print("Obrazy z .bin i .hex identyczne bajt w bajt.")
    else:
        print("Brak pliku .hex — pominięto kontrolę krzyżową formatów.")

    if len(image) % DOUBLEWORD:
        problems.append("Długość obrazu nie jest wielokrotnością ośmiu bajtów.")
    if len(image) > APP_MAX:
        problems.append(f"Obraz {len(image)} B przekracza slot aplikacji {APP_MAX} B.")
    if len(image) == 0:
        problems.append("Obraz jest pusty.")

    stack = int.from_bytes(image[0:4], "little")
    entry = int.from_bytes(image[4:8], "little")
    if not APP_BASE <= entry < NVM_BASE:
        problems.append(f"Wektor startowy 0x{entry:08X} leży poza obszarem aplikacji.")

    crc = zlib.crc32(image) & 0xFFFFFFFF

    print(f"\nDługość surowa      : {len(raw)} B")
    print(f"Dopełnienie         : {padding} B wartością 0x{GAP_FILL:02X}")
    print(f"Wektor startowy     : SP = 0x{stack:08X}, PC = 0x{entry:08X}")
    print(f"Zajętość slotu      : {len(image) / APP_MAX * 100:.1f} % z {APP_MAX} B")
    print(f"Bloków po {BLOCK_SIZE} B      : {-(-len(image) // BLOCK_SIZE)}")
    print("\nWartości do BL_OP_VERIFY:")
    print(f"  app_len   = {len(image)}   (0x{len(image):X})")
    print(f"  app_crc32 = 0x{crc:08X}")

    if problems:
        print("\n" + "=" * 72)
        print(" OBRAZ ODRZUCONY:")
        for p in problems:
            print(f"   - {p}")
        print("=" * 72)
        return 1

    if args.check_only:
        print("\nTryb kontrolny — katalog wydania nie został utworzony.")
        return 0

    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    work_bin.write_bytes(image)
    for suffix in (".bin", ".hex", ".elf"):
        src = args.elf.with_suffix(suffix)
        if src.is_file():
            shutil.copy2(src, out / src.name)

    print(f"\nKatalog wydania: {out}")
    for f in sorted(out.iterdir()):
        if f.suffix in (".bin", ".hex", ".elf"):
            print(f"  {f.name:32s} {f.stat().st_size:>8} B  {sha256(f)}")

    manifest = out / "MANIFEST.txt"
    if manifest.exists():
        # Artefakty zostaly wlasnie nadpisane. Manifest opisujacy inny obraz
        # tworzylby katalog, w ktorym podane app_len i app_crc32 nie odpowiadaja
        # zawartemu plikowi - a sa to wartosci uzywane przy wycofywaniu wersji.
        text = manifest.read_text(encoding="utf-8", errors="replace")
        recorded = re.search(r"app_crc32\s*=\s*0x([0-9A-Fa-f]{8})", text)
        if recorded and int(recorded.group(1), 16) != crc:
            print("\n" + "=" * 72)
            print(" ROZBIEZNOSC: istniejacy MANIFEST.txt opisuje inny obraz")
            print("=" * 72)
            print(f"   manifest : app_crc32 = 0x{int(recorded.group(1), 16):08X}")
            print(f"   obraz    : app_crc32 = 0x{crc:08X}")
            print("\n Artefakty w katalogu zostaly nadpisane, wiec manifest opisuje teraz")
            print(" nieistniejacy juz obraz. Wartosci app_len i app_crc32 sluza do")
            print(" weryfikacji przy wycofywaniu wersji, wiec taka rozbieznosc jest")
            print(" grozna. Zaktualizuj manifest albo uzyj osobnego katalogu wydania.")
            print("=" * 72)
            return 1
        print(f"\n{manifest.name} opisuje ten sam obraz — pozostawiony bez zmian.")
    else:
        manifest.write_text(
            "===============================================================================\n"
            " Obraz aplikacji\n"
            "===============================================================================\n"
            " Wersja firmware : UZUPELNIC\n"
            " Build revision  : UZUPELNIC\n"
            " Commit zrodla   : UZUPELNIC\n\n"
            "-------------------------------------------------------------------------------\n"
            " WARTOSCI DO BL_OP_VERIFY\n"
            "-------------------------------------------------------------------------------\n"
            f"   app_len   = {len(image)}      (0x{len(image):X})\n"
            f"   app_crc32 = 0x{crc:08X}\n\n"
            " Obraz wytworzono z wypelnieniem przerw 0xFF i dopelnieniem do wielokrotnosci\n"
            " osmiu bajtow; postacie .bin i .hex opisuja identyczna zawartosc pamieci.\n\n"
            " SHA-256:\n" + "".join(
                f"   {f.name:24s} {sha256(f)}\n"
                for f in sorted(out.iterdir()) if f.suffix in (".bin", ".hex", ".elf"))
            + "\n-------------------------------------------------------------------------------\n"
              " STATUS WERYFIKACJI:  [ ] niewykonana\n"
              "-------------------------------------------------------------------------------\n",
            encoding="utf-8", newline="\n")
        print(f"\nUtworzono szkic {manifest.name} — uzupełnij pola oznaczone UZUPELNIC.")

    print("\nObraz nie został jeszcze wgrany. Po wgraniu odnotuj wynik w manifeście.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
