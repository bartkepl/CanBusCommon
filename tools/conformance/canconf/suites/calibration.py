"""
CAL — kalibracja torow liczona w wezle (rewizja 2.2, ADR 0010).

Dotyczy wylacznie wezla, ktory deklaruje zdolnosc CAL_POINT. Wezel starszej
rewizji jej nie deklaruje — zgodnosc zdolnosci z komendami sprawdza suita
capabilities, wiec tutaj wszystkie kontrole sa wtedy pomijane.

Bezpieczenstwo zapisow:

  * CAL-002 i CAL-003 wysylaja wylacznie punkt A. Punkt A tylko zapamietuje
    pare (wskazanie, srednia wezla) — zadnego parametru nie zmienia, nawet
    gdyby wezel przyjal go wbrew blokadzie;
  * CAL-003 korzysta z NORMATYWNEJ kolejnosci kontroli: ERR_BAD_PARAM dla
    ARG spoza torow kalibrowanych idzie przed sprawdzeniem CAL_LOCK, wiec
    odpowiedz jest okreslona niezaleznie od stanu blokady;
  * CAL-004 (punkt B bez A) moze, na wezle wadliwym, wpisac wspolczynniki.
    Dlatego wymaga poziomu FULL i CAL_LOCK = 0 ustawionego przez operatora,
    a tester robi migawke wszystkich parametrow kalibracyjnych i przywraca
    je po probie.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level

TITLE = "Kalibracja torow (CAL_POINT)"

ALL = ("CAL-001", "CAL-002", "CAL-003", "CAL-004")

PARAM_CAL_LOCK = 0x09
PARAM_CAL_DATE = 0x0D
STATUS_OK = 0x00
STATUS_BAD_PARAM = 0x02
STATUS_READONLY = 0x07
STATUS_NOT_READY = 0x08
QTY_NONE = 0x00          # id wielkosci zarezerwowany ("brak") — nigdy toru
STRUCT_FMT = {"u8": "B", "u16": "H", "u32": "I", "i16": "h", "i32": "i", "f32": "f"}


def _req_point(ctx: Context, qty: int, point: int, ref: int = 0, note: str = ""):
    return ctx.req("CAL_POINT", arg=qty, data=struct.pack("<Bi", point, ref),
                   note=note or f"CAL_POINT ARG 0x{qty:02X} punkt "
                                f"{'AB'[point]} REF {ref}")


def _entry(ctx: Context, pid: int):
    for e in ctx.device.params:
        if e["id"] == pid:
            return e
    return None


def run(ctx: Context):
    if not ctx.cap_known():
        for cid in ALL:
            yield ctx.skip(cid, "nie odczytano bitmapy CAPABILITIES")
        return
    if not ctx.has_cap("CAL_POINT"):
        for cid in ALL:
            yield ctx.skip(cid, "wezel nie deklaruje zdolnosci CAL_POINT "
                                "(rewizja 2.2, opcjonalna)")
        return

    yield from _cal_date(ctx)

    lock = _entry(ctx, PARAM_CAL_LOCK)
    lock_value = lock.get("value") if lock else None

    gate = ctx.gate("CAL-002", Level.WRITE)
    if gate:
        yield gate
        yield ctx.gate("CAL-003", Level.WRITE)
    else:
        yield from _locked(ctx, lock_value)
        yield from _unknown_qty(ctx)

    gate = ctx.gate("CAL-004", Level.FULL)
    if gate:
        yield gate
    else:
        yield from _b_without_a(ctx, lock_value)


# --------------------------------------------------------------------------- #
def _cal_date(ctx: Context):
    e = _entry(ctx, PARAM_CAL_DATE)
    if not ctx.device.params:
        yield ctx.skip("CAL-001", "brak wyniku LIST_PARAMS")
        return
    problems = []
    if e is None:
        problems.append("parametr 0x0D nie wystepuje w LIST_PARAMS")
    else:
        if e["type"] != "u32":
            problems.append(f"typ {e['type']}, wymagany u32")
        if not e["calibration"]:
            problems.append("brak flagi kalibracyjnej")
        if not e["writable"]:
            problems.append("brak flagi zapisu")
    yield ctx.verdict(
        "CAL-001", not problems,
        ok_detail="CAL_DATE (0x0D): u32, zapisywalny, kalibracyjny",
        fail_detail="; ".join(problems) + ". Wezel z CAL_POINT musi miec "
                    "uniwersalny parametr CAL_DATE — host generyczny czyta "
                    "z niego date ostatniej kalibracji",
        expected="0x0D u32 rw, flaga kalibracyjna",
        observed="; ".join(problems) or "zgodny")


def _locked(ctx: Context, lock_value):
    if lock_value is None:
        yield ctx.skip("CAL-002", "nie odczytano parametru CAL_LOCK")
        return
    if not lock_value:
        yield ctx.skip("CAL-002", "CAL_LOCK = 0 — tester nie zaklada blokady "
                                  "sam, wiec odmowy nie da sie sprawdzic")
        return
    # Wszystkie kanaly, bez limitu: tor kalibrowany moze stac na dowolnej
    # pozycji LIST_CHANNELS (zgloszenie CanGnssNode 2026-12-14 — 0x12/0x13 na
    # pozycjach 13-14). Punkt A przy CAL_LOCK = 1 i tak jest odrzucany, wiec
    # koszt to jedna ramka na kanal.
    qtys = list(dict.fromkeys(c["id"] for c in ctx.device.channels))
    if not qtys:
        yield ctx.skip("CAL-002", "wezel nie zglasza kanalow — brak "
                                  "kandydatow na tor kalibrowany")
        return
    seen, bad, evidence = {}, [], []
    for q in qtys:
        ex = _req_point(ctx, q, 0)
        seen[q] = ex.status if ex.answered else None
        if ex.status not in (STATUS_READONLY, STATUS_BAD_PARAM):
            bad.append(f"0x{q:02X}: "
                       + (ctx.status_text(ex) if ex.answered else ex.describe()))
            evidence.append(ex)
    readonly = [q for q, s in seen.items() if s == STATUS_READONLY]
    if not bad and not readonly:
        bad.append("zaden kanal nie dal ERR_READONLY — albo wezel nie kalibruje "
                   "zadnej nadawanej wielkosci, albo blokada nie jest "
                   "sprawdzana")
    yield ctx.verdict(
        "CAL-002", not bad,
        ok_detail=f"przy CAL_LOCK = 1 tory "
                  f"{', '.join(f'0x{q:02X}' for q in readonly)} odpowiadaja "
                  f"ERR_READONLY, pozostale kanaly ERR_BAD_PARAM",
        fail_detail="; ".join(bad) + ". Kalibracja ma byc zablokowana tak "
                    "samo jak zapis parametru kalibracyjnego",
        expected="ERR_READONLY dla torow kalibrowanych, ERR_BAD_PARAM dla "
                 "pozostalych",
        observed="; ".join(f"0x{q:02X}: {s if s is None else f'0x{s:02X}'}"
                           for q, s in seen.items()),
        evidence=ctx.ev(*evidence[:4]) if evidence else None)


def _unknown_qty(ctx: Context):
    ex = _req_point(ctx, QTY_NONE, 0, note="CAL_POINT ARG 0x00 (wielkosc "
                                            "zarezerwowana) punkt A")
    yield ctx.verdict(
        "CAL-003", ex.status == STATUS_BAD_PARAM,
        ok_detail="ARG spoza torow kalibrowanych odrzucony kodem ERR_BAD_PARAM",
        fail_detail="odpowiedz "
                    + (ctx.status_text(ex) if ex.answered else ex.describe())
                    + ". ERR_BAD_PARAM ma poprzedzac sprawdzenie CAL_LOCK "
                      "(kolejnosc normatywna, common.yaml CAL_POINT)",
        expected="ERR_BAD_PARAM (0x02)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex))


def _b_without_a(ctx: Context, lock_value):
    if lock_value is None or lock_value:
        yield ctx.skip("CAL-004", "wymaga CAL_LOCK = 0 ustawionego przez "
                                  "operatora (tester nie zdejmuje blokady)")
        return
    qtys = [c["id"] for c in ctx.device.channels]
    cal_params = [e for e in ctx.device.params
                  if e["calibration"] and e["type"] in STRUCT_FMT]
    snapshot = {}
    for e in cal_params:
        ex = ctx.req("READ_PARAM", arg=e["id"], note=f"migawka 0x{e['id']:02X}")
        if ex.status == STATUS_OK and ex.data:
            snapshot[e["id"]] = (e["type"], bytes(ex.data))

    target, ex = None, None
    for q in qtys:
        ex = _req_point(ctx, q, 1)
        if ex.status != STATUS_BAD_PARAM:
            target = q
            break
    if target is None:
        yield ctx.skip("CAL-004", "zaden kanal nie jest torem kalibrowanym")
        return

    changed = []
    for pid, (ctype, raw) in snapshot.items():
        exr = ctx.req("READ_PARAM", arg=pid, note=f"kontrola 0x{pid:02X}")
        if exr.status == STATUS_OK and bytes(exr.data) != raw:
            changed.append(pid)
            size = struct.calcsize("<" + STRUCT_FMT[ctype])
            ctx.req("WRITE_PARAM", arg=pid, data=raw[:size],
                    note=f"WRITE_PARAM 0x{pid:02X} (przywrocenie migawki)")

    if ex.status == STATUS_NOT_READY and not changed:
        yield ctx.ok("CAL-004", f"punkt B toru 0x{target:02X} bez punktu A "
                                f"odrzucony kodem ERR_NOT_READY",
                     evidence=ctx.ev(ex))
    elif ex.status == STATUS_OK or changed:
        yield ctx.fail(
            "CAL-004",
            f"punkt B toru 0x{target:02X} bez A: "
            f"{ctx.status_text(ex) if ex.answered else ex.describe()}"
            + (f"; zmienione parametry {', '.join(f'0x{p:02X}' for p in changed)}"
               f" — przywrocone z migawki" if changed else ""),
            expected="ERR_NOT_READY, bez zmiany parametrow",
            observed=ctx.status_text(ex) if ex.answered else ex.describe(),
            evidence=ctx.ev(ex))
    else:
        yield ctx.warn(
            "CAL-004",
            f"punkt B toru 0x{target:02X}: "
            f"{ctx.status_text(ex) if ex.answered else ex.describe()} zamiast "
            f"ERR_NOT_READY. Mozliwa para A z wczesniejszej pracy operatora "
            f"(wygasa po {600} s) — wynik nierozstrzygniety",
            expected="ERR_NOT_READY (0x08)",
            observed=ctx.status_text(ex) if ex.answered else ex.describe(),
            evidence=ctx.ev(ex))
