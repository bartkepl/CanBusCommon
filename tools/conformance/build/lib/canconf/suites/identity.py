"""
ID — ramka identyfikacyjna, profil i zgodnosc z rejestrami.

Pierwsza suita przebiegu: buduje obraz wezla, na ktorym opieraja sie wszystkie
nastepne. Wezel, ktory tu milczy, sprawia, ze reszta testu nie ma podstaw —
runner przerywa przebieg i oznacza go jako nierozstrzygniety.
"""
from __future__ import annotations

import struct

from ..context import Context
from ..verdict import Level

TITLE = "Ramka identyfikacyjna i profil"

PROFILE_LENGTHS = {4: 0, 21: 1, 28: 2}


def _decode_info(buf: bytes) -> dict:
    """Rozbior ramki identyfikacyjnej, tolerancyjny na krotsze profile."""
    out: dict = {"len": len(buf)}

    def u8(off):
        return buf[off] if len(buf) > off else None

    def u16(off):
        return struct.unpack_from("<H", buf, off)[0] if len(buf) >= off + 2 else None

    def u32(off):
        return struct.unpack_from("<I", buf, off)[0] if len(buf) >= off + 4 else None

    out["proto_version"] = u8(0)
    out["fw"] = (u8(1), u8(2))
    out["node"] = u8(3)
    out["hw"] = (u8(4), u8(5))
    out["build_revision"] = u16(6)
    out["build_flags"] = u8(8)
    out["uid"] = bytes(buf[9:21]) if len(buf) >= 21 else b""
    out["device_type"] = u16(21)
    out["profile_version"] = u8(23)
    out["capabilities"] = u32(24)
    return out


