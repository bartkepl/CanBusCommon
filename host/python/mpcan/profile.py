"""
Rozpoznawanie profilu wezla i zgodnosc wsteczna.

Na jednej magistrali moga pracowac jednoczesnie wezly sprzed ujednolicenia
i po nim. Host musi umiec obsluzyc oba, bo zalanego MPSWP nie da sie
zaktualizowac "na zawolanie", a niezmigrowany MPCC moze jeszcze lezec w szufladzie.

Profil rozpoznaje sie po DLUGOSCI odpowiedzi GET_INFO — pola [0:20] sa
zamrozone i zgodne wstecz, wiec sama tresc nie wystarczy do rozroznienia:

    4 B  -> profil 0   MPCC sprzed ujednolicenia
    21 B -> profil 1   MPSWP sprzed ujednolicenia
    28 B -> profil 2   pelna zgodnosc ze wspolna baza

Wezel profilu 2 podaje numer wprost w polu PROFILE_VERSION — wtedy ufamy jemu,
a dlugosc sluzy tylko jako zabezpieczenie.
"""
from __future__ import annotations

from typing import Any

PROFILE_LEGACY_MPCC = 0
PROFILE_LEGACY_MPSWP = 1
PROFILE_COMMON = 2

_INFO_LEN_TO_PROFILE = {4: PROFILE_LEGACY_MPCC, 21: PROFILE_LEGACY_MPSWP,
                        28: PROFILE_COMMON}


def detect_profile(info_payload: bytes, declared: int | None = None) -> int:
    """Profil wezla na podstawie odpowiedzi GET_INFO.

    `declared` to pole PROFILE_VERSION, jesli wezel je podal. Ma pierwszenstwo:
    wezel wie o sobie wiecej niz my zgadujemy z dlugosci.
    """
    if declared is not None and declared >= PROFILE_COMMON:
        return int(declared)
    n = len(info_payload)
    if n in _INFO_LEN_TO_PROFILE:
        return _INFO_LEN_TO_PROFILE[n]
    # Nieznana dlugosc: przypisz najblizszy nizszy znany profil. Zaniżenie jest
    # bezpieczne — host uzyje ostrozniejszych zalozen, zamiast siegac po pola,
    # ktorych moze nie byc.
    for length in sorted(_INFO_LEN_TO_PROFILE, reverse=True):
        if n >= length:
            return _INFO_LEN_TO_PROFILE[length]
    return PROFILE_LEGACY_MPCC


def is_legacy(profile: int) -> bool:
    return profile < PROFILE_COMMON


def opcode_name(proto: Any, profile: int, device: str, opcode: int) -> str | None:
    """Nazwa opcode'u tak, jak rozumie go wezel w danym profilu.

    Dla profilu 2 uzywa biezacej tablicy. Dla 0/1 siega do mapy zgodnosci
    wstecznej — inaczej 0x0E z niezmigrowanego MPSWP zostalby pokazany jako
    komenda, ktora ten wezel wcale nie zna.
    """
    if profile >= PROFILE_COMMON:
        try:
            return proto.ReqOp(opcode).name
        except (ValueError, TypeError):
            return None
    entry = proto.LEGACY_OPCODES.get((profile, device, opcode))
    return entry[0] if entry else None


def event_name(proto: Any, profile: int, device: str, code: int) -> str | None:
    """Nazwa kodu zdarzenia w danym profilu.

    Wazniejsze niz przy opcode'ach: zdarzenia sa asynchroniczne, wiec moga
    dotrzec, zanim host wykona GET_INFO na tym wezle. Jesli profil jest jeszcze
    nieznany, lepiej pokazac surowy kod niz nazwe z niewlasciwej epoki.
    """
    if profile >= PROFILE_COMMON:
        try:
            return proto.EventCode(code).name
        except (ValueError, TypeError):
            return None
    entry = proto.LEGACY_EVENTS.get((profile, device, code))
    return entry[0] if entry else None


def current_opcode_for(proto: Any, profile: int, device: str, legacy_opcode: int) -> int | None:
    """Gdzie dana komenda mieszka DZIS, jesli w starym profilu byla gdzie indziej."""
    entry = proto.LEGACY_OPCODES.get((profile, device, legacy_opcode))
    return entry[1] if entry else None


def enter_bootloader_opcode(proto: Any, profile: int, device: str) -> int:
    """Opcode wejscia w bootloader wlasciwy dla profilu wezla.

    Ma znaczenie praktyczne przy migracji: niezmigrowany MPCC slucha na 0x11,
    zmigrowany i MPSWP na uniwersalnym 0x0D. Wyslanie pod zly numer po prostu
    nic nie da — ale wtedy nie da sie wgrac nowego firmware.
    """
    if profile >= PROFILE_COMMON:
        return int(proto.ReqOp.ENTER_BOOTLOADER)
    for (prof, dev, value), (name, moved) in proto.LEGACY_OPCODES.items():
        if prof == profile and dev == device and name == "ENTER_BOOTLOADER":
            return value
    return int(proto.ReqOp.ENTER_BOOTLOADER)


def describe(proto: Any, info) -> str:
    """Jednolinijkowy opis wezla do logu i paska stanu."""
    profile = detect_profile(b"", info.profile_version) if info.profile_version \
        else PROFILE_LEGACY_MPCC
    parts = [f"fw {info.fw[0]}.{info.fw[1]}", f"hw {info.hw[0]}.{info.hw[1]}"]
    if info.build_revision:
        parts.append(f"build {info.build_revision}")
    parts.append(f"profil {profile}")
    if info.device_type is not None:
        parts.append(f"typ 0x{info.device_type:04X}")
    if info.uid:
        parts.append(f"UID {info.uid_hex}")
    return ", ".join(parts)


def compatibility_warning(proto: Any, info) -> str | None:
    """Ostrzezenie o niezgodnosci host <-> firmware, albo None.

    Roznica PROTO_VERSION albo FW_MAJOR jest przelamujaca; FW_MINOR i
    BUILD_REVISION to tylko informacja.
    """
    if info.proto_version and info.proto_version != proto.PROTO_VERSION:
        return (f"Wezel zglasza wersje ukladu ID {info.proto_version}, "
                f"aplikacja zbudowana dla {proto.PROTO_VERSION} — "
                f"dekodowanie ramek moze byc bledne.")
    if info.fw[0] != proto.FW_VERSION_MAJOR:
        return (f"Wezel ma firmware {info.fw[0]}.{info.fw[1]}, aplikacje zbudowano "
                f"dla {proto.FW_VERSION_MAJOR}.{proto.FW_VERSION_MINOR} — "
                f"zmiana przelamujaca.")
    if info.device_type is not None and info.device_type != proto.DEVICE_TYPE:
        return (f"Wezel zglasza typ urzadzenia 0x{info.device_type:04X}, "
                f"a ten modul obsluguje 0x{proto.DEVICE_TYPE:04X}.")
    return None
