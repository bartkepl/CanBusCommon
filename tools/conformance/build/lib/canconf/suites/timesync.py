"""
SYN — wspolna os czasu i wzorzec czasu (rewizja 2.1, ADR 0007).

Kontrole bierne, na materiale zebranym przez caly przebieg. Wykonywane w fazie
pasywnej, po oknie obserwacji — rozgloszenie wzorca czasu przychodzi co
TIME_SYNC_PERIOD sekund, wiec im dluzszy przebieg, tym wiecej materialu.

Tester nie odroznia nadawcy ramki REQUEST po identyfikatorze: pole NODE niesie
adresata (tu 0xFF). Od rewizji 2.1 adres zrodla czasu niesie ARG, wiec ramka
SET_TIME_SYNC z ARG rownym adresowi badanego wezla jest JEGO deklaracja bycia
zrodlem. Z tej samej przyczyny kontrola nie moze rozstrzygnac, czy ramke
nadal fizycznie ten wezel — rozstrzyga, czy ktos podal sie za niego.

Synchronizacja precyzyjna (TIME_SYNC / TIME_FOLLOW_UP) ma status provisional:
numery sa zamrozone, uklad moze sie jeszcze zmienic do pomiaru na sprzecie.
Jej naruszenia sa wiec ostrzezeniami, nie niezgodnoscia.
"""
from __future__ import annotations

from ..context import Context

TITLE = "Wspolna os czasu"

ALL = ("SYN-001", "SYN-002", "SYN-003", "SYN-004", "SYN-005")
PARAM_TIME_SYNC_PERIOD = 0x0B


def run(ctx: Context):
    std = ctx.std
    if not std.time_sync_layout:
        for cid in ALL:
            yield ctx.skip(cid, "standard nie opisuje wspolnej osi czasu")
        return
    yield from _source(ctx)
    yield from _precise(ctx)


def _param_value(ctx: Context, pid: int):
    for e in ctx.device.params:
        if e["id"] == pid:
            return e.get("value")
    return None


def _own_syncs(ctx: Context) -> list:
    return [s for s in ctx.s.time_syncs if s.source == ctx.s.node]


def _source(ctx: Context):
    std = ctx.std
    window = ctx.s.now_ms() / 1000.0
    own = _own_syncs(ctx)
    ctx.device.time_syncs_seen = [{"t_ms": s.t_ms, "source": s.source,
                                   "len": len(s.data)} for s in ctx.s.time_syncs]

    if not ctx.cap_known():
        reason = ("bitmapa CAPABILITIES nie zostala odczytana — nie ma jak "
                  "zestawic obserwacji z deklaracja wezla")
        for cid in ("SYN-001", "SYN-003"):
            yield ctx.skip(cid, reason)
    elif ctx.has_cap("TIME_SOURCE"):
        # --- SYN-001: wzorzec nadaje ze swoim adresem w ARG -----------------
        period = _param_value(ctx, PARAM_TIME_SYNC_PERIOD)
        if period is None:
            yield ctx.skip("SYN-001", "nie odczytano parametru TIME_SYNC_PERIOD "
                                      "(brak LIST_PARAMS albo READ_PARAM)")
        elif int(period) == 0:
            yield ctx.skip("SYN-001", "TIME_SYNC_PERIOD = 0 — wzorzec czasu "
                                      "wylaczony nastawa")
        elif window < 1.5 * int(period):
            yield ctx.skip("SYN-001", f"okno obserwacji {window:.0f} s jest za "
                                      f"krotkie wobec okresu {int(period)} s — "
                                      f"wydluz je opcja --observe")
        else:
            others = sorted({f"0x{s.source:02X}" for s in ctx.s.time_syncs
                             if s.source != ctx.s.node})
            yield ctx.verdict(
                "SYN-001", bool(own),
                ok_detail=f"{len(own)} rozgloszen SET_TIME_SYNC z ARG "
                          f"0x{ctx.s.node:02X} w oknie {window:.0f} s przy "
                          f"okresie {int(period)} s",
                fail_detail=f"brak rozgloszenia SET_TIME_SYNC z ARG rownym "
                            f"adresowi wezla w oknie {window:.0f} s"
                            + (f"; widziane zrodla: {', '.join(others)}" if others
                               else "")
                            + ". Bez adresu w ARG odbiorcy nie wiedza, od kogo "
                              "maja czas, a dwa zrodla nadaja ramki o tym samym "
                              "identyfikatorze i koliduja na magistrali",
                expected=f"SET_TIME_SYNC z ARG = 0x{ctx.s.node:02X}",
                observed=f"{len(own)} ramek")
        yield ctx.skip("SYN-003", "wezel deklaruje TIME_SOURCE")
    else:
        yield ctx.skip("SYN-001", "wezel nie deklaruje TIME_SOURCE")
        # --- SYN-003: wezel bez TIME_SOURCE nie podaje sie za zrodlo --------
        yield ctx.verdict(
            "SYN-003", not own,
            ok_detail="zadne rozgloszenie SET_TIME_SYNC nie podaje adresu "
                      "wezla jako zrodla",
            fail_detail=f"{len(own)} rozgloszen SET_TIME_SYNC podaje adres "
                        f"wezla jako zrodlo, choc wezel nie deklaruje "
                        f"TIME_SOURCE. Host generyczny nie wie, ze ma do "
                        f"czynienia ze wzorcem czasu, i nie zastosuje reguly "
                        f"wyboru zrodla",
            expected="brak ramek z ARG rownym adresowi wezla",
            observed=f"{len(own)} ramek")

    # --- SYN-002: uklad ramek wzorca ----------------------------------------
    if not own:
        yield ctx.skip("SYN-002", "w oknie obserwacji nie bylo rozgloszenia "
                                  "SET_TIME_SYNC z adresem wezla")
        return
    layout = std.time_sync_layout
    known_bits = 0
    for f in std.common.common.get("time_sync_layout") or []:
        if f["name"] == "QUALITY" and isinstance(f.get("bits"), list):
            for b in f["bits"]:
                known_bits |= 1 << int(b["bit"])
    off_q = layout["offsets"].get("QUALITY")
    off_ms = layout["offsets"].get("MS")
    bad = []
    for s in own:
        if len(s.data) != layout["len"]:
            bad.append(f"{len(s.data)} B zamiast {layout['len']} B")
            continue
        ms = int.from_bytes(s.data[off_ms:off_ms + 2], "little")
        if ms > 999:
            bad.append(f"MS = {ms}")
        if off_q is not None and s.data[off_q] & ~known_bits & 0xFF:
            bad.append(f"QUALITY 0x{s.data[off_q]:02X} z bitami zarezerwowanymi")
    yield ctx.verdict(
        "SYN-002", not bad,
        ok_detail=f"{len(own)} ramek o ukladzie time_sync_layout "
                  f"({layout['len']} B)",
        fail_detail="; ".join(sorted(set(bad)))
                    + ". Wzorzec rewizji 2.1 nadaje pelny uklad — krotsza ramka "
                      "nie niesie jakosci, wedlug ktorej odbiorcy wybieraja zrodlo",
        expected=f"{layout['len']} B, MS 0..999, QUALITY bez bitow zarezerwowanych",
        observed="; ".join(sorted(set(bad))) or "zgodne")


