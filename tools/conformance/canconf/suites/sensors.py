"""
SEN — czujniki i odczyty czujnikow.

Kontrola krzyzowa trzech zrodel, z ktorych kazde mowi o tym samym:

    LIST_SENSORS   lista czujnikow i ich stanow
    GET_STATUS     bitmapy PRESENT i FAULT, indeksowane pozycja na tej liscie
    READ_SENSOR    wielkosci, ktore dany czujnik faktycznie zwraca

Zgodnosc miedzy nimi da sie sprawdzic nie wiedzac, co to za urzadzenie, bo
identyfikatory czujnikow i wielkosci pochodza z rejestrow globalnych. To ta
sama wlasnosc, dzieki ktorej generyczny rejestrator dekoduje magistrale bez
wkompilowanej wiedzy o typach wezlow.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level

TITLE = "Czujniki"

ALL = ("SEN-001", "SEN-002", "SEN-003", "SEN-004", "SEN-005", "SEN-006",
       "SEN-007", "SEN-008", "SEN-009", "SEN-010")

STATUS_PRESENT, STATUS_ABSENT, STATUS_FAULT, STATUS_DISABLED = 0, 1, 2, 3
STATUS_NAMES = {0: "PRESENT", 1: "ABSENT", 2: "FAULT", 3: "DISABLED"}


def run(ctx: Context):
    std, dev = ctx.std, ctx.device

    gate = ctx.gate("SEN-001", Level.READONLY)
    if gate:
        for cid in ALL:
            yield ctx.skip(cid, gate.detail)
        return

    if ctx.probe("LIST_SENSORS") != "present":
        reason = "komenda LIST_SENSORS nieobslugiwana przez wezel"
        for cid in ALL:
            yield ctx.skip(cid, reason)
        return

    ex = ctx.req("LIST_SENSORS", note="LIST_SENSORS")
    payload = ex.payload
    if payload is None:
        for cid in ALL:
            yield ctx.skip(cid, f"LIST_SENSORS: {ex.describe()}")
        return

    rec = std.record_for("LIST_SENSORS")
    size = rec["len"] if rec else 2
    ok_len = len(payload) % size == 0
    yield ctx.verdict(
        "SEN-001", ok_len,
        ok_detail=f"{len(payload) // size} czujnikow w {len(payload)} B "
                  f"(rekord {size} B)",
        fail_detail=f"{len(payload)} B nie dzieli sie przez {size} — rozbior "
                    f"calej listy jest przesuniety",
        expected=f"wielokrotnosc {size}", observed=f"{len(payload)} B",
        evidence=ctx.ev(ex), elapsed_ms=ex.complete_ms)
    if not ok_len:
        for cid in ALL[1:]:
            yield ctx.skip(cid, "lista czujnikow nie nadaje sie do rozbioru")
        return

    off = rec["offsets"] if rec else {"SENSOR": 0, "STATUS": 1}
    sensors = [{"id": payload[i + off["SENSOR"]],
                "status": payload[i + off["STATUS"]], "pos": i // size}
               for i in range(0, len(payload), size)]
    for s in sensors:
        entry = std.sensor(s["id"])
        s["name"] = entry["name"] if entry else None
        s["registered"] = entry is not None
    dev.sensors = sensors

    # --- SEN-002: identyfikatory z rejestru ---------------------------------
    ids = [s["id"] for s in sensors]
    unknown = [f"0x{s['id']:02X}" for s in sensors if not s["registered"]]
    dups = sorted({i for i in ids if ids.count(i) > 1})
    zero = 0x00 in ids
    yield ctx.verdict(
        "SEN-002", not unknown and not dups and not zero,
        ok_detail="; ".join(f"0x{s['id']:02X} {s['name']} "
                            f"({STATUS_NAMES.get(s['status'], '?')})"
                            for s in sensors),
        fail_detail="; ".join(filter(None, [
            ("identyfikatory spoza rejestru: " + ", ".join(unknown)) if unknown else "",
            ("powtorzone: " + ", ".join(f"0x{d:02X}" for d in dups)) if dups else "",
            "identyfikator 0x00 jest zarezerwowany dla zrodla SYSTEM" if zero else "",
        ])) + ". Numer czujnika jedzie w polu OBJ zdarzen, wiec musi znaczyc "
              "to samo u kazdego nadawcy",
        expected="wpisy w registry/sensor_types.yaml, unikalne, rozne od 0x00",
        observed=", ".join(f"0x{i:02X}" for i in ids), evidence=ctx.ev(ex))

    # --- SEN-003: kody statusu ----------------------------------------------
    bad_status = [f"0x{s['id']:02X}: status {s['status']}" for s in sensors
                  if s["status"] > STATUS_DISABLED]
    yield ctx.verdict(
        "SEN-003", not bad_status,
        ok_detail="statusy w zakresie PRESENT/ABSENT/FAULT/DISABLED",
        fail_detail="; ".join(bad_status),
        expected="0x00-0x03", observed="; ".join(bad_status) or "w zakresie")

    # --- SEN-004: bitmapy statusu a lista -----------------------------------
    if dev.status is None:
        yield ctx.skip("SEN-004", "brak odpowiedzi GET_STATUS do zestawienia")
    else:
        present, fault = dev.status["present"], dev.status["fault"]
        mism = []
        for s in sensors:
            bit = 1 << s["pos"]
            want_present = s["status"] == STATUS_PRESENT
            want_fault = s["status"] == STATUS_FAULT
            if bool(present & bit) != want_present:
                mism.append(f"0x{s['id']:02X} (poz. {s['pos']}): lista mowi "
                            f"{STATUS_NAMES.get(s['status'])}, bit PRESENT = "
                            f"{int(bool(present & bit))}")
            if bool(fault & bit) != want_fault:
                mism.append(f"0x{s['id']:02X} (poz. {s['pos']}): lista mowi "
                            f"{STATUS_NAMES.get(s['status'])}, bit FAULT = "
                            f"{int(bool(fault & bit))}")
        yield ctx.verdict(
            "SEN-004", not mism,
            ok_detail=f"PRESENT=0x{present:04X} i FAULT=0x{fault:04X} zgodne "
                      f"z lista {len(sensors)} czujnikow",
            fail_detail="; ".join(mism) + ". Rozjazd sprawia, ze host pokazuje "
                        "awarie niewlasciwego czujnika",
            expected="bit na pozycji i odpowiada statusowi i-tego czujnika",
            observed="; ".join(mism) or "zgodne")

    # --- SEN-005..007: READ_SENSOR dla czujnikow obecnych -------------------
    yield from _read_sensors(ctx, sensors)

    # --- SEN-008: czujnik nieobecny -----------------------------------------
    absent = [s for s in sensors if s["status"] == STATUS_ABSENT]
    if not absent:
        yield ctx.skip("SEN-008", "wezel nie zglasza zadnego czujnika "
                                  "o statusie ABSENT")
    else:
        bad = []
        for s in absent:
            exr = ctx.req("READ_SENSOR", arg=s["id"],
                          note=f"READ_SENSOR czujnika nieobecnego 0x{s['id']:02X}")
            if exr.status != 0x04:
                bad.append(f"0x{s['id']:02X}: "
                           + (ctx.status_text(exr) if exr.answered
                              else exr.describe()))
        absent_list = ", ".join("0x%02X" % s["id"] for s in absent)
        yield ctx.verdict(
            "SEN-008", not bad,
            ok_detail=f"odrzucone kodem ERR_SENSOR_ABSENT: {absent_list}",
            fail_detail="; ".join(bad) + ". Czujnik zgloszony jako nieobecny "
                        "nie moze jednoczesnie zwracac odczytow",
            expected="ERR_SENSOR_ABSENT (0x04)",
            observed="; ".join(bad) or "ERR_SENSOR_ABSENT")

    # --- SEN-009: czujnik nieznany ------------------------------------------
    used = set(ids)
    probe_id = next((v for v in range(0xF0, 0xFF) if v not in used), 0xFE)
    exr = ctx.req("READ_SENSOR", arg=probe_id,
                  note=f"READ_SENSOR nieznanego czujnika 0x{probe_id:02X}")
    yield ctx.verdict(
        "SEN-009", exr.status in (0x04, 0x02),
        ok_detail=f"0x{probe_id:02X} odrzucony kodem {ctx.status_text(exr)}",
        fail_detail=f"0x{probe_id:02X}: "
                    + (ctx.status_text(exr) if exr.answered else exr.describe()),
        expected="ERR_SENSOR_ABSENT (0x04) albo ERR_BAD_PARAM (0x02)",
        observed=ctx.status_text(exr) if exr.answered else exr.describe(),
        evidence=ctx.ev(exr))


def _read_sensors(ctx: Context, sensors: list):
    std = ctx.std
    present = [s for s in sensors if s["status"] == 0]
    if not present:
        for cid in ("SEN-005", "SEN-006", "SEN-007", "SEN-010"):
            yield ctx.skip(cid, "wezel nie zglasza zadnego czujnika obecnego")
        return
    if ctx.probe("READ_SENSOR") != "present":
        for cid in ("SEN-005", "SEN-006", "SEN-007", "SEN-010"):
            yield ctx.skip(cid, "komenda READ_SENSOR nieobslugiwana przez wezel")
        return

    rec = std.record_for("READ_SENSOR")
    size = rec["len"] if rec else 6
    off = rec["offsets"] if rec else {"QTY": 0, "VALUE": 1, "READING_STATUS": 5}

    bad_len, bad_qty, bad_status, non_ok, not_ready = [], [], [], [], []
    seen = 0
    for s in present:
        ex = ctx.req("READ_SENSOR", arg=s["id"],
                     note=f"READ_SENSOR 0x{s['id']:02X} {s['name'] or ''}")
        payload = ex.payload

        # Czujnik obecny, ktory nie ma w tej chwili odczytu, odpowiada
        # ERR_NOT_READY zamiast strumienia — droga dopisana do standardu po
        # zgloszeniu Z3. Dotyczy detektora czekajacego na zdarzenie (AS3935)
        # oraz czujnika, ktory z zalozenia nie raportuje wielkosci: pusta lista
        # 'provides' w rejestrze (PCF8574 — ekspander wejsc, zrodlo przerwan).
        if payload is None and ex.status == 0x08:
            declared_q = std.sensor_provides(s["id"])
            why = ("czujnik nie raportuje zadnych wielkosci wedlug rejestru"
                   if not declared_q else "brak odczytu w tej chwili")
            not_ready.append(f"0x{s['id']:02X} {s['name'] or ''}: {why}")
            continue

        if payload is None:
            bad_len.append(f"0x{s['id']:02X}: {ex.describe()}")
            continue
        if len(payload) % size != 0 or not payload:
            bad_len.append(f"0x{s['id']:02X}: {len(payload)} B nie dzieli sie "
                           f"przez {size}")
            continue
        seen += 1
        declared = set(std.sensor_provides(s["id"]))
        for i in range(0, len(payload), size):
            qty = payload[i + off["QTY"]]
            value = struct.unpack_from("<i", payload, i + off["VALUE"])[0]
            rst = payload[i + off["READING_STATUS"]]
            q = std.quantity(qty)
            if q is None:
                bad_qty.append(f"0x{s['id']:02X}: wielkosc 0x{qty:02X} spoza "
                               f"rejestru")
            elif declared and qty not in declared:
                names = ", ".join(std.common.quantities_by_id[d]["name"]
                                  for d in sorted(declared))
                bad_qty.append(f"0x{s['id']:02X} {s['name']}: zwraca "
                               f"{q['name']} (0x{qty:02X}), a rejestr podaje "
                               f"dla tego czujnika {names}")
            if rst > 0x04:
                bad_status.append(f"0x{s['id']:02X}/0x{qty:02X}: status "
                                  f"odczytu {rst}")
            elif rst != 0x00:
                non_ok.append(f"0x{s['id']:02X}/0x{qty:02X}: status {rst}, "
                              f"wartosc {value}")

    yield ctx.verdict(
        "SEN-005", not bad_len,
        ok_detail=f"odczytano {seen} czujnikow w rekordach po {size} B"
                  + (f"; ERR_NOT_READY (dopuszczalne): {'; '.join(not_ready)}"
                     if not_ready else ""),
        fail_detail="; ".join(bad_len),
        expected=f"strumien rekordow po {size} B albo ERR_NOT_READY, gdy "
                 f"czujnik obecny nie ma odczytu",
        observed="; ".join(bad_len) or "zgodne")

    yield ctx.verdict(
        "SEN-006", not bad_qty,
        ok_detail="wielkosci zwracane przez czujniki zgodne z rejestrem",
        fail_detail="; ".join(bad_qty),
        expected="wielkosci z pola 'provides' danego czujnika",
        observed="; ".join(bad_qty) or "zgodne")

    yield ctx.verdict(
        "SEN-007", not bad_status,
        ok_detail="statusy odczytu w zakresie OK/WARN/ERR",
        fail_detail="; ".join(bad_status),
        expected="0x00-0x04", observed="; ".join(bad_status) or "w zakresie")

    # --- SEN-010: statusy zakresu bez capability ----------------------------
    if not non_ok:
        yield ctx.skip("SEN-010", "wszystkie odczyty maja status OK — brak "
                                  "objawu do zestawienia z capability")
    elif not ctx.cap_known():
        yield ctx.skip("SEN-010", "bitmapa CAPABILITIES nie zostala odczytana — "
                                  "nie ma czego zestawic z obserwacja")
    else:
        has = ctx.has_cap("RANGE_LIMITS")
        yield ctx.verdict(
            "SEN-010", has, soft=True,
            ok_detail=f"capability RANGE_LIMITS zgloszone; odczyty poza "
                      f"zakresem: {'; '.join(non_ok[:6])}",
            fail_detail="wezel rozroznia stany zakresu odczytu, a nie zglasza "
                        "capability RANGE_LIMITS: " + "; ".join(non_ok[:6]),
            expected="RANGE_LIMITS zgloszone w CAPABILITIES",
            observed="; ".join(non_ok[:6]))
