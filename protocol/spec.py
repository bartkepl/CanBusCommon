#!/usr/bin/env python3
"""
CanBusCommon — wczytywanie i scalanie specyfikacji protokolu.

Wspolny modul dla generatora (generate.py) i walidatora
(tools/validate_ecosystem.py). Jedno miejsce, w ktorym zdefiniowane jest, co
znaczy "specyfikacja urzadzenia" — dzieki temu generator nigdy nie wyemituje
czegos, czego walidator by nie przepuscil.

Model:
    common.yaml + registry/*.yaml   warstwa wspolna (to repozytorium)
    <projekt>/protocol/device.yaml  warstwa device-specific (repo urzadzenia)
        -> DeviceSpec               scalona, rozwiazana specyfikacja
"""
from __future__ import annotations

import hashlib
import json
import pathlib
from dataclasses import dataclass, field
from typing import Any

try:
    import yaml
except ImportError:  # pragma: no cover
    raise SystemExit("Brak PyYAML — zainstaluj:  pip install pyyaml")

COMMON_ROOT = pathlib.Path(__file__).resolve().parent
REGISTRY_DIR = COMMON_ROOT / "registry"

# Rozmiary typow w bajtach — jedno zrodlo prawdy dla ukladow pol.
# u24 (od rewizji 2.1): trzy bajty little-endian, wylacznie w ukladach ladunkow
# (np. mikrosekundy w TIME_FOLLOW_UP). Nie jest typem parametru — kodowanie
# typow parametrow (param_type_codes) jest zamrozone i go nie obejmuje.
CTYPE_SIZE = {"u8": 1, "u16": 2, "u24": 3, "u32": 4, "i16": 2, "i32": 4, "f32": 4}

C_TYPE = {
    "u8": "uint8_t", "u16": "uint16_t", "u24": "uint32_t", "u32": "uint32_t",
    "i16": "int16_t", "i32": "int32_t", "f32": "float",
}


def layout_len(fields: list, base_only: bool = False) -> int:
    """Dlugosc ukladu pol w bajtach.

    base_only=True liczy wylacznie pola bez znacznika 'since', czyli dlugosc,
    jaka uklad mial przed rewizja, ktora dopisala pola na koncu. Host i tester
    rozpoznaja po niej wezel starszej rewizji zamiast brac go za uszkodzony.
    """
    return sum(CTYPE_SIZE[f["ctype"]] * f.get("len", 1) for f in fields
               if not (base_only and f.get("since")))


def layout_min_len(fields: list) -> int:
    """Dlugosc ukladu bez pol opcjonalnych ('optional: true', od rewizji 2.2).

    Pole opcjonalne lezy na koncu ukladu; wezel moze je pominac, a odbiorca
    przyjmuje kazda dlugosc od layout_min_len do layout_len.
    """
    return sum(CTYPE_SIZE[f["ctype"]] * f.get("len", 1) for f in fields
               if not f.get("optional"))
PY_STRUCT = {"u8": "B", "u16": "H", "u32": "I", "i16": "h", "i32": "i", "f32": "f"}


def _load_yaml(path: pathlib.Path) -> dict:
    if not path.is_file():
        raise SystemExit(f"Brak pliku specyfikacji: {path}")
    with open(path, "r", encoding="utf-8") as fh:
        return yaml.safe_load(fh)


def _sha256(path: pathlib.Path) -> str:
    """Skrot TRESCI pliku YAML (od rewizji 2.3): kanoniczny JSON danych po
    wczytaniu, z posortowanymi kluczami. Komentarze, wciecia i konce linii nie
    zmieniaja wyniku — poprawka komentarza nie unieaktualnia `generate --check`
    w wezlach. Kazda zmiana danych (takze pola 'desc', ktore trafia do
    komentarzy w kodzie generowanym) zmienia skrot."""
    data = _load_yaml(path)
    canon = json.dumps(data, sort_keys=True, ensure_ascii=False,
                       separators=(",", ":"), default=str)
    return hashlib.sha256(canon.encode("utf-8")).hexdigest()


