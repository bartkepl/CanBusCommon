"""
PAR — parametry konfiguracyjne.

Suita opiera sie na LIST_PARAMS, czyli na tym, co wezel sam o sobie mowi.
Tester nie ma tablicy parametrow zadnego urzadzenia i miec jej nie moze — to
warstwa device-specific. Sprawdzalne sa za to trzy rzeczy, ktore nie wymagaja
znajomosci typu:

  * parametry UNIWERSALNE maja zamrozony numer, typ i zakres, wiec deklaracje
    wezla mozna zestawic ze wspolna baza;
  * kazdy zadeklarowany parametr musi dac sie odczytac, a dlugosc odpowiedzi
    musi zgadzac sie z typem, ktory wezel sam podal;
  * numery musza lezec we wlasciwych zakresach warstw.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..standard import (PARAM_FLAG_CALIBRATION, PARAM_FLAG_NONVOLATILE,
                        PARAM_FLAG_WRITABLE)
from ..verdict import Level

TITLE = "Parametry konfiguracyjne"

TYPE_SIZE = {"u8": 1, "u16": 2, "u32": 4, "i16": 2, "i32": 4, "f32": 4}
STRUCT_FMT = {"u8": "B", "u16": "H", "u32": "I", "i16": "h", "i32": "i", "f32": "f"}

ALL = ("PAR-001", "PAR-002", "PAR-003", "PAR-004", "PAR-005", "PAR-006",
       "PAR-007", "PAR-008", "PAR-009", "PAR-010", "PAR-011")


def run(ctx: Context):
    std, dev = ctx.std, ctx.device

    gate = ctx.gate("PAR-001", Level.READONLY)
    if gate:
        for cid in ALL:
            yield ctx.skip(cid, gate.detail)
        return

    if ctx.probe("LIST_PARAMS") != "present":
        reason = ("komenda LIST_PARAMS nieobslugiwana przez wezel — bez "
                  "enumeracji parametrow tester nie wie, o co pytac")
        for cid in ("PAR-001", "PAR-002", "PAR-003", "PAR-004", "PAR-005",
                    "PAR-006", "PAR-007"):
            yield ctx.skip(cid, reason)
        yield from _without_list(ctx)
        return

    ex = ctx.req("LIST_PARAMS", note="LIST_PARAMS")
    payload = ex.payload
    if payload is None:
        for cid in ALL:
            yield ctx.skip(cid, f"LIST_PARAMS: {ex.describe()}")
        return

    # --- PAR-001: dlugosc podzielna przez rozmiar rekordu -------------------
    # Rozmiar bierze sie z common.yaml (record_layouts.param_entry), nie ze
    # stalej w kodzie — patrz zgloszenie Z2.
    rec = std.record_for("LIST_PARAMS")
    size = rec["len"] if rec else 3
    ok_len = len(payload) % size == 0 and len(payload) > 0
    yield ctx.verdict(
        "PAR-001", ok_len,
        ok_detail=f"{len(payload) // size} parametrow w {len(payload)} B "
                  f"(rekord {size} B)",
        fail_detail=f"{len(payload)} B nie dzieli sie przez {size} — rozbior "
                    f"calej listy jest przesuniety",
        expected=f"wielokrotnosc {size}", observed=f"{len(payload)} B",
        evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms)
    if not ok_len:
        for cid in ALL[1:]:
            yield ctx.skip(cid, "lista parametrow nie nadaje sie do rozbioru")
        return

    off = rec["offsets"] if rec else {"ID": 0, "TYPE": 1, "FLAGS": 2}
    entries = []
    for i in range(0, len(payload), size):
        pid = payload[i + off["ID"]]
        tcode = payload[i + off["TYPE"]]
        flags = payload[i + off["FLAGS"]]
        entries.append({
            "id": pid, "type_code": tcode,
            "type": std.param_type_codes.get(tcode),
            "flags": flags,
            "writable": bool(flags & PARAM_FLAG_WRITABLE),
            "nonvolatile": bool(flags & PARAM_FLAG_NONVOLATILE),
            "calibration": bool(flags & PARAM_FLAG_CALIBRATION),
        })
    dev.params = entries

    # --- PAR-002: unikalnosc i zero -----------------------------------------
    ids = [e["id"] for e in entries]
    dups = sorted({i for i in ids if ids.count(i) > 1})
    yield ctx.verdict(
        "PAR-002", not dups and 0x00 not in ids,
        ok_detail=f"{len(ids)} parametrow, identyfikatory unikalne",
        fail_detail=("identyfikatory powtorzone: "
                     + ", ".join(f"0x{d:02X}" for d in dups) if dups else "")
                    + ("; identyfikator 0x00 jest niedozwolony"
                       if 0x00 in ids else ""),
        expected="identyfikatory unikalne, rozne od 0x00",
        observed=", ".join(f"0x{i:02X}" for i in ids), evidence=ctx.ev(ex))

    # --- PAR-003: obowiazkowe ------------------------------------------------
    mandatory = {int(p["id"]): p["name"] for p in std.common.common["universal_params"]
                 if p.get("mandatory")}
    missing = [f"0x{pid:02X} {name}" for pid, name in mandatory.items()
               if pid not in ids]
    yield ctx.verdict(
        "PAR-003", not missing,
        ok_detail="NODE_ID i TELEMETRY_PERIOD zadeklarowane",
        fail_detail="brak parametrow obowiazkowych: " + ", ".join(missing),
        expected=", ".join(f"0x{p:02X} {n}" for p, n in mandatory.items()),
        observed=", ".join(missing) or "komplet")

    # --- PAR-004: typy parametrow uniwersalnych -----------------------------
    bad_types, unknown_codes = [], []
    for e in entries:
        if e["type"] is None:
            unknown_codes.append(f"0x{e['id']:02X}: kod typu {e['type_code']}")
            continue
        std_p = std.universal_params.get(e["id"])
        if std_p and std_p["type"] != e["type"]:
            bad_types.append(f"0x{e['id']:02X} {std_p['name']}: zgloszono "
                             f"{e['type']}, standard wymaga {std_p['type']}")
    yield ctx.verdict(
        "PAR-004", not bad_types and not unknown_codes,
        ok_detail="typy parametrow uniwersalnych zgodne ze wspolna baza",
        fail_detail="; ".join(bad_types + unknown_codes)
                    + (" (kodowanie bajtu typu: common.yaml/param_type_codes)"
                       if unknown_codes else ""),
        expected="typ zgodny z common.yaml",
        observed="; ".join(bad_types + unknown_codes) or "zgodne")

    # --- PAR-005: zakresy warstw ---------------------------------------------
    u_first, u_last = std.range_of_tier("param_ids", "universal")
    d_first, d_last = std.range_of_tier("param_ids", "device_specific")
    misplaced = []
    for e in entries:
        pid = e["id"]
        if u_first <= pid <= u_last and pid not in std.universal_params:
            misplaced.append(f"0x{pid:02X}: numer z zakresu uniwersalnego "
                             f"(0x{u_first:02X}-0x{u_last:02X}), a wspolna baza "
                             f"nie przydziela mu znaczenia")
        elif not (u_first <= pid <= u_last or d_first <= pid <= d_last):
            misplaced.append(f"0x{pid:02X}: poza zakresami przestrzeni nazw")
    yield ctx.verdict(
        "PAR-005", not misplaced,
        ok_detail="numery we wlasciwych zakresach warstw",
        fail_detail="; ".join(misplaced),
        expected=f"0x{u_first:02X}-0x{u_last:02X} uniwersalne, "
                 f"0x{d_first:02X}-0x{d_last:02X} device-specific",
        observed="; ".join(misplaced) or "zgodne")

    # --- PAR-006 / PAR-007 / PAR-008: odczyty -------------------------------
    unreadable, wrong_len, out_of_range = [], [], []
    for e in entries:
        exr = ctx.req("READ_PARAM", arg=e["id"],
                      note=f"READ_PARAM 0x{e['id']:02X}")
        if exr.status != 0x00:
            unreadable.append(f"0x{e['id']:02X}: {ctx.status_text(exr)}")
            continue
        e["raw"] = exr.data
        size = TYPE_SIZE.get(e["type"] or "", None)
        if size is not None and len(exr.data) != size:
            wrong_len.append(f"0x{e['id']:02X}: typ {e['type']} wymaga {size} B, "
                             f"odebrano {len(exr.data)} B")
            continue
        if size is not None:
            e["value"] = struct.unpack_from("<" + STRUCT_FMT[e["type"]],
                                            exr.data, 0)[0]
            std_p = std.universal_params.get(e["id"])
            if std_p is not None:
                lo, hi = int(std_p["min"]), int(std_p["max"])
                if not lo <= e["value"] <= hi:
                    out_of_range.append(
                        f"0x{e['id']:02X} {std_p['name']} = {e['value']}, "
                        f"zakres standardu {lo}-{hi}")

    yield ctx.verdict(
        "PAR-006", not unreadable,
        ok_detail=f"odczytano wszystkie {len(entries)} zadeklarowanych parametrow",
        fail_detail="parametry zadeklarowane, a nieodczytywalne: "
                    + "; ".join(unreadable),
        expected="status OK dla kazdego identyfikatora z listy",
        observed="; ".join(unreadable) or "wszystkie odczytane")

    yield ctx.verdict(
        "PAR-007", not wrong_len,
        ok_detail="dlugosci odpowiedzi zgodne z zadeklarowanymi typami",
        fail_detail="; ".join(wrong_len),
        expected="liczba bajtow rowna rozmiarowi typu",
        observed="; ".join(wrong_len) or "zgodne")

    yield ctx.verdict(
        "PAR-008", not out_of_range,
        ok_detail="wartosci parametrow uniwersalnych w zakresach standardu",
        fail_detail="; ".join(out_of_range) + ". Wartosc poza zakresem oznacza "
                    "brak walidacji zapisu albo uszkodzona pamiec nieulotna",
        expected="wartosc w przedziale min-max ze wspolnej bazy",
        observed="; ".join(out_of_range) or "w zakresie")

    yield from _without_list(ctx)


def _without_list(ctx: Context):
    """Kontrole, ktore nie potrzebuja LIST_PARAMS."""
    std, dev = ctx.std, ctx.device
    ids = {e["id"] for e in dev.params}

    # --- PAR-009: identyfikator nieistniejacy -------------------------------
    candidates = [0x00] + [v for v in range(0xF0, 0xFF) if v not in ids][:1]
    bad = []
    for pid in candidates:
        ex = ctx.req("READ_PARAM", arg=pid,
                     note=f"READ_PARAM nieistniejacy 0x{pid:02X}")
        if ex.status != 0x02:
            bad.append(f"0x{pid:02X}: "
                       + (ctx.status_text(ex) if ex.answered else "brak odpowiedzi"))
    yield ctx.verdict(
        "PAR-009", not bad,
        ok_detail=f"odrzucone kodem ERR_BAD_PARAM: "
                  f"{', '.join(f'0x{p:02X}' for p in candidates)}",
        fail_detail="; ".join(bad) + ". Odpowiedz inna niz ERR_BAD_PARAM "
                    "podsuwa hostowi wartosc wzieta znikad",
        expected="ERR_BAD_PARAM (0x02)", observed="; ".join(bad) or "ERR_BAD_PARAM")

    # --- PAR-010: NODE_ID ----------------------------------------------------
    ex = ctx.req("READ_PARAM", arg=0x01, note="READ_PARAM NODE_ID")
    if ex.status != 0x00 or not ex.data:
        yield ctx.skip("PAR-010", f"parametr NODE_ID nie zostal odczytany "
                                  f"({ctx.status_text(ex)})")
    else:
        value = ex.data[0]
        yield ctx.verdict(
            "PAR-010", value == ctx.s.node,
            ok_detail=f"NODE_ID = 0x{value:02X}",
            fail_detail=f"NODE_ID = 0x{value:02X}, a wezel odpowiada pod "
                        f"adresem 0x{ctx.s.node:02X}",
            expected=f"0x{ctx.s.node:02X}", observed=f"0x{value:02X}",
            evidence=ctx.ev(ex))

    # --- PAR-011: telemetria syntetyczna ------------------------------------
    ex = ctx.req("READ_PARAM", arg=0x06, note="READ_PARAM TELEMETRY_SYNTH")
    if ex.status == 0x02 or ex.status == 0x01:
        yield ctx.skip("PAR-011", "parametr TELEMETRY_SYNTH nie jest "
                                  "zaimplementowany — zachowanie domyslne "
                                  "(brak wartosci syntetycznych)")
    elif ex.status != 0x00 or not ex.data:
        yield ctx.skip("PAR-011", f"parametr nie zostal odczytany "
                                  f"({ctx.status_text(ex)})")
    else:
        value = ex.data[0]
        yield ctx.verdict(
            "PAR-011", value == 0, soft=True,
            ok_detail="TELEMETRY_SYNTH = 0",
            fail_detail="TELEMETRY_SYNTH = 1 — kanal bez zrodla nadaje wartosci "
                        "wymyslone zamiast zglaszac brak danych. Ustawienie "
                        "nie nalezy do instalacji pomiarowej, a odczyty z tego "
                        "przebiegu nie sa swiadectwem o czujnikach",
            expected="0", observed=str(value), evidence=ctx.ev(ex))
