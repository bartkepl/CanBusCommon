"""
DIS — operacje, po ktorych wezel nie wraca sam do stanu wyjsciowego.

Kazda kontrola tej suity wymaga OSOBNEJ zgody podanej w wierszu polecen.
Poziom `full` sam z siebie nie wystarcza: zgoda na reset nie jest zgoda na
zapis konfiguracji do pamieci nieulotnej, a zgoda na oba nie jest zgoda na
ustawienie zegara wszystkim wezlom magistrali.

Kontrola opcode'ow wycofanych zasluguje na osobne ostrzezenie. Numery
0x0E-0x11 maja w profilach 0 i 1 zupelnie inne znaczenia — 0x11 to
ENTER_BOOTLOADER z bajtem 0xB0 na niezmigrowanym MPCC, a 0x0E to SET_OUTPUT.
Wyslanie ich do wezla, ktory NIE zglosil profilu 2, moze zalaczyc wyjscie albo
wprowadzic wezel w tryb programowania. Dlatego kontrola jest wykonywana
wylacznie wobec wezla, ktory jawnie zglosil profil 2 w polu PROFILE_VERSION,
a przy kazdym innym konczy sie pominieciem z podanym powodem.

SET_TIME_SYNC jest rozgloszeniem: dotyka KAZDEGO wezla na magistrali, nie tylko
badanego. Kontrola DIS-001 wysyla wiec biezacy czas systemowy, zeby skutek
uboczny byl skutkiem pozadanym.
"""
from __future__ import annotations

import time

from ..context import Context
from ..verdict import Level

TITLE = "Operacje nieodwracalne"

ALL = ("DIS-001", "DIS-002", "DIS-003", "DIS-004", "DIS-005", "DIS-006",
       "DIS-007")
EVENT_BOOT = 0x01


def run(ctx: Context):
    gate = ctx.gate("DIS-001", Level.FULL)
    if gate:
        for cid in ALL:
            yield ctx.skip(cid, gate.detail)
        return

    yield from _time_sync(ctx)
    yield from _time_sync_source(ctx)
    yield from _retired(ctx)
    yield from _bootloader_range(ctx)
    yield from _set_time(ctx)
    yield from _save_config(ctx)
    yield from _reset(ctx)


def _time_sync(ctx: Context):
    skip = ctx.gate("DIS-001", Level.FULL, ctx.opt.allow_set_time,
                    "--allow-set-time (rozgloszenie ustawia zegar WSZYSTKIM "
                    "wezlom magistrali)")
    if skip:
        yield skip
        return

    mark = len(ctx.s.frames)
    frame = ctx.s.codec.set_time_sync(int(time.time()), 0)
    ctx.s.send_raw(frame, note="SET_TIME_SYNC (rozgloszenie, czas biezacy)")
    ctx.s.sniff(0.4)

    replies = []
    for rec in ctx.s.frames[mark:]:
        if rec.direction != "RX":
            continue
        func, node, _obj, _arg = ctx.std.proto.id_unpack(rec.can_id)
        if func in (int(ctx.std.proto.Func.RESPONSE),
                    int(ctx.std.proto.Func.STREAM)):
            replies.append((node, rec))

    yield ctx.verdict(
        "DIS-001", not replies,
        ok_detail="zaden wezel nie odpowiedzial na rozgloszenie",
        fail_detail=f"na rozgloszenie odpowiedzialy adresy "
                    f"{', '.join(sorted({f'0x{n:02X}' for n, _ in replies}))}. "
                    f"Odpowiedzi od wszystkich wezlow jednoczesnie zalewaja "
                    f"magistrale, a nadawca nie ma jak ich rozroznic",
        expected="brak odpowiedzi", observed=f"{len(replies)} odpowiedzi",
        evidence=[r for _n, r in replies[:6]])


