#!/usr/bin/env python3
"""
Walidator zgodnosci ekosystemu CAN.

Sprawdza, czy wspolna baza i wszystkie specyfikacje urzadzen daja sie bezpiecznie
polaczyc na JEDNEJ magistrali. Uruchamiany w CI kazdego repozytorium urzadzenia
oraz recznie przed kazda zmiana protokolu.

Filozofia: lepiej zatrzymac commit niz wypuscic na magistrale numer o dwoch
znaczeniach. Kazda kontrola ma uzasadnienie "co sie stanie, jesli tego nie
sprawdzimy" — bo regula bez konsekwencji nie jest regula, tylko zyczeniem.

Uzycie:
    python tools/validate_ecosystem.py                  # auto-wykrywanie repo obok
    python tools/validate_ecosystem.py <device.yaml>... # konkretne pliki
    python tools/validate_ecosystem.py --strict         # ostrzezenia tez sa bledami

Kod wyjscia: 0 = wszystko zgodne, 1 = wykryto naruszenia.
"""
from __future__ import annotations

import pathlib
import sys

# Konsola Windows domyslnie nie jest UTF-8; bez tego polskie znaki w raporcie
# wychodza krzakami, a narzedzie CI musi byc czytelne na kazdej platformie.
for _stream in (sys.stdout, sys.stderr):
    try:
        _stream.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent / "protocol"))
import spec as spec_mod  # noqa: E402


class Report:
    """Zbiera wyniki kontroli i drukuje je w jednolitym formacie."""

    def __init__(self, strict: bool = False):
        self.errors: list[str] = []
        self.warnings: list[str] = []
        self.checks = 0
        self.strict = strict

    def check(self, ok: bool, label: str, detail: str = "") -> bool:
        self.checks += 1
        if ok:
            print(f"  [ OK ] {label}")
        else:
            print(f"  [FAIL] {label}")
            if detail:
                for line in detail.splitlines():
                    print(f"         {line}")
            self.errors.append(label)
        return ok

    def warn(self, ok: bool, label: str, detail: str = "") -> bool:
        self.checks += 1
        if ok:
            print(f"  [ OK ] {label}")
        else:
            tag = "FAIL" if self.strict else "OSTR"
            print(f"  [{tag}] {label}")
            if detail:
                for line in detail.splitlines():
                    print(f"         {line}")
            (self.errors if self.strict else self.warnings).append(label)
        return ok

    def section(self, title: str) -> None:
        print(f"\n{title}")
        print("-" * len(title))


def _dups(values) -> list:
    seen, dup = set(), []
    for v in values:
        if v in seen and v not in dup:
            dup.append(v)
        seen.add(v)
    return dup


def _hx(values) -> str:
    return ", ".join(f"0x{v:02X}" for v in sorted(values))


