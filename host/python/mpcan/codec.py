"""
Wspolny kodek protokolu — warstwa uniwersalna i powszechnej praktyki.

Zamienia surowe ramki CAN na typowane komunikaty i buduje ramki zadan. Dziala
z KAZDYM wezlem ekosystemu: klasa Codec wiaze sie z wygenerowanym modulem
protocol_gen konkretnego urzadzenia.

    from mpcan.codec import Codec
    from . import protocol_gen as proto
    codec = Codec(proto)

    msg = codec.decode(frame)
    bus.send(codec.ping(0x10))

Komendy DEVICE SPECIFIC (OBJ >= 0x80) nie naleza tutaj — buduje je cienka
warstwa w aplikacji urzadzenia, przez codec.request(...).

Dotad kazdy projekt mial wlasna kopie tego pliku. Trzy kopie zdazyly sie juz
rozjechac (MPSWP vs CanSensorLoggerPi) mimo naglowka "NIE EDYTOWAC RECZNIE".
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import Any, NamedTuple, Union

from .frame import Frame


# --------------------------------------------------------------------------- #
#  Typowane komunikaty (niezalezne od urzadzenia)
# --------------------------------------------------------------------------- #
@dataclass
class Telemetry:
    node: int
    channel: int            # id wielkosci z globalnego rejestru
    seq: int
    raw: int
    value: float            # NaN gdy VALID=0
    unit: str
    valid: bool
    n_sensors: int
    qual: int
    range_warn: bool = False
    range_err_dropped: bool = False
    clamped: bool = False


@dataclass
class Response:
    node: int
    opcode: int             # echo pola OBJ
    arg: int
    status: int
    data: bytes


@dataclass
class StreamFrame:
    node: int
    obj: int
    arg: int
    index: int
    last: bool
    payload: bytes


@dataclass
class Event:
    node: int
    source: int             # OBJ: SYSTEM(0) albo id czujnika
    code: int
    data: bytes


@dataclass
class Request:
    node: int
    opcode: int
    arg: int
    data: bytes


@dataclass
class DeviceStatus:
    """Status podsystemow (GET_STATUS albo ladunek CRITICAL_ALARM)."""
    sys: int
    err: int
    present: list = field(default_factory=list)   # id czujnikow sprawnych
    fault: list = field(default_factory=list)     # id czujnikow w awarii
    nhealthy: int = 0
    sys_flags: list = field(default_factory=list)
    err_flags: list = field(default_factory=list)

    @property
    def critical(self) -> bool:
        """Aktywny blad krytyczny — bit 0 bajtu ERR.

        Ten sam warunek wyzwala asynchroniczne zdarzenie CRITICAL_ALARM, wiec
        host moze go zauwazyc bez odpytywania.
        """
        return bool(self.err & 0x01)


@dataclass
class DeviceInfo:
    """Ramka identyfikacyjna (GET_INFO, jak HART cmd 0)."""
    proto_version: int
    fw: tuple
    hw: tuple
    node: int
    build_revision: int
    build_flags: int
    uid: bytes
    # --- pola profilu 2; None gdy wezel zglasza starszy profil ---
    device_type: int | None = None
    profile_version: int | None = None
    capabilities: int | None = None

    @property
    def uid_hex(self) -> str:
        return self.uid.hex().upper()

    @property
    def debug(self) -> bool:
        """Obraz zbudowany w konfiguracji Debug — nie do zastosowan docelowych.

        Bit 0 bajtu BUILD_FLAGS (info_build_flags w warstwie wspolnej).
        """
        return bool(self.build_flags & 0x01)

    @property
    def profile(self) -> int:
        """Profil rozpoznany po dlugosci odpowiedzi — patrz mpcan.profile."""
        return self.profile_version if self.profile_version is not None else 0


Message = Union[Telemetry, Response, StreamFrame, Event, Request]


def _enum_or_int(enum_cls, value):
    """Zwraca wartosc enuma albo surowy int, gdy kod jest nieznany.

    Nieznany kod NIE jest bledem: na magistrali moze pracowac wezel nowszy niz
    host albo w innym profilu. Lepiej pokazac surowa liczbe niz wywrocic odbior.
    """
    if enum_cls is None:
        return value
    try:
        return enum_cls(value)
    except (ValueError, TypeError):
        return value


class Codec:
    """Kodek zwiazany z wygenerowanym protocol_gen konkretnego urzadzenia."""

    def __init__(self, proto: Any):
        self.proto = proto

    # ---------------------------------------------------------------- dekod --
    def decode(self, frame: Frame) -> Message:
        p = self.proto
        func, node, obj, arg = p.id_unpack(frame.can_id)
        data = bytes(frame.data)

        if func == p.Func.TELEMETRY:
            u = p.telemetry_unpack(data)
            value = (u["value"] * p.scale_of(obj)) if u["valid"] else float("nan")
            return Telemetry(
                node=node, channel=_enum_or_int(getattr(p, "Channel", None), obj),
                seq=u["seq"], raw=u["value"], value=value, unit=p.unit_of(obj),
                valid=u["valid"], n_sensors=u["n_sensors"], qual=u["qual"],
                range_warn=u["range_warn"], range_err_dropped=u["range_err_dropped"],
                clamped=u["clamped"],
            )

        if func == p.Func.RESPONSE:
            status = _enum_or_int(p.Status, data[0]) if data else p.Status.OK
            return Response(node, _enum_or_int(p.ReqOp, obj), arg, status, data[1:])

        if func == p.Func.STREAM:
            hdr = data[0] if data else 0
            return StreamFrame(node, obj, arg, hdr & p.STREAM_IMASK,
                               bool(hdr & p.STREAM_LAST), data[1:])

        if func == p.Func.EVENT:
            return Event(node, obj, _enum_or_int(p.EventCode, arg), data)

        if func == p.Func.REQUEST:
            return Request(node, _enum_or_int(p.ReqOp, obj), arg, data)

        raise ValueError(f"Nieznana klasa FUNC=0x{func:02X} w ID 0x{frame.can_id:08X}")

    # -------------------------------------------------------------- budowanie --
    def _frame(self, func, node, obj, arg, data: bytes = b"") -> Frame:
        return Frame(self.proto.id_pack(int(func), int(node), int(obj), int(arg)),
                     bytes(data))

    def request(self, node, opcode, arg=0, data: bytes = b"") -> Frame:
        """Dowolne zadanie — takze device-specific (OBJ >= 0x80)."""
        return self._frame(self.proto.Func.REQUEST, node, opcode, arg, data)

    def _guarded(self, node, opcode, arg=0) -> Frame:
        """Zadanie z bajtem zabezpieczajacym z definicji protokolu.

        Guard jest brany z wygenerowanej tablicy, nie wpisywany na sztywno —
        pomylka w tej jednej liczbie oznaczalaby np. reset zamiast odmowy.
        """
        guard = self.proto.GUARD.get(opcode)
        if guard is None:
            raise ValueError(f"Opcode {opcode!r} nie ma zdefiniowanego bajtu guard")
        return self.request(node, opcode, arg, bytes([guard]))

    # --- komendy uniwersalne -------------------------------------------------
    def ping(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.PING)

    def get_info(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.GET_INFO)

    def read_avg(self, node, quantity) -> Frame:
        return self.request(node, self.proto.ReqOp.READ_AVG, int(quantity))

    def read_sensor(self, node, sensor) -> Frame:
        return self.request(node, self.proto.ReqOp.READ_SENSOR, int(sensor))

    def list_sensors(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.LIST_SENSORS)

    def read_param(self, node, param_id) -> Frame:
        return self.request(node, self.proto.ReqOp.READ_PARAM, int(param_id))

    def write_param(self, node, param_id, value) -> Frame:
        return self.request(node, self.proto.ReqOp.WRITE_PARAM, int(param_id),
                            self.encode_param_value(param_id, value))

    def save_config(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.SAVE_CONFIG)

    def load_defaults(self, node) -> Frame:
        """Kasuje cala konfiguracje wraz z kalibracja — stad bajt guard."""
        return self._guarded(node, self.proto.ReqOp.LOAD_DEFAULTS)

    def get_status(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.GET_STATUS)

    def get_time(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.GET_TIME)

    def set_time(self, node, sec, minute, hour, day, month, year, wday=1) -> Frame:
        """Zegar wezla: 7 B BINARNYCH pol [s, min, h, dzien, mies, rok%100, dow]
        (common.yaml: time_layout).

        UWAGA: wczesniejsza dokumentacja MPSWP podawala tu 'unix u32', a standard
        do rewizji 2.0 — 'BCD'. Oba wezly od poczatku przesylaja pola binarnie.
        """
        data = bytes([sec & 0xFF, minute & 0xFF, hour & 0xFF, day & 0xFF,
                      month & 0xFF, (year % 100) & 0xFF, wday & 0x07])
        return self.request(node, self.proto.ReqOp.SET_TIME, 0, data)

    @staticmethod
    def parse_time(data: bytes) -> dict:
        """Odpowiedz GET_TIME: 7 B binarnych [s, min, h, dzien, mies, rok%100, dow].

        Sterownik RTC konwertuje na BCD po swojej stronie; na magistrali pola sa
        binarne.
        """
        if len(data) < 7:
            return {}
        return {"sec": data[0], "min": data[1], "hour": data[2], "day": data[3],
                "month": data[4], "year": 2000 + data[5], "wday": data[6]}

    def reset(self, node) -> Frame:
        return self._guarded(node, self.proto.ReqOp.RESET)

    def enter_bootloader(self, node) -> Frame:
        return self._guarded(node, self.proto.ReqOp.ENTER_BOOTLOADER)

    def get_capabilities(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.GET_CAPABILITIES)

    def list_params(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.LIST_PARAMS)

    def list_channels(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.LIST_CHANNELS)

    def get_counters(self, node) -> Frame:
        return self.request(node, self.proto.ReqOp.GET_COUNTERS)

    # --- kalibracja torow (rewizja 2.2, ADR 0010) ----------------------------
    def cal_point(self, node, quantity, point, ref) -> Frame:
        """CAL_POINT: punkt A (0) albo B (1) toru `quantity`; `ref` = wskazanie
        wzorca w jednostkach wielkosci (wartosc skalowana, i32).

        Komenda powszechnej praktyki — wysylac tylko do wezla, ktory deklaruje
        zdolnosc CAL_POINT. Wezel starszej rewizji odpowie ERR_UNKNOWN_CMD.
        """
        p = self.proto
        data = bytearray(p.CAL_POINT_REQ_LEN)
        data[p.CAL_POINT_REQ_OFF_POINT] = int(point) & 0xFF
        struct.pack_into("<i", data, p.CAL_POINT_REQ_OFF_REF, int(ref))
        return self.request(node, p.ReqOp.CAL_POINT, int(quantity), bytes(data))

    def decode_cal_point(self, data: bytes) -> dict:
        """Odpowiedz OK na CAL_POINT: X i32 zawsze, SPREAD u16 opcjonalnie
        (4 albo 6 B). Brak SPREAD to brak klucza w wyniku, nie zero."""
        p, d = self.proto, bytes(data)
        if len(d) < p.CAL_POINT_RESP_LEN_MIN:
            return {}
        out = {"x": struct.unpack_from("<i", d, p.CAL_POINT_RESP_OFF_X)[0]}
        off = p.CAL_POINT_RESP_OFF_SPREAD
        if len(d) >= off + 2:
            out["spread"] = struct.unpack_from("<H", d, off)[0]
        return out

    def set_time_sync(self, unix_s: int, ms: int = 0, source: int | None = None,
                      quality: int = 0) -> Frame:
        """Rozgloszenie wspolnej osi czasu (common.yaml: time_sync_layout).
        Wezly NIE odpowiadaja.

        `source` trafia do ARG: domyslnie adres hosta (0xFE). Wzorzec czasu
        podaje tu wlasny adres — dzieki temu kazde zrodlo ma inny identyfikator
        i dwa zrodla nadajace jednoczesnie rozstrzyga zwykly arbitraz CAN.
        Wezly sprzed rewizji 2.1 ARG pomijaja i czytaja tylko 4 B.

        Przy protocol_gen sprzed rewizji 2.1 (brak TIME_SYNC_LEN) ramka ma 6 B,
        tak jak dotad.
        """
        p = self.proto
        if source is None:
            source = getattr(p, "TIME_SOURCE_HOST", p.NODE_HOST)
        data = int(unix_s).to_bytes(4, "little") + int(ms).to_bytes(2, "little")
        if getattr(p, "TIME_SYNC_LEN", 6) >= 7:
            data += bytes([int(quality) & 0xFF])
        return self.request(p.NODE_BROADCAST, p.ReqOp.SET_TIME_SYNC, int(source), data)

    def decode_time_sync(self, arg: int, data: bytes) -> dict:
        """Ladunek SET_TIME_SYNC (zadanie hosta albo ramka wzorca czasu).

        Ramka 6 B (sprzed rewizji 2.1) ma jakosc 0. `legacy` mowi, czy nadawca
        nie podal zrodla (ARG = 0) — tak nadaja hosty sprzed 2.1.
        """
        p, d = self.proto, bytes(data)
        if len(d) < 4:
            return {}
        return {
            "source": int(arg),
            "unix": int.from_bytes(d[0:4], "little"),
            "ms": int.from_bytes(d[4:6], "little") if len(d) >= 6 else 0,
            "quality": d[6] if len(d) >= 7 else 0,
            "legacy": int(arg) == getattr(p, "TIME_SOURCE_UNSPECIFIED", 0x00),
        }

    def is_time_sync_event(self, ev) -> bool:
        """Czy zdarzenie nalezy do synchronizacji precyzyjnej (TIME_SYNC,
        TIME_FOLLOW_UP). Takie zdarzenia NIE sa alarmami — host nie wpisuje ich
        do dziennika zdarzen, tylko przekazuje warstwie czasu."""
        ec = getattr(self.proto, "EventCode", None)
        codes = {getattr(ec, n, None) for n in ("TIME_SYNC", "TIME_FOLLOW_UP")} - {None}
        return int(ev.code) in {int(c) for c in codes}

    @staticmethod
    def decode_time_sync_event(data: bytes) -> dict:
        """Zdarzenie TIME_SYNC: [SEQ u8, QUALITY u8] (status: provisional)."""
        d = bytes(data)
        if len(d) < 2:
            return {}
        return {"seq": d[0], "quality": d[1]}

    @staticmethod
    def decode_time_follow_up(data: bytes) -> dict:
        """Zdarzenie TIME_FOLLOW_UP: [SEQ u8, UNIX u32, USEC u24] (provisional)."""
        d = bytes(data)
        if len(d) < 8:
            return {}
        return {"seq": d[0], "unix": int.from_bytes(d[1:5], "little"),
                "usec": int.from_bytes(d[5:8], "little")}

    # --- odpowiedzi i zdarzenia (symulatory, testy) --------------------------
    def build_response(self, node, opcode, arg, status, data: bytes = b"") -> Frame:
        return self._frame(self.proto.Func.RESPONSE, node, opcode, arg,
                           bytes([int(status)]) + bytes(data))

    def build_stream(self, node, obj, arg, index, last, payload: bytes) -> Frame:
        hdr = (index & self.proto.STREAM_IMASK) | (self.proto.STREAM_LAST if last else 0)
        return self._frame(self.proto.Func.STREAM, node, obj, arg,
                           bytes([hdr]) + bytes(payload))

    def build_event(self, node, source, code, data: bytes = b"") -> Frame:
        return self._frame(self.proto.Func.EVENT, node, source, code, data)

    def build_telemetry(self, node, quantity, raw, **kw) -> Frame:
        payload = self.proto.telemetry_pack(kw.pop("seq", 0), raw, **kw)
        return self._frame(self.proto.Func.TELEMETRY, node, quantity, 0, payload)

    def stream_segments(self, node, obj, arg, payload: bytes, seg_len: int = 7):
        """Dzieli ladunek na segmenty STREAM (7 B na ramke: 8 - naglowek)."""
        chunks = [payload[i:i + seg_len] for i in range(0, len(payload), seg_len)] or [b""]
        return [self.build_stream(node, obj, arg, i, i == len(chunks) - 1, ch)
                for i, ch in enumerate(chunks)]

    # --- parametry -----------------------------------------------------------
    def encode_param_value(self, param_id, value) -> bytes:
        pd = self.proto.PARAM_BY_ID[int(param_id)]
        return self.proto.pack_param(pd, value)

    def decode_param_value(self, param_id, data: bytes):
        pd = self.proto.PARAM_BY_ID[int(param_id)]
        return self.proto.unpack_param(pd, bytes(data))

    def param_in_range(self, param_id, value) -> bool:
        """Ta sama walidacja co w firmware — obie strony z jednej tablicy."""
        pd = self.proto.PARAM_BY_ID[int(param_id)]
        return pd.min <= value <= pd.max

    # --- status --------------------------------------------------------------
    def decode_status(self, data: bytes) -> DeviceStatus:
        p, d = self.proto, bytes(data)

        def u8(off):
            return d[off] if len(d) > off else 0

        def u16(off):
            return struct.unpack_from("<H", d, off)[0] if len(d) >= off + 2 else 0

        sys_b, err_b = u8(p.STATUS_OFF_SYS), u8(p.STATUS_OFF_ERR)
        present_bits, fault_bits = u16(p.STATUS_OFF_PRESENT), u16(p.STATUS_OFF_FAULT)
        ids = getattr(p, "SENSOR_IDS", [])
        return DeviceStatus(
            sys=sys_b, err=err_b,
            present=[s for i, s in enumerate(ids) if present_bits & (1 << i)],
            fault=[s for i, s in enumerate(ids) if fault_bits & (1 << i)],
            nhealthy=u8(p.STATUS_OFF_NHEALTHY),
            sys_flags=[f.name for f in p.StatusSys if sys_b & f],
            err_flags=[f.name for f in p.StatusErr if err_b & f],
        )

    def decode_status_ext(self, payload: bytes) -> dict:
        """GET_STATUS_EXT. Rewizje rozpoznawane po dlugosci: 10 B (2.0) albo
        13 B (2.1, dopisane TIME_SOURCE i TIME_AGE_S). Pole nieobecne w ukladzie
        starszej rewizji nie trafia do wyniku — brak jest informacja, nie zerem.
        """
        p, d = self.proto, bytes(payload)
        out: dict = {}
        if len(d) < 10:
            return out
        sys2, err2, up, boots, last_fault, post = struct.unpack_from("<BBIHBB", d, 0)
        out.update(sys2=sys2, err2=err2, uptime_s=up, boot_count=boots,
                   last_fault=last_fault, post_mask=post, revision="2.0")
        off_src = getattr(p, "STATUS_EXT_OFF_TIME_SOURCE", None)
        off_age = getattr(p, "STATUS_EXT_OFF_TIME_AGE_S", None)
        if off_src is not None and off_age is not None and len(d) >= off_age + 2:
            out["time_source"] = d[off_src]
            out["time_age_s"] = int.from_bytes(d[off_age:off_age + 2], "little")
            out["revision"] = "2.1"
        return out

    def decode_critical_alarm(self, data: bytes) -> DeviceStatus:
        """Ladunek EVENT CRITICAL_ALARM = [SYS, ERR] — bez bitmap czujnikow."""
        p, d = self.proto, bytes(data)
        sys_b = d[0] if len(d) >= 1 else 0
        err_b = d[1] if len(d) >= 2 else 0
        return DeviceStatus(sys=sys_b, err=err_b,
                            sys_flags=[f.name for f in p.StatusSys if sys_b & f],
                            err_flags=[f.name for f in p.StatusErr if err_b & f])

    def decode_info(self, data: bytes) -> DeviceInfo:
        """Ramka identyfikacyjna. Tolerancyjna na krotsze dane — profil 0 ma 4 B,
        profil 1 ma 21 B, profil 2 ma 28 B."""
        p, d = self.proto, bytes(data)

        def u8(off):
            return d[off] if len(d) > off else 0

        def u16(off):
            return struct.unpack_from("<H", d, off)[0] if len(d) >= off + 2 else None

        def u32(off):
            return struct.unpack_from("<I", d, off)[0] if len(d) >= off + 4 else None

        return DeviceInfo(
            proto_version=u8(p.INFO_OFF_PROTO_VERSION),
            fw=(u8(p.INFO_OFF_FW_MAJOR), u8(p.INFO_OFF_FW_MINOR)),
            hw=(u8(p.INFO_OFF_HW_MAJOR), u8(p.INFO_OFF_HW_MINOR)),
            node=u8(p.INFO_OFF_NODE),
            build_revision=u16(p.INFO_OFF_BUILD_REVISION) or 0,
            build_flags=u8(p.INFO_OFF_BUILD_FLAGS),
            uid=d[p.INFO_OFF_UID:p.INFO_OFF_UID + 12],
            device_type=u16(p.INFO_OFF_DEVICE_TYPE),
            profile_version=(d[p.INFO_OFF_PROFILE_VERSION]
                             if len(d) > p.INFO_OFF_PROFILE_VERSION else None),
            capabilities=u32(p.INFO_OFF_CAPABILITIES),
        )

    def decode_sensor_stream(self, payload: bytes) -> list[dict]:
        """READ_SENSOR: segmenty po 6 B [qty u8, value i32 LE, reading_status u8].

        Zwracane sa TAKZE odczyty odrzucone (status ERR_*) — widac wtedy, jaka
        wartosc czujnik faktycznie podal, zamiast samego 'brak danych'.
        """
        p, out = self.proto, []
        for i in range(0, len(payload) - 5, 6):
            qty = payload[i]
            value = int.from_bytes(payload[i + 1:i + 5], "little", signed=True)
            st = payload[i + 5]
            out.append({
                "qty": _enum_or_int(getattr(p, "Quantity", None), qty),
                "raw": value,
                "value": value * p.scale_of(qty),
                "unit": p.unit_of(qty),
                "status": _enum_or_int(p.ReadingStatus, st),
            })
        return out

    def decode_sensor_list(self, payload: bytes) -> list[dict]:
        """LIST_SENSORS: pary (id_czujnika, status)."""
        p = self.proto
        return [{"sensor": payload[i], "status": _enum_or_int(p.SensorStatus, payload[i + 1])}
                for i in range(0, len(payload) - 1, 2)]

    def decode_counters(self, payload: bytes) -> dict:
        """GET_COUNTERS — liczniki warstwy lacza."""
        p, d = self.proto, bytes(payload)
        out = {}
        for name, size in (("RX_FRAMES", 4), ("TX_FRAMES", 4), ("TX_DROPPED", 2),
                           ("RX_DROPPED", 2), ("BUSOFF", 2), ("I2C_ERR", 2)):
            off = getattr(p, f"COUNTERS_OFF_{name}", None)
            if off is not None and len(d) >= off + size:
                out[name.lower()] = int.from_bytes(d[off:off + size], "little")
        return out


# --------------------------------------------------------------------------- #
#  Skladanie transferow segmentowanych
# --------------------------------------------------------------------------- #
class IncompleteTransfer(NamedTuple):
    """Opis transferu porzuconego z powodu brakujacych segmentow."""
    node: int
    obj: int
    arg: int
    missing: list[int]
    expected: int


class StreamAssembler:
    """Zbiera segmenty STREAM per (node, obj, arg) i zwraca kompletny bufor.

    Transfer z brakujacym segmentem jest PORZUCANY, a metoda zwraca None — tak
    samo jak przy braku odpowiedzi. Sklejenie tego, co dotarlo, byloby grozniejsze
    niz brak danych: odbiorca dostalby krotszy bufor bez zadnego sygnalu bledu.
    Przy ramce identyfikacyjnej daje to bufor nieodrozninalny od starszego profilu
    protokolu, co prowadzi do blednego rozpoznania wezla.

    Protokol nie ma retransmisji pojedynczego segmentu — cale zadanie ponawia sie
    na wyzszym poziomie. Ostatni porzucony transfer jest dostepny przez
    `last_incomplete`, do diagnostyki i dziennika.
    """

    def __init__(self):
        self._buf: dict = {}
        self._expected: dict = {}
        self.last_incomplete: IncompleteTransfer | None = None

    def push(self, sf: StreamFrame) -> bytes | None:
        key = (sf.node, sf.obj, sf.arg)
        segs = self._buf.setdefault(key, {})
        segs[sf.index] = sf.payload

        # Segment koncowy wyznacza liczbe segmentow, ale NIE konczy transferu:
        # kolejnosc odbioru nie musi odpowiadac kolejnosci nadania. Kontroler CAN
        # nadaje z kilku skrzynek, a przy jednakowych identyfikatorach — a takie
        # maja wszystkie segmenty jednego transferu — o kolejnosci decyduje numer
        # skrzynki, nie moment zgloszenia. Segment koncowy potrafi wiec wyprzedzic
        # poprzedzajacy go segment.
        if sf.last:
            self._expected[key] = sf.index + 1

        expected = self._expected.get(key)
        if expected is None or len(segs) < expected:
            return None

        del self._buf[key]
        del self._expected[key]
        self.last_incomplete = None
        return b"".join(segs[i] for i in range(expected))

    def expire(self, node, obj, arg) -> IncompleteTransfer | None:
        """Porzuca nieukonczony transfer i opisuje, czego zabraklo.

        Wywolywane przez warstwe zadania po uplywie limitu oczekiwania. Do tego
        momentu brakujacy segment moze jeszcze nadejsc, wiec transfer nie jest
        odrzucany od razu po odebraniu segmentu koncowego.
        """
        key = (node, obj, arg)
        segs = self._buf.pop(key, None)
        expected = self._expected.pop(key, None)
        if segs is None:
            return None
        known = expected if expected is not None else (max(segs) + 1)
        missing = [i for i in range(known) if i not in segs]
        self.last_incomplete = IncompleteTransfer(node, obj, arg, missing, known)
        return self.last_incomplete

    def pending(self, node, obj, arg) -> list[int]:
        """Indeksy segmentow odebranych dla transferu jeszcze nieukonczonego."""
        return sorted(self._buf.get((node, obj, arg), {}))

    def reset(self) -> None:
        self._buf.clear()
        self._expected.clear()
        self.last_incomplete = None
