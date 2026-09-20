"""
CHN — kanaly telemetrii i odczyt na zadanie.

Identyfikator kanalu JEST identyfikatorem wielkosci fizycznej z rejestru
globalnego. To nie jest wygoda notacyjna, tylko warunek istnienia generycznego
rejestratora: telemetria jest rozglaszana, wiec odbiorca nie musi znac nadawcy,
a jedynym kluczem do znaczenia liczby w polu OBJ pozostaje rejestr.

Dlatego kanal spoza rejestru jest tu bledem, a nie rozszerzeniem — w odroznieniu
od parametrow, gdzie numery device-specific sa dozwolone i moga sie miedzy
typami urzadzen powtarzac.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level

TITLE = "Kanaly telemetrii"

ALL = ("CHN-001", "CHN-002", "CHN-003", "CHN-004", "CHN-005")


def run(ctx: Context):
    std, dev = ctx.std, ctx.device

    gate = ctx.gate("CHN-001", Level.READONLY)
    if gate:
        for cid in ALL:
            yield ctx.skip(cid, gate.detail)
        return

    if ctx.probe("LIST_CHANNELS") != "present":
        reason = "komenda LIST_CHANNELS nieobslugiwana przez wezel"
        for cid in ("CHN-001", "CHN-002", "CHN-003"):
            yield ctx.skip(cid, reason)
        yield from _read_avg_negative(ctx)
        yield ctx.skip("CHN-005", reason)
        return

    ex = ctx.req("LIST_CHANNELS", note="LIST_CHANNELS")
    payload = ex.payload
    if payload is None:
        for cid in ALL:
            yield ctx.skip(cid, f"LIST_CHANNELS: {ex.describe()}")
        return

    ok_len = len(payload) % 2 == 0
    yield ctx.verdict(
        "CHN-001", ok_len,
        ok_detail=f"{len(payload) // 2} kanalow w {len(payload)} B",
        fail_detail=f"{len(payload)} B — dlugosc nieparzysta przesuwa rozbior "
                    f"calej listy",
        expected="dlugosc parzysta", observed=f"{len(payload)} B",
        evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms)
    if not ok_len:
        for cid in ALL[1:]:
            yield ctx.skip(cid, "lista kanalow nie nadaje sie do rozbioru")
        return

    channels = []
    for i in range(0, len(payload), 2):
        qid, flags = payload[i], payload[i + 1]
        q = std.quantity(qid)
        channels.append({"id": qid, "flags": flags, "active": bool(flags & 0x01),
                         "name": q["name"] if q else None,
                         "unit": q["unit"] if q else None,
                         "scale": float(q["scale"]) if q else None,
                         "registered": q is not None})
    dev.channels = channels

    # --- CHN-002: kanaly z rejestru wielkosci -------------------------------
    ids = [c["id"] for c in channels]
    unknown = [f"0x{c['id']:02X}" for c in channels if not c["registered"]]
    dups = sorted({i for i in ids if ids.count(i) > 1})
    zero = 0x00 in ids
    yield ctx.verdict(
        "CHN-002", not unknown and not dups and not zero,
        ok_detail="; ".join(f"0x{c['id']:02X} {c['name']} [{c['unit']}]"
                            + ("" if c["active"] else " (nieaktywny)")
                            for c in channels),
        fail_detail="; ".join(filter(None, [
            ("kanaly spoza rejestru wielkosci: " + ", ".join(unknown))
            if unknown else "",
            ("powtorzone: " + ", ".join(f"0x{d:02X}" for d in dups)) if dups else "",
            "kanal 0x00 oznacza brak kanalu" if zero else "",
        ])) + ". Generyczny rejestrator nie ma jak zdekodowac kanalu, ktorego "
              "numer nadano lokalnie",
        expected="wpisy w registry/quantities.yaml, unikalne, rozne od 0x00",
        observed=", ".join(f"0x{i:02X}" for i in ids), evidence=ctx.ev(ex))

    # --- CHN-003: READ_AVG kanalow aktywnych --------------------------------
    active = [c for c in channels if c["active"]]
    if ctx.probe("READ_AVG") != "present":
        yield ctx.skip("CHN-003", "komenda READ_AVG nieobslugiwana przez wezel")
    elif not active:
        yield ctx.skip("CHN-003", "wezel nie zglasza zadnego kanalu aktywnego")
    else:
        bad = []
        for c in active:
            exr = ctx.req("READ_AVG", arg=c["id"],
                          note=f"READ_AVG 0x{c['id']:02X} {c['name'] or ''}")
            if exr.status != 0x00:
                bad.append(f"0x{c['id']:02X} {c['name']}: "
                           + (ctx.status_text(exr) if exr.answered
                              else exr.describe()))
            elif len(exr.data) >= 4:
                c["read_avg"] = struct.unpack_from("<i", exr.data, 0)[0]
        yield ctx.verdict(
            "CHN-003", not bad,
            ok_detail=f"odczytano {len(active)} kanalow aktywnych",
            fail_detail="; ".join(bad) + ". Kanal zgloszony jako aktywny ma "
                        "zrodlo danych, wiec odczyt musi byc mozliwy",
            expected="status OK dla kazdego kanalu aktywnego",
            observed="; ".join(bad) or "wszystkie odczytane")

    # CHN-005 (zestawienie READ_AVG z telemetria) wykonuje suita pasywna: tu
    # wartosci sa dopiero zbierane, a porownanie wymaga materialu z calego okna
    # obserwacji. Wynik tej kontroli pochodzi wiec stamtad, a gdyby suita
    # pasywna nie doszla do skutku, runner dopisze ja jako nieosiagnieta.
    yield from _read_avg_negative(ctx)


def _read_avg_negative(ctx: Context):
    std, dev = ctx.std, ctx.device
    if ctx.probe("READ_AVG") != "present":
        yield ctx.skip("CHN-004", "komenda READ_AVG nieobslugiwana przez wezel")
        return
    used = {c["id"] for c in dev.channels}
    registered = set(std.common.quantities_by_id)
    probe = next((v for v in range(0xF0, 0xFF)
                  if v not in used and v not in registered), 0xFE)
    ex = ctx.req("READ_AVG", arg=probe,
                 note=f"READ_AVG nieznanego kanalu 0x{probe:02X}")
    yield ctx.verdict(
        "CHN-004", ex.status in (0x02, 0x04),
        ok_detail=f"0x{probe:02X} odrzucony kodem {ctx.status_text(ex)}",
        fail_detail=f"0x{probe:02X}: "
                    + (ctx.status_text(ex) if ex.answered else ex.describe())
                    + ". Kanal spoza listy musi zostac odrzucony jawnym kodem, "
                      "nie wartoscia domyslna",
        expected="ERR_BAD_PARAM (0x02) albo ERR_SENSOR_ABSENT (0x04)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex))