def _time_sync_source(ctx: Context):
    """DIS-007: po rozgloszeniu z DIS-001 wezel rewizji 2.1 podaje hosta jako
    zrodlo. Sprawdza przy okazji, ze wezel czyta ARG — wezel, ktory go pomija,
    zapisze tu 0x00 (nadawca nieokreslony) zamiast 0xFE."""
    skip = ctx.gate("DIS-007", Level.FULL, ctx.opt.allow_set_time,
                    "--allow-set-time (rozgloszenie ustawia zegar WSZYSTKIM "
                    "wezlom magistrali)")
    if skip:
        yield skip
        return
    if ctx.cap_known() and not ctx.has_cap("TIME_SYNC"):
        yield ctx.skip("DIS-007", "wezel nie deklaruje TIME_SYNC")
        return
    if ctx.probe("GET_STATUS_EXT") != "present":
        yield ctx.skip("DIS-007", "komenda GET_STATUS_EXT nieobslugiwana — "
                                  "stanu synchronizacji nie da sie odczytac")
        return
    host = ctx.std.time_source_arg("HOST")
    others = sorted({s.source for s in ctx.s.time_syncs if s.source != host})
    if ctx.s.node in others:
        yield ctx.skip("DIS-007", "badany wezel sam jest aktywnym wzorcem czasu — "
                                  "z fixem slusznie nie przyjmuje czasu od hosta")
        return
    if others:
        yield ctx.skip("DIS-007", "na magistrali nadaje inne zrodlo czasu ("
                       + ", ".join(f"0x{s:02X}" for s in others)
                       + ") — wezel moze slusznie przedlozyc je nad hosta")
        return
    ex = ctx.req("GET_STATUS_EXT", note="GET_STATUS_EXT po SET_TIME_SYNC")
    payload = ex.payload if ex.payload is not None else ex.data
    st = ctx.s.codec.decode_status_ext(payload) if ex.answered else {}
    if "time_source" not in st:
        yield ctx.skip("DIS-007", "uklad statusu rozszerzonego bez pol czasu "
                                  "(rewizja wczesniejsza niz 2.1)")
        return
    ok = st["time_source"] == host and st["time_age_s"] <= 5
    yield ctx.verdict(
        "DIS-007", ok,
        ok_detail=f"zrodlo 0x{st['time_source']:02X} (host), wiek "
                  f"{st['time_age_s']} s",
        fail_detail=f"po rozgloszeniu z ARG 0x{host:02X} wezel podaje zrodlo "
                    f"0x{st['time_source']:02X} i wiek {st['time_age_s']} s. "
                    f"Wezel, ktory pomija ARG albo nie odnotowuje synchronizacji, "
                    f"nie pozwala hostowi stwierdzic, od kogo i kiedy ma czas",
        expected=f"TIME_SOURCE 0x{host:02X}, TIME_AGE_S <= 5",
        observed=f"TIME_SOURCE 0x{st['time_source']:02X}, TIME_AGE_S "
                 f"{st['time_age_s']}",
        evidence=ctx.ev(ex))


def _retired(ctx: Context):
    std, dev = ctx.std, ctx.device
    skip = ctx.gate("DIS-002", Level.FULL, ctx.opt.allow_retired,
                    "--allow-retired")
    if skip:
        yield skip
        return
    if dev.profile != 2:
        yield ctx.skip(
            "DIS-002",
            f"wezel zglasza profil {dev.profile} — numery wycofane maja w tym "
            f"profilu czynne znaczenia (0x11 to ENTER_BOOTLOADER, 0x0E to "
            f"SET_OUTPUT), wiec sonda moglaby zalaczyc wyjscie albo wprowadzic "
            f"wezel w tryb programowania")
        return

    bad = []
    for value in std.retired_opcodes:
        ex = ctx.req_raw(value, note=f"opcode wycofany 0x{value:02X} "
                                     f"(pusty ladunek)")
        if ex.status != 0x01:
            bad.append(f"0x{value:02X}: "
                       + (ctx.status_text(ex) if ex.answered else ex.describe()))
    yield ctx.verdict(
        "DIS-002", not bad,
        ok_detail="; ".join(f"0x{v:02X}" for v in std.retired_opcodes)
                  + " — kazdy odrzucony kodem ERR_UNKNOWN_CMD",
        fail_detail="; ".join(bad) + ". Wezel profilu 2 reagujacy na numer "
                    "wycofany przeniosl stara semantyke do nowego profilu",
        expected="ERR_UNKNOWN_CMD (0x01)",
        observed="; ".join(bad) or "ERR_UNKNOWN_CMD dla kazdego")


def _bootloader_range(ctx: Context):
    std = ctx.std
    skip = ctx.gate("DIS-003", Level.FULL, ctx.opt.allow_retired,
                    "--allow-retired")
    if skip:
        yield skip
        return
    first, last = std.range_of_tier("request_opcodes", "bootloader")
    probe = first          # BL_OP_HELLO
    ex = ctx.req_raw(probe, note=f"opcode bootloadera 0x{probe:02X} wyslany "
                                 f"do aplikacji")
    yield ctx.verdict(
        "DIS-003", ex.status == 0x01,
        ok_detail=f"0x{probe:02X} odrzucony przez aplikacje kodem "
                  f"ERR_UNKNOWN_CMD",
        fail_detail=f"0x{probe:02X}: "
                    + (ctx.status_text(ex) if ex.answered else ex.describe())
                    + f". Zakres 0x{first:02X}-0x{last:02X} nalezy do "
                      f"bootloadera i jest poza zasiegiem aplikacji; aplikacja "
                      f"odpowiadajaca na te numery moze zostac pomylona "
                      f"z bootloaderem przez narzedzie flashujace",
        expected="ERR_UNKNOWN_CMD (0x01)",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex))


