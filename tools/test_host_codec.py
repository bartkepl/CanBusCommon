#!/usr/bin/env python3
"""
Test wspolnej biblioteki hosta (mpcan) na rzeczywistym wygenerowanym protokole.

Generuje protocol_gen ze specyfikacji urzadzenia do katalogu tymczasowego,
wiaze z nim Codec i sprawdza round-tripy: zbuduj ramke -> zdekoduj -> porownaj.

To jest test KONTRAKTU miedzy generatorem a kodekiem. Obie strony zmieniaja sie
niezaleznie i bez niego rozjazd wyszedlby dopiero na magistrali.

Uzycie:
    python tools/test_host_codec.py [sciezka/do/device.yaml]
"""
from __future__ import annotations

import importlib.util
import math
import pathlib
import shutil
import subprocess
import sys
import tempfile

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "host" / "python"))

from mpcan import Codec, Frame, StreamAssembler, profile  # noqa: E402


class Check:
    def __init__(self):
        self.failed: list[str] = []
        self.count = 0

    def __call__(self, ok: bool, label: str, detail: str = "") -> bool:
        self.count += 1
        print(f"  [{' OK ' if ok else 'FAIL'}] {label}")
        if not ok:
            if detail:
                print(f"         {detail}")
            self.failed.append(label)
        return ok


def _common_revision() -> str:
    sys.path.insert(0, str(ROOT / "protocol"))
    import spec  # noqa: E402
    return spec.load_common().revision


def check_cal_point(chk) -> None:
    """CAL_POINT (rewizja 2.2) na warstwie niezaleznej od urzadzenia."""
    from mpcan.universal import protocol as u
    print("\nKalibracja torow CAL_POINT (rewizja 2.2)")
    codec = Codec(u)
    fr = codec.decode(codec.cal_point(0x30, 0x12, 1, 24000))
    chk(int(fr.opcode) == 0x23 and fr.arg == 0x12 and fr.data == bytes([1])
        + (24000).to_bytes(4, "little", signed=True),
        "CAL_POINT: opcode 0x23, ARG = wielkosc, 5 B: POINT, REF i32",
        f"opcode 0x{int(fr.opcode):02X} arg 0x{fr.arg:02X} data {fr.data.hex()}")
    r4 = codec.decode_cal_point((-1234).to_bytes(4, "little", signed=True))
    r6 = codec.decode_cal_point((5000).to_bytes(4, "little", signed=True)
                                + (17).to_bytes(2, "little"))
    chk(r4 == {"x": -1234}, "odpowiedz 4 B: X bez SPREAD", f"{r4}")
    chk(r6 == {"x": 5000, "spread": 17}, "odpowiedz 6 B: X i SPREAD", f"{r6}")
    chk(codec.decode_cal_point(b"\x01\x02") == {},
        "odpowiedz krotsza niz 4 B odrzucona")
    chk(u.CAL_POINT_RESP_LEN == 6 and u.CAL_POINT_RESP_LEN_MIN == 4
        and u.CAL_POINT_REQ_LEN == 5, "dlugosci ukladow CAL_POINT: 5 / 4..6 B")


def load_proto(device_yaml: pathlib.Path, workdir: pathlib.Path):
    """Generuje protocol_gen do katalogu tymczasowego i importuje go."""
    proto_dir = workdir / "protocol"
    proto_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy(device_yaml, proto_dir / "device.yaml")

    res = subprocess.run(
        [sys.executable, str(ROOT / "protocol" / "generate.py"),
         str(proto_dir / "device.yaml")],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
    )
    if res.returncode != 0:
        raise SystemExit(f"Generator zwrocil blad:\n{res.stdout}\n{res.stderr}")

    gen = next(workdir.rglob("protocol_gen.py"), None)
    if gen is None:
        raise SystemExit("Generator nie wytworzyl protocol_gen.py")

    spec = importlib.util.spec_from_file_location("protocol_gen_under_test", gen)
    mod = importlib.util.module_from_spec(spec)
    sys.modules["protocol_gen_under_test"] = mod   # dataclasses tego wymagaja
    spec.loader.exec_module(mod)
    return mod