# --------------------------------------------------------------------------- #
#  Warstwa wspolna
# --------------------------------------------------------------------------- #
def validate_common(base: spec_mod.Common, rep: Report) -> None:
    c = base.common
    rep.section("Warstwa wspolna — przestrzen nazw")

    uni = {o["value"]: o["name"] for o in c["universal_opcodes"]}
    cpc = {o["value"]: o["name"] for o in c["common_practice_opcodes"]}
    retired_o = {r["value"] for r in c["retired_opcodes"]}
    adopted_o = {a["value"] for a in c["adopted_opcodes"]}

    rep.check(
        not _dups([o["value"] for o in c["universal_opcodes"]]),
        "Opcode'y uniwersalne sa unikalne",
        f"duplikaty: {_hx(_dups([o['value'] for o in c['universal_opcodes']]))}",
    )
    u_first, u_last = base.range_for("request_opcodes", "universal")
    out = [v for v in uni if not u_first <= v <= u_last]
    rep.check(not out, f"Opcode'y uniwersalne miesza sie w 0x{u_first:02X}..0x{u_last:02X}",
              f"poza zakresem: {_hx(out)}")

    p_first, p_last = base.range_for("request_opcodes", "common_practice")
    out = [v for v in cpc if not p_first <= v <= p_last]
    rep.check(not out, f"Komendy powszechnej praktyki w 0x{p_first:02X}..0x{p_last:02X}",
              f"poza zakresem: {_hx(out)}")

    # Bez tego host nie odroznilby komendy bootloadera od aplikacyjnej, a
    # bootloader zalanego MPSWP jest niezmienialny.
    bl_first, bl_last = base.range_for("request_opcodes", "bootloader")
    intruders = [v for v in list(uni) + list(cpc) if bl_first <= v <= bl_last]
    rep.check(not intruders,
              f"Zaden opcode aplikacji nie wchodzi w zakres bootloadera 0x{bl_first:02X}..0x{bl_last:02X}",
              f"naruszenia: {_hx(intruders)}")

    # Numer o dwoch znaczeniach jest nierozstrzygalny, gdy host nie zdazyl
    # wykonac GET_INFO — a przy zdarzeniach nie zdazy nigdy.
    clash = retired_o & set(uni)
    rep.check(not clash, "Zaden wycofany opcode nie zostal uzyty ponownie",
              f"ponownie uzyte: {_hx(clash)}")

    hist_o = {m["value"] for m in c["legacy_opcode_map"]}
    unaccounted = hist_o - retired_o - adopted_o - set()
    rep.check(not unaccounted,
              "Kazdy historyczny opcode ma jawna decyzje (wycofany albo przyjety)",
              f"bez decyzji: {_hx(unaccounted)}")

    uev = {e["value"]: e["name"] for e in c["universal_events"]}
    retired_e = {r["value"] for r in c["retired_events"]}
    rep.check(not _dups([e["value"] for e in c["universal_events"]]),
              "Kody zdarzen uniwersalnych sa unikalne")
    clash = retired_e & set(uev)
    rep.check(not clash, "Zaden wycofany kod zdarzenia nie zostal uzyty ponownie",
              f"ponownie uzyte: {_hx(clash)}")
    rep.check(0x00 not in uev, "Kod zdarzenia 0x00 pozostaje nieuzywany")

    up = [p["id"] for p in c["universal_params"]]
    rep.check(not _dups(up), "Id parametrow uniwersalnych sa unikalne")
    pu_first, pu_last = base.range_for("param_ids", "universal")
    out = [v for v in up if not pu_first <= v <= pu_last]
    rep.check(not out, f"Parametry uniwersalne miesza sie w 0x{pu_first:02X}..0x{pu_last:02X}",
              f"poza zakresem: {_hx(out)}")

    rep.section("Warstwa wspolna — uklady pol")

    # Dziura albo nachodzenie pol = host czyta smieci pod wlasciwa nazwa.
    for layout_name in ("info_layout", "status_layout", "status_ext_layout",
                        "counters_layout", "telemetry_payload"):
        layout = c.get(layout_name)
        if not layout:
            continue
        off, bad = 0, None
        for f in layout:
            size = spec_mod.CTYPE_SIZE[f["ctype"]] * f.get("len", 1)
            if f["offset"] != off:
                bad = f"pole {f['name']}: offset {f['offset']}, oczekiwano {off}"
                break
            off += size
        rep.check(bad is None, f"{layout_name}: pola bez dziur i nachodzenia ({off} B)",
                  bad or "")

    tlm_len = sum(spec_mod.CTYPE_SIZE[f["ctype"]] for f in c["telemetry_payload"])
    rep.check(tlm_len <= c["meta"]["can"]["max_dlc"],
              f"Ramka telemetrii miesci sie w jednej ramce CAN ({tlm_len} B <= 8 B)")

    status_len = sum(spec_mod.CTYPE_SIZE[f["ctype"]] for f in c["status_layout"])
    rep.check(1 + status_len <= c["meta"]["can"]["max_dlc"],
              f"GET_STATUS miesci sie w jednej ramce CAN (1+{status_len} B <= 8 B)")

    rep.section("Warstwa wspolna — rejestry")

    qids = [q["id"] for q in base.quantities_by_id.values()]
    rep.check(not _dups(qids), "Id wielkosci fizycznych sa unikalne")
    rep.check(0x00 not in qids, "Id wielkosci 0x00 pozostaje nieuzywane (rezerwa 'brak')")

    caps = [cp["bit"] for cp in c["capabilities"]]
    rep.check(not _dups(caps), "Bity CAPABILITIES sa unikalne")
    rep.check(max(caps) < 32, "Bity CAPABILITIES miesza sie w u32",
              f"najwyzszy bit: {max(caps)}")

    ranges = sorted((r["first"], r["last"], r.get("name")) for r in base.node_addresses["ranges"])
    overlap = [(a, b) for a, b in zip(ranges, ranges[1:]) if a[1] >= b[0]]
    rep.check(not overlap, "Zakresy adresow wezlow sa rozlaczne", f"zachodza: {overlap}")

    special = base.node_addresses["special"]
    inside = [f"{k}=0x{v:02X}" for k, v in special.items()
              if any(r["first"] <= v <= r["last"] for r in base.node_addresses["ranges"])]
    rep.check(not inside, "Adresy specjalne nie wpadaja w zakresy urzadzen",
              f"kolizje: {', '.join(inside)}")

    for r in base.node_addresses["ranges"]:
        if r["device_type"] is None:
            continue
        dt = base.device_types.get(r["device_type"])
        rep.check(dt is not None,
                  f"Zakres 0x{r['first']:02X}..0x{r['last']:02X} wskazuje zarejestrowany typ")
        if dt:
            rep.check(list(dt["node_range"]) == [r["first"], r["last"]],
                      f"{dt['name']}: zakres adresow zgodny w obu rejestrach",
                      f"device_types: {dt['node_range']}, node_addresses: [{r['first']}, {r['last']}]")

    dt_ids = [d["id"] for d in base.device_types.values()]
    rep.check(not _dups(dt_ids), "DEVICE_TYPE sa unikalne")