# --------------------------------------------------------------------------- #
#  Warstwa wspolna
# --------------------------------------------------------------------------- #
@dataclass
class Common:
    """Wspolna baza: common.yaml + wszystkie rejestry."""
    common: dict
    quantities: dict            # name -> wpis rejestru
    quantities_by_id: dict      # id   -> wpis rejestru
    sensors: dict               # name -> wpis rejestru
    sensors_by_id: dict         # id   -> wpis rejestru
    device_types: dict          # id   -> wpis rejestru
    node_addresses: dict
    opcode_ranges: dict
    base_hash: str              # skrot calej warstwy wspolnej

    @property
    def profile_version(self) -> int:
        return int(self.common["meta"]["profile_version"])

    @property
    def proto_version(self) -> int:
        return int(self.common["meta"]["proto_version"])

    @property
    def revision(self) -> str:
        """Rewizja standardu w obrebie profilu (meta.revision), np. '2.1'."""
        return str(self.common["meta"].get("revision", f"{self.profile_version}.0"))

    def capability_bit(self, name: str) -> int:
        for cap in self.common["capabilities"]:
            if cap["name"] == name:
                return int(cap["bit"])
        raise KeyError(f"Nieznane capability: {name}")

    def range_for(self, space: str, tier: str) -> tuple[int, int]:
        """Zakres (first, last) dla warstwy 'tier' w przestrzeni 'space'."""
        for r in self.opcode_ranges[space]:
            if r["tier"] == tier:
                return int(r["first"]), int(r["last"])
        raise KeyError(f"Brak zakresu {space}/{tier}")


def load_common() -> Common:
    common_path = COMMON_ROOT / "common.yaml"
    reg = {
        name: REGISTRY_DIR / f"{name}.yaml"
        for name in ("quantities", "sensor_types", "device_types",
                     "node_addresses", "opcode_ranges")
    }

    common = _load_yaml(common_path)
    quantities_doc = _load_yaml(reg["quantities"])
    sensors_doc = _load_yaml(reg["sensor_types"])
    device_types_doc = _load_yaml(reg["device_types"])
    node_addresses = _load_yaml(reg["node_addresses"])
    opcode_ranges = _load_yaml(reg["opcode_ranges"])

    # Skrot warstwy wspolnej — stemplowany w kazdy generowany plik. Rozjazd
    # miedzy projektami staje sie przez to natychmiast widoczny.
    digest = hashlib.sha256()
    for path in [common_path, *reg.values()]:
        digest.update(_sha256(path).encode())
    base_hash = digest.hexdigest()[:16]

    quantities = {q["name"]: q for q in quantities_doc["quantities"]}
    quantities_by_id = {q["id"]: q for q in quantities_doc["quantities"]}
    sensors = {s["name"]: s for s in sensors_doc["sensors"]}
    sensors_by_id = {s["id"]: s for s in sensors_doc["sensors"]}

    return Common(
        common=common,
        quantities=quantities,
        quantities_by_id=quantities_by_id,
        sensors=sensors,
        sensors_by_id=sensors_by_id,
        device_types={d["id"]: d for d in device_types_doc["device_types"]},
        node_addresses=node_addresses,
        opcode_ranges=opcode_ranges,
        base_hash=base_hash,
    )


