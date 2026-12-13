"""
Warstwa protokolu niezalezna od typu urzadzenia.

Odpowiednik wygenerowanego `protocol_gen` dla hostow, ktore obsluguja dowolny
wezel magistrali, nie jeden konkretny typ — rejestratora danych, monitora ruchu,
narzedzi diagnostycznych. Wystawia te sama powierzchnie, ktorej oczekuje
`mpcan.codec.Codec`, lecz buduje ja z warstwy wspolnej i rejestrow globalnych,
wczytywanych w czasie dzialania:

    from mpcan import Codec
    from mpcan.universal import protocol

    codec = Codec(protocol)
    msg = codec.decode(frame)      # dziala dla kazdego wezla

Jest to mozliwe, poniewaz identyfikator kanalu telemetrii jest identyfikatorem
wielkosci fizycznej z rejestru globalnego: ten sam numer oznacza te sama wielkosc
na kazdym wezle. Host nie musi wiec wiedziec, z czym rozmawia, zeby poprawnie
zdekodowac i opisac telemetrie.

Czego ta warstwa NIE zawiera, bo jest device-specific:
  * tablicy parametrow — PARAM_BY_ID i PARAMS sa puste; odczyt parametru wymaga
    wiedzy o urzadzeniu albo komendy LIST_PARAMS;
  * kolejnosci czujnikow w bitmapach PRESENT i FAULT odpowiedzi GET_STATUS —
    jest wlasciwa dla urzadzenia. Wezel podaje ja sam w odpowiedzi LIST_SENSORS,
    wiec host moze ja poznac w czasie dzialania (patrz `sensor_order_from_list`).
"""
from __future__ import annotations

import enum
import pathlib
import struct
import sys
import types

_COMMON_ROOT = pathlib.Path(__file__).resolve().parents[3] / "protocol"
if str(_COMMON_ROOT) not in sys.path:
    sys.path.insert(0, str(_COMMON_ROOT))

import spec as _spec  # noqa: E402