def _precise(ctx: Context):
    std = ctx.std
    names = std.events_by_value
    code_sync = next((v for v, n in names.items() if n == "TIME_SYNC"), None)
    code_fu = next((v for v, n in names.items() if n == "TIME_FOLLOW_UP"), None)
    evs = [e for e in ctx.s.events if e.code in (code_sync, code_fu)]

    # --- SYN-005: zdarzenia synchronizacji tylko od wzorca ------------------
    if not ctx.cap_known():
        yield ctx.skip("SYN-005", "bitmapa CAPABILITIES nie zostala odczytana")
    elif not evs:
        yield ctx.skip("SYN-005", "w oknie obserwacji nie bylo zdarzen "
                                  "TIME_SYNC / TIME_FOLLOW_UP od wezla")
    else:
        yield ctx.verdict(
            "SYN-005", ctx.has_cap("TIME_SOURCE"),
            ok_detail=f"{len(evs)} zdarzen synchronizacji od wezla "
                      f"deklarujacego TIME_SOURCE",
            fail_detail=f"{len(evs)} zdarzen TIME_SYNC / TIME_FOLLOW_UP od "
                        f"wezla, ktory nie deklaruje TIME_SOURCE. Odbiorcy "
                        f"przyjeliby czas od nadawcy, ktorego host nie zna "
                        f"jako wzorca",
            expected="nadawca deklaruje TIME_SOURCE", observed="nie deklaruje")

    # --- SYN-004: pary SYNC / FOLLOW_UP (provisional) -----------------------
    fus = [e for e in evs if e.code == code_fu]
    if not fus:
        yield ctx.skip("SYN-004", "w oknie obserwacji nie bylo zdarzenia "
                                  "TIME_FOLLOW_UP od wezla")
        return
    window_ms = float(std.time_sync.get("follow_up_window_ms", 100))
    syncs = [e for e in evs if e.code == code_sync]
    bad = []
    for fu in fus:
        if len(fu.data) < 8:
            bad.append(f"TIME_FOLLOW_UP {len(fu.data)} B")
            continue
        seq = fu.data[0]
        usec = int.from_bytes(fu.data[5:8], "little")
        if usec > 999_999:
            bad.append(f"USEC = {usec}")
        prev = [s for s in syncs if s.t_ms <= fu.t_ms and s.data[:1] == bytes([seq])]
        if not prev:
            bad.append(f"SEQ {seq}: brak poprzedzajacego TIME_SYNC")
        elif fu.t_ms - prev[-1].t_ms > window_ms:
            bad.append(f"SEQ {seq}: FOLLOW_UP po {fu.t_ms - prev[-1].t_ms:.0f} ms "
                       f"(limit {window_ms:.0f} ms)")
    yield ctx.verdict(
        "SYN-004", not bad, soft=True,
        ok_detail=f"{len(fus)} par TIME_SYNC / TIME_FOLLOW_UP zgodnych "
                  f"(status provisional)",
        fail_detail="; ".join(sorted(set(bad)))
                    + ". Odbiorca odrzuci FOLLOW_UP bez pasujacej fazy 1. "
                      "Ostrzezenie, nie niezgodnosc: uklad ma status provisional",
        expected=f"FOLLOW_UP z SEQ poprzedniego TIME_SYNC, do {window_ms:.0f} ms, "
                 f"USEC < 1000000",
        observed="; ".join(sorted(set(bad))) or "zgodne")