# --------------------------------------------------------------------------- #
#  Pojedyncze urzadzenie
# --------------------------------------------------------------------------- #
def validate_device(dev: spec_mod.DeviceSpec, rep: Report) -> None:
    base = dev.base
    c = base.common
    rep.section(f"Urzadzenie: {dev.name}  ({dev.path})")

    reg = base.device_types.get(dev.device_type)
    if not rep.check(reg is not None,
                     f"DEVICE_TYPE 0x{dev.device_type:04X} jest w rejestrze",
                     "Niezarejestrowany typ urzadzenia — dopisz go do "
                     "registry/device_types.yaml"):
        return

    rep.check(reg["name"] == dev.name,
              "Nazwa urzadzenia zgodna z rejestrem",
              f"device.yaml: {dev.name}, rejestr: {reg['name']}")

    node = int(dev.device["node_default"])
    lo, hi = reg["node_range"]
    rep.check(lo <= node <= hi,
              f"Domyslny adres 0x{node:02X} miesci sie w przydzielonym zakresie "
              f"0x{lo:02X}..0x{hi:02X}")

    # Bootloader ma adres WKOMPILOWANY i dla zalanego MPSWP niezmienialny.
    bl_node = int(dev.device["bootloader_node"])
    rep.check(bl_node == int(reg["bootloader_node"]),
              f"Adres bootloadera 0x{bl_node:02X} zgodny z rejestrem",
              "Adres bootloadera jest wkompilowany w obraz BL. Rozjazd oznacza, "
              "ze narzedzie flashujace nie trafi do wezla.")

    rep.check(int(dev.device["enter_bootloader_opcode"]) == 0x0D,
              "ENTER_BOOTLOADER pozostaje na uniwersalnym 0x0D",
              "Wartosc 0x0D jest zamrozona dla calego ekosystemu.")

    # --- opcode'y device-specific -------------------------------------------
    ds_first, ds_last = base.range_for("request_opcodes", "device_specific")
    ds_ops = {o["value"]: o["name"] for o in dev.device_opcodes}
    out = [v for v in ds_ops if not ds_first <= v <= ds_last]
    rep.check(not out,
              f"Opcode'y device-specific w 0x{ds_first:02X}..0x{ds_last:02X}",
              f"poza zakresem: {_hx(out)}")
    rep.check(not _dups([o["value"] for o in dev.device_opcodes]),
              "Opcode'y device-specific sa unikalne")

    uni_vals = {o["value"] for o in c["universal_opcodes"]}
    cpc_vals = {o["value"] for o in c["common_practice_opcodes"]}
    clash = set(ds_ops) & (uni_vals | cpc_vals)
    rep.check(not clash, "Opcode'y device-specific nie koliduja z warstwa wspolna",
              f"kolizje: {_hx(clash)}")

    # --- zdarzenia device-specific ------------------------------------------
    de_first, de_last = base.range_for("event_codes", "device_specific")
    ds_ev = {e["value"]: e["name"] for e in dev.device_events}
    out = [v for v in ds_ev if not de_first <= v <= de_last]
    rep.check(not out,
              f"Zdarzenia device-specific w 0x{de_first:02X}..0x{de_last:02X}",
              f"poza zakresem: {_hx(out)}")
    rep.check(not _dups([e["value"] for e in dev.device_events]),
              "Zdarzenia device-specific sa unikalne")
    clash = set(ds_ev) & {e["value"] for e in c["universal_events"]}
    rep.check(not clash, "Zdarzenia device-specific nie koliduja z uniwersalnymi",
              f"kolizje: {_hx(clash)}")

    # --- parametry ----------------------------------------------------------
    dp_first, dp_last = base.range_for("param_ids", "device_specific")
    dp = {p["id"]: p["name"] for p in dev.device_params}
    out = [v for v in dp if not dp_first <= v <= dp_last]
    rep.check(not out,
              f"Parametry device-specific w 0x{dp_first:02X}..0x{dp_last:02X}",
              f"poza zakresem: {_hx(out)}")
    rep.check(not _dups([p["id"] for p in dev.device_params]),
              "Id parametrow device-specific sa unikalne")
    clash = set(dp) & {p["id"] for p in c["universal_params"]}
    rep.check(not clash, "Parametry device-specific nie koliduja z uniwersalnymi",
              f"kolizje: {_hx(clash)}")

    mandatory = {p["name"] for p in c["universal_params"] if p.get("mandatory")}
    have = {p["name"] for p in dev.all_params}
    missing = mandatory - have
    rep.check(not missing, "Wszystkie obowiazkowe parametry uniwersalne sa obecne",
              f"brakuje: {', '.join(sorted(missing))}")

    # Urzadzenie moze ZAWEZIC zakres parametru uniwersalnego (np. wymusic
    # dluzszy okres pomiaru), ale nie moze go poszerzyc — inaczej host
    # walidowalby wartosci wg innych regul niz wezel.
    base_params = {p["name"]: p for p in c["universal_params"]}
    for name, ov in (dev.raw.get("universal_param_overrides") or {}).items():
        bp = base_params.get(name)
        if not bp:
            rep.check(False, f"Nadpisanie '{name}' dotyczy istniejacego parametru uniwersalnego")
            continue
        why: list[str] = []
        if "min" in ov and ov["min"] < bp["min"]:
            why.append(f"min {ov['min']} < uniwersalne {bp['min']}")
        if "max" in ov and ov["max"] > bp["max"]:
            why.append(f"max {ov['max']} > uniwersalne {bp['max']}")
        for frozen in ("id", "type", "access", "storage"):
            if frozen in ov and ov[frozen] != bp[frozen]:
                why.append(f"'{frozen}' jest zamrozone w warstwie uniwersalnej")
        rep.check(not why, f"Nadpisanie parametru '{name}' tylko zaweza zakres",
                  "\n".join(why))

    # --- telemetria ---------------------------------------------------------
    ch_ids = [q["id"] for q in dev.telemetry]
    rep.check(not _dups(ch_ids), "Kanaly telemetrii sa unikalne",
              f"duplikaty: {_hx(_dups(ch_ids))}")
    rep.check(all(cid in base.quantities_by_id for cid in ch_ids),
              "Kazdy kanal telemetrii pochodzi z globalnego rejestru wielkosci")

    # --- capabilities -------------------------------------------------------
    known = {cp["name"] for cp in c["capabilities"]}
    unknown = set(dev.device.get("capabilities", [])) - known
    rep.check(not unknown, "Wszystkie zadeklarowane CAPABILITIES sa znane",
              f"nieznane: {', '.join(sorted(unknown))}")

    declared = set(dev.device.get("capabilities", []))
    rep.warn(bool(dev.telemetry) == ("TELEMETRY" in declared),
             "Deklaracja TELEMETRY zgodna z obecnoscia kanalow",
             f"kanalow: {len(dev.telemetry)}, TELEMETRY zadeklarowane: "
             f"{'TELEMETRY' in declared}")
    rep.warn(bool(dev.sensors) == ("SENSORS" in declared),
             "Deklaracja SENSORS zgodna z obecnoscia czujnikow",
             f"czujnikow: {len(dev.sensors)}, SENSORS zadeklarowane: "
             f"{'SENSORS' in declared}")

    # Zdarzenia warstwy wspolnej bywaja warunkowane capability (np. SENSOR_RANGE
    # wymaga RANGE_LIMITS). Wezel, ktory nie deklaruje capability, nie ma prawa
    # takiego zdarzenia nadawac — host by go nie zinterpretowal.
    gated = [e["name"] for e in c["universal_events"]
             if e.get("capability") and e["capability"] not in declared]
    if gated:
        print(f"         (wezel nie nadaje zdarzen warunkowych: {', '.join(gated)})")
    rep.check(True, "Zdarzenia warunkowane capability rozpoznane")


