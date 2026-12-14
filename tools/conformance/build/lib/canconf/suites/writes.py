"""
WR — zapisy z przywroceniem.

Poziom, na ktorym tester zmienia stan wezla. Kazda zmiana jest cofana, a fakt
cofniecia jest osobna kontrola raportowana czytelnikowi (WR-006) — nie
zalozeniem. Narzedzie, ktore twierdzi, ze przywrocilo stan, a tego nie
sprawdza, zostawia po sobie wezel w stanie nieznanym.

Dobor wartosci jest tu czescia bezpieczenstwa, nie szczegolem:

  * zapisy, ktore MAJA zostac odrzucone (WR-003, WR-004), niosa wartosc WLASNIE
    ODCZYTANA z tego samego parametru. Nawet gdyby wezel je przyjal wbrew
    standardowi, nie zmieni to jego nastaw — a kontrola i tak wykaze
    niezgodnosc, bo oczekiwanym wynikiem jest odmowa;
  * zapis, ktory MA zostac odrzucony jako poza zakresem (WR-001), idzie na
    TELEMETRY_PERIOD, bo skutek ewentualnego przyjecia jest lagodny
    i odwracalny: rzadsza telemetria. Nie idzie na NODE_ID, gdzie przyjecie
    wartosci 0 uczynilo by wezel nieskonfigurowanym, ani na CAN_TERMINATION,
    gdzie skutek jest elektryczny;
  * zapis drogi pozytywnej (WR-005) zmienia TELEMETRY_PERIOD o jeden krok
    w obrebie zakresu i natychmiast wraca.

Zapisy ida do pamieci ulotnej: tester NIE wykonuje SAVE_CONFIG, wiec zdjecie
zasilania przywraca stan poprzedni nawet wtedy, gdy przywrocenie zawiodlo.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level

TITLE = "Zapisy z przywroceniem"

ALL = ("WR-001", "WR-002", "WR-003", "WR-004", "WR-005", "WR-006", "WR-007",
       "WR-008", "WR-009", "WR-010")

PARAM_TELEMETRY_PERIOD = 0x02
EVENT_CONFIG_CHANGED = 0x0E
STRUCT_FMT = {"u8": "B", "u16": "H", "u32": "I", "i16": "h", "i32": "i", "f32": "f"}


def run(ctx: Context):
    gate = ctx.gate("WR-001", Level.WRITE)
    if gate:
        for cid in ALL:
            yield ctx.skip(cid, gate.detail)
        return

    if ctx.probe("WRITE_PARAM") != "present":
        for cid in ("WR-001", "WR-002", "WR-003", "WR-004", "WR-005", "WR-006",
                    "WR-007", "WR-010"):
            yield ctx.skip(cid, "komenda WRITE_PARAM nieobslugiwana przez wezel")
    else:
        restored: list = []
        yield from _out_of_range(ctx)
        yield from _calibration(ctx)
        yield from _readonly(ctx)
        yield from _positive(ctx, restored)
        yield from _restore_check(ctx, restored)
        yield from _rewrite_current(ctx)

    yield from _clear_counters(ctx)
    yield from _self_test(ctx)


def _pack(ctype: str, value) -> bytes:
    return struct.pack("<" + STRUCT_FMT[ctype],
                       float(value) if ctype == "f32" else int(value))


def _read(ctx: Context, pid: int, ctype: str):
    ex = ctx.req("READ_PARAM", arg=pid, note=f"READ_PARAM 0x{pid:02X}")
    if ex.status != 0x00 or not ex.data:
        return None, ex
    try:
        return struct.unpack_from("<" + STRUCT_FMT[ctype], ex.data, 0)[0], ex
    except (struct.error, KeyError):
        return None, ex


def _entry(ctx: Context, pid: int):
    for e in ctx.device.params:
        if e["id"] == pid:
            return e
    return None


# --------------------------------------------------------------------------- #
def _out_of_range(ctx: Context):
    std = ctx.std
    entry = _entry(ctx, PARAM_TELEMETRY_PERIOD)
    std_p = std.universal_params.get(PARAM_TELEMETRY_PERIOD)
    if entry is None or std_p is None or not entry["writable"]:
        yield ctx.skip("WR-001", "parametr TELEMETRY_PERIOD nie jest "
                                 "zadeklarowany jako zapisywalny")
        yield ctx.skip("WR-002", "brak odrzuconego zapisu do zweryfikowania")
        return

    ctype = entry["type"] or std_p["type"]
    before, _ = _read(ctx, PARAM_TELEMETRY_PERIOD, ctype)
    hi = int(std_p["max"])
    bad = hi + 1
    try:
        payload = _pack(ctype, bad)
    except struct.error:
        bad = int(std_p["min"]) - 1
        payload = _pack(ctype, max(bad, 0))

    ex = ctx.req("WRITE_PARAM", arg=PARAM_TELEMETRY_PERIOD, data=payload,
                 note=f"WRITE_PARAM TELEMETRY_PERIOD = {bad} (poza zakresem)")
    yield ctx.verdict(
        "WR-001", ex.status == 0x03,
        ok_detail=f"wartosc {bad} odrzucona kodem ERR_OUT_OF_RANGE "
                  f"(zakres standardu {std_p['min']}-{std_p['max']})",
        fail_detail=f"wartosc {bad} spoza zakresu {std_p['min']}-{std_p['max']}: "
                    + (ctx.status_text(ex) if ex.answered else ex.describe())
                    + ". Firmware nieegzekwujace zakresu da sie wprowadzic "
                      "w stan nieopisany przez standard jedna ramka",
        expected="ERR_OUT_OF_RANGE (0x03)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex))

    after, exr = _read(ctx, PARAM_TELEMETRY_PERIOD, ctype)
    if before is None or after is None:
        yield ctx.skip("WR-002", "nie udalo sie odczytac parametru przed albo "
                                 "po probie zapisu")
    else:
        yield ctx.verdict(
            "WR-002", after == before,
            ok_detail=f"wartosc niezmieniona: {before}",
            fail_detail=f"wartosc zmienila sie z {before} na {after} mimo "
                        f"odrzucenia zapisu — odrzucenie ma byc calkowite",
            expected=str(before), observed=str(after), evidence=ctx.ev(exr))


def _calibration(ctx: Context):
    cal = [e for e in ctx.device.params if e["calibration"]]
    lock = _entry(ctx, 0x09)
    lock_value = lock.get("value") if lock else None

    if not cal:
        yield ctx.skip("WR-003", "wezel nie zglasza zadnego parametru "
                                 "z flaga kalibracyjna")
        return
    if lock_value is None:
        yield ctx.skip("WR-003", "nie odczytano parametru CAL_LOCK — bez niego "
                                 "nie wiadomo, czy odmowa jest wymagana")
        return
    if not lock_value:
        yield ctx.skip("WR-003", "CAL_LOCK = 0, wiec zapis parametru "
                                 "kalibracyjnego jest dozwolony; tester nie "
                                 "zdejmuje ani nie zaklada blokady sam")
        return

    e = cal[0]
    ctype = e["type"]
    value, _ = _read(ctx, e["id"], ctype) if ctype else (None, None)
    if value is None:
        yield ctx.skip("WR-003", f"nie odczytano parametru 0x{e['id']:02X}")
        return

    # Zapis TA SAMA wartoscia: nawet przyjety, nie zmienia nastawy.
    ex = ctx.req("WRITE_PARAM", arg=e["id"], data=_pack(ctype, value),
                 note=f"WRITE_PARAM 0x{e['id']:02X} = {value} "
                      f"(parametr kalibracyjny, wartosc biezaca)")
    yield ctx.verdict(
        "WR-003", ex.status == 0x07,
        ok_detail=f"zapis parametru kalibracyjnego 0x{e['id']:02X} odrzucony "
                  f"kodem ERR_READONLY przy CAL_LOCK = 1",
        fail_detail=f"zapis parametru kalibracyjnego 0x{e['id']:02X} przy "
                    f"CAL_LOCK = 1: "
                    + (ctx.status_text(ex) if ex.answered else ex.describe())
                    + ". Metrologia wezla ma byc nietykalna dopoki operator "
                      "swiadomie nie zdejmie blokady (wartosc zapisywana byla "
                      "rowna biezacej, wiec nastawa sie nie zmienila)",
        expected="ERR_READONLY (0x07)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex))


def _readonly(ctx: Context):
    ro = [e for e in ctx.device.params if not e["writable"]]
    if not ro:
        yield ctx.skip("WR-004", "wezel nie zglasza zadnego parametru tylko "
                                 "do odczytu")
        return
    e = ro[0]
    ctype = e["type"]
    if ctype is None:
        yield ctx.skip("WR-004", f"nieznany typ parametru 0x{e['id']:02X}")
        return
    value, _ = _read(ctx, e["id"], ctype)
    if value is None:
        yield ctx.skip("WR-004", f"nie odczytano parametru 0x{e['id']:02X}")
        return
    ex = ctx.req("WRITE_PARAM", arg=e["id"], data=_pack(ctype, value),
                 note=f"WRITE_PARAM 0x{e['id']:02X} = {value} "
                      f"(parametr tylko do odczytu, wartosc biezaca)")
    yield ctx.verdict(
        "WR-004", ex.status == 0x07,
        ok_detail=f"zapis parametru 0x{e['id']:02X} odrzucony kodem ERR_READONLY",
        fail_detail=f"parametr 0x{e['id']:02X} zgloszony w LIST_PARAMS jako "
                    f"tylko do odczytu, a zapis dal "
                    + (ctx.status_text(ex) if ex.answered else ex.describe())
                    + ". Flaga dostepu ma byc egzekwowana, nie tylko zglaszana",
        expected="ERR_READONLY (0x07)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex))


def _positive(ctx: Context, restored: list):
    std = ctx.std
    entry = _entry(ctx, PARAM_TELEMETRY_PERIOD)
    std_p = std.universal_params.get(PARAM_TELEMETRY_PERIOD)
    if entry is None or std_p is None or not entry["writable"]:
        yield ctx.skip("WR-005", "parametr TELEMETRY_PERIOD nie jest "
                                 "zadeklarowany jako zapisywalny")
        yield ctx.skip("WR-007", "brak udanego zapisu do zaobserwowania")
        return

    ctype = entry["type"] or std_p["type"]
    lo, hi = int(std_p["min"]), int(std_p["max"])
    before, _ = _read(ctx, PARAM_TELEMETRY_PERIOD, ctype)
    if before is None:
        yield ctx.skip("WR-005", "nie odczytano wartosci wyjsciowej")
        yield ctx.skip("WR-007", "brak udanego zapisu do zaobserwowania")
        return

    new = before + 100 if before + 100 <= hi else before - 100
    if not lo <= new <= hi:
        yield ctx.skip("WR-005", f"nie ma bezpiecznej wartosci zastepczej "
                                 f"w zakresie {lo}-{hi} wokol {before}")
        yield ctx.skip("WR-007", "brak udanego zapisu do zaobserwowania")
        return

    events_before = len(ctx.s.events_of(EVENT_CONFIG_CHANGED))
    ex = ctx.req("WRITE_PARAM", arg=PARAM_TELEMETRY_PERIOD,
                 data=_pack(ctype, new),
                 note=f"WRITE_PARAM TELEMETRY_PERIOD = {new} (wartosc "
                      f"dopuszczalna)")
    restored.append((PARAM_TELEMETRY_PERIOD, ctype, before, new))
    read_back, exr = _read(ctx, PARAM_TELEMETRY_PERIOD, ctype)

    yield ctx.verdict(
        "WR-005", ex.status == 0x00 and read_back == new,
        ok_detail=f"{before} -> {new} ms, odczyt potwierdza",
        fail_detail=(f"zapis odrzucony: {ctx.status_text(ex)}"
                     if ex.status != 0x00 else
                     f"zapis przyjety, ale odczyt zwraca {read_back} zamiast "
                     f"{new} — potwierdzenie bez pokrycia"),
        expected=f"status OK i odczyt {new}",
        observed=f"{ctx.status_text(ex) if ex.answered else ex.describe()}, "
                 f"odczyt {read_back}",
        evidence=ctx.ev(ex, exr))

    # --- WR-007: zdarzenie CONFIG_CHANGED -----------------------------------
    ctx.s.sniff(0.2)
    fresh = ctx.s.events_of(EVENT_CONFIG_CHANGED)[events_before:]
    if ex.status != 0x00:
        yield ctx.skip("WR-007", "zapis nie doszedl do skutku, wiec zdarzenie "
                                 "nie miało prawa wystapic")
    else:
        match = [e for e in fresh if e.data and e.data[0] == PARAM_TELEMETRY_PERIOD]
        yield ctx.verdict(
            "WR-007", bool(match), soft=True,
            ok_detail=f"zdarzenie CONFIG_CHANGED z identyfikatorem "
                      f"0x{PARAM_TELEMETRY_PERIOD:02X}",
            fail_detail=f"po udanym zapisie nie przyszlo zdarzenie "
                        f"CONFIG_CHANGED ({len(fresh)} zdarzen tego kodu "
                        f"w oknie). Bez niego drugi host nie zauwazy zmiany "
                        f"dokonanej nie przez niego",
            expected="zdarzenie 0x0E z identyfikatorem zapisanego parametru",
            observed=f"{len(fresh)} zdarzen CONFIG_CHANGED")


def _restore_check(ctx: Context, restored: list):
    if not restored:
        yield ctx.skip("WR-006", "tester nie zmienil zadnego parametru")
        return
    problems = []
    for pid, ctype, original, _tmp in restored:
        ctx.req("WRITE_PARAM", arg=pid, data=_pack(ctype, original),
                note=f"WRITE_PARAM 0x{pid:02X} = {original} (przywrocenie)")
        back, _ = _read(ctx, pid, ctype)
        if back != original:
            problems.append(f"0x{pid:02X}: wartosc pierwotna {original}, po "
                            f"przywroceniu {back}")
    yield ctx.verdict(
        "WR-006", not problems,
        ok_detail="; ".join(f"0x{pid:02X} = {orig}"
                            for pid, _c, orig, _t in restored),
        fail_detail="; ".join(problems) + ". UWAGA: wezel pozostal ze zmieniona "
                    "nastawa. Tester nie wykonywal SAVE_CONFIG, wiec zdjecie "
                    "i podanie zasilania powinno przywrocic wartosc zapisana "
                    "w pamieci nieulotnej",
        expected="kazdy zmieniony parametr wrocil do wartosci pierwotnej",
        observed="; ".join(problems) or "przywrocone")


def _rewrite_current(ctx: Context):
    """WR-010: zapis wartosci wlasnie odczytanej z kazdego parametru urzadzenia.

    Wartosc pochodzi od samego wezla, wiec MUSI miescic sie w jego granicach.
    Odmowa ERR_OUT_OF_RANGE oznacza granice zle porownywane — typowo u32
    z granica > INT32_MAX porownany ze znakiem (zgloszenie CanGeigerProbe
    2026-12-13). Zapis ta sama wartoscia nie zmienia nastaw.
    """
    lock = _entry(ctx, 0x09)
    locked = bool(lock.get("value")) if lock else True
    cand = [e for e in ctx.device.params
            if e["id"] >= 0x10 and e["writable"] and e["type"]
            and not (e["calibration"] and locked)]
    if not cand:
        yield ctx.skip("WR-010", "wezel nie zglasza zapisywalnych parametrow "
                                 "urzadzenia (id >= 0x10) dostepnych do zapisu")
        return

    problems, done, evidence = [], [], []
    for e in cand:
        pid, ctype = e["id"], e["type"]
        value, exr = _read(ctx, pid, ctype)
        if value is None:
            problems.append(f"0x{pid:02X}: nie odczytano wartosci "
                            f"({exr.describe()})")
            continue
        ex = ctx.req("WRITE_PARAM", arg=pid, data=_pack(ctype, value),
                     note=f"WRITE_PARAM 0x{pid:02X} = {value} (wartosc biezaca)")
        back, _ = _read(ctx, pid, ctype)
        if ex.status != 0x00:
            hint = (" — granice porownywane ze znakiem? (u32 > INT32_MAX ma "
                    "w tablicy C wzorzec ujemnej liczby int32)"
                    if ex.status == 0x03 else "")
            problems.append(f"0x{pid:02X} {ctype} = {value}: "
                            f"{ctx.status_text(ex) if ex.answered else ex.describe()}"
                            + hint)
            evidence.append(ex)
        elif back != value:
            problems.append(f"0x{pid:02X}: po zapisie odczyt {back} zamiast {value}")
            evidence.append(ex)
        else:
            done.append(f"0x{pid:02X}")
    yield ctx.verdict(
        "WR-010", not problems,
        ok_detail=f"wartosc biezaca przyjeta: {', '.join(done)}",
        fail_detail="; ".join(problems) + ". Wartosc odczytana z wezla musi "
                    "byc przyjeta przy zapisie — inaczej parametr nie daje "
                    "sie ustawic",
        expected="OK i niezmieniony odczyt dla kazdego parametru",
        observed="; ".join(problems) or "przyjete",
        evidence=ctx.ev(*evidence[:4]) if evidence else None)


def _clear_counters(ctx: Context):
    skip = ctx.gate("WR-008", Level.WRITE, ctx.opt.allow_clear_counters,
                    "--allow-clear-counters")
    if skip:
        yield skip
        return
    if ctx.probe("CLEAR_COUNTERS") != "present":
        yield ctx.skip("WR-008", "komenda CLEAR_COUNTERS nieobslugiwana "
                                 "przez wezel")
        return
    if ctx.probe("GET_COUNTERS") != "present":
        yield ctx.skip("WR-008", "bez GET_COUNTERS nie da sie sprawdzic skutku")
        return

    ex = ctx.req("CLEAR_COUNTERS", note="CLEAR_COUNTERS")
    exg = ctx.req("GET_COUNTERS", note="GET_COUNTERS po wyzerowaniu")
    payload = exg.payload if exg.payload is not None else exg.data
    if ex.status != 0x00 or len(payload) < 16:
        yield ctx.fail("WR-008", f"CLEAR_COUNTERS: {ctx.status_text(ex)}; "
                                 f"odczyt kontrolny: {exg.describe()}",
                       expected="status OK i odczyt licznikow",
                       observed=ctx.status_text(ex), evidence=ctx.ev(ex, exg))
        return
    rx, tx = struct.unpack_from("<II", payload, 0)
    # Kilka ramek musialo przejsc miedzy zerowaniem a odczytem, wiec liczniki
    # nie beda dokladnie zerowe — istotne jest, ze spadly do wartosci rzedu
    # pojedynczych ramek.
    yield ctx.verdict(
        "WR-008", rx <= 8 and tx <= 8,
        ok_detail=f"po wyzerowaniu RX_FRAMES = {rx}, TX_FRAMES = {tx} "
                  f"(ramki wymienione po samym zerowaniu)",
        fail_detail=f"po wyzerowaniu RX_FRAMES = {rx}, TX_FRAMES = {tx} — "
                    f"liczniki nie zostaly wyzerowane, wiec nie da sie odniesc "
                    f"zliczen do konkretnego przedzialu czasu",
        expected="wartosci bliskie zera",
        observed=f"RX {rx}, TX {tx}", evidence=ctx.ev(ex, exg))


def _self_test(ctx: Context):
    skip = ctx.gate("WR-009", Level.WRITE, ctx.opt.allow_self_test,
                    "--allow-self-test")
    if skip:
        yield skip
        return
    if ctx.probe("SELF_TEST") != "present":
        yield ctx.skip("WR-009", "komenda SELF_TEST nieobslugiwana przez wezel")
        return
    ex = ctx.req("SELF_TEST", note="SELF_TEST", timeout=max(2.0, ctx.opt.timeout_s))
    yield ctx.verdict(
        "WR-009", ex.status in (0x00, 0x06),
        ok_detail=(f"maska wynikow POST: "
                   f"{' '.join(f'{b:02X}' for b in ex.data) or 'brak danych'}"
                   if ex.status == 0x00 else
                   "wezel zglosil zajetosc (ERR_BUSY) — dopuszczalne w trakcie "
                   "operacji krytycznej"),
        fail_detail=f"odpowiedzia jest "
                    + (ctx.status_text(ex) if ex.answered else ex.describe()),
        expected="OK (0x00) z maska wynikow albo ERR_BUSY (0x06)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex), elapsed_ms=ex.latency_ms)