# --------------------------------------------------------------------------- #
#  Specyfikacja urzadzenia
# --------------------------------------------------------------------------- #
@dataclass
class DeviceSpec:
    """Scalona specyfikacja jednego typu urzadzenia."""
    base: Common
    device: dict
    raw: dict
    path: pathlib.Path
    # Kanaly telemetrii rozwiazane z nazw na pelne wpisy rejestru wielkosci.
    telemetry: list[dict] = field(default_factory=list)
    # Wielkosci uzywane przez czujniki (READ_SENSOR) — tez z rejestru.
    quantities: list[dict] = field(default_factory=list)
    # Czujniki rozwiazane z nazw na wpisy rejestru typow czujnikow.
    sensors: list[dict] = field(default_factory=list)
    # Tory kalibrowane przez CAL_POINT (rewizja 2.2): wpis rejestru wielkosci
    # + nazwy parametrow C0/C1 z device_params.
    calibration_channels: list[dict] = field(default_factory=list)

    @property
    def name(self) -> str:
        return self.device["name"]

    @property
    def device_type(self) -> int:
        return int(self.device["device_type"])

    @property
    def capabilities_mask(self) -> int:
        mask = 0
        for cap in self.device.get("capabilities", []):
            mask |= 1 << self.base.capability_bit(cap)
        return mask

    # --- sekcje device-specific (puste listy gdy urzadzenie ich nie ma) ------
    @property
    def device_opcodes(self) -> list[dict]:
        return self.raw.get("device_opcodes") or []

    @property
    def device_events(self) -> list[dict]:
        return self.raw.get("device_events") or []

    @property
    def device_params(self) -> list[dict]:
        return self.raw.get("device_params") or []

    @property
    def device_event_payloads(self) -> dict:
        """Uklady ladunkow zdarzen wlasnych urzadzenia — ksztalt jak w warstwie wspolnej."""
        return self.raw.get("device_event_payloads") or {}

    @property
    def device_events_without_payload(self) -> list[str]:
        """Zdarzenia wlasne bez danych. Wymienione jawnie, zeby odroznic
        'urzadzenie mowi: brak danych' od 'urzadzenie nie rozstrzyga'."""
        return self.raw.get("device_events_without_payload") or []

    @property
    def universal_event_field_bits(self) -> dict:
        """Bity pol, ktorych znaczenie warstwa wspolna odsyla do urzadzenia.

        Klucz ma postac 'ZDARZENIE.POLE' i odpowiada polu oznaczonemu
        w common.yaml jako 'bits: device_specific'. Warstwa wspolna nie moze
        tych bitow nadac, bo zaleza od peryferiow wezla — ale odeslanie bez
        adresu znaczyloby tyle, co ich brak.
        """
        return self.raw.get("universal_event_field_bits") or {}

    def resolved_event_payloads(self) -> dict:
        """Ladunki zdarzen widziane przez ten wezel: uniwersalne z wypelnionymi
        bitami device-specific, plus wlasne."""
        out = {}
        filled = self.universal_event_field_bits
        for ev, fields in (self.base.common.get("event_payloads") or {}).items():
            merged = []
            for f in fields:
                if f.get("bits") == "device_specific":
                    f = dict(f)
                    bits = filled.get(f"{ev}.{f['name']}")
                    f["bits"] = list(bits) if bits else "device_specific"
                merged.append(f)
            out[ev] = merged
        out.update(self.device_event_payloads)
        return out

    @property
    def all_opcodes(self) -> list[dict]:
        """Uniwersalne + powszechnej praktyki obslugiwane + device-specific."""
        base = list(self.base.common["universal_opcodes"])
        supported = set(self.device.get("capabilities", []))
        for op in self.base.common["common_practice_opcodes"]:
            if op.get("capability") in supported:
                base.append(op)
        return base + self.device_opcodes

    @property
    def all_events(self) -> list[dict]:
        """Uniwersalne + powszechnej praktyki + wlasne urzadzenia.

        Zdarzenia powszechnej praktyki wchodza w calosci, niezaleznie od
        zdolnosci wezla — tak jak uniwersalne warunkowane capability. Wezel,
        ktory ich nie nadaje, i tak musi umiec je ROZPOZNAC: synchronizacje
        czasu nadaje wzorzec, a odbiera kazdy wezel deklarujacy
        TIME_SYNC_PRECISE.
        """
        return (list(self.base.common["universal_events"])
                + list(self.base.common.get("common_practice_events") or [])
                + self.device_events)

    @property
    def all_params(self) -> list[dict]:
        """Uniwersalne (tylko zadeklarowane przez urzadzenie) + device-specific.

        Urzadzenie deklaruje w 'universal_params_implemented', ktore parametry
        warstwy uniwersalnej go dotycza. Obowiazkowe sa dokladane zawsze.
        """
        implemented = set(self.device.get("universal_params_implemented", []))
        out = []
        for p in self.base.common["universal_params"]:
            if p.get("mandatory") or p["name"] in implemented:
                merged = dict(p)
                # Urzadzenie moze zawezic zakres/domyslna wartosc, nigdy poszerzyc.
                override = (self.raw.get("universal_param_overrides") or {}).get(p["name"])
                if override:
                    merged.update(override)
                out.append(merged)
        return out + self.device_params