# --------------------------------------------------------------------------- #
#  Miedzy urzadzeniami
# --------------------------------------------------------------------------- #
def validate_cross(devices: list[spec_mod.DeviceSpec], rep: Report) -> None:
    if len(devices) < 2:
        return
    rep.section("Zgodnosc miedzy urzadzeniami (wspolna magistrala)")

    types = [d.device_type for d in devices]
    rep.check(not _dups(types), "Zaden DEVICE_TYPE nie jest uzyty dwukrotnie",
              f"duplikaty: {_dups(types)}")

    ranges = []
    for d in devices:
        reg = d.base.device_types[d.device_type]
        ranges.append((reg["node_range"][0], reg["node_range"][1], d.name))
    ranges.sort()
    overlap = [(a, b) for a, b in zip(ranges, ranges[1:]) if a[1] >= b[0]]
    rep.check(not overlap, "Zakresy adresow urzadzen nie zachodza na siebie",
              f"zachodza: {overlap}")

    bl_nodes = [(d.base.device_types[d.device_type]["bootloader_node"], d.name)
                for d in devices]
    rep.check(not _dups([n for n, _ in bl_nodes]),
              "Adresy bootloaderow sa unikalne",
              "Dwa bootloadery na tym samym adresie odpowiadalyby jednoczesnie "
              "na te sama komende flashowania.")

    # Sedno calego ujednolicenia: ten sam numer kanalu MUSI wszedzie znaczyc
    # to samo, inaczej generyczny logger nie ma jak dekodowac magistrali.
    meaning: dict[int, tuple[str, str]] = {}
    conflicts = []
    for d in devices:
        for q in d.telemetry:
            prev = meaning.get(q["id"])
            if prev and prev[0] != q["name"]:
                conflicts.append(f"0x{q['id']:02X}: {prev[0]} ({prev[1]}) vs {q['name']} ({d.name})")
            meaning.setdefault(q["id"], (q["name"], d.name))
    rep.check(not conflicts,
              "Ten sam numer kanalu telemetrii znaczy to samo na kazdym wezle",
              "\n".join(conflicts))


