#!/usr/bin/env python3
"""
Testy wspolnych modulow firmware realizacji STM32L4
(CanBusCommon/platforms/st/stm32l4/firmware, ADR 0011 i 0012).

1. Testy na PC: moduly niezalezne od HAL (wsc_config, wsc_sched, wsc_timesync,
   wsc_cal) kompilowane gcc hosta z -Wall -Wextra -Werror i uruchamiane;
   wsc_can na atrapie HAL (platforms/st/stm32l4/firmware/tests/can).
   protocol_gen.h powstaje z firmware/tests/protocol/device.yaml (w katalogu platformy) w katalogu
   tymczasowym. Kompilator: `gcc` z PATH, a na Windows bez niego — `wsl gcc`.
2. Kompilacja krzyzowa (bez linkowania) WSZYSTKICH modulow arm-none-eabi-gcc
   z naglowkami HAL STM32L4 — sprawdza, ze moduly zalezne od HAL budują sie
   czysto. Sterowniki: zmienna WSC_HAL_PROJECT (katalog projektu CubeIDE
   z Core/Inc/main.h i Drivers/), domyslnie ../MPCC/firmware/MPCC obok
   repozytorium. Brak kompilatora albo sterownikow = krok pominiety
   z komunikatem, nie blad.

Uruchomienie:
    python platforms/st/stm32l4/tools/test_firmware.py
Kod wyjscia: 0 = wszystko przeszlo (kroki pominiete nie sa bledem).
"""
from __future__ import annotations

import os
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

# Realizacja STM32L4 (ADR 0012): platforms/st/stm32l4/tools/ -> korzen repozytorium.
PLATFORM = pathlib.Path(__file__).resolve().parent.parent
ROOT = PLATFORM.parents[2]
FW = PLATFORM / "firmware"
PC_SOURCES = ["wsc_config.c", "wsc_sched.c", "wsc_timesync.c", "wsc_cal.c"]
CFLAGS = ["-std=c11", "-Wall", "-Wextra", "-Werror", "-Wshadow",
          "-Wdouble-promotion"]


def _wsl_path(p: pathlib.Path) -> str:
    s = str(p.resolve()).replace("\\", "/")
    if len(s) > 1 and s[1] == ":":
        return f"/mnt/{s[0].lower()}{s[2:]}"
    return s


def _host_gcc() -> tuple[list[str], callable] | None:
    if shutil.which("gcc"):
        return ["gcc"], str
    if os.name == "nt" and shutil.which("wsl"):
        r = subprocess.run(["wsl", "-e", "gcc", "--version"], capture_output=True)
        if r.returncode == 0:
            return ["wsl", "-e", "gcc"], _wsl_path
    return None