def run(ctx: Context):
    std, dev = ctx.std, ctx.device

    gate = ctx.gate("ID-001", Level.READONLY)
    if gate:
        for cid in ("ID-001", "ID-002", "ID-003", "ID-004", "ID-005", "ID-006",
                    "ID-007", "ID-008", "ID-009", "ID-010", "ID-011", "ID-012",
                    "ID-013", "ADR-003"):
            yield ctx.skip(cid, gate.detail)
        return

    ex = ctx.req("GET_INFO", note="GET_INFO — ramka identyfikacyjna")
    dev.responded = ex.answered

    if ex.payload is None:
        detail = ("wezel nie odpowiedzial na GET_INFO" if not ex.segments else
                  f"transfer niekompletny: odebrano segmenty "
                  f"{[s.index for s in ex.segments]}, brakuje {ex.missing}")
        yield ctx.fail("ID-001", detail, expected="kompletny transfer STREAM",
                       observed=ex.describe(), evidence=ctx.ev(ex))
        for cid in ("ID-002", "ID-003", "ID-004", "ID-005", "ID-006", "ID-007",
                    "ID-008", "ID-009", "ID-010", "ID-011", "ID-012", "ID-013",
                    "ADR-003"):
            yield ctx.skip(cid, "brak ramki identyfikacyjnej")
        return

    buf = ex.payload
    info = _decode_info(buf)
    dev.info_raw = buf
    dev.fw, dev.hw = info["fw"], info["hw"]
    dev.build_revision, dev.build_flags = info["build_revision"], info["build_flags"]
    dev.uid = info["uid"]

    yield ctx.ok("ID-001", f"transfer zlozony z {len(ex.segments)} segmentow",
                 observed=ex.describe(), evidence=ctx.ev(ex),
                 elapsed_ms=ex.complete_ms)

    # --- ID-002: dlugosc a profil -------------------------------------------
    by_len = PROFILE_LENGTHS.get(len(buf))
    yield ctx.verdict(
        "ID-002", by_len is not None,
        ok_detail=f"{len(buf)} B — profil {by_len}",
        fail_detail=f"dlugosc {len(buf)} B nie odpowiada zadnemu profilowi; "
                    f"host nie ma jak wybrac tablicy znaczen",
        expected="4, 21 albo 28 B", observed=f"{len(buf)} B",
        evidence=ctx.ev(ex))

    declared = info["profile_version"]
    profile = declared if (declared is not None and declared >= 2) else (by_len or 0)
    dev.profile = profile

    # --- ID-003: profil 2 ma 28 B -------------------------------------------
    #  Wezel, ktory zwraca 21 B, jest z ramki identyfikacyjnej NIEODROZNIALNY od
    #  poprawnego wezla profilu 1 — i to jest wlasnie grozna wlasnosc tej
    #  usterki. Rozstrzygac mozna jednak inaczej: komendy uniwersalne o numerach
    #  powyzej wycofanych pochodza dopiero ze wspolnej bazy, wiec ich obecnosc
    #  dowodzi profilu 2 niezaleznie od dlugosci ramki. Wtedy krotka ramka jest
    #  bledem, a nie starszym profilem.
    expect = ctx.opt.expect_profile
    evidence_ops = [n for n in std.profile2_only_opcodes() if ctx.is_present(n)]
    if len(buf) == 28 or (declared is not None and declared >= 2):
        yield ctx.verdict(
            "ID-003", len(buf) == 28,
            ok_detail="28 B zgodnie z profilem 2",
            fail_detail=f"wezel zglasza PROFILE_VERSION = {declared}, a ramka "
                        f"ma {len(buf)} B zamiast 28 B",
            expected="28 B", observed=f"{len(buf)} B", evidence=ctx.ev(ex))
    elif expect is not None and expect >= 2:
        yield ctx.fail(
            "ID-003",
            f"operator zadeklarowal profil {expect}, a ramka identyfikacyjna ma "
            f"{len(buf)} B. Transfer 28-bajtowy, ktoremu zabraklo jednego "
            f"segmentu, daje dokladnie 21 B — wartosc nieodrozninalna od "
            f"poprawnej odpowiedzi profilu 1",
            expected="28 B", observed=f"{len(buf)} B", evidence=ctx.ev(ex))
    elif evidence_ops:
        yield ctx.fail(
            "ID-003",
            f"ramka ma {len(buf)} B, co wskazywaloby na profil {by_len}, ale "
            f"wezel obsluguje komendy wprowadzone dopiero we wspolnej bazie "
            f"({', '.join(evidence_ops)}) — w profilu {by_len} tych numerow nie "
            f"bylo. Wezel jest wiec profilu 2 z ramka identyfikacyjna krotsza "
            f"niz wymagana, albo transfer zgubil segment",
            expected="28 B", observed=f"{len(buf)} B",
            evidence=ctx.ev(ex))
    else:
        yield ctx.skip("ID-003", f"wezel zglasza profil {by_len} (sprzed "
                                 f"ujednolicenia) i nie obsluguje zadnej "
                                 f"komendy wprowadzonej we wspolnej bazie — "
                                 f"wymaganie dotyczy profilu 2. Jesli wezel "
                                 f"MIAL byc profilu 2, powtorz przebieg "
                                 f"z opcja --expect-profile 2")

    # --- ID-004: PROTO_VERSION ----------------------------------------------
    yield ctx.verdict(
        "ID-004", info["proto_version"] == std.proto_version,
        ok_detail=f"wersja ukladu ID = {info['proto_version']}",
        fail_detail="rozna wersja ukladu identyfikatora oznacza, ze pola "
                    "FUNC/NODE/OBJ/ARG moga znaczyc co innego",
        expected=std.proto_version, observed=info["proto_version"],
        evidence=ctx.ev(ex))

    # --- ID-005: PROFILE_VERSION a dlugosc ----------------------------------
    if declared is None:
        yield ctx.skip("ID-005", "wezel nie podaje pola PROFILE_VERSION "
                                 "(profil sprzed ujednolicenia)")
    else:
        coherent = (declared >= 2) == (len(buf) == 28)
        yield ctx.verdict(
            "ID-005", coherent,
            ok_detail=f"PROFILE_VERSION = {declared} przy {len(buf)} B",
            fail_detail=f"PROFILE_VERSION = {declared} nie zgadza sie "
                        f"z dlugoscia {len(buf)} B",
            expected="PROFILE_VERSION 2 <=> 28 B",
            observed=f"PROFILE_VERSION {declared}, {len(buf)} B",
            evidence=ctx.ev(ex))

    # --- ID-006: NODE --------------------------------------------------------
    yield ctx.verdict(
        "ID-006", info["node"] == ctx.s.node,
        ok_detail=f"NODE = 0x{info['node']:02X}",
        fail_detail="wezel zglasza inny adres niz ten, pod ktorym odpowiada — "
                    "ewidencja egzemplarzy i detekcja konfliktu adresow "
                    "przestaja dzialac",
        expected=f"0x{ctx.s.node:02X}",
        observed=None if info["node"] is None else f"0x{info['node']:02X}",
        evidence=ctx.ev(ex))

    # --- ID-007: DEVICE_TYPE w rejestrze ------------------------------------
    dt = info["device_type"]
    dev.device_type = dt
    if dt is None:
        yield ctx.skip("ID-007", "profil sprzed ujednolicenia nie niesie pola "
                                 "DEVICE_TYPE")
        yield ctx.skip("ID-008", "brak DEVICE_TYPE — nie ma wzgledem czego "
                                 "sprawdzic zakresu adresow")
    else:
        entry = std.device_type(dt)
        dev.device_name = entry["name"] if entry else None
        known = entry is not None and dt not in (0x0000, 0xFFFF)
        yield ctx.verdict(
            "ID-007", known,
            ok_detail=f"0x{dt:04X} = {dev.device_name}",
            fail_detail=f"typ 0x{dt:04X} nie wystepuje w rejestrze — host nie "
                        f"ma jak wybrac tablic device-specific",
            expected="wpis w registry/device_types.yaml",
            observed=f"0x{dt:04X}", evidence=ctx.ev(ex))

        # --- ID-008: adres w zakresie typu ----------------------------------
        rng = std.node_range_for_type(dt) if known else None
        if rng is None:
            yield ctx.skip("ID-008", f"rejestr nie przydziela zakresu adresow "
                                     f"typowi 0x{dt:04X}")
        else:
            lo, hi = rng
            yield ctx.verdict(
                "ID-008", lo <= ctx.s.node <= hi,
                ok_detail=f"0x{ctx.s.node:02X} w zakresie "
                          f"0x{lo:02X}-0x{hi:02X} ({dev.device_name})",
                fail_detail=f"adres 0x{ctx.s.node:02X} lezy poza zakresem "
                            f"0x{lo:02X}-0x{hi:02X} przydzielonym typowi "
                            f"{dev.device_name}",
                expected=f"0x{lo:02X}-0x{hi:02X}",
                observed=f"0x{ctx.s.node:02X}")

    # --- ID-009: UID ---------------------------------------------------------
    uid = info["uid"]
    if len(uid) < 12:
        yield ctx.skip("ID-009", "profil sprzed ujednolicenia nie niesie "
                                 "pelnego pola UID")
    else:
        bad = all(b == 0 for b in uid) or all(b == 0xFF for b in uid)
        yield ctx.verdict(
            "ID-009", not bad,
            ok_detail=f"UID {uid.hex().upper()}",
            fail_detail="UID wypelniony jedna wartoscia — pole nie zostalo "
                        "wypelnione, a jest jedynym pewnym sposobem "
                        "rozpoznania fizycznego egzemplarza",
            expected="12 B niezerowego identyfikatora",
            observed=uid.hex().upper(), evidence=ctx.ev(ex))

    # --- ID-010 / ADR-003: powtarzalnosc ------------------------------------
    ex2 = ctx.req("GET_INFO", note="GET_INFO — odczyt powtorzony")
    if ex2.payload is None:
        yield ctx.fail("ID-010", "drugi odczyt GET_INFO nie doszedl do skutku: "
                                 + ex2.describe(), evidence=ctx.ev(ex2))
        yield ctx.skip("ADR-003", "brak drugiego odczytu ramki identyfikacyjnej")
    else:
        same = ex2.payload == buf
        diff = [i for i, (a, b) in enumerate(zip(buf, ex2.payload)) if a != b]
        yield ctx.verdict(
            "ID-010", same,
            ok_detail="oba odczyty identyczne",
            fail_detail=f"odczyty roznia sie na offsetach {diff} — bufor nie "
                        f"jest jawnie zerowany przed wypelnieniem, wiec na "
                        f"magistrale trafia zawartosc przypadkowa",
            expected="bufor identyczny", observed=f"roznice na offsetach {diff}",
            evidence=ctx.ev(ex, ex2))
        uid2 = _decode_info(ex2.payload)["uid"]
        if len(uid) < 12 or len(uid2) < 12:
            yield ctx.skip("ADR-003", "profil sprzed ujednolicenia nie niesie "
                                      "pelnego pola UID")
        else:
            yield ctx.verdict(
                "ADR-003", uid == uid2,
                ok_detail="ten sam UID w obu odczytach",
                fail_detail=f"dwa rozne UID spod jednego adresu "
                            f"({uid.hex().upper()} i {uid2.hex().upper()}) — "
                            f"pod adresem 0x{ctx.s.node:02X} odpowiadaja dwa "
                            f"fizyczne egzemplarze",
                expected="jeden UID", observed=f"{uid.hex().upper()} / "
                                              f"{uid2.hex().upper()}",
                evidence=ctx.ev(ex, ex2))

    # --- ID-011: segmentacja -------------------------------------------------
    idx = [s.index for s in ex.segments]
    lasts = [s.index for s in ex.segments if s.last]
    ok_seg = (sorted(idx) == list(range(len(idx))) and len(lasts) == 1
              and lasts[0] == len(idx) - 1)
    yield ctx.verdict(
        "ID-011", ok_seg,
        ok_detail=f"segmenty {idx}, znacznik konca na {lasts[0] if lasts else '-'}",
        fail_detail=f"segmenty odebrane jako {idx}, znaczniki konca na {lasts}",
        expected=f"indeksy 0..{len(idx) - 1}, jeden znacznik konca na ostatnim",
        observed=f"{idx}, konce: {lasts}", evidence=ctx.ev(ex))

    # --- ID-012: build Debug -------------------------------------------------
    bf = info["build_flags"]
    if bf is None:
        yield ctx.skip("ID-012", "profil sprzed ujednolicenia nie niesie pola "
                                 "BUILD_FLAGS")
    else:
        yield ctx.verdict(
            "ID-012", not (bf & 0x01), soft=True,
            ok_detail="konfiguracja Release",
            fail_detail="obraz zbudowany w konfiguracji Debug — nie jest "
                        "przeznaczony do zastosowan docelowych",
            expected="bit DEBUG wyzerowany", observed=f"BUILD_FLAGS 0x{bf:02X}")

    # --- ID-013: pula testowa ------------------------------------------------
    yield ctx.verdict(
        "ID-013", not std.is_test_pool(ctx.s.node), soft=True,
        ok_detail=f"adres 0x{ctx.s.node:02X} spoza puli testowej",
        fail_detail=f"adres 0x{ctx.s.node:02X} pochodzi z puli stanowiska "
                    f"testowego (0xC0-0xFD), ktora nie daje gwarancji "
                    f"unikalnosci — nie nalezy uzywac go w instalacji docelowej",
        expected="adres spoza 0xC0-0xFD", observed=f"0x{ctx.s.node:02X}")
