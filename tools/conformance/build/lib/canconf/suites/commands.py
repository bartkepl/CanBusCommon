"""
CMD — komendy uniwersalne: obecnosc i postac odpowiedzi.

Tutaj powstaje mapa tego, co wezel faktycznie obsluguje. Mapa jest wynikiem
skanu zakresu uniwersalnego i powszechnej praktyki, a nie wiedzy o typie
urzadzenia — bez niej wszystkie dalsze kontrole musialyby zakladac, ze komenda
istnieje, i zglaszac jej brak jako blad odpowiedzi.

Skan uzywa pustego ladunku. Dla komend chronionych bajtem zabezpieczajacym
oznacza to odmowe wykonania, a wiec obecnosc stwierdzona bez skutku ubocznego —
szerzej w docstringu `canconf.context`.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level

TITLE = "Komendy uniwersalne"

MANDATORY = ["PING", "GET_INFO", "GET_STATUS", "READ_PARAM", "GET_CAPABILITIES"]

# Ile numerow nieprzydzielonych sondowac w kazdej warstwie. Pelny przemiat
# zakresu 0x20-0x5F to 61 zadan, a wezel milczacy na komende nieznana kosztuje
# przy kazdym pelny limit oczekiwania. Probka rozstrzyga to samo pytanie
# w ulamku czasu; pelny przemiat wlacza sie osobna opcja.
SAMPLE_UNASSIGNED = 3


def run(ctx: Context):
    std, dev = ctx.std, ctx.device

    gate = ctx.gate("CMD-001", Level.READONLY)
    if gate:
        for cid in ("CMD-001", "CMD-002", "CMD-003", "CMD-004", "CMD-005",
                    "CMD-006", "CMD-007", "CMD-008", "CMD-009", "CMD-010",
                    "CMD-011", "CMD-012", "CMD-013", "CMD-014", "CMD-015",
                    "CMD-016"):
            yield ctx.skip(cid, gate.detail)
        return

    # --- CMD-001 / CMD-002: PING --------------------------------------------
    ping_op = std.opcode("PING")
    ex = ctx.req("PING", arg=0x5C, note="PING (z argumentem kontrolnym)")
    yield ctx.verdict(
        "CMD-001", ex.status == 0x00,
        ok_detail=f"odpowiedz OK w {ex.latency_ms:.2f} ms" if ex.latency_ms else "OK",
        fail_detail=f"odpowiedzia jest {ctx.status_text(ex)}",
        expected="status OK (0x00)", observed=ctx.status_text(ex),
        evidence=ctx.ev(ex), elapsed_ms=ex.latency_ms)

    if not ex.answered:
        yield ctx.skip("CMD-002", "brak odpowiedzi na PING")
    else:
        rx = [f for f in ex.frames if f.direction == "RX"]
        fields = [std.proto.id_unpack(f.can_id) for f in rx]
        good = any(fn == int(std.proto.Func.RESPONSE) and nd == ctx.s.node
                   and ob == ping_op and ar == 0x5C for fn, nd, ob, ar in fields)
        yield ctx.verdict(
            "CMD-002", good,
            ok_detail="FUNC, NODE, OBJ i ARG odpowiedzi zgodne z zadaniem",
            fail_detail="odpowiedz nie powtarza pol zadania — host nie ma jak "
                        "dopasowac jej do wyslanej komendy",
            expected=f"FUNC=RESPONSE NODE=0x{ctx.s.node:02X} "
                     f"OBJ=0x{ping_op:02X} ARG=0x5C",
            observed=", ".join(f"FUNC=0x{f:02X} NODE=0x{n:02X} OBJ=0x{o:02X} "
                               f"ARG=0x{a:02X}" for f, n, o, a in fields) or "brak",
            evidence=ctx.ev(ex))

    # --- CMD-003: mapa obslugiwanych komend ---------------------------------
    present, absent, silent, unknown = [], [], [], []
    for name in sorted(std.opcodes, key=lambda n: std.opcode(n)):
        state = ctx.probe(name)
        label = f"0x{std.opcode(name):02X} {name}"
        {"present": present, "absent": absent,
         "silent": silent, "unknown": unknown}[state].append(label)

    yield ctx.info(
        "CMD-003",
        "obslugiwane: " + (", ".join(present) or "brak")
        + (" | nieobslugiwane: " + ", ".join(absent) if absent else "")
        + (" | bez odpowiedzi: " + ", ".join(silent) if silent else "")
        + (" | niesprawdzone: " + ", ".join(unknown) if unknown else ""),
        observed=f"{len(present)} obslugiwanych z {len(std.opcodes)} "
                 f"opisanych w standardzie")

    # --- CMD-004: komendy obowiazkowe ---------------------------------------
    missing = [n for n in MANDATORY if ctx.probe(n) == "absent"]
    unclear = [n for n in MANDATORY if ctx.probe(n) in ("silent", "unknown")]
    yield ctx.verdict(
        "CMD-004", not missing and not unclear,
        ok_detail="wszystkie komendy obowiazkowe odpowiadaja",
        fail_detail=("brak komend obowiazkowych: " + ", ".join(missing)
                     if missing else "")
                    + ("; bez rozstrzygniecia: " + ", ".join(unclear)
                       if unclear else ""),
        expected=", ".join(MANDATORY),
        observed=", ".join(missing + unclear) or "komplet")

    # --- CMD-008 / CMD-009: numery nieprzydzielone --------------------------
    for cid, tier, label in (("CMD-008", "universal", "uniwersalnej"),
                             ("CMD-009", "common_practice", "powszechnej praktyki")):
        free = std.unassigned_opcodes(tier)
        if not free:
            yield ctx.skip(cid, f"warstwa {label} nie ma numerow "
                                f"nieprzydzielonych")
            continue
        sample = (free if ctx.opt.full_opcode_scan
                  else free[:SAMPLE_UNASSIGNED] + free[-1:])
        sample = sorted(set(sample))
        bad = []
        for value in sample:
            exx = ctx.req_raw(value, note=f"opcode nieprzydzielony 0x{value:02X}")
            if exx.status is None:
                bad.append(f"0x{value:02X}: brak odpowiedzi")
            elif exx.status != 0x01:
                bad.append(f"0x{value:02X}: {std.status_name(exx.status)}")
        yield ctx.verdict(
            cid, not bad,
            ok_detail=f"sprawdzono {len(sample)} numerow "
                      f"({', '.join(f'0x{v:02X}' for v in sample)}), kazdy "
                      f"odrzucony kodem ERR_UNKNOWN_CMD",
            fail_detail="numery reagujace inaczej niz ERR_UNKNOWN_CMD: "
                        + "; ".join(bad),
            expected="ERR_UNKNOWN_CMD (0x01)",
            observed="; ".join(bad) or "ERR_UNKNOWN_CMD dla kazdego")

    # --- CMD-005 / CMD-006 / CMD-007: GET_STATUS ----------------------------
    yield from _status(ctx)

    # --- CMD-010: GET_STATUS_EXT --------------------------------------------
    yield from _status_ext(ctx)

    # --- CMD-011..013: liczniki ---------------------------------------------
    yield from _counters(ctx)

    # --- CMD-014: GET_TIME ---------------------------------------------------
    if ctx.probe("GET_TIME") != "present":
        yield ctx.skip("CMD-014", "komenda GET_TIME nieobslugiwana przez wezel")
    else:
        ext = ctx.req("GET_TIME", note="GET_TIME")
        ok = ext.status == 0x00 and len(ext.data) >= 7
        yield ctx.verdict(
            "CMD-014", ok,
            ok_detail=f"7 B zegara: {' '.join(f'{b:02X}' for b in ext.data[:7])}",
            fail_detail=f"odpowiedz {ctx.status_text(ext)}, dane "
                        f"{len(ext.data)} B",
            expected="status OK i 7 bajtow danych",
            observed=f"{ctx.status_text(ext)}, {len(ext.data)} B",
            evidence=ctx.ev(ext), elapsed_ms=ext.latency_ms)

    # --- CMD-015: CAL_LOCKED a CAL_LOCK -------------------------------------
    yield from _cal_lock(ctx)


def _status(ctx: Context):
    std, dev = ctx.std, ctx.device
    if ctx.probe("GET_STATUS") != "present":
        for cid in ("CMD-005", "CMD-006", "CMD-007"):
            yield ctx.skip(cid, "komenda GET_STATUS nieobslugiwana przez wezel")
        return

    ex = ctx.req("GET_STATUS", note="GET_STATUS")
    if ex.status is None:
        for cid in ("CMD-005", "CMD-006", "CMD-007"):
            yield ctx.skip(cid, "brak odpowiedzi na GET_STATUS")
        return

    n = len(ex.data)
    single_frame = not ex.is_stream
    yield ctx.verdict(
        "CMD-005", n == 7 and single_frame and ex.status == 0x00,
        ok_detail="7 B w jednej ramce CAN",
        fail_detail=f"odebrano {n} B"
                    + ("" if single_frame else " w transferze segmentowanym")
                    + " — wlasnosc 'status w jednej ramce' jest zamrozona, "
                      "rozszerzenia ida przez GET_STATUS_EXT",
        expected="dokladnie 7 bajtow, jedna ramka",
        observed=f"{n} B, {'jedna ramka' if single_frame else 'STREAM'}",
        evidence=ctx.ev(ex), elapsed_ms=ex.latency_ms)

    if n < 7:
        for cid in ("CMD-006", "CMD-007"):
            yield ctx.skip(cid, "uklad statusu krotszy niz 7 B — nie ma czego "
                                "sprawdzac")
        return

    sys_b, err_b, present, fault, nhealthy = struct.unpack("<BBHHB", ex.data[:7])
    dev.status = {"sys": sys_b, "err": err_b, "present": present,
                  "fault": fault, "nhealthy": nhealthy}

    n_present = bin(present).count("1")
    problems = []
    if nhealthy > n_present:
        problems.append(f"NHEALTHY={nhealthy} przekracza liczbe bitow "
                        f"PRESENT ({n_present})")
    if present & fault:
        overlap = [i for i in range(16) if present & fault & (1 << i)]
        problems.append(f"czujniki jednoczesnie sprawne i w awarii na "
                        f"pozycjach {overlap}")
    sensors_ok = bool(sys_b & (1 << 7))
    no_sensors = bool(err_b & (1 << 2))
    if sensors_ok and nhealthy == 0:
        problems.append("flaga SENSORS_OK przy NHEALTHY=0")
    if no_sensors and nhealthy > 0:
        problems.append(f"flaga NO_SENSORS przy NHEALTHY={nhealthy}")
    sensor_fault_flag = bool(err_b & (1 << 1))
    if sensor_fault_flag != (fault != 0):
        problems.append(f"flaga SENSOR_FAULT={int(sensor_fault_flag)} przy "
                        f"bitmapie FAULT=0x{fault:04X}")

    yield ctx.verdict(
        "CMD-006", not problems,
        ok_detail=f"SYS=0x{sys_b:02X} ERR=0x{err_b:02X} PRESENT=0x{present:04X} "
                  f"FAULT=0x{fault:04X} NHEALTHY={nhealthy}",
        fail_detail="; ".join(problems),
        expected="bitmapy, licznik i flagi opisuja ten sam stan",
        observed="; ".join(problems) or "spojny", evidence=ctx.ev(ex))

    yield ctx.verdict(
        "CMD-007", bool(sys_b & (1 << 2)),
        ok_detail="flaga CAN_OK ustawiona",
        fail_detail="wezel odpowiedzial przez CAN, a zglasza CAN_OK = 0 — "
                    "flaga nie jest podtrzymywana",
        expected="bit 2 pola SYS ustawiony", observed=f"SYS=0x{sys_b:02X}",
        evidence=ctx.ev(ex))


def _status_ext(ctx: Context):
    std, dev = ctx.std, ctx.device
    if ctx.probe("GET_STATUS_EXT") != "present":
        yield ctx.skip("CMD-010", "komenda GET_STATUS_EXT nieobslugiwana "
                                  "przez wezel")
        yield ctx.skip("CMD-016", "komenda GET_STATUS_EXT nieobslugiwana "
                                  "przez wezel")
        return
    ex = ctx.req("GET_STATUS_EXT", note="GET_STATUS_EXT")
    payload = ex.payload if ex.payload is not None else ex.data
    full = std.status_ext_len
    base = std.status_ext_len_base or full
    n = len(payload)
    decoded = ctx.s.codec.decode_status_ext(payload) if ex.answered else {}
    if decoded:
        dev.status_ext = dict(decoded)
    detail = (f"uptime {decoded['uptime_s']} s, bootow {decoded['boot_count']}, "
              f"ERR2=0x{decoded['err2']:02X}" if decoded else "")

    # Uklad rosnie przez dopisywanie pol na koncu (pola 'since' w YAML-u).
    # Wezel starszej rewizji zwraca dokladnie dlugosc bazowa — to nie jest
    # uszkodzenie, tylko wczesniejsza rewizja, wiec ostrzezenie, nie FAIL.
    if ex.answered and n == full:
        yield ctx.ok("CMD-010", detail + f" — uklad rewizji {std.revision} ({full} B)",
                     expected=f"{full} bajtow", observed=f"{n} B",
                     evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms or ex.latency_ms)
    elif ex.answered and n == base and base != full:
        yield ctx.warn("CMD-010",
                       detail + f" — {n} B to uklad sprzed rewizji {std.revision}: "
                       f"brak pol TIME_SOURCE i TIME_AGE_S. Host odczyta status, "
                       f"lecz nie stan synchronizacji czasu",
                       expected=f"{full} bajtow", observed=f"{n} B",
                       evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms or ex.latency_ms)
    else:
        yield ctx.fail("CMD-010",
                       f"oczekiwano {full} B (albo {base} B wczesniejszej rewizji), "
                       f"odebrano {n} B ({ex.describe()})",
                       expected=f"{full} bajtow", observed=f"{n} B",
                       evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms or ex.latency_ms)

    # --- CMD-016: stan synchronizacji spojny z ERR2.TIME_UNSYNCED ------------
    if "time_source" not in decoded:
        yield ctx.skip("CMD-016", "uklad statusu rozszerzonego bez pol czasu "
                                  "(rewizja wczesniejsza niz 2.1)")
        return
    none = std.time_source_arg("NONE")
    unsynced_bit = int(getattr(std.proto.StatusErr2, "TIME_UNSYNCED", 0))
    unsynced = bool(decoded["err2"] & unsynced_bit)
    src, age = decoded["time_source"], decoded["time_age_s"]
    problems = []
    if unsynced and src != none:
        problems.append(f"ERR2.TIME_UNSYNCED ustawione, a TIME_SOURCE = 0x{src:02X}")
    if not unsynced and src == none:
        problems.append("TIME_SOURCE = 0xFF (brak synchronizacji), a "
                        "ERR2.TIME_UNSYNCED wyzerowane")
    if src == none and age != 0xFFFF:
        problems.append(f"brak synchronizacji, a TIME_AGE_S = {age}")
    yield ctx.verdict(
        "CMD-016", not problems,
        ok_detail=("bez synchronizacji od startu (TIME_SOURCE 0xFF, "
                   "TIME_UNSYNCED)" if src == none else
                   f"zrodlo 0x{src:02X}, wiek {age} s"),
        fail_detail="; ".join(problems)
                    + ". Wezel po samej regeneracji protocol_gen, bez "
                      "wypelnienia nowych pol, nadaje tu zera — czyli "
                      "\"zsynchronizowany przed chwila\"",
        expected="TIME_SOURCE = 0xFF i TIME_AGE_S = 0xFFFF dokladnie wtedy, "
                 "gdy ERR2.TIME_UNSYNCED",
        observed=f"ERR2.TIME_UNSYNCED={int(unsynced)}, TIME_SOURCE=0x{src:02X}, "
                 f"TIME_AGE_S={age}",
        evidence=ctx.ev(ex))


def _counters(ctx: Context):
    std, dev = ctx.std, ctx.device
    if ctx.probe("GET_COUNTERS") != "present":
        for cid in ("CMD-011", "CMD-012", "CMD-013"):
            yield ctx.skip(cid, "komenda GET_COUNTERS nieobslugiwana przez wezel")
        return

    ex = ctx.req("GET_COUNTERS", note="GET_COUNTERS (odczyt pierwszy)")
    payload = ex.payload if ex.payload is not None else ex.data
    expected_len = std.proto.COUNTERS_LEN
    ok = ex.answered and len(payload) == expected_len
    yield ctx.verdict(
        "CMD-011", ok,
        ok_detail=f"{len(payload)} B zgodnie z counters_layout",
        fail_detail=f"oczekiwano {expected_len} B, odebrano {len(payload)} B "
                    f"({ex.describe()})",
        expected=f"{expected_len} bajtow", observed=f"{len(payload)} B",
        evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms or ex.latency_ms)

    if not ok:
        for cid in ("CMD-012", "CMD-013"):
            yield ctx.skip(cid, "uklad licznikow nie zostal odczytany")
        return

    rx1, tx1, txd, rxd, busoff, i2c = struct.unpack("<IIHHHH", payload[:16])
    dev.counters = {"rx_frames": rx1, "tx_frames": tx1, "tx_dropped": txd,
                    "rx_dropped": rxd, "busoff": busoff, "i2c_err": i2c}

    # Kilka zadan, zeby licznik odbioru mial co liczyc.
    for _ in range(3):
        ctx.req("PING", note="PING (obciazenie licznika odbioru)")
    ex2 = ctx.req("GET_COUNTERS", note="GET_COUNTERS (odczyt drugi)")
    payload2 = ex2.payload if ex2.payload is not None else ex2.data
    if len(payload2) < 16:
        yield ctx.skip("CMD-012", "drugi odczyt licznikow nie doszedl do skutku")
    else:
        rx2 = struct.unpack_from("<I", payload2, 0)[0]
        yield ctx.verdict(
            "CMD-012", rx2 > rx1,
            ok_detail=f"RX_FRAMES {rx1} -> {rx2}",
            fail_detail=f"RX_FRAMES nie drgnal ({rx1} -> {rx2}) mimo kilku "
                        f"zadan wyslanych w miedzyczasie — licznik nie jest "
                        f"prowadzony, wiec zero w nim nic nie znaczy",
            expected="wartosc rosnaca", observed=f"{rx1} -> {rx2}",
            evidence=ctx.ev(ex2))

    yield ctx.verdict(
        "CMD-013", txd == 0,
        ok_detail="TX_DROPPED = 0",
        fail_detail=f"TX_DROPPED = {txd} — wezel porzuca ramki przy pelnej "
                    f"kolejce nadawczej zamiast czekac na miejsce. To wlasnie "
                    f"ta usterka powoduje gubienie segmentow transferow",
        expected="0", observed=str(txd), evidence=ctx.ev(ex))

    if rxd:
        yield ctx.info("CMD-011", f"RX_DROPPED = {rxd} — wezel nie nadaza "
                                  f"z obsluga ruchu; licznik nie jest "
                                  f"kryterium zgodnosci, ale wskazuje na "
                                  f"przeciazenie")


def _cal_lock(ctx: Context):
    dev = ctx.device
    if dev.status_ext is None:
        yield ctx.skip("CMD-015", "brak statusu rozszerzonego (capability "
                                  "STATUS_EXT niezgloszone albo komenda "
                                  "nieobslugiwana)")
        return
    ex = ctx.req("READ_PARAM", arg=0x09, note="READ_PARAM CAL_LOCK")
    if ex.status != 0x00 or not ex.data:
        yield ctx.skip("CMD-015", "parametr CAL_LOCK nie zostal odczytany "
                                  f"({ctx.status_text(ex)})")
        return
    cal_lock = ex.data[0]
    flag = bool(dev.status_ext["err2"] & (1 << 1))
    yield ctx.verdict(
        "CMD-015", flag == bool(cal_lock),
        ok_detail=f"CAL_LOCK = {cal_lock}, flaga CAL_LOCKED = {int(flag)}",
        fail_detail=f"parametr CAL_LOCK = {cal_lock}, a flaga CAL_LOCKED "
                    f"w ERR2 = {int(flag)} — operator moze byc przekonany "
                    f"o blokadzie, ktorej nie ma",
        expected="flaga zgodna z parametrem",
        observed=f"parametr {cal_lock}, flaga {int(flag)}", evidence=ctx.ev(ex))