# --------------------------------------------------------------------------- #
def main() -> int:
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    strict = "--strict" in sys.argv
    rep = Report(strict=strict)

    print("=" * 72)
    print(" Walidator zgodnosci ekosystemu CAN — CanBusCommon")
    print("=" * 72)

    base = spec_mod.load_common()
    print(f"\nProfil wspolnej bazy : {base.profile_version}")
    print(f"Wersja ukladu ID     : {base.proto_version}")
    print(f"Skrot warstwy wspolnej: {base.base_hash}")

    validate_common(base, rep)

    if args:
        paths = [pathlib.Path(a).resolve() for a in args]
    else:
        paths = spec_mod.discover_devices(spec_mod.COMMON_ROOT.parent.parent)
        if paths:
            print(f"\nWykryto {len(paths)} specyfikacji urzadzen obok repo wspolnego.")
        else:
            print("\nNie znaleziono zadnego protocol/device.yaml — "
                  "sprawdzam wylacznie warstwe wspolna.")

    devices = []
    for p in paths:
        try:
            devices.append(spec_mod.load_device(p, base))
        except SystemExit as exc:
            rep.section(f"Urzadzenie: {p}")
            rep.check(False, "Specyfikacja daje sie wczytac", str(exc))

    for dev in devices:
        validate_device(dev, rep)
    validate_cross(devices, rep)

    print("\n" + "=" * 72)
    if rep.errors:
        print(f" WYNIK: NARUSZENIA — {len(rep.errors)} z {rep.checks} kontroli nie przeszlo")
        for e in rep.errors:
            print(f"   - {e}")
    else:
        print(f" WYNIK: ZGODNE — wszystkie {rep.checks} kontroli przeszlo")
    if rep.warnings:
        print(f" Ostrzezenia ({len(rep.warnings)}):")
        for w in rep.warnings:
            print(f"   - {w}")
    print("=" * 72)
    return 1 if rep.errors else 0


if __name__ == "__main__":
    sys.exit(main())