def _set_time(ctx: Context):
    skip = ctx.gate("DIS-004", Level.FULL, ctx.opt.allow_set_time,
                    "--allow-set-time")
    if skip:
        yield skip
        return
    if ctx.probe("SET_TIME") != "present" or ctx.probe("GET_TIME") != "present":
        yield ctx.skip("DIS-004", "wezel nie obsluguje pary SET_TIME / GET_TIME")
        return

    now = time.localtime()
    ex = ctx.s.request(ctx.std.opcode("SET_TIME"), 0,
                       bytes([now.tm_sec, now.tm_min, now.tm_hour, now.tm_mday,
                              now.tm_mon, now.tm_year % 100, now.tm_wday + 1]),
                       note="SET_TIME (czas systemowy stanowiska)")
    if ex.status != 0x00:
        yield ctx.fail("DIS-004", f"SET_TIME: "
                                  + (ctx.status_text(ex) if ex.answered
                                     else ex.describe()),
                       expected="status OK",
                       observed=ctx.status_text(ex) if ex.answered
                                else ex.describe(), evidence=ctx.ev(ex))
        return
    exg = ctx.req("GET_TIME", note="GET_TIME (potwierdzenie)")
    if exg.status != 0x00 or len(exg.data) < 7:
        yield ctx.fail("DIS-004", f"odczyt potwierdzajacy: {exg.describe()}",
                       expected="7 bajtow zegara", observed=exg.describe(),
                       evidence=ctx.ev(exg))
        return
    d = exg.data
    close = (d[1] == now.tm_min and d[2] == now.tm_hour
             and d[3] == now.tm_mday and d[4] == now.tm_mon)
    yield ctx.verdict(
        "DIS-004", close,
        ok_detail=f"zegar ustawiony: {2000 + d[5]:04d}-{d[4]:02d}-{d[3]:02d} "
                  f"{d[2]:02d}:{d[1]:02d}:{d[0]:02d}",
        fail_detail=f"po zapisie odczyt zwraca "
                    f"{2000 + d[5]:04d}-{d[4]:02d}-{d[3]:02d} "
                    f"{d[2]:02d}:{d[1]:02d}:{d[0]:02d}, a ustawiano "
                    f"{now.tm_year:04d}-{now.tm_mon:02d}-{now.tm_mday:02d} "
                    f"{now.tm_hour:02d}:{now.tm_min:02d}",
        expected=f"{now.tm_hour:02d}:{now.tm_min:02d} "
                 f"{now.tm_mday:02d}.{now.tm_mon:02d}",
        observed=f"{d[2]:02d}:{d[1]:02d} {d[3]:02d}.{d[4]:02d}",
        evidence=ctx.ev(ex, exg))


def _save_config(ctx: Context):
    skip = ctx.gate("DIS-005", Level.FULL, ctx.opt.allow_save_config,
                    "--allow-save-config (zapis do pamieci nieulotnej)")
    if skip:
        yield skip
        return
    ex = ctx.req("SAVE_CONFIG", note="SAVE_CONFIG")
    yield ctx.verdict(
        "DIS-005", ex.status == 0x00,
        ok_detail="konfiguracja zapisana do pamieci nieulotnej",
        fail_detail=f"SAVE_CONFIG: "
                    + (ctx.status_text(ex) if ex.answered else ex.describe()),
        expected="status OK",
        observed=ctx.status_text(ex) if ex.answered else ex.describe(),
        evidence=ctx.ev(ex), elapsed_ms=ex.latency_ms)


def _reset(ctx: Context):
    std = ctx.std
    skip = ctx.gate("DIS-006", Level.FULL, ctx.opt.allow_reset, "--allow-reset")
    if skip:
        yield skip
        return
    guard = std.guard_of("RESET")
    if guard is None or ctx.probe("RESET") == "absent":
        yield ctx.skip("DIS-006", "komenda RESET nieobslugiwana przez wezel")
        return

    boots_before = len(ctx.s.events_of(EVENT_BOOT))
    ex = ctx.req("RESET", data=bytes([guard]),
                 note=f"RESET z bajtem zabezpieczajacym 0x{guard:02X}")
    acked = ex.status == 0x00

    ctx.s.sniff(2.0)
    boots_after = len(ctx.s.events_of(EVENT_BOOT))
    rebooted = boots_after > boots_before

    back = False
    for _ in range(10):
        if ctx.s.alive(attempts=1, timeout=0.5):
            back = True
            break

    yield ctx.verdict(
        "DIS-006", acked and rebooted and back,
        ok_detail=f"potwierdzenie przed restartem, {boots_after - boots_before} "
                  f"zdarzenie BOOT, wezel wrocil do odpowiadania",
        fail_detail="; ".join(filter(None, [
            "" if acked else f"brak potwierdzenia przed restartem "
                             f"({ctx.status_text(ex) if ex.answered else ex.describe()}); "
                             f"wezel ma odeslac ACK PRZED wykonaniem resetu",
            "" if rebooted else "nie odebrano zdarzenia BOOT po restarcie",
            "" if back else "wezel nie wrocil do odpowiadania w ciagu 5 s",
        ])),
        expected="ACK, zdarzenie BOOT, powrot do odpowiadania",
        observed=f"ACK {'tak' if acked else 'nie'}, BOOT "
                 f"{boots_after - boots_before}, powrot "
                 f"{'tak' if back else 'nie'}",
        evidence=ctx.ev(ex))
