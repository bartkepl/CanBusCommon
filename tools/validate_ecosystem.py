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
                                                        # (bez nich: examples/)
    python tools/validate_ecosystem.py <device.yaml>... # konkretne pliki
    python tools/validate_ecosystem.py --strict         # ostrzezenia tez sa bledami

Kod wyjscia: 0 = wszystko zgodne, 1 = wykryto naruszenia.
"""
from __future__ import annotations

import math
import pathlib
import re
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


# Zakresy typow parametrow (param_type_codes). f32 sprawdzane osobno.
PARAM_TYPE_RANGE = {
    "u8": (0, 0xFF), "u16": (0, 0xFFFF), "u32": (0, 0xFFFFFFFF),
    "i16": (-0x8000, 0x7FFF), "i32": (-0x80000000, 0x7FFFFFFF),
}
INT32_MAX = 0x7FFFFFFF
F32_MAX = 3.4028234663852886e38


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

    # --- zdarzenia powszechnej praktyki (od rewizji 2.1) --------------------
    cpe = c.get("common_practice_events") or []
    ce_first, ce_last = base.range_for("event_codes", "common_practice")
    poza = [e["value"] for e in cpe if not ce_first <= e["value"] <= ce_last]
    rep.check(not poza,
              f"Zdarzenia powszechnej praktyki w 0x{ce_first:02X}..0x{ce_last:02X}",
              f"poza zakresem: {_hx(poza)}")
    vals = [e["value"] for e in cpe]
    kol = (set(vals) & (set(uev) | retired_e)) | set(_dups(vals))
    rep.check(not kol,
              "Zdarzenia powszechnej praktyki unikalne i bez kolizji z uniwersalnymi "
              "i wycofanymi", f"kolizje: {_hx(kol)}")
    opisane = set(c.get("event_payloads") or {}) | set(c.get("events_without_payload") or [])
    bez = sorted({e["name"] for e in list(c["universal_events"]) + cpe} - opisane)
    rep.check(not bez, "Kazde zdarzenie warstwy wspolnej ma rozstrzygniety uklad ladunku",
              f"bez ukladu: {', '.join(bez)}")

    # --- opcode'y bootloadera jako dana (ADR 0006) --------------------------
    blo = c.get("bootloader_opcodes") or []
    poza = [o["value"] for o in blo if not bl_first <= o["value"] <= bl_last]
    dup = _dups([o["value"] for o in blo])
    rep.check(not poza and not dup,
              f"Opcode'y bootloadera unikalne i w 0x{bl_first:02X}..0x{bl_last:02X}",
              f"poza zakresem: {_hx(poza)}; duplikaty: {_hx(dup)}")
    zly_stat = [f"0x{o['value']:02X}={o.get('status')}" for o in blo
                if o.get("status") not in ("in_service", "reserved", "retired")]
    rep.check(not zly_stat, "Status opcode'ow bootloadera: in_service / reserved / retired",
              ", ".join(zly_stat))
    # Kazda realizacja platformowa z bootloaderem (ADR 0012): platforms/
    # <producent>/<rodzina>/bootloader/bl.h ma byc zgodna z kontraktem na linii.
    platforms = spec_mod.COMMON_ROOT.parent / "platforms"
    for bl_h in sorted(platforms.glob("*/*/bootloader/bl.h")):
        bl_rel = bl_h.relative_to(platforms.parent).as_posix()
        if not blo:
            continue
        src = bl_h.read_text(encoding="utf-8", errors="replace")
        w_zrodlach = {int(v, 16): n for n, v in
                      re.findall(r"BL_OP_(\w+)\s*=\s*0x([0-9A-Fa-f]+)u", src)}
        w_sluzbie = {o["value"]: o.get("name") for o in blo if o["status"] == "in_service"}
        nadmiar = {v: n for v, n in w_zrodlach.items() if v not in w_sluzbie}
        brak = {v: n for v, n in w_sluzbie.items() if v not in w_zrodlach}
        inna = {v: (w_zrodlach[v], n) for v, n in w_sluzbie.items()
                if v in w_zrodlach and w_zrodlach[v] != n}
        rep.check(not (nadmiar or brak or inna),
                  f"{bl_rel} zgodny z bootloader_opcodes ({len(w_sluzbie)} w sluzbie)",
                  "; ".join(
                      [f"w bl.h, a nie w sluzbie wg standardu: 0x{v:02X} {n}"
                       for v, n in sorted(nadmiar.items())]
                      + [f"w sluzbie wg standardu, brak w bl.h: 0x{v:02X} {n}"
                         for v, n in sorted(brak.items())]
                      + [f"0x{v:02X}: bl.h {a}, standard {b}"
                         for v, (a, b) in sorted(inna.items())]))

    # --- odwolania 'capability' wskazuja istniejace zdolnosci ---------------
    znane = {cp["name"] for cp in c["capabilities"]}
    odwolania = []
    for sekcja in ("universal_opcodes", "common_practice_opcodes",
                   "universal_events", "common_practice_events", "universal_params"):
        for e in c.get(sekcja) or []:
            cap = e.get("capability")
            if cap is not None and cap not in znane:
                odwolania.append(f"{sekcja}/{e['name']}: {cap}")
    rep.check(not odwolania, "Kazde pole 'capability' wskazuje zdefiniowana zdolnosc",
              "; ".join(odwolania))

    up = [p["id"] for p in c["universal_params"]]
    rep.check(not _dups(up), "Id parametrow uniwersalnych sa unikalne")
    pu_first, pu_last = base.range_for("param_ids", "universal")
    out = [v for v in up if not pu_first <= v <= pu_last]
    rep.check(not out, f"Parametry uniwersalne miesza sie w 0x{pu_first:02X}..0x{pu_last:02X}",
              f"poza zakresem: {_hx(out)}")

    rep.section("Warstwa wspolna — uklady pol")

    # Dziura albo nachodzenie pol = host czyta smieci pod wlasciwa nazwa.
    for layout_name in ("info_layout", "status_layout", "status_ext_layout",
                        "counters_layout", "telemetry_payload", "time_layout",
                        "time_sync_layout", "read_avg_layout",
                        "cal_point_request_layout", "cal_point_response_layout"):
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

    # Pola dopisane w pozniejszej rewizji (znacznik 'since') musza lezec za
    # wszystkimi polami starszymi. Inaczej wezel starszej rewizji zwraca
    # krotszy uklad, w ktorym pod znanym offsetem lezy co innego, a host
    # rozpoznajacy rewizje po dlugosci czyta smieci pod wlasciwa nazwa.
    zle_since = []
    for layout_name, layout in sorted(c.items()):
        if not (isinstance(layout, list) and layout and isinstance(layout[0], dict)
                and "offset" in layout[0]):
            continue
        widziane = False
        for f in layout:
            if f.get("since"):
                widziane = True
            elif widziane:
                zle_since.append(f"{layout_name}.{f['name']}")
    rep.check(not zle_since,
              "Pola z nowszej rewizji ('since') dopisane wylacznie na koncu ukladu",
              f"pole starsze za polem dopisanym: {', '.join(zle_since)}")

    # Pola opcjonalne (od rewizji 2.2) tak samo: wylacznie na koncu. Odbiorca
    # rozpoznaje ich brak po dlugosci, wiec pole obowiazkowe za opcjonalnym
    # nie mialoby stalego offsetu.
    zle_opt = []
    for layout_name, layout in sorted(c.items()):
        if not (isinstance(layout, list) and layout and isinstance(layout[0], dict)
                and "offset" in layout[0]):
            continue
        widziane = False
        for f in layout:
            if f.get("optional"):
                widziane = True
            elif widziane:
                zle_opt.append(f"{layout_name}.{f['name']}")
    rep.check(not zle_opt,
              "Pola opcjonalne leza wylacznie na koncu ukladu",
              f"pole obowiazkowe za opcjonalnym: {', '.join(zle_opt)}")

    # CAL_POINT (rewizja 2.2): zadanie i odpowiedz w jednej ramce.
    if c.get("cal_point_request_layout"):
        rq = spec_mod.layout_len(c["cal_point_request_layout"])
        rs = spec_mod.layout_len(c["cal_point_response_layout"])
        rep.check(rq <= c["meta"]["can"]["max_dlc"]
                  and rs <= int(c["response_max_data"]),
                  f"CAL_POINT miesci sie w jednej ramce (zadanie {rq} B, "
                  f"odpowiedz {rs} B <= {c['response_max_data']} B)")

    # GET_TIME/SET_TIME: wezly sprawdzaja dlugosc >= 7, uklad zamrozony w calosci.
    if c.get("time_layout"):
        tl = spec_mod.layout_len(c["time_layout"])
        rep.check(tl == 7, f"Uklad zegara GET_TIME/SET_TIME ma 7 B ({tl} B)",
                  "MPSWP i MPCC odrzucaja SET_TIME krotsze niz 7 B i zwracaja "
                  "7 B w GET_TIME — zmiana dlugosci lamie oba wezly.")

    # SET_TIME_SYNC: wezly sprzed 2.1 czytaja UNIX z offsetu 0 przy dlugosci
    # >= 4 i pomijaja reszte. Przesuniecie UNIX albo MS ustawialoby im zegar
    # na wartosc z innego pola — bez zadnego sygnalu bledu.
    tsl = {f["name"]: f for f in c.get("time_sync_layout") or []}
    if tsl:
        prefiks = (tsl.get("UNIX", {}).get("offset") == 0
                   and tsl.get("UNIX", {}).get("ctype") == "u32"
                   and tsl.get("MS", {}).get("offset") == 4
                   and tsl.get("MS", {}).get("ctype") == "u16")
        rep.check(prefiks,
                  "SET_TIME_SYNC zachowuje zamrozony prefiks UNIX u32 @0, MS u16 @4",
                  "Wezly sprzed rewizji 2.1 czytaja sekundy z offsetu 0 — "
                  "przesuniecie pola ustawiloby im zegar na wartosc innego pola.")
        tlen = spec_mod.layout_len(c["time_sync_layout"])
        rep.check(tlen <= c["meta"]["can"]["max_dlc"],
                  f"Ladunek SET_TIME_SYNC miesci sie w jednej ramce ({tlen} B <= 8 B)",
                  "Rozgloszenie nie jest segmentowane.")
        lm = int((c.get("time_sync") or {}).get("legacy_min_len", 4))
        rep.check(lm == 4, "time_sync.legacy_min_len odpowiada wezlom sprzed 2.1 (4 B)",
                  f"podano {lm} — MPSWP i MPCC przyjmuja ramke od 4 B")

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

    # --- uklady ladunkow zdarzen --------------------------------------------
    # Warstwa wspolna oznacza czesc pol jako 'bits: device_specific' — nie moze
    # nadac im bitow, bo zaleza od peryferiow wezla. Odeslanie bez adresu
    # znaczyloby tyle, co proza sprzed ADR 0003, wiec obecnosc tych bitow
    # w device.yaml jest wymagana, nie zalecana.
    filled = dev.universal_event_field_bits
    odeslane = [f"{ev}.{f['name']}"
                for ev, fields in (c.get("event_payloads") or {}).items()
                for f in fields if f.get("bits") == "device_specific"]
    brak = [k for k in odeslane if not filled.get(k)]
    rep.check(not brak,
              f"Pola odeslane przez warstwe wspolna maja bity w device.yaml "
              f"({len(odeslane)} pol)",
              f"bez definicji w 'universal_event_field_bits': {', '.join(brak)}")

    nadmiar = [k for k in filled if k not in odeslane]
    rep.check(not nadmiar,
              "'universal_event_field_bits' opisuje wylacznie pola odeslane",
              f"warstwa wspolna nie odsyla: {', '.join(nadmiar)}")

    # Kazde zdarzenie wlasne ma uklad ladunku albo jest jawnie wymienione jako
    # bezdanowe. Milczenie jest tu nieodroznialne od przeoczenia.
    own = {e["name"] for e in dev.device_events}
    described = set(dev.device_event_payloads) | set(dev.device_events_without_payload)
    rep.check(not (own - described),
              f"Kazde zdarzenie wlasne ma opisany ladunek ({len(own)} zdarzen)",
              f"bez opisu: {', '.join(sorted(own - described))}")
    rep.check(not (described - own),
              "Opisy ladunkow dotycza istniejacych zdarzen wlasnych",
              f"opisane, lecz niezadeklarowane: {', '.join(sorted(described - own))}")
    rep.check(not (set(dev.device_event_payloads) & set(dev.device_events_without_payload)),
              "Zdarzenie wlasne nie jest zarazem bezdanowe i z ladunkiem")

    # Spojnosc ukladow: offsety ciagle od zera, dlugosc miesci sie w ramce CAN,
    # bity i wartosci bez powtorzen i w zakresie typu pola. Kontrole sa zbiorcze
    # — szczegol trafia do komunikatu, zeby raport nie rosl o wiersz na pole.
    bad_off, too_long, bad_bits, bad_names, bad_type = [], [], [], [], []
    for ev, fields in sorted(dev.resolved_event_payloads().items()):
        pos = 0
        for f in fields:
            if f["offset"] != pos:
                bad_off.append(f"{ev}.{f['name']}: offset {f['offset']}, oczekiwano {pos}")
            pos += spec_mod.CTYPE_SIZE[f["ctype"]] * f.get("len", 1)

            width = 8 * spec_mod.CTYPE_SIZE[f["ctype"]] * f.get("len", 1)
            bits = f.get("bits") if isinstance(f.get("bits"), list) else []
            nums = [b["bit"] for b in bits]
            if _dups(nums):
                bad_bits.append(f"{ev}.{f['name']}: powtorzone bity {_dups(nums)}")
            poza = [n for n in nums if not 0 <= n < width]
            if poza:
                bad_bits.append(f"{ev}.{f['name']}: bity {poza} poza polem {width}-bitowym")

            vals = f.get("values") or []
            names = [b["name"] for b in bits] + [v["name"] for v in vals]
            if _dups(names):
                bad_names.append(f"{ev}.{f['name']}: powtorzone nazwy {_dups(names)}")
            if _dups([v["value"] for v in vals]):
                bad_names.append(f"{ev}.{f['name']}: powtorzone wartosci")
            # YAML 1.1 czyta gole ON/OFF/YES/NO jako wartosci logiczne, przez co
            # nazwa trafia do generatora jako True/False i wychodzi z niego jako
            # MPC_..._True. Cicho, bo sam plik wyglada poprawnie.
            nie_lancuch = [n for n in names if not isinstance(n, str)]
            if nie_lancuch:
                bad_type.append(f"{ev}.{f['name']}: {nie_lancuch}")
        if pos > 8:
            too_long.append(f"{ev}: {pos} B")

    n_pol = sum(len(f) for f in dev.resolved_event_payloads().values())
    rep.check(not bad_off, f"Offsety ladunkow zdarzen ciagle od zera ({n_pol} pol)",
              "; ".join(bad_off))
    rep.check(not too_long, "Ladunki zdarzen miesza sie w ramce CAN",
              f"zdarzenia nie sa segmentowane, limit 8 B: {'; '.join(too_long)}")
    rep.check(not bad_bits, "Bity pol unikalne i w zakresie typu",
              "; ".join(bad_bits))
    rep.check(not bad_names, "Nazwy i wartosci pol wyliczeniowych unikalne",
              "; ".join(bad_names))
    rep.check(not bad_type, "Nazwy wartosci sa lancuchami",
              f"YAML odczytal jako inny typ — uj w cudzyslow: {'; '.join(bad_type)}")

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

    # Parametry uniwersalne warunkowane zdolnoscia (od rewizji 2.1: parametry
    # wzorca czasu). Wezel z TIME_SOURCE bez TIME_SYNC_PERIOD nie da sie
    # skonfigurowac z hosta generycznego; wezel bez TIME_SOURCE z tym
    # parametrem udaje wzorzec, ktorym nie jest.
    declared_caps = set(dev.device.get("capabilities", []))
    implemented = set(dev.device.get("universal_params_implemented", []))
    zle = []
    for prm in c["universal_params"]:
        cap = prm.get("capability")
        if not cap:
            continue
        if cap in declared_caps and prm["name"] not in implemented:
            zle.append(f"{prm['name']}: wymagany przy {cap}, brak w universal_params_implemented")
        if cap not in declared_caps and prm["name"] in implemented:
            zle.append(f"{prm['name']}: wymaga zdolnosci {cap}, ktorej wezel nie deklaruje")
    rep.check(not zle, "Parametry warunkowane zdolnoscia zgodne z CAPABILITIES",
              "\n".join(zle))
    rep.check(not ("TIME_SYNC_PRECISE" in declared_caps and "TIME_SYNC" not in declared_caps),
              "TIME_SYNC_PRECISE deklarowane wraz z TIME_SYNC",
              "Synchronizacja precyzyjna uzupelnia zgrubna, nie zastepuje jej — "
              "bez SET_TIME_SYNC wezel nie zna sekundy, do ktorej odnosi poprawke.")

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

    # --- granice parametrow wzgledem typu -----------------------------------
    # Tablica parametrow w C trzyma min/max/def w polu int32_t. Granica spoza
    # zakresu typu albo default poza [min, max] daje parametr, ktorego nie da
    # sie poprawnie zapisac (zgloszenie CanGeigerProbe 2026-12-13: u32 max
    # 4000000000 jako int32 = -294967296, kazdy WRITE_PARAM odrzucony).
    bad: list[str] = []
    wide: list[str] = []
    for prm in dev.all_params:
        typ = prm.get("type")
        vals = {k: prm.get(k) for k in ("min", "max", "default")}
        if typ not in PARAM_TYPE_RANGE and typ != "f32":
            bad.append(f"{prm['name']}: nieznany typ {typ!r}")
            continue
        if any(v is None for v in vals.values()):
            bad.append(f"{prm['name']}: brak min/max/default")
            continue
        if typ == "f32":
            fv = {k: float(v) for k, v in vals.items()}
            if not all(math.isfinite(v) and abs(v) <= F32_MAX for v in fv.values()):
                bad.append(f"{prm['name']} (f32): wartosc nieskonczona "
                           f"albo poza zakresem float")
            elif not fv["min"] <= fv["default"] <= fv["max"]:
                bad.append(f"{prm['name']}: nie zachodzi min <= default <= max "
                           f"({fv['min']} / {fv['default']} / {fv['max']})")
            continue
        lo, hi = PARAM_TYPE_RANGE[typ]
        iv = {k: int(v) for k, v in vals.items()}
        out_of_type = [f"{k} {v}" for k, v in iv.items() if not lo <= v <= hi]
        if out_of_type:
            bad.append(f"{prm['name']} ({typ}, {lo}..{hi}): "
                       + ", ".join(out_of_type))
        elif not iv["min"] <= iv["default"] <= iv["max"]:
            bad.append(f"{prm['name']}: nie zachodzi min <= default <= max "
                       f"({iv['min']} / {iv['default']} / {iv['max']})")
        if typ.startswith("u") and max(iv.values()) > INT32_MAX:
            wide.append(f"{prm['name']} ({typ}): {max(iv.values())}")
    rep.check(not bad, "Granice i wartosci domyslne parametrow mieszcza sie "
                       "w typie, min <= default <= max", "\n".join(bad))
    rep.warn(not wide,
             "Parametry bez znaku nie przekraczaja INT32_MAX",
             "\n".join(wide) + "\nW tablicy C granica ma wzorzec bitowy ujemnej "
             "liczby int32 - wezel MUSI porownywac typy bez znaku jako "
             "uint32_t (docs/integracja.md §6, canconf WR-010)")

    # --- tory kalibrowane (rewizja 2.2, ADR 0010) ----------------------------
    # CAL_POINT bez listy torow = host nie wie, co wolno kalibrowac; lista bez
    # zdolnosci = deklaracja martwa. Wspolczynniki musza byc parametrami
    # kalibracyjnymi f32 — inaczej CAL_LOCK ich nie chroni, a host generyczny
    # zapisze je jako liczby calkowite.
    has_cal = "CAL_POINT" in declared_caps
    chans = dev.calibration_channels
    rep.check(has_cal == bool(chans),
              "CAL_POINT w CAPABILITIES wtedy i tylko wtedy, gdy jest "
              "sekcja calibration_channels",
              "zdolnosc bez torow" if has_cal else "tory bez zdolnosci CAL_POINT")
    if chans:
        byname = {p_["name"]: p_ for p_ in dev.device_params}
        lo_c1, hi_c1 = (c.get("cal_coefficients") or {}).get("c1_range", [0.5, 1.5])
        zle_cal, szer = [], []
        qs = [ch["quantity"]["id"] for ch in chans]
        if _dups(qs):
            zle_cal.append(f"powtorzona wielkosc: {_hx(_dups(qs))}")
        for ch in chans:
            qn = ch["quantity"]["name"]
            for role in ("c0", "c1"):
                pn = ch.get(role)
                prm = byname.get(pn)
                if prm is None:
                    zle_cal.append(f"{qn}.{role}: parametr '{pn}' nie istnieje "
                                   f"w device_params")
                    continue
                if prm.get("type") != "f32":
                    zle_cal.append(f"{qn}.{role} = {pn}: typ {prm.get('type')}, "
                                   f"wymagany f32")
                if not prm.get("calibration"):
                    zle_cal.append(f"{qn}.{role} = {pn}: brak flagi calibration")
                if prm.get("access") != "rw" or prm.get("storage") != "nv":
                    zle_cal.append(f"{qn}.{role} = {pn}: wymagane rw i nv")
                if role == "c1" and prm.get("type") == "f32" and not (
                        lo_c1 <= float(prm["min"]) and float(prm["max"]) <= hi_c1
                        and float(prm["min"]) <= 1.0 <= float(prm["max"])):
                    szer.append(f"{pn}: {prm['min']}..{prm['max']} "
                                f"(konwencja {lo_c1}..{hi_c1}, z 1,0)")
        rep.check(not zle_cal, "Tory kalibrowane wskazuja parametry kalibracyjne "
                               "f32 rw/nv", "\n".join(zle_cal))
        rep.warn(not szer, "Zakres C1 torow kalibrowanych zgodny z konwencja",
                 "\n".join(szer))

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
def _norm_cap(s: str) -> str:
    """Nazwa zdolnosci bez roznic zapisu: PARAMS_NV i ParamsNv to jedno."""
    return s.replace("_", "").upper()


def validate_csharp_host(devices: list[spec_mod.DeviceSpec], rep: Report) -> None:
    """Kontrola recznie utrzymywanych kopii w hoscie C# (ADR 0004).

    CanSensorHub jako jedyny odbiorca protokolu nie korzysta z generatora —
    warstwa protokolu jest tam przepisana w C#. Zbior zdolnosci istnieje wiec
    u niego jako literal, z ktorego korzysta symulator przy budowaniu sztucznej
    ramki identyfikacyjnej. Rozejscie sie z device.yaml sprawia, ze wezel
    symulowany opisuje sie inaczej niz rzeczywisty, czyli narzedzie sluzace do
    pracy bez sprzetu przestaje odwzorowywac sprzet.

    Usuniecia kopii nie da sie dzis zastosowac: maska pochodzi z device.yaml
    kazdego wezla, a te leza w repozytoriach, ktorych publiczny CanSensorHub
    nie wpina. Kontrola zastepuje zatem usuniecie kopii jej pilnowaniem —
    uzasadnienie w ADR 0004.

    Pomijana, gdy CanSensorHub nie jest rozwiniety obok. Miejscem uruchomienia
    jest drzewo robocze z wszystkimi repozytoriami rodziny, czyli dokladnie to,
    w ktorym zmienia sie device.yaml.
    """
    src = pathlib.Path(__file__).resolve().parents[2] / "CanSensorHub" / "src"
    if not src.is_dir():
        return

    rep.section("Kopie w hoscie C# (CanSensorHub, ADR 0004)")

    # 1. Wyliczenie DeviceCapability wobec sekcji 'capabilities' warstwy wspolnej.
    core = src / "CanSensorHub.Core" / "Protocol" / "DeviceIdentity.cs"
    if not core.is_file():
        rep.warn(False, "DeviceIdentity.cs odnaleziony", f"nie ma pliku {core}")
    else:
        txt = core.read_text(encoding="utf-8", errors="replace")
        blok = re.search(r"enum\s+DeviceCapability\s*:\s*uint\s*\{(.*?)\n\}", txt, re.S)
        cs_bits = {}
        if blok:
            for name, shift in re.findall(r"(\w+)\s*=\s*1u\s*<<\s*(\d+)", blok.group(1)):
                cs_bits[_norm_cap(name)] = int(shift)
        yaml_bits = {c["name"]: c["bit"]
                     for c in (devices[0].base.common.get("capabilities") or [])}
        # Zly numer bitu myli dekodowanie zawsze. Brak wpisu szkodzi dopiero,
        # gdy zdolnosc deklaruje jakis wezel (symulator nie zbuduje jego maski,
        # co i tak wykazuje kontrola 2). Zdolnosc nowej rewizji, ktorej nie
        # uzywa jeszcze zaden wezel, moze poczekac na host — ostrzezenie.
        uzywane = {_norm_cap(cp) for d in devices
                   for cp in d.device.get("capabilities", [])}
        rozjazd, czeka = [], []
        for n, b in sorted(yaml_bits.items()):
            cb = cs_bits.get(_norm_cap(n))
            if cb == b:
                continue
            if cb is None and _norm_cap(n) not in uzywane:
                czeka.append(f"{n} (bit {b})")
            else:
                rozjazd.append(f"{n}: YAML bit {b}, C# bit {cb}")
        rep.check(not rozjazd,
                  f"Wyliczenie DeviceCapability zgodne z warstwa wspolna "
                  f"({len(yaml_bits)} zdolnosci)",
                  "; ".join(rozjazd))
        rep.warn(not czeka,
                 "DeviceCapability zna wszystkie zdolnosci warstwy wspolnej",
                 "brak w C#: " + ", ".join(czeka) + " — zadna z nich nie jest "
                 "jeszcze deklarowana przez wezel; dopisac w CanSensorHub przed "
                 "pierwszym wezlem, ktory ja zadeklaruje")

    # 2. Maski per-wezel wobec 'capabilities' w device.yaml danego wezla.
    for dev in devices:
        modul = dev.name.capitalize()
        plik = (src / f"CanSensorHub.Modules.{modul}" / "Protocol"
                / f"{modul}Protocol.cs")
        if not plik.is_file():
            rep.warn(False, f"Maska zdolnosci modulu {modul} odnaleziona",
                     f"nie ma pliku {plik}")
            continue
        txt = plik.read_text(encoding="utf-8", errors="replace")
        blok = re.search(r"class\s+\w*Capabilities\s*\{(.*?)\n\}", txt, re.S)
        if not blok:
            rep.warn(False, f"Maska zdolnosci modulu {modul} rozpoznana",
                     "nie znaleziono klasy *Capabilities")
            continue
        cs = {_norm_cap(n) for n in re.findall(r"DeviceCapability\.(\w+)",
                                               blok.group(1))}
        yaml = {_norm_cap(c) for c in dev.device.get("capabilities", [])}
        rep.check(cs == yaml,
                  f"Maska {modul}Capabilities zgodna z device.yaml "
                  f"({len(yaml)} zdolnosci)",
                  f"tylko w C#: {sorted(cs - yaml)}; "
                  f"tylko w device.yaml: {sorted(yaml - cs)}")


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
    print(f"Rewizja standardu    : {base.revision}")
    print(f"Wersja ukladu ID     : {base.proto_version}")
    print(f"Skrot warstwy wspolnej: {base.base_hash}")

    validate_common(base, rep)

    if args:
        paths = [pathlib.Path(a).resolve() for a in args]
    else:
        paths = spec_mod.discover_devices()
        if paths:
            print(f"\nWykryto {len(paths)} specyfikacji urzadzen.")
        else:
            # Samodzielny klon (np. CI): bez repozytoriow wezlow obok sprawdzamy
            # przyklady z examples/, zeby reguly urzadzen tez byly wykonane.
            ex_root = spec_mod.COMMON_ROOT.parent / "examples"
            paths = sorted(ex_root.glob("*/protocol/device.yaml")) \
                if ex_root.is_dir() else []
            if paths:
                print(f"\nBrak repozytoriow wezlow obok — sprawdzam "
                      f"{len(paths)} przyklad(y) z examples/.")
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
    validate_csharp_host(devices, rep)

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