def load_device(device_yaml: pathlib.Path, base: Common | None = None) -> DeviceSpec:
    """Wczytuje device.yaml i rozwiazuje odwolania do rejestrow."""
    base = base or load_common()
    raw = _load_yaml(device_yaml)

    if "device" not in raw:
        raise SystemExit(f"{device_yaml}: brak sekcji 'device'")

    spec = DeviceSpec(base=base, device=raw["device"], raw=raw, path=device_yaml)

    # Kanaly telemetrii podawane sa NAZWAMI wielkosci, nie numerami — numer
    # pochodzi wylacznie z rejestru. Dzieki temu nie da sie przypisac kanalowi
    # blednego identyfikatora.
    for qname in raw.get("telemetry_channels") or []:
        if qname not in base.quantities:
            raise SystemExit(
                f"{device_yaml}: kanal telemetrii '{qname}' nie istnieje w "
                f"registry/quantities.yaml"
            )
        spec.telemetry.append(base.quantities[qname])

    # Czujniki tak samo: nazwa z rejestru, numer WYLACZNIE z rejestru. Numer
    # czujnika jedzie w OBJ zdarzen, ktore host moze odebrac zanim pozna typ
    # wezla — dlatego musi znaczyc to samo na calej magistrali.
    for sname in raw.get("sensors") or []:
        if sname not in base.sensors:
            raise SystemExit(
                f"{device_yaml}: czujnik '{sname}' nie istnieje w "
                f"registry/sensor_types.yaml"
            )
        spec.sensors.append(base.sensors[sname])

    used: dict[str, dict] = {}
    for qname in raw.get("quantities") or []:
        if qname not in base.quantities:
            raise SystemExit(
                f"{device_yaml}: wielkosc '{qname}' nie istnieje w "
                f"registry/quantities.yaml"
            )
        used[qname] = base.quantities[qname]
    # Kanaly telemetrii sa zawsze takze wielkosciami urzadzenia.
    for q in spec.telemetry:
        used.setdefault(q["name"], q)
    # Podobnie wszystko, co deklaruja czujniki urzadzenia — inaczej READ_SENSOR
    # zwrocilby wielkosc, ktorej nie ma w wygenerowanej tablicy skal.
    for s in spec.sensors:
        for qname in s.get("provides") or []:
            if qname not in base.quantities:
                raise SystemExit(
                    f"registry/sensor_types.yaml: czujnik '{s['name']}' deklaruje "
                    f"wielkosc '{qname}', ktorej nie ma w registry/quantities.yaml"
                )
            used.setdefault(qname, base.quantities[qname])
    spec.quantities = sorted(used.values(), key=lambda q: q["id"])

    # Tory kalibrowane (rewizja 2.2, ADR 0010): wielkosc z rejestru, wspolczynniki
    # jako NAZWY parametrow urzadzenia. Spojnosc (typ, flaga, zakres) sprawdza
    # walidator — tu tylko rozwiazanie nazw.
    for ent in raw.get("calibration_channels") or []:
        qname = ent.get("quantity")
        if qname not in base.quantities:
            raise SystemExit(
                f"{device_yaml}: calibration_channels: wielkosc '{qname}' nie "
                f"istnieje w registry/quantities.yaml"
            )
        spec.calibration_channels.append(
            {"quantity": base.quantities[qname], "c0": ent.get("c0"),
             "c1": ent.get("c1")})

    return spec


def discover_devices(search_root: pathlib.Path | None = None) -> list[pathlib.Path]:
    """Znajduje specyfikacje urzadzen — w obu ukladach, w jakich to repo zyje.

    1. Jako PODMODUL w repozytorium urzadzenia (<projekt>/common/): interesuje
       nas wylacznie specyfikacja tego jednego projektu.
    2. Jako repozytorium OBOK repozytoriow urzadzen (uklad warsztatowy): wtedy
       zbieramy wszystkie, zeby moc sprawdzic zgodnosc miedzy wezlami.

    Bez tego rozroznienia walidator uruchomiony z podmodulu nie znajdowalby
    niczego i cicho przepuszczal kazda zmiane.
    """
    repo_root = COMMON_ROOT.parent          # korzen CanBusCommon
    parent = repo_root.parent               # katalog nadrzedny

    if search_root is None:
        own = parent / "protocol" / "device.yaml"
        if own.is_file():
            return [own]                    # uklad 1: podmodul
        search_root = parent                # uklad 2: repozytoria obok siebie

    found = []
    for child in sorted(search_root.iterdir()):
        if not child.is_dir() or child.resolve() == repo_root.resolve():
            continue
        candidate = child / "protocol" / "device.yaml"
        if candidate.is_file():
            found.append(candidate)
    return found
