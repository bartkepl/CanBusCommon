"""
CAP — bitmapa CAPABILITIES i jej pokrycie w rzeczywistosci.

Sedno testu wobec wezla nieznanego typu. Host generyczny — rejestrator, monitor
ruchu, to narzedzie — konfiguruje sie wylacznie na podstawie tej bitmapy. Jesli
bitmapa klamie, klamie w sposob, ktorego host nie ma jak zauwazyc: buduje swoja
konfiguracje na deklaracji i dowiaduje sie prawdy dopiero przy uzyciu.

Dlatego kontrola idzie w obie strony. CAP-010 szuka funkcji zadeklarowanych,
a nieobecnych. CAP-011 — obecnych, a niezadeklarowanych. Pierwsze prowadzi do
bledow w czasie pracy, drugie do funkcji martwej, z ktorej nikt nigdy nie
skorzysta.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..standard import CAPABILITY_COVERAGE
from ..verdict import Level

TITLE = "Bitmapa CAPABILITIES"


def run(ctx: Context):
    std, dev = ctx.std, ctx.device

    gate = ctx.gate("CAP-001", Level.READONLY)
    if gate:
        for cid in ("CAP-001", "CAP-002", "CAP-003", "CAP-010", "CAP-011"):
            yield ctx.skip(cid, gate.detail)
        return

    from_info = dev.capabilities
    if dev.info_raw is not None and len(dev.info_raw) >= 28:
        from_info = struct.unpack_from("<I", dev.info_raw, 24)[0]

    ex = ctx.req("GET_CAPABILITIES", note="GET_CAPABILITIES")

    if ex.status == 0x01:
        yield ctx.fail("CAP-001", "komenda nieobslugiwana — host generyczny nie "
                                  "ma jak ustalic, co wezel potrafi",
                       expected="odpowiedz z bitmapa u32",
                       observed=ctx.status_text(ex), evidence=ctx.ev(ex))
        from_cmd = None
    elif ex.status is None:
        yield ctx.fail("CAP-001", "brak odpowiedzi na GET_CAPABILITIES",
                       expected="odpowiedz z bitmapa u32",
                       observed=ex.describe(), evidence=ctx.ev(ex))
        from_cmd = None
    else:
        ok_len = len(ex.data) >= 4
        from_cmd = struct.unpack_from("<I", ex.data, 0)[0] if ok_len else None
        yield ctx.verdict(
            "CAP-001", ok_len and ex.status == 0x00,
            ok_detail=f"bitmapa 0x{from_cmd:08X}" if from_cmd is not None else "",
            fail_detail=f"odpowiedz {ctx.status_text(ex)}, dane {len(ex.data)} B",
            expected="status OK i 4 bajty danych",
            observed=f"{ctx.status_text(ex)}, {len(ex.data)} B",
            evidence=ctx.ev(ex), elapsed_ms=ex.latency_ms)

    caps = from_info if from_info is not None else from_cmd
    dev.capabilities = caps
    dev.capability_names = std.capability_names(caps) if caps is not None else []

    # --- CAP-002: dwa zrodla tej samej informacji ---------------------------
    if from_info is None or from_cmd is None:
        yield ctx.skip("CAP-002", "bitmapa dostepna tylko jednym z dwoch zrodel")
    else:
        yield ctx.verdict(
            "CAP-002", from_info == from_cmd,
            ok_detail=f"oba zrodla podaja 0x{from_info:08X}",
            fail_detail=f"GET_INFO podaje 0x{from_info:08X}, GET_CAPABILITIES "
                        f"0x{from_cmd:08X} — roznia sie bity "
                        f"{_bit_list(from_info ^ from_cmd, std)}",
            expected="wartosci rowne",
            observed=f"GET_INFO 0x{from_info:08X} / "
                     f"GET_CAPABILITIES 0x{from_cmd:08X}", evidence=ctx.ev(ex))

    if caps is None:
        for cid in ("CAP-003", "CAP-010", "CAP-011"):
            yield ctx.skip(cid, "nie udalo sie odczytac bitmapy CAPABILITIES")
        return

    # --- CAP-003: bity spoza zakresu ----------------------------------------
    undefined = std.undefined_capability_bits(caps)
    yield ctx.verdict(
        "CAP-003", not undefined, soft=True,
        ok_detail=f"zgloszone: {', '.join(dev.capability_names) or 'brak'}",
        fail_detail=f"ustawione bity bez definicji w common.yaml: {undefined}. "
                    f"Albo pomylka, albo wezel nowszy od standardu, wedlug "
                    f"ktorego jest badany (base_hash {std.base_hash})",
        expected="wylacznie bity zdefiniowane",
        observed=f"0x{caps:08X}, bity nieznane {undefined}")

    # --- CAP-010 / CAP-011: pokrycie w obie strony --------------------------
    declared_missing: list = []
    undeclared_present: list = []
    undecided: list = []

    for cov in CAPABILITY_COVERAGE:
        bit = std.capability_bits.get(cov.capability)
        if bit is None:
            continue
        declared = bool(caps & (1 << bit))
        state = _observe(ctx, cov)

        if state == "present" and not declared:
            undeclared_present.append(f"{cov.capability} ({cov.opcodes[0]} "
                                      f"odpowiada)" if cov.opcodes
                                      else cov.capability)
        elif state == "absent" and declared:
            declared_missing.append(
                f"{cov.capability} (zgloszone, a {', '.join(cov.opcodes)} "
                f"zwraca ERR_UNKNOWN_CMD)")
        elif state == "unknown":
            reason = cov.undetectable or "brak sondy dla tego poziomu ingerencji"
            undecided.append(f"{cov.capability}: {reason}")

    # Nierozstrzygniete ida do TEGO SAMEGO wyniku, a nie osobnym wpisem:
    # jeden identyfikator kontroli ma dawac jeden wiersz raportu, inaczej
    # zestawienie dwoch przebiegow przestaje sie zgadzac co do liczby pozycji.
    undecided_note = ("  Nierozstrzygniete w tym przebiegu: "
                      + "; ".join(undecided) if undecided else "")
    yield ctx.verdict(
        "CAP-010", not declared_missing,
        ok_detail=f"kazda zgloszona funkcja odpowiada "
                  f"({len(CAPABILITY_COVERAGE) - len(undecided)} z "
                  f"{len(CAPABILITY_COVERAGE)} bitow rozstrzygnietych)."
                  + undecided_note,
        fail_detail="funkcje zgloszone, a nieobecne: "
                    + "; ".join(declared_missing) + "." + undecided_note,
        expected="kazdy zgloszony bit ma pokrycie w komendzie",
        observed="; ".join(declared_missing) or "brak rozbieznosci")

    yield ctx.verdict(
        "CAP-011", not undeclared_present,
        ok_detail="kazda obecna funkcja jest zgloszona",
        fail_detail="funkcje obecne, a niezgloszone: "
                    + "; ".join(undeclared_present)
                    + ". Host generyczny ich nie uzyje",
        expected="kazda dzialajaca komenda ma ustawiony swoj bit",
        observed="; ".join(undeclared_present) or "brak rozbieznosci")



def _observe(ctx: Context, cov) -> str:
    """Czy funkcja jest obecna: 'present', 'absent' albo 'unknown'."""
    for op in cov.opcodes:
        state = ctx.probe(op)
        if state in ("present", "absent"):
            return state
    for pid in cov.param_ids:
        params = {p["id"] for p in ctx.device.params}
        if params:
            return "present" if pid in params else "absent"
    if cov.capability == "TELEMETRY":
        # Rozstrzygane dopiero po oknie obserwacji — patrz suita pasywna.
        return "unknown"
    return "unknown"


def _bit_list(mask: int, std) -> str:
    names = []
    for name, bit in sorted(std.capability_bits.items(), key=lambda kv: kv[1]):
        if mask & (1 << bit):
            names.append(name)
    extra = [b for b in range(32) if (mask >> b) & 1
             and b not in std.capability_bits.values()]
    if extra:
        names.append(f"bity nieznane {extra}")
    return ", ".join(names) or "brak"