def generate(tmp: pathlib.Path) -> pathlib.Path:
    proto = tmp / "protocol"
    proto.mkdir(parents=True)
    shutil.copy(FW / "tests" / "protocol" / "device.yaml", proto / "device.yaml")
    r = subprocess.run([sys.executable, str(ROOT / "protocol" / "generate.py"),
                        str(proto / "device.yaml")],
                       capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        print(r.stdout + r.stderr)
        raise SystemExit("generacja protocol_gen nie powiodla sie")
    return tmp / "out"


def pc_tests(gen: pathlib.Path, tmp: pathlib.Path) -> bool:
    print("1. Testy na PC (moduly niezalezne od HAL)")
    found = _host_gcc()
    if found is None:
        print("   [POMIN] brak gcc hosta (ani w PATH, ani w WSL)")
        return True
    cc, conv = found
    exe = tmp / "fwtest"
    cmd = (cc + CFLAGS
           + ["-I", conv(FW / "Inc"), "-I", conv(gen), "-I", conv(FW / "tests")]
           + [conv(FW / "Src" / s) for s in PC_SOURCES]
           + [conv(gen / "protocol_gen.c"), conv(FW / "tests" / "test_main.c"),
              "-lm", "-o", conv(exe)])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        print(r.stdout + r.stderr)
        print("   [FAIL] kompilacja testow")
        return False
    run = (["wsl", "-e", conv(exe)] if cc[0] == "wsl" else [str(exe)])
    r = subprocess.run(run, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    print(r.stdout.rstrip())
    ok = r.returncode == 0

    # wsc_can na atrapie HAL (platforms/st/stm32l4/firmware/tests/can): tryb "sam na magistrali"
    # (ADR 0013). wsc_port.h testu nie zna nowych makr — sprawdza tez wartosci
    # domyslne dla wezlow z dotychczasowym wsc_port.h.
    can = FW / "tests" / "can"
    exe2 = tmp / "fwtest_can"
    cmd = (cc + CFLAGS
           + ["-I", conv(can), "-I", conv(FW / "Inc"),
              conv(FW / "Src" / "wsc_can.c"), conv(can / "test_can.c"),
              "-o", conv(exe2)])
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    if r.returncode != 0:
        print(r.stdout + r.stderr)
        print("   [FAIL] kompilacja testu wsc_can")
        return False
    run = (["wsl", "-e", conv(exe2)] if cc[0] == "wsl" else [str(exe2)])
    r = subprocess.run(run, capture_output=True, text=True, encoding="utf-8",
                       errors="replace")
    print(r.stdout.rstrip())
    return ok and r.returncode == 0


def cross_compile(gen: pathlib.Path, tmp: pathlib.Path) -> bool:
    print("\n2. Kompilacja krzyzowa wszystkich modulow (arm-none-eabi-gcc, HAL STM32L4)")
    arm = os.environ.get("ARM_GCC") or shutil.which("arm-none-eabi-gcc")
    if not arm:
        print("   [POMIN] brak arm-none-eabi-gcc (PATH albo zmienna ARM_GCC)")
        return True
    proj = pathlib.Path(os.environ.get(
        "WSC_HAL_PROJECT", ROOT.parent / "MPCC" / "firmware" / "MPCC"))
    drv = proj / "Drivers"
    if not (proj / "Core" / "Inc" / "main.h").is_file() or not drv.is_dir():
        print(f"   [POMIN] brak projektu z HAL: {proj} (zmienna WSC_HAL_PROJECT)")
        return True
    port = tmp / "port"
    port.mkdir()
    shutil.copy(FW / "wsc_port.h.template", port / "wsc_port.h")
    inc = ["-I", str(FW / "Inc"), "-I", str(gen), "-I", str(port),
           "-I", str(proj / "Core" / "Inc"),
           "-I", str(drv / "STM32L4xx_HAL_Driver" / "Inc"),
           "-I", str(drv / "CMSIS" / "Device" / "ST" / "STM32L4xx" / "Include"),
           "-I", str(drv / "CMSIS" / "Include")]
    flags = ["-mcpu=cortex-m4", "-mthumb", "-mfloat-abi=hard", "-mfpu=fpv4-sp-d16",
             "-std=gnu11", "-O2", "-Wall", "-Wextra", "-DUSE_HAL_DRIVER",
             "-DSTM32L432xx"]
    ok = True
    for src in sorted((FW / "Src").glob("*.c")):
        r = subprocess.run([arm] + flags + inc + ["-c", str(src), "-o",
                                                  str(tmp / (src.stem + ".o"))],
                           capture_output=True, text=True, encoding="utf-8",
                           errors="replace")
        out = (r.stdout + r.stderr).strip()
        if r.returncode != 0 or out:
            ok = False
            print(f"  [FAIL] {src.name}")
            print("         " + out.replace("\n", "\n         "))
        else:
            print(f"  [ OK ] {src.name} — bez ostrzezen")
    return ok


def main() -> int:
    print("=" * 72)
    print(" Testy modulow firmware — CanBusCommon/platforms/st/stm32l4")
    print("=" * 72)
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        gen = generate(tmp)
        ok_pc = pc_tests(gen, tmp)
        ok_x = cross_compile(gen, tmp)
    print("\n" + "=" * 72)
    ok = ok_pc and ok_x
    print(" WYNIK: " + ("wszystko przeszlo" if ok else "NIEPOWODZENIE"))
    print("=" * 72)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