def _build() -> types.ModuleType:
    base = _spec.load_common()
    c = base.common
    m = types.ModuleType("mpcan.universal.protocol")
    m.__doc__ = ("Protokol warstwy uniwersalnej, zbudowany z rejestrow globalnych. "
                 "Nie zawiera tablic specyficznych dla urzadzenia.")

    m.PROTO_VERSION = base.proto_version
    m.PROFILE_VERSION = base.profile_version
    m.STANDARD_REVISION = base.revision
    m.COMMON_BASE_HASH = base.base_hash
    m.DEVICE_TYPE = None
    m.DEVICE_NAME = "uniwersalny"

    can = c["meta"]["can"]
    m.CAN_BITRATE = can["bitrate"]
    m.CAN_ID_BITS = can["id_bits"]
    m.CAN_MAX_DLC = can["max_dlc"]

    m.NODE_BROADCAST = c["nodes"]["broadcast"]
    m.NODE_UNCONFIGURED = c["nodes"]["unconfigured"]
    m.NODE_HOST = c["nodes"]["host"]
    m.NODE_DEFAULT = c["nodes"]["unconfigured"]

    # --- uklad identyfikatora ------------------------------------------------
    for f in c["id_layout"]:
        setattr(m, f"{f['name']}_SHIFT", f["shift"])
        setattr(m, f"{f['name']}_MASK", (1 << f["bits"]) - 1)

    def id_pack(func, node, obj, arg):
        return (((int(func) & m.FUNC_MASK) << m.FUNC_SHIFT)
                | ((int(node) & m.NODE_MASK) << m.NODE_SHIFT)
                | ((int(obj) & m.OBJ_MASK) << m.OBJ_SHIFT)
                | ((int(arg) & m.ARG_MASK) << m.ARG_SHIFT))

    def id_unpack(ident):
        return ((ident >> m.FUNC_SHIFT) & m.FUNC_MASK,
                (ident >> m.NODE_SHIFT) & m.NODE_MASK,
                (ident >> m.OBJ_SHIFT) & m.OBJ_MASK,
                (ident >> m.ARG_SHIFT) & m.ARG_MASK)

    m.id_pack, m.id_unpack = id_pack, id_unpack

    # --- enumeracje warstwy wspolnej ----------------------------------------
    def _enum(name, pairs, base_cls=enum.IntEnum):
        return base_cls(name, pairs) if pairs else base_cls(name, {"NONE": 0})

    m.Func = _enum("Func", [(f["name"], f["value"]) for f in c["functions"]])
    m.Status = _enum("Status", [(s["name"], s["value"]) for s in c["status_codes"]])
    m.ReadingStatus = _enum("ReadingStatus",
                            [(s["name"], s["value"]) for s in c["reading_status_codes"]])
    m.SensorStatus = _enum("SensorStatus",
                           [(s["name"], s["value"]) for s in c["sensor_status_codes"]])
    m.EventSrc = _enum("EventSrc", [(s["name"], s["value"]) for s in c["event_sources"]])

    # Wylacznie komendy i zdarzenia warstwy wspolnej. Numery device-specific
    # (0x80 wzwyz) sa niejednoznaczne bez znajomosci typu urzadzenia, wiec kodek
    # zwroci dla nich surowa liczbe.
    m.ReqOp = _enum("ReqOp", [(o["name"], o["value"]) for o in c["universal_opcodes"]]
                    + [(o["name"], o["value"]) for o in c["common_practice_opcodes"]])
    # Zdarzenia powszechnej praktyki (od rewizji 2.1) maja jednoznaczne numery
    # na calej magistrali, wiec naleza tu tak samo jak uniwersalne.
    m.EventCode = _enum("EventCode", [(e["name"], e["value"]) for e in c["universal_events"]]
                        + [(e["name"], e["value"])
                           for e in c.get("common_practice_events") or []])

    for cls_name, key in (("StatusSys", "status_sys_flags"),
                          ("StatusErr", "status_err_flags"),
                          ("StatusErr2", "status_err2_flags"),
                          ("InfoFlags", "info_build_flags")):
        flags = c.get(key) or []
        setattr(m, cls_name, enum.IntFlag(
            cls_name, [(f["name"], 1 << f["bit"]) for f in flags] or [("NONE", 0)]))
        setattr(m, {"StatusSys": "STATUS_SYS_DESC", "StatusErr": "STATUS_ERR_DESC",
                    "StatusErr2": "STATUS_ERR2_DESC", "InfoFlags": "INFO_FLAGS_DESC"}[cls_name],
                {getattr(getattr(m, cls_name), f["name"]): f.get("desc", f["name"])
                 for f in flags})

    m.Capability = enum.IntFlag("Capability",
                                [(cap["name"], 1 << cap["bit"]) for cap in c["capabilities"]])

    # --- telemetria ----------------------------------------------------------
    for f in c["telemetry_payload"]:
        setattr(m, f"TLM_OFF_{f['name'].upper()}", f["offset"])
    for f in c["telemetry_flags"]:
        setattr(m, f"TLM_FLAG_{f['name']}", 1 << f["bit"])
    m.TLM_SRC_SHIFT = c["telemetry_source_count"]["shift"]
    m.TLM_SRC_MASK = c["telemetry_source_count"]["mask"]

    def telemetry_unpack(data: bytes) -> dict:
        buf = bytes(data).ljust(8, b"\x00")
        flags = buf[m.TLM_OFF_FLAGS]
        return {
            "seq": buf[m.TLM_OFF_SEQ],
            "flags": flags,
            "value": int.from_bytes(buf[m.TLM_OFF_VALUE:m.TLM_OFF_VALUE + 4],
                                    "little", signed=True),
            "qual": int.from_bytes(buf[m.TLM_OFF_QUAL:m.TLM_OFF_QUAL + 2], "little"),
            "valid": bool(flags & m.TLM_FLAG_VALID),
            "clamped": bool(flags & m.TLM_FLAG_CLAMPED),
            "range_warn": bool(flags & m.TLM_FLAG_RANGE_WARN),
            "range_err_dropped": bool(flags & m.TLM_FLAG_RANGE_ERR_DROPPED),
            "n_sensors": (flags >> m.TLM_SRC_SHIFT) & m.TLM_SRC_MASK,
        }

    def telemetry_pack(seq, value, n_sensors=0, valid=True, clamped=False,
                       range_warn=False, range_err_dropped=False, qual=0) -> bytes:
        flags = (n_sensors & m.TLM_SRC_MASK) << m.TLM_SRC_SHIFT
        if valid:             flags |= m.TLM_FLAG_VALID
        if clamped:           flags |= m.TLM_FLAG_CLAMPED
        if range_warn:        flags |= m.TLM_FLAG_RANGE_WARN
        if range_err_dropped: flags |= m.TLM_FLAG_RANGE_ERR_DROPPED
        return (bytes([seq & 0xFF, flags & 0xFF])
                + int(value).to_bytes(4, "little", signed=True)
                + int(qual).to_bytes(2, "little"))

    m.telemetry_unpack, m.telemetry_pack = telemetry_unpack, telemetry_pack

    m.STREAM_LAST = 1 << c["stream_header"]["last_bit"]
    m.STREAM_IMASK = c["stream_header"]["index_mask"]

    # --- uklady pol ----------------------------------------------------------
    for label, key in (("STATUS", "status_layout"), ("STATUS_EXT", "status_ext_layout"),
                       ("COUNTERS", "counters_layout"), ("INFO", "info_layout"),
                       ("TIME", "time_layout"), ("TIME_SYNC", "time_sync_layout"),
                       ("CAL_POINT_REQ", "cal_point_request_layout"),
                       ("CAL_POINT_RESP", "cal_point_response_layout")):
        fields = c.get(key) or []
        setattr(m, f"{label}_LEN", _spec.layout_len(fields))
        if any(f.get("since") for f in fields):
            setattr(m, f"{label}_LEN_BASE", _spec.layout_len(fields, base_only=True))
        if any(f.get("optional") for f in fields):
            setattr(m, f"{label}_LEN_MIN", _spec.layout_min_len(fields))
        for f in fields:
            setattr(m, f"{label}_OFF_{f['name']}", f["offset"])

    # --- wspolna os czasu (rewizja 2.1, ADR 0007) ---------------------------
    for f in c.get("time_sync_layout") or []:
        for bt in f.get("bits") if isinstance(f.get("bits"), list) else []:
            setattr(m, f"TIME_SYNC_{f['name']}_{bt['name']}", 1 << bt["bit"])
    ts = c.get("time_sync") or {}
    for s in ts.get("source_arg") or []:
        setattr(m, f"TIME_SOURCE_{s['name']}", s["value"])
    for key in ("legacy_min_len", "silence_periods", "valid_s", "follow_up_window_ms"):
        if key in ts:
            setattr(m, f"TIME_SYNC_{key.upper()}", int(ts[key]))
    m.BOOTLOADER_OPCODES = {o["value"]: (o.get("name"), o["status"])
                            for o in c.get("bootloader_opcodes") or []}

    # --- rejestr globalny wielkosci -----------------------------------------
    # Sedno niezaleznosci od typu urzadzenia: ten sam numer kanalu oznacza te sama
    # wielkosc fizyczna na kazdym wezle magistrali.
    m.SCALES = {q["id"]: float(q["scale"]) for q in base.quantities.values()}
    m.UNITS = {q["id"]: q["unit"] for q in base.quantities.values()}
    m.QUANTITY_NAMES = {q["id"]: q["name"] for q in base.quantities.values()}
    m.QUANTITY_DESC = {q["id"]: q.get("desc", "") for q in base.quantities.values()}
    m.Quantity = _enum("Quantity", [(q["name"], q["id"]) for q in base.quantities.values()])
    m.Channel = m.Quantity          # identyfikator kanalu JEST identyfikatorem wielkosci

    m.SENSOR_NAMES = {s["id"]: s["name"] for s in base.sensors.values()}
    m.SENSOR_PARTS = {s["id"]: s.get("part", "") for s in base.sensors.values()}
    m.Sensor = _enum("Sensor", [(s["name"], s["id"]) for s in base.sensors.values()])

    m.DEVICE_TYPE_NAMES = {d["id"]: d["name"] for d in base.device_types.values()}

    def scale_of(qty) -> float:
        return m.SCALES.get(int(qty), 1.0)

    def unit_of(qty) -> str:
        return m.UNITS.get(int(qty), "?")

    def name_of(qty) -> str:
        return m.QUANTITY_NAMES.get(int(qty), f"QTY_{int(qty):02X}")

    m.scale_of, m.unit_of, m.name_of = scale_of, unit_of, name_of

    # --- bajty zabezpieczajace ----------------------------------------------
    m.GUARD = {m.ReqOp[o["name"]]: o["guard"]
               for o in c["universal_opcodes"] if "guard" in o}

    # --- parametry: brak, bo sa wlasciwe dla urzadzenia ---------------------
    m.PARAMS = []
    m.PARAM_BY_ID = {}
    m.PARAM_BY_NAME = {}
    m.PY_STRUCT = _spec.PY_STRUCT

    def pack_param(pd, value) -> bytes:
        fmt = "<" + m.PY_STRUCT[pd.type]
        return struct.pack(fmt, float(value) if pd.type == "f32" else int(value))

    def unpack_param(pd, data: bytes):
        fmt = "<" + m.PY_STRUCT[pd.type]
        return struct.unpack(fmt, data[:struct.calcsize(fmt)])[0]

    m.pack_param, m.unpack_param = pack_param, unpack_param

    # --- zgodnosc wsteczna ---------------------------------------------------
    m.LEGACY_OPCODES = {(x["profile"], x["device"], x["value"]): (x["name"], x["moved_to"])
                        for x in c["legacy_opcode_map"]}
    m.LEGACY_EVENTS = {(x["profile"], x["device"], x["value"]): (x["name"], x["moved_to"])
                       for x in c["legacy_event_map"]}
    m.RETIRED_OPCODES = [x["value"] for x in c["retired_opcodes"]]
    m.RETIRED_EVENTS = [x["value"] for x in c["retired_events"]]

    return m


protocol = _build()


def sensor_order_from_list(pairs) -> list[int]:
    """Kolejnosc czujnikow w bitmapach PRESENT i FAULT odpowiedzi GET_STATUS.

    Bitmapy sa indeksowane pozycyjnie wedlug wlasnej listy czujnikow urzadzenia,
    ktorej host niezalezny od typu wezla nie zna z gory. Odpowiedz LIST_SENSORS
    zawiera te sama liste w tej samej kolejnosci, wiec wystarczy odpytac wezel raz
    po nawiazaniu lacznosci.

    `pairs` to wynik `Codec.decode_sensor_list()`.
    """
    return [int(p["sensor"]) for p in pairs]