def main() -> int:
    device_yaml = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else \
        ROOT / "examples" / "CanGeigerProbe" / "protocol" / "device.yaml"
    if not device_yaml.is_file():
        print(f"Brak specyfikacji: {device_yaml}")
        return 1

    print("=" * 72)
    print(" Test kontraktu generator <-> wspolna biblioteka hosta (mpcan)")
    print("=" * 72)
    print(f"\nSpecyfikacja: {device_yaml}")

    chk = Check()
    with tempfile.TemporaryDirectory() as tmp:
        p = load_proto(device_yaml, pathlib.Path(tmp))
        codec = Codec(p)
        print(f"Urzadzenie:   {p.DEVICE_NAME} (0x{p.DEVICE_TYPE:04X}), "
              f"profil {p.PROFILE_VERSION}, baza {p.COMMON_BASE_HASH}\n")

        node = p.NODE_DEFAULT

        # --- telemetria -----------------------------------------------------
        print("Telemetria")
        ch = p.CHANNEL_IDS[0]
        fr = codec.build_telemetry(node, ch, 2345, seq=7, n_sensors=3,
                                   valid=True, range_warn=True)
        t = codec.decode(fr)
        chk(t.node == node and int(t.channel) == ch, "kanal i wezel przetrwaly round-trip")
        chk(t.seq == 7 and t.raw == 2345, "seq i wartosc surowa zgodne")
        chk(t.n_sensors == 3, "liczba zrodel w usrednieniu zgodna")
        chk(t.range_warn and not t.range_err_dropped, "flagi zakresu zgodne")
        chk(abs(t.value - 2345 * p.scale_of(ch)) < 1e-9,
            f"wartosc fizyczna przeskalowana ({t.value} {t.unit})")

        # VALID=0 musi dac NaN, nie zero - zero jest poprawnym pomiarem.
        t0 = codec.decode(codec.build_telemetry(node, ch, 0, valid=False))
        chk(math.isnan(t0.value), "VALID=0 daje NaN, nie zero",
            f"otrzymano {t0.value!r}")

        # --- zadania --------------------------------------------------------
        print("\nZadania i odpowiedzi")
        r = codec.decode(codec.ping(node))
        chk(int(r.opcode) == int(p.ReqOp.PING), "PING buduje sie i dekoduje")

        for name, build in (("RESET", codec.reset),
                            ("ENTER_BOOTLOADER", codec.enter_bootloader),
                            ("LOAD_DEFAULTS", codec.load_defaults)):
            fr = build(node)
            op = p.ReqOp[name]
            chk(fr.data[:1] == bytes([p.GUARD[op]]),
                f"{name} niesie bajt guard 0x{p.GUARD[op]:02X}",
                f"otrzymano {fr.data.hex()}")

        chk(int(p.ReqOp.ENTER_BOOTLOADER) == 0x0D,
            "ENTER_BOOTLOADER na zamrozonym 0x0D")

        sync = codec.decode(codec.set_time_sync(1700000000, 250))
        chk(sync.node == p.NODE_BROADCAST, "SET_TIME_SYNC idzie broadcastem")
        chk(int.from_bytes(sync.data[:4], "little") == 1700000000,
            "znacznik czasu w SET_TIME_SYNC zgodny")

        # --- wspolna os czasu (rewizja 2.1, ADR 0007) -----------------------
        print("\nWspolna os czasu (rewizja 2.1)")
        rev = _common_revision()
        chk(getattr(p, "STANDARD_REVISION", None) == rev,
            f"protocol_gen stempluje rewizje standardu z common.yaml ({rev})",
            f"STANDARD_REVISION = {getattr(p, 'STANDARD_REVISION', None)!r}")
        chk(sync.arg == p.TIME_SOURCE_HOST,
            "SET_TIME_SYNC od hosta niesie w ARG adres hosta (0xFE)",
            f"ARG = 0x{sync.arg:02X}")
        chk(len(sync.data) == p.TIME_SYNC_LEN == 7,
            "SET_TIME_SYNC ma 7 B: UNIX, MS, QUALITY",
            f"dlugosc {len(sync.data)}, TIME_SYNC_LEN {p.TIME_SYNC_LEN}")
        # Zamrozony prefiks: wezly sprzed 2.1 czytaja UNIX z offsetu 0.
        chk(p.TIME_SYNC_OFF_UNIX == 0 and p.TIME_SYNC_OFF_MS == 4
            and p.TIME_SYNC_LEN_BASE == 6,
            "prefiks SET_TIME_SYNC zgodny z wezlami sprzed 2.1 (UNIX @0, MS @4, 6 B)")
        src = codec.decode(codec.set_time_sync(1700000001, 0, source=0x20,
                                               quality=p.TIME_SYNC_QUALITY_FIX
                                               | p.TIME_SYNC_QUALITY_PPS))
        ts = codec.decode_time_sync(src.arg, src.data)
        chk(ts == {"source": 0x20, "unix": 1700000001, "ms": 0,
                   "quality": 0x03, "legacy": False},
            "ramka wzorca czasu: zrodlo, sekunda i jakosc przetrwaly round-trip",
            f"{ts}")
        old = codec.decode_time_sync(0x00, (1700000002).to_bytes(4, "little") + b"\x10\x00")
        chk(old.get("legacy") and old.get("quality") == 0 and old.get("ms") == 16,
            "ramka 6 B z ARG 0 (host sprzed 2.1) rozpoznana jako legacy, jakosc 0",
            f"{old}")

        ev_sync = codec.decode(codec.build_event(0x20, 0, p.EventCode.TIME_SYNC,
                                                 bytes([7, 0x03])))
        ev_fu = codec.decode(codec.build_event(
            0x20, 0, p.EventCode.TIME_FOLLOW_UP,
            bytes([7]) + (1700000003).to_bytes(4, "little")
            + (999999).to_bytes(3, "little")))
        chk(codec.is_time_sync_event(ev_sync) and codec.is_time_sync_event(ev_fu),
            "zdarzenia TIME_SYNC / TIME_FOLLOW_UP rozpoznane jako synchronizacja, nie alarm")
        hb = codec.decode(codec.build_event(node, 0, p.EventCode.HEARTBEAT, bytes(7)))
        chk(not codec.is_time_sync_event(hb), "HEARTBEAT nie jest brany za synchronizacje")
        fu = codec.decode_time_follow_up(ev_fu.data)
        chk(fu == {"seq": 7, "unix": 1700000003, "usec": 999999},
            "TIME_FOLLOW_UP: SEQ, UNIX i USEC (u24) przetrwaly round-trip", f"{fu}")
        chk(p.EVENT_PAYLOADS["TIME_FOLLOW_UP"]["len"] == 8
            and p.EVENT_PAYLOADS["TIME_SYNC"]["len"] == 2,
            "uklady zdarzen synchronizacji z generatora: 2 B i 8 B")

        st20 = codec.decode_status_ext(bytes(10))
        st21 = codec.decode_status_ext(bytes(10) + bytes([0xFE]) + (42).to_bytes(2, "little"))
        chk(st20.get("revision") == "2.0" and "time_source" not in st20,
            "GET_STATUS_EXT 10 B rozpoznany jako rewizja 2.0, bez pol czasu")
        chk(st21.get("revision") == "2.1" and st21.get("time_source") == 0xFE
            and st21.get("time_age_s") == 42,
            "GET_STATUS_EXT 13 B: zrodlo i wiek synchronizacji odczytane", f"{st21}")
        chk(p.STATUS_EXT_LEN == 13 and p.STATUS_EXT_LEN_BASE == 10,
            "STATUS_EXT_LEN 13 B, STATUS_EXT_LEN_BASE 10 B")
        chk(p.BOOTLOADER_OPCODES.get(0x78, (None, None))[1] == "retired",
            "opcode bootloadera 0x78 oznaczony jako wycofany")

        resp = codec.decode(codec.build_response(node, p.ReqOp.GET_STATUS, 0,
                                                 p.Status.OK, b"\x01\x02"))
        chk(resp.status == p.Status.OK and resp.data == b"\x01\x02",
            "RESPONSE: status i ladunek zgodne")

        # --- status ---------------------------------------------------------
        print("\nStatus podsystemow")
        sys_b = int(p.StatusSys.CAN_OK | p.StatusSys.I2C_OK)
        err_b = int(p.StatusErr.CRITICAL | p.StatusErr.VBAT_LOW)
        raw = bytes([sys_b, err_b]) + (1).to_bytes(2, "little") + \
              (0).to_bytes(2, "little") + bytes([1])
        st = codec.decode_status(raw)
        chk("CAN_OK" in st.sys_flags and "I2C_OK" in st.sys_flags,
            "flagi SYS zdekodowane", str(st.sys_flags))
        chk("CRITICAL" in st.err_flags and "VBAT_LOW" in st.err_flags,
            "flagi ERR zdekodowane", str(st.err_flags))
        chk(st.present == [p.SENSOR_IDS[0]], "bitmapa PRESENT mapuje na id czujnikow",
            str(st.present))

        ca = codec.decode_critical_alarm(bytes([sys_b, err_b]))
        chk("CRITICAL" in ca.err_flags, "CRITICAL_ALARM dekoduje sie tym samym torem")

        # --- GET_INFO i profile ---------------------------------------------
        print("\nRamka identyfikacyjna i profile")
        info_raw = bytearray(p.INFO_LEN)
        info_raw[p.INFO_OFF_PROTO_VERSION] = p.PROTO_VERSION
        info_raw[p.INFO_OFF_FW_MAJOR] = p.FW_VERSION_MAJOR
        info_raw[p.INFO_OFF_FW_MINOR] = p.FW_VERSION_MINOR
        info_raw[p.INFO_OFF_NODE] = node
        info_raw[p.INFO_OFF_HW_MAJOR] = p.HW_VERSION_MAJOR
        info_raw[p.INFO_OFF_HW_MINOR] = p.HW_VERSION_MINOR
        info_raw[p.INFO_OFF_BUILD_REVISION:p.INFO_OFF_BUILD_REVISION + 2] = \
            p.BUILD_REVISION.to_bytes(2, "little")
        info_raw[p.INFO_OFF_UID:p.INFO_OFF_UID + 12] = bytes(range(12))
        info_raw[p.INFO_OFF_DEVICE_TYPE:p.INFO_OFF_DEVICE_TYPE + 2] = \
            p.DEVICE_TYPE.to_bytes(2, "little")
        info_raw[p.INFO_OFF_PROFILE_VERSION] = p.PROFILE_VERSION
        info_raw[p.INFO_OFF_CAPABILITIES:p.INFO_OFF_CAPABILITIES + 4] = \
            p.CAPABILITIES.to_bytes(4, "little")

        info = codec.decode_info(bytes(info_raw))
        chk(info.node == node and info.fw == (p.FW_VERSION_MAJOR, p.FW_VERSION_MINOR),
            "GET_INFO: wezel i wersja firmware")
        chk(info.device_type == p.DEVICE_TYPE, "GET_INFO: DEVICE_TYPE")
        chk(info.capabilities == p.CAPABILITIES, "GET_INFO: bitmapa CAPABILITIES")
        chk(info.uid_hex == bytes(range(12)).hex().upper(), "GET_INFO: UID")

        chk(p.INFO_LEN == 28, f"dlugosc ramki identyfikacyjnej = 28 B (jest {p.INFO_LEN})")
        chk(profile.detect_profile(bytes(4)) == 0, "4 B -> profil 0")
        chk(profile.detect_profile(bytes(21)) == 1, "21 B -> profil 1")
        chk(profile.detect_profile(bytes(28)) == 2, "28 B -> profil 2")
        chk(profile.detect_profile(bytes(21), declared=2) == 2,
            "zadeklarowany profil ma pierwszenstwo przed dlugoscia")

        # Starsze wezly: host musi wiedziec, gdzie slucha ich bootloader.
        chk(profile.enter_bootloader_opcode(p, 0, "MPCC") == 0x11,
            "MPCC w profilu 0 slucha ENTER_BOOTLOADER na 0x11")
        chk(profile.enter_bootloader_opcode(p, 2, "MPCC") == 0x0D,
            "MPCC w profilu 2 slucha na uniwersalnym 0x0D")
        chk(profile.opcode_name(p, 1, "MPSWP", 0x0E) == "CALIB_ANTENNA",
            "0x0E w profilu 1 rozpoznane jako CALIB_ANTENNA")
        chk(profile.event_name(p, 0, "MPCC", 0x0A) == "BUTTON",
            "zdarzenie 0x0A w profilu 0 rozpoznane jako BUTTON")
        chk(profile.event_name(p, 1, "MPSWP", 0x0A) == "CALIB_DONE",
            "to samo 0x0A w profilu 1 to CALIB_DONE — stad wycofanie numeru")

        # --- STREAM ---------------------------------------------------------
        print("\nTransfery segmentowane")
        payload = bytes(range(28))
        segs = codec.stream_segments(node, p.ReqOp.GET_INFO, 0, payload)
        chk(len(segs) == 4, f"28 B dzieli sie na 4 segmenty po 7 B (jest {len(segs)})")
        asm = StreamAssembler()
        out = None
        for s in segs:
            out = asm.push(codec.decode(s))
        chk(out == payload, "segmenty skladaja sie z powrotem w oryginal")
        chk(not asm._buf, "asembler nie trzyma niedokonczonych transferow")

        # Segmenty moga dotrzec w innej kolejnosci niz nadane: kontroler CAN nadaje
        # z kilku skrzynek, a przy jednakowych identyfikatorach — takich jak w
        # jednym transferze — decyduje numer skrzynki, nie moment zgloszenia.
        # Segment koncowy potrafi wyprzedzic poprzedzajacy go segment.
        asm_ooo = StreamAssembler()
        out_ooo = None
        for i in (0, 1, 3, 2):
            out_ooo = asm_ooo.push(codec.decode(segs[i])) or out_ooo
        chk(out_ooo == payload,
            "segmenty odebrane w kolejnosci 0,1,3,2 skladaja sie poprawnie",
            f"otrzymano {len(out_ooo) if out_ooo else 0} B z {len(payload)} B")

        # Transfer, ktoremu segment naprawde zaginal, nie moze zostac sklejony.
        # Krotszy bufor bez sygnalu bledu jest grozniejszy niz brak danych — przy
        # ramce identyfikacyjnej bylby nieodrozninalny od starszego profilu.
        asm2 = StreamAssembler()
        dropped = None
        for i, s in enumerate(segs):
            if i == 2:
                continue                      # symulacja zgubionego segmentu
            dropped = asm2.push(codec.decode(s)) or dropped
        chk(dropped is None, "transfer z luka nie zwraca krotszego bufora",
            f"otrzymano {len(dropped) if dropped else 0} B")
        inc = asm2.expire(node, int(p.ReqOp.GET_INFO), 0)
        chk(inc is not None and inc.missing == [2],
            "po uplywie limitu asembler wskazuje brakujacy segment",
            f"expire() = {inc}")

        # --- parametry ------------------------------------------------------
        print("\nParametry")
        node_id_param = p.PARAM_BY_NAME["NODE_ID"]
        # Wartosc z zawezonego zakresu wezla (min + 1), a nie stala jednego
        # urzadzenia — test ma przechodzic na kazdej poprawnej specyfikacji.
        nid = int(node_id_param.min) + 1
        fr = codec.write_param(node, node_id_param.id, nid)
        req = codec.decode(fr)
        chk(codec.decode_param_value(node_id_param.id, req.data) == nid,
            "WRITE_PARAM: wartosc u8 przetrwala round-trip")

        f32 = next((x for x in p.PARAMS if x.type == "f32"), None)
        if f32:
            fr = codec.write_param(node, f32.id, 1.25)
            got = codec.decode_param_value(f32.id, codec.decode(fr).data)
            chk(abs(got - 1.25) < 1e-6, f"WRITE_PARAM: f32 ({f32.name}) round-trip",
                f"otrzymano {got}")

        chk(codec.param_in_range(node_id_param.id, nid), "walidacja zakresu: wartosc w zakresie")
        chk(not codec.param_in_range(node_id_param.id, 0xFE),
            "walidacja zakresu: wartosc poza zawezonym zakresem odrzucona")

        cal = [x for x in p.PARAMS if x.calibration]
        chk(bool(cal), f"parametry kalibracyjne oznaczone flaga ({len(cal)} szt.)")

    check_cal_point(chk)

    print("\n" + "=" * 72)
    if chk.failed:
        print(f" WYNIK: {len(chk.failed)} z {chk.count} kontroli nie przeszlo:")
        for f in chk.failed:
            print(f"   - {f}")
        print("=" * 72)
        return 1
    print(f" WYNIK: wszystkie {chk.count} kontroli przeszlo")
    print("=" * 72)
    return 0


if __name__ == "__main__":
    sys.exit(main())
