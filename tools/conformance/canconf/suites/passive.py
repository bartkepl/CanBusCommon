"""
TLM, EVT, TIM — obserwacja pasywna.

Suita wykonywana na koncu przebiegu, na materiale zbieranym przez CALY czas
jego trwania. Watek odbiorczy sesji zapisuje telemetrie i zdarzenia od chwili
otwarcia lacznosci, wiec ruch odebrany "przy okazji" komend jest pelnoprawnym
materialem — okno obserwacji na koncu tylko uzupelnia go do zadanej dlugosci.

Zakres czasowy jest tu istotny w sposob, ktorego nie widac po nazwach kontroli.
Telemetria o okresie 2 s daje w oknie 30 s okolo pietnastu ramek na kanal —
wystarczajaco, by ocenic ciaglosc licznika sekwencji, ale za malo, by cokolwiek
powiedziec o stabilnosci dlugookresowej. HEARTBEAT o okresie 10 s daje w tym
samym oknie dwa, moze trzy zdarzenia. Raport podaje wiec zawsze dlugosc okna
i liczbe probek, zeby czytelnik wiedzial, na czym opiera sie wniosek.

CZASY SA MIERZONE, NIE OCENIANE. Standard nie okresla ani dopuszczalnego czasu
odpowiedzi, ani tolerancji okresu telemetrii, wiec tester nie wystawia za nie
werdyktu — podaje rozklad i zestawia go z wartoscia parametru oraz z czasem
nadania ramki na magistrali. Liczba wzieta z sufitu bylaby gorsza niz brak
liczby: raz wpisana do raportu zaczelaby zyc jako wymaganie.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level, Measurement
from . import timesync

TITLE = "Telemetria, zdarzenia i czasy"

EVENT_BOOT = 0x01
EVENT_HEARTBEAT = 0x07
EVENT_CRITICAL = 0x09
EVENT_ADDR_CONFLICT = 0x0D

TLM_ALL = ("TLM-001", "TLM-002", "TLM-003", "TLM-004", "TLM-005", "TLM-006",
           "TLM-007", "TLM-008")
EVT_ALL = ("EVT-001", "EVT-002", "EVT-003", "EVT-004", "EVT-005", "EVT-006")


def run(ctx: Context):
    yield from _telemetry(ctx)
    yield from _events(ctx)
    yield from _addr_conflict(ctx)
    yield from _read_avg_vs_telemetry(ctx)
    yield from _timing(ctx)
    # Wspolna os czasu (rewizja 2.1) — takze na materiale z calego przebiegu.
    yield from timesync.run(ctx)


# --------------------------------------------------------------------------- #
#  Telemetria
# --------------------------------------------------------------------------- #
def _telemetry(ctx: Context):
    std, dev = ctx.std, ctx.device
    by_ch = ctx.s.telemetry_by_channel()
    dev.telemetry_seen = {ch: len(v) for ch, v in by_ch.items()}
    declares = ctx.has_cap("TELEMETRY")
    window = ctx.s.now_ms() / 1000.0

    # --- TLM-001 / TLM-008: deklaracja a obserwacja -------------------------
    if not ctx.cap_known():
        reason = ("bitmapa CAPABILITIES nie zostala odczytana — przebieg "
                  "pasywny nie nadaje, wiec nie ma jak zestawic obserwacji "
                  "z deklaracja wezla")
        yield ctx.skip("TLM-001", reason)
        yield ctx.skip("TLM-008", reason)
    elif declares:
        yield ctx.verdict(
            "TLM-001", bool(by_ch),
            ok_detail=f"{sum(len(v) for v in by_ch.values())} ramek na "
                      f"{len(by_ch)} kanalach w oknie {window:.0f} s",
            fail_detail=f"capability TELEMETRY zgloszone, a w oknie "
                        f"{window:.0f} s nie przyszla ani jedna ramka. "
                        f"Rejestrator zbudowany na tej deklaracji czekalby na "
                        f"dane, ktore nie przychodza",
            expected="co najmniej jedna ramka TELEMETRY",
            observed=f"0 ramek w {window:.0f} s")
        yield ctx.skip("TLM-008", "wezel zglasza capability TELEMETRY — "
                                  "kontrola dotyczy wezla, ktory go nie zglasza")
    else:
        yield ctx.skip("TLM-001", "wezel nie zglasza capability TELEMETRY")
        yield ctx.verdict(
            "TLM-008", not by_ch,
            ok_detail="brak telemetrii, zgodnie z niezgloszonym capability",
            fail_detail=f"wezel nadaje telemetrie na kanalach "
                        f"{', '.join(f'0x{c:02X}' for c in sorted(by_ch))}, "
                        f"a nie zglasza capability TELEMETRY — dla hosta "
                        f"generycznego ten ruch jest zaskoczeniem",
            expected="brak ramek TELEMETRY",
            observed=f"{len(by_ch)} kanalow")

    if not by_ch:
        for cid in ("TLM-002", "TLM-003", "TLM-004", "TLM-005", "TLM-006",
                    "TLM-007"):
            yield ctx.skip(cid, "w oknie obserwacji nie odebrano telemetrii")
        return

    # --- TLM-002: kanaly z rejestru -----------------------------------------
    unknown = [f"0x{ch:02X}" for ch in sorted(by_ch) if std.quantity(ch) is None]
    yield ctx.verdict(
        "TLM-002", not unknown,
        ok_detail="; ".join(f"0x{ch:02X} {std.quantity(ch)['name']} "
                            f"({len(by_ch[ch])} ramek)"
                            for ch in sorted(by_ch) if std.quantity(ch)),
        fail_detail=f"kanaly spoza rejestru wielkosci: {', '.join(unknown)}. "
                    f"Telemetria jest rozglaszana, wiec odbiorca nie zna "
                    f"nadawcy — numer nadany lokalnie jest dla niego "
                    f"nierozszyfrowywalny",
        expected="kazdy kanal w registry/quantities.yaml",
        observed=", ".join(unknown) or "wszystkie zarejestrowane")

    # --- TLM-003: zgodnosc z LIST_CHANNELS ----------------------------------
    if not dev.channels:
        yield ctx.skip("TLM-003", "brak odpowiedzi LIST_CHANNELS do zestawienia")
    else:
        declared = {c["id"] for c in dev.channels}
        extra = sorted(set(by_ch) - declared)
        silent = sorted({c["id"] for c in dev.channels if c["active"]} - set(by_ch))
        yield ctx.verdict(
            "TLM-003", not extra,
            ok_detail=f"wszystkie {len(by_ch)} nadawane kanaly wystepuja "
                      f"w LIST_CHANNELS"
                      + (f"; kanaly aktywne bez ruchu w oknie: "
                         f"{', '.join(f'0x{c:02X}' for c in silent)}"
                         if silent else ""),
            fail_detail=f"kanaly nadawane, a niezgloszone w LIST_CHANNELS: "
                        f"{', '.join(f'0x{c:02X}' for c in extra)}. Enumeracja "
                        f"ma pozwolic hostowi przygotowac sie na to, co "
                        f"przyjdzie",
            expected="zbior nadawany zawarty w zgloszonym",
            observed=f"nadmiarowe: {[hex(c) for c in extra]}")

    # --- TLM-004: dlugosc ladunku -------------------------------------------
    short = {}
    for ch, items in by_ch.items():
        bad = [t for t in items if t.dlc != 8]
        if bad:
            short[ch] = (len(bad), bad[0].dlc)
    yield ctx.verdict(
        "TLM-004", not short,
        ok_detail="kazda ramka telemetrii niesie 8 bajtow",
        fail_detail="; ".join(f"0x{ch:02X}: {n} ramek o dlugosci {dlc} B"
                              for ch, (n, dlc) in short.items())
                    + ". Krotsza ramka zmusza odbiorce do domyslania sie "
                      "brakujacych pol",
        expected="8 bajtow", observed="; ".join(
            f"0x{ch:02X}={dlc} B" for ch, (_n, dlc) in short.items()) or "8 B")

    # --- TLM-005: ciaglosc licznika sekwencji -------------------------------
    # Restart wezla zeruje licznik na KAZDYM kanale — to zachowanie poprawne,
    # a nie zgubiona ramka. Tester pracujacy na poziomie 'full' sam wysyla
    # RESET, wiec bez tego wyjatku kazde takie badanie konczylo sie wlasnym
    # falszywym zgloszeniem, kierujacym przy okazji diagnoze na nieistniejaca
    # usterke indeksowania (zgloszenie Z5). Rozstrzyga zdarzenie BOOT w oknie
    # miedzy dwiema ramkami kanalu.
    #
    # Zaleglosci sprzed sesji (ADR 0013, zgloszenie CanGeigerProbe
    # 2026-12-14): wezel, ktory przed otwarciem adaptera byl sam na magistrali,
    # oddaje na poczatku paczke starych ramek (odstepy duzo krotsze od okresu),
    # a potem luke — ramki porzucone przy braku ACK. To nie jest blad licznika
    # i nie dotyczy przebiegu badania; opis trafia do wyniku jako informacja.
    boots = [e.t_ms for e in ctx.s.events_of(EVENT_BOOT)]
    breaks, after_boot, backlog = [], [], []
    checked = 0
    for ch, items in sorted(by_ch.items()):
        if len(items) < 3:
            continue
        checked += 1
        gaps = sorted(b.t_ms - a.t_ms for a, b in zip(items, items[1:]))
        period = gaps[len(gaps) // 2]
        burst_end = items[0].t_ms + period / 8
        for a, b in zip(items, items[1:]):
            want = (a.seq + 1) & 0xFF
            if b.seq == want:
                continue
            rebooted = any(a.t_ms < t <= b.t_ms for t in boots)
            entry = (f"0x{ch:02X}: {a.seq} -> {b.seq} "
                     f"(oczekiwano {want}) w chwili {b.t_ms / 1000:.1f} s")
            if rebooted:
                after_boot.append(entry)
            elif a.t_ms <= burst_end and items[1].t_ms <= burst_end:
                backlog.append(entry)
            else:
                breaks.append(entry)

    excused = ""
    if after_boot:
        excused = (f" Pominieto {len(after_boot)} nieciaglosci nastepujacych po "
                   f"zdarzeniu BOOT — restart wezla zeruje licznik na kazdym "
                   f"kanale i jest to zachowanie poprawne: "
                   + "; ".join(after_boot[:4])
                   + (f" (i {len(after_boot) - 4} dalszych)"
                      if len(after_boot) > 4 else ""))

    if backlog:
        excused += (f" Pominieto {len(backlog)} nieciaglosci po paczce ramek "
                    f"odebranej na poczatku obserwacji (odstepy duzo krotsze "
                    f"od okresu): to zaleglosci z bufora wezla sprzed sesji, "
                    f"a luka to ramki porzucone, gdy nikt nie potwierdzal "
                    f"(brak ACK, ADR 0013). Wezel, ktory oddaje stare ramki, "
                    f"nie stosuje jeszcze trybu 'sam na magistrali': "
                    + "; ".join(backlog[:4])
                    + (f" (i {len(backlog) - 4} dalszych)"
                       if len(backlog) > 4 else ""))

    if not checked:
        yield ctx.skip("TLM-005", "zaden kanal nie dostarczyl trzech ramek — "
                                  "za malo, by ocenic ciaglosc licznika")
    else:
        yield ctx.verdict(
            "TLM-005", not breaks,
            ok_detail=f"licznik ciagly na {checked} kanalach." + excused,
            fail_detail="; ".join(breaks[:8])
                        + (f" (i {len(breaks) - 8} dalszych)" if len(breaks) > 8
                           else "")
                        + ". Przeskok albo cofniecie w trakcie sesji, "
                          "niepoprzedzone restartem: ramki gubione przez "
                          "wezel albo licznik prowadzony niezaleznie dla "
                          "kanalu (np. tablica indeksowana identyfikatorem "
                          "wielkosci zamiast pozycja kanalu)." + excused,
            expected="kolejne wartosci rosnace o 1 modulo 256, poza zerowaniem "
                     "po restarcie wezla",
            observed=f"{len(breaks)} nieciaglosci niewyjasnionych"
                     + (f", {len(after_boot)} po restarcie" if after_boot else ""))

    # --- TLM-006: flagi zakresu a capability --------------------------------
    range_flagged = [t for items in by_ch.values() for t in items
                     if t.flags & 0xC0]
    if not range_flagged:
        yield ctx.skip("TLM-006", "zadna ramka nie ma ustawionych flag zakresu")
    elif not ctx.cap_known():
        yield ctx.skip("TLM-006", "bitmapa CAPABILITIES nie zostala odczytana — "
                                  "nie ma czego zestawic z obserwacja")
    else:
        has = ctx.has_cap("RANGE_LIMITS")
        yield ctx.verdict(
            "TLM-006", has, soft=True,
            ok_detail=f"{len(range_flagged)} ramek z flagami zakresu, "
                      f"capability RANGE_LIMITS zgloszone",
            fail_detail=f"{len(range_flagged)} ramek niesie flagi zakresu "
                        f"(RANGE_WARN / RANGE_ERR_DROPPED), a capability "
                        f"RANGE_LIMITS nie jest zgloszone",
            expected="RANGE_LIMITS w CAPABILITIES",
            observed=f"{len(range_flagged)} ramek z flagami zakresu")

    # --- TLM-007: liczba zrodel przy waznej wartosci ------------------------
    zero_src = [t for items in by_ch.values() for t in items
                if (t.flags & 0x01) and ((t.flags >> 1) & 0x0F) == 0]
    yield ctx.verdict(
        "TLM-007", not zero_src, soft=True,
        ok_detail="kazda wazna wartosc podaje co najmniej jedno zrodlo",
        fail_detail=f"{len(zero_src)} ramek ma ustawiona flage VALID przy "
                    f"zerowej liczbie zrodel — wartosc wazna, a nikt jej nie "
                    f"zmierzyl",
        expected="liczba zrodel > 0 przy VALID = 1",
        observed=f"{len(zero_src)} ramek sprzecznych")


# --------------------------------------------------------------------------- #
#  Zdarzenia
# --------------------------------------------------------------------------- #
def _events(ctx: Context):
    std, dev = ctx.std, ctx.device
    events = ctx.s.events
    dev.events_seen = [{"t_ms": e.t_ms, "source": e.source, "code": e.code,
                        "len": len(e.data)} for e in events]
    window = ctx.s.now_ms() / 1000.0

    # Uniwersalne i powszechnej praktyki (od rewizji 2.1: synchronizacja czasu).
    known = dict(std.events_by_value)
    cp_first, cp_last = std.range_of_tier("event_codes", "common_practice")
    ds_first, ds_last = std.range_of_tier("event_codes", "device_specific")

    if not events:
        for cid in ("EVT-001", "EVT-002", "EVT-003", "EVT-004"):
            yield ctx.skip(cid, f"w oknie {window:.0f} s nie odebrano zadnego "
                                f"zdarzenia")
    else:
        # --- EVT-001: kody wycofane -----------------------------------------
        retired = sorted({e.code for e in events if e.code in std.retired_events})
        yield ctx.verdict(
            "EVT-001", not retired,
            ok_detail=f"{len(events)} zdarzen, zaden kod nie jest wycofany",
            fail_detail="uzyte kody wycofane: "
                        + ", ".join(f"0x{c:02X}" for c in retired)
                        + ". Zdarzenia nie maja bajtu zabezpieczajacego, ktory "
                          "moglby rozstrzygnac niezgodnosc, a host moze je "
                          "odebrac zanim zidentyfikuje nadawce",
            expected="kody spoza " + ", ".join(f"0x{c:02X}"
                                               for c in std.retired_events),
            observed=", ".join(f"0x{c:02X}" for c in retired) or "brak")

        # --- EVT-002: kody w przydzielonych zakresach -----------------------
        bad = sorted({e.code for e in events
                      if e.code not in known
                      and not (cp_first <= e.code <= cp_last
                               or ds_first <= e.code <= ds_last)})
        yield ctx.verdict(
            "EVT-002", not bad,
            ok_detail="; ".join(sorted({f"0x{e.code:02X} "
                                        f"{known.get(e.code, 'device-specific')}"
                                        for e in events})),
            fail_detail="kody spoza przydzielonych zakresow: "
                        + ", ".join(f"0x{c:02X}" for c in bad),
            expected=f"zdarzenie uniwersalne albo kod "
                     f"0x{cp_first:02X}-0x{ds_last:02X}",
            observed=", ".join(f"0x{c:02X}" for c in bad) or "zgodne")

        # --- EVT-003: zrodlo ------------------------------------------------
        bad_src = sorted({e.source for e in events
                          if e.source != 0x00 and std.sensor(e.source) is None})
        yield ctx.verdict(
            "EVT-003", not bad_src,
            ok_detail="zrodla: " + ", ".join(sorted({
                "SYSTEM" if e.source == 0 else
                f"0x{e.source:02X} {std.sensor(e.source)['name']}"
                for e in events if e.source == 0 or std.sensor(e.source)})),
            fail_detail="zrodla spoza rejestru czujnikow: "
                        + ", ".join(f"0x{c:02X}" for c in bad_src),
            expected="0x00 (SYSTEM) albo identyfikator z "
                     "registry/sensor_types.yaml",
            observed=", ".join(f"0x{c:02X}" for c in bad_src) or "zgodne")

        # --- EVT-004: dlugosci ladunkow -------------------------------------
        # Dlugosc bierze sie z ukladu w common.yaml (event_payloads), a nie
        # z liczenia pol wymienionych w opisie slownym. Wczesniejsza wersja
        # liczyla pola zamiast bajtow i zglaszala naruszenie na HEARTBEAT,
        # ktory ma szesc pol, ale siedem bajtow — patrz zgloszenie Z2.
        wrong, checked = [], []
        # Zdarzenie o statusie provisional ma uklad, ktory moze sie jeszcze
        # zmienic — jego rozbieznosc jest ostrzezeniem, nie niezgodnoscia.
        wrong_hard = False
        for e in events:
            name = known.get(e.code)
            layout = std.event_payload(name)
            if layout is None:
                continue
            checked.append(e)
            if len(e.data) != layout["len"]:
                if name not in std.provisional:
                    wrong_hard = True
                fields = ", ".join(f"{fn} {ct}" for fn, _off, ct in layout["fields"])
                wrong.append(f"{name} (0x{e.code:02X}): {len(e.data)} B zamiast "
                             f"{layout['len']} B"
                             + (f" — uklad: {fields}" if fields else
                                " — standard przewiduje ladunek pusty"))
        if not checked:
            yield ctx.skip("EVT-004", "zadne z odebranych zdarzen nie ma "
                                      "ukladu rozstrzygnietego przez standard")
        else:
            yield ctx.verdict(
                "EVT-004", not wrong, soft=not wrong_hard,
                ok_detail=f"sprawdzono {len(checked)} zdarzen o ukladzie "
                          f"opisanym w common.yaml: "
                          + ", ".join(sorted({known.get(e.code, "?")
                                              for e in checked})),
                fail_detail="; ".join(sorted(set(wrong)))
                            + ". Krotszy ladunek zmusza hosta do interpretacji "
                              "brakujacych pol jako zer",
                expected="dlugosc zgodna z opisem w common.yaml",
                observed="; ".join(sorted(set(wrong))) or "zgodne")

    # --- EVT-005: HEARTBEAT --------------------------------------------------
    hb = ctx.s.events_of(EVENT_HEARTBEAT)
    hb_period = _param_value(ctx, 0x0A)
    if hb_period is None:
        yield ctx.skip("EVT-005", "wezel nie deklaruje parametru "
                                  "HEARTBEAT_PERIOD — zdarzenie jest opcjonalne")
    elif window < (hb_period / 1000.0) * 1.5:
        yield ctx.skip("EVT-005", f"okno obserwacji {window:.0f} s jest za "
                                  f"krotkie wobec okresu {hb_period / 1000:.0f} s "
                                  f"— wydluz je opcja --observe")
    else:
        yield ctx.verdict(
            "EVT-005", bool(hb),
            ok_detail=f"{len(hb)} zdarzen HEARTBEAT w oknie {window:.0f} s "
                      f"przy okresie {hb_period / 1000:.0f} s",
            fail_detail=f"brak zdarzenia HEARTBEAT w oknie {window:.0f} s, mimo "
                        f"zadeklarowanego okresu {hb_period / 1000:.0f} s. Host "
                        f"uznaje wezel za utracony po trzech okresach bez "
                        f"zdarzenia",
            expected="co najmniej jedno zdarzenie",
            observed=f"{len(hb)} zdarzen")

    # --- EVT-006: CRITICAL_ALARM a status -----------------------------------
    crit = ctx.s.events_of(EVENT_CRITICAL)
    if not crit:
        if dev.status and dev.status["err"] & 0x01:
            yield ctx.warn(
                "EVT-006",
                "GET_STATUS zglasza aktywny blad krytyczny (ERR.CRITICAL), "
                "a w oknie obserwacji nie bylo zdarzenia CRITICAL_ALARM. "
                "Zdarzenie jest wyzwalane zboczem, wiec mogl minac przed "
                "rozpoczeciem testu — sprawdz historie wezla",
                expected="zdarzenie na zboczu flagi",
                observed="flaga aktywna, brak zdarzenia w oknie")
        else:
            yield ctx.skip("EVT-006", "w oknie obserwacji nie bylo zdarzenia "
                                      "CRITICAL_ALARM")
    elif dev.status is None:
        yield ctx.skip("EVT-006", "brak odpowiedzi GET_STATUS do zestawienia")
    else:
        last = crit[-1]
        ok = len(last.data) >= 2 and last.data[1] == dev.status["err"]
        yield ctx.verdict(
            "EVT-006", ok,
            ok_detail=f"ladunek zdarzenia SYS=0x{last.data[0]:02X} "
                      f"ERR=0x{last.data[1]:02X} zgodny z GET_STATUS",
            fail_detail=f"ladunek zdarzenia "
                        f"{' '.join(f'{b:02X}' for b in last.data)} nie zgadza "
                        f"sie ze statusem SYS=0x{dev.status['sys']:02X} "
                        f"ERR=0x{dev.status['err']:02X} — dwa niezalezne "
                        f"zrodla prawdy o stanie krytycznym",
            expected=f"ERR = 0x{dev.status['err']:02X}",
            observed=" ".join(f"{b:02X}" for b in last.data))


def _addr_conflict(ctx: Context):
    dev = ctx.device
    conflicts = ctx.s.events_of(EVENT_ADDR_CONFLICT)
    flag = bool(dev.status_ext and dev.status_ext["err2"] & 0x01)
    yield ctx.verdict(
        "ADR-004", not conflicts and not flag,
        ok_detail="wezel nie zglasza konfliktu adresow",
        fail_detail=(f"wezel zglosil {len(conflicts)} zdarzen ADDR_CONFLICT"
                     if conflicts else "")
                    + ("; flaga ADDR_CONFLICT w statusie rozszerzonym jest "
                       "ustawiona" if flag else "")
                    + ". Wezel w tym stanie WSTRZYMUJE telemetrie, wiec brak "
                      "danych w tym przebiegu ma wyjasnienie. Adresu nie "
                      "zmienia sam — trzeba go przeadresowac",
        expected="brak zdarzen ADDR_CONFLICT i wyzerowana flaga",
        observed=f"{len(conflicts)} zdarzen, flaga "
                 f"{'ustawiona' if flag else 'wyzerowana'}")


def _read_avg_vs_telemetry(ctx: Context):
    """CHN-005 — zestawienie odczytu na zadanie z telemetria wokol odczytu."""
    std, dev = ctx.std, ctx.device
    by_ch = ctx.s.telemetry_by_channel()
    pairs = [(c, c.get("read_avg"), by_ch.get(c["id"]))
             for c in dev.channels if c.get("read_avg") is not None]
    pairs = [(c, r, t) for c, r, t in pairs if t]
    if not pairs:
        yield ctx.skip("CHN-005", "brak kanalu, dla ktorego zebrano jednoczesnie "
                                  "odczyt READ_AVG i telemetrie")
        return

    # Porownanie z ramkami telemetrii OTACZAJACYMI chwile odczytu (ostatnia
    # przed i pierwsza po), a nie z ostatnia ramka sesji: wielkosc zmienna
    # w czasie po kilku minutach ma inna wartosc (zgloszenie CanGeigerProbe
    # 2026-12-15). Wynik pomiaru mogl sie odswiezyc miedzy ramkami, wiec
    # wystarcza rownosc z ktorakolwiek z nich.
    diffs = []
    for c, read_avg, items in pairs:
        valid = [t for t in items if t.flags & 0x01]
        if not valid:
            continue
        t_read = c.get("read_avg_t_ms")
        if t_read is None:
            around = [valid[-1]]
        else:
            before = [t for t in valid if t.t_ms <= t_read]
            after = [t for t in valid if t.t_ms > t_read]
            around = ([before[-1]] if before else []) + ([after[0]] if after else [])
        if any(t.raw == read_avg for t in around):
            continue
        scale = c["scale"] or 1.0
        when = (f" przy {t_read / 1000:.2f} s" if t_read is not None else "")
        tl = ", ".join(f"{t.raw} ({t.raw * scale:.3g} {c['unit']}) przy "
                       f"{t.t_ms / 1000:.2f} s" for t in around)
        diffs.append(f"0x{c['id']:02X} {c['name']}: READ_AVG {read_avg} "
                     f"({read_avg * scale:.3g} {c['unit']}){when}, telemetria "
                     f"otaczajaca odczyt: {tl}")
    yield ctx.verdict(
        "CHN-005", not diffs, soft=True,
        ok_detail=f"wartosci zgodne na {len(pairs)} kanalach",
        fail_detail="; ".join(diffs[:6])
                    + ". READ_AVG nie jest rowny zadnej z ramek telemetrii "
                      "nadanych tuz przed odczytem i tuz po nim — telemetria "
                      "i odczyt na zadanie siegaja prawdopodobnie do roznych "
                      "zrodel",
        expected="READ_AVG rowny ramce telemetrii tuz przed albo tuz po "
                 "odczycie",
        observed=f"{len(diffs)} rozbieznosci na {len(pairs)} kanalach")


# --------------------------------------------------------------------------- #
#  Czasy
# --------------------------------------------------------------------------- #
def _timing(ctx: Context):
    std = ctx.std
    if ctx.opt.skip_timing:
        for cid in ("TIM-001", "TIM-002", "TIM-003", "TIM-004", "TIM-005",
                    "TIM-006"):
            yield ctx.skip(cid, "pomiary czasu wylaczone dla tego przebiegu "
                                "(odtwarzanie zapisu z mnoznikiem predkosci "
                                "albo opcja --no-timing)")
        return

    frame_us = std.nominal_frame_time_us()
    ref = (f"czas nadania ramki rozszerzonej z 8 B danych przy "
           f"{std.bitrate // 1000} kbit/s to okolo {frame_us:.0f} us")

    for cid, m in (("TIM-001", ctx.s.m_latency),
                   ("TIM-002", ctx.s.m_stream),
                   ("TIM-003", ctx.s.m_seggap)):
        if not m.n:
            yield ctx.skip(cid, "brak probek w tym przebiegu")
            continue
        yield ctx.info(
            cid,
            f"{m.n} probek: min {m.min:.2f} ms, mediana {m.median:.2f} ms, "
            f"p95 {m.p95:.2f} ms, max {m.max:.2f} ms. Dla odniesienia: {ref}",
            observed=f"mediana {m.median:.2f} ms, p95 {m.p95:.2f} ms, "
                     f"max {m.max:.2f} ms")

    # Restart wezla przerywa odmierzanie okresu: licznik startuje od zera, wiec
    # odstep obejmujacy BOOT nie jest okresem nadawania, tylko suma resztki
    # sprzed restartu i czasu rozruchu. Na poziomie 'full' tester sam zadaje
    # RESET, wiec taki odstep pojawia sie ZAWSZE — a przy dwoch zdarzeniach
    # w oknie obserwacji bylby cala mediana. Blad gruby, nie odchylka.
    boots = [e.t_ms for e in ctx.s.events_of(EVENT_BOOT)]

    # --- TIM-004: okres telemetrii -------------------------------------------
    by_ch = ctx.s.telemetry_by_channel()
    declared = _param_value(ctx, 0x02)
    lines, dropped_total = [], 0
    for ch, items in sorted(by_ch.items()):
        gaps, dropped = _periods([t.t_ms for t in items], boots)
        dropped_total += dropped
        if len(gaps) < 2:
            continue
        m = Measurement(f"kanal 0x{ch:02X}", "ms", gaps)
        q = std.quantity(ch)
        lines.append(f"0x{ch:02X} {q['name'] if q else '?'}: mediana "
                     f"{m.median:.0f} ms, min {m.min:.0f}, max {m.max:.0f} "
                     f"({m.n} odstepow)")
    skipped = (f" Pominieto {dropped_total} odstepow obejmujacych restart wezla."
               if dropped_total else "")
    if not lines:
        yield ctx.skip("TIM-004", "zaden kanal nie dostarczyl dwoch odstepow "
                                  "nieprzerwanych restartem." + skipped)
    else:
        note = (f"parametr TELEMETRY_PERIOD = {declared} ms"
                if declared is not None else
                "parametru TELEMETRY_PERIOD nie odczytano")
        yield ctx.info("TIM-004", "; ".join(lines) + f". {note}. Standard nie "
                       f"okresla tolerancji okresu, wiec wynik jest dana, nie "
                       f"kryterium." + skipped,
                       observed="; ".join(lines))

    # --- TIM-005: okres HEARTBEAT --------------------------------------------
    hb = ctx.s.events_of(EVENT_HEARTBEAT)
    hb_declared = _param_value(ctx, 0x0A)
    gaps, dropped = _periods([e.t_ms for e in hb], boots)
    hb_skipped = (f" Pominieto {dropped} odstepow obejmujacych restart wezla."
                  if dropped else "")
    if not gaps:
        yield ctx.skip(
            "TIM-005",
            f"odebrano {len(hb)} zdarzen HEARTBEAT, z czego zaden odstep nie "
            f"nadaje sie do pomiaru okresu." + hb_skipped
            + " Wydluz okno obserwacji opcja --observe albo zbadaj wezel na "
              "poziomie, ktory nie zadaje resetu.")
    else:
        m = Measurement("HEARTBEAT", "ms", gaps)
        note = (f"parametr HEARTBEAT_PERIOD = {hb_declared} ms"
                if hb_declared is not None else
                "parametru HEARTBEAT_PERIOD nie odczytano")
        yield ctx.info("TIM-005", f"{m.n} odstepow: mediana {m.median:.0f} ms, "
                       f"min {m.min:.0f}, max {m.max:.0f}. {note}." + hb_skipped,
                       observed=f"mediana {m.median:.0f} ms z {m.n} odstepow")

    # --- TIM-006: przekroczenia limitu oczekiwania --------------------------
    yield ctx.info(
        "TIM-006",
        f"{ctx.s.timeouts} przekroczen przy {ctx.s.requests_sent} wyslanych "
        f"zadaniach, limit {ctx.opt.timeout_s * 1000:.0f} ms. Limit jest "
        f"ustawieniem testera, nie wymaganiem standardu",
        observed=f"{ctx.s.timeouts} / {ctx.s.requests_sent}")


def _periods(times: list, boots: list) -> tuple:
    """Odstepy miedzy kolejnymi chwilami, z pominieciem obejmujacych restart.

    Zwraca (odstepy, liczba pominietych). Odstep, w ktorym miescilo sie
    zdarzenie BOOT, nie jest okresem nadawania: po restarcie odmierzanie
    zaczyna sie od zera, wiec zmierzona wartosc jest suma resztki sprzed
    restartu i czasu rozruchu wezla. Wliczenie jej do mediany daje blad gruby,
    a nie odchylke — zwlaszcza gdy probek jest kilka.
    """
    kept, dropped = [], 0
    for a, b in zip(times, times[1:]):
        if any(a < t <= b for t in boots):
            dropped += 1
        else:
            kept.append(b - a)
    return kept, dropped


def _param_value(ctx: Context, pid: int):
    for e in ctx.device.params:
        if e["id"] == pid:
            return e.get("value")
    return None
