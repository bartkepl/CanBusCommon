#!/usr/bin/env python3
"""
Generator protokolu — wspolna baza + warstwa urzadzenia -> kod C i Python.

Czyta <projekt>/protocol/device.yaml, scala go z warstwa wspolna tego
repozytorium i emituje:
    protocol_gen.h    (C: enumy, makra ID, offsety, skale)
    protocol_gen.c    (C: tablice parametrow i limitow)
    protocol_gen.py   (Python: enumy, tablice, pack/unpack)

Sciezki wyjsciowe podaje sama specyfikacja (sekcja 'outputs'), wzgledem korzenia
repozytorium urzadzenia.

Uzycie:
    python common/protocol/generate.py protocol/device.yaml
    python common/protocol/generate.py --check protocol/device.yaml   # tylko kontrola

Tryb --check nie zapisuje niczego; zwraca 1, gdy pliki na dysku roznia sie od
tego, co wygenerowalby ten skrypt. Do uzycia w CI: wykrywa recznie edytowane
albo nieodswiezone pliki generowane.

Kazdy wygenerowany plik nosi skrot warstwy wspolnej. Rozjazd miedzy projektami
przestaje byc niewidoczny — wystarczy porownac stempel.
"""
from __future__ import annotations

import pathlib
import struct
import sys

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8")
    except (AttributeError, OSError):
        pass

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
import spec as spec_mod  # noqa: E402

P = "MPC"      # prefiks makr i enumow w C
p = "mpc"      # prefiks typow i tablic w C


# --------------------------------------------------------------------------- #
#  Pomocnicze
# --------------------------------------------------------------------------- #
INT32_MAX = 0x7FFFFFFF
UNSIGNED_TYPES = ("u8", "u16", "u24", "u32")


def f32_bits(x) -> int:
    """Wzorzec bitowy int32 liczby float — tak f32 trafia do tablicy C."""
    return struct.unpack("<i", struct.pack("<f", float(x)))[0]


def cfloat(x) -> str:
    s = repr(float(x))
    if not any(ch in s for ch in ".eE"):
        s += ".0"
    return s + "f"


def param_c(prm, key) -> str:
    """Wartosc min/max/def parametru jako literal pola int32_t tablicy C.

    f32 trafia tam jako wzorzec bitowy. Typ bez znaku z wartoscia powyzej
    INT32_MAX (u32: np. 4000000000) nie miesci sie w int32_t jako liczba —
    emitujemy jawny wzorzec bitowy (int32_t)0x...u, zeby nikt nie wzial
    ujemnej liczby w tablicy za granice. Wezel porownuje typy bez znaku jako
    uint32_t (docs/integracja.md §6).
    """
    if prm["type"] == "f32":
        return str(f32_bits(prm[key]))
    v = int(prm[key])
    if prm["type"] in UNSIGNED_TYPES and v > INT32_MAX:
        return f"(int32_t)0x{v & 0xFFFFFFFF:08X}u"
    return str(v)


def param_py(prm, key):
    return repr(float(prm[key]) if prm["type"] == "f32" else int(prm[key]))


def to_raw(physical, scale) -> int:
    return int(round(float(physical) / float(scale)))


def banner(dev: spec_mod.DeviceSpec, comment: str) -> str:
    b = dev.base
    lines = [
        f"AUTO-GENEROWANE — NIE EDYTOWAC RECZNIE",
        f"",
        # Bez gwiazdki po ukosniku: w komentarzu blokowym C sekwencja "/*"
        # wyzwala ostrzezenie -Wcomment przy kazdej jednostce kompilacji.
        f"Zrodla: CanBusCommon/protocol/common.yaml oraz registry/",
        f"        {dev.path.parent.name}/{dev.path.name}",
        f"Regeneracja: python common/protocol/generate.py protocol/device.yaml",
        f"",
        f"Urzadzenie      : {dev.name} (DEVICE_TYPE 0x{dev.device_type:04X})",
        f"Profil wspolny  : {b.profile_version}",
        f"Rewizja         : {b.revision}",
        f"Skrot bazy      : {b.base_hash}",
    ]
    if comment == "c":
        return "/* " + "\n * ".join(lines) + "\n */"
    return '"""' + "\n".join(lines) + '"""'


# --------------------------------------------------------------------------- #
#  Naglowek C
# --------------------------------------------------------------------------- #
def gen_h(dev: spec_mod.DeviceSpec) -> str:
    b, c = dev.base, dev.base.common
    info = dev.raw["info"]
    out: list[str] = [banner(dev, "c"), "#ifndef PROTOCOL_GEN_H", "#define PROTOCOL_GEN_H",
                      "", "#include <stdint.h>", "", "#ifdef __cplusplus",
                      'extern "C" {', "#endif", ""]

    a = out.append
    a(f"#define {P}_PROFILE_VERSION   {b.profile_version}u")
    a(f"#define {P}_PROTO_VERSION     {b.proto_version}u")
    a(f'#define {P}_STANDARD_REVISION "{b.revision}"')
    a(f'#define {P}_COMMON_BASE_HASH  "{b.base_hash}"')
    a(f"#define {P}_DEVICE_TYPE       0x{dev.device_type:04X}u")
    a(f'#define {P}_DEVICE_NAME       "{dev.name}"')
    a(f"#define {P}_FW_VERSION_MAJOR  {info['fw_version_major']}u")
    a(f"#define {P}_FW_VERSION_MINOR  {info['fw_version_minor']}u")
    a(f"#define {P}_HW_VERSION_MAJOR  {info['hw_version_major']}u")
    a(f"#define {P}_HW_VERSION_MINOR  {info['hw_version_minor']}u")
    a(f"#define {P}_BUILD_REVISION    {info['build_revision']}u")
    a(f"#define {P}_CAPABILITIES      0x{dev.capabilities_mask:08X}u")
    a("")
    can = c["meta"]["can"]
    a(f"#define {P}_CAN_BITRATE       {can['bitrate']}u")
    a(f"#define {P}_CAN_ID_BITS       {can['id_bits']}u")
    a(f"#define {P}_CAN_MAX_DLC       {can['max_dlc']}u")
    a("")
    a(f"#define {P}_NODE_BROADCAST    0x{c['nodes']['broadcast']:02X}u")
    a(f"#define {P}_NODE_UNCONFIGURED 0x{c['nodes']['unconfigured']:02X}u")
    a(f"#define {P}_NODE_HOST         0x{c['nodes']['host']:02X}u")
    a(f"#define {P}_NODE_DEFAULT      0x{int(dev.device['node_default']):02X}u")
    a(f"#define {P}_NODE_MIN          0x{b.device_types[dev.device_type]['node_range'][0]:02X}u")
    a(f"#define {P}_NODE_MAX          0x{b.device_types[dev.device_type]['node_range'][1]:02X}u")
    a("")

    a("/* ---- Uklad 29-bitowego identyfikatora ---- */")
    for f in c["id_layout"]:
        a(f"#define {P}_{f['name']}_SHIFT {f['shift']}u")
        a(f"#define {P}_{f['name']}_MASK  0x{(1 << f['bits']) - 1:02X}u")
    a(f"#define {P}_ID_PACK(func, node, obj, arg) ( \\")
    parts = [f"  (((uint32_t)(({f['name'].lower()}) & {P}_{f['name']}_MASK)) << {P}_{f['name']}_SHIFT)"
             for f in c["id_layout"]]
    a(" | \\\n".join(parts) + " )")
    for f in c["id_layout"]:
        n = f["name"]
        a(f"#define {P}_ID_{n}(id) (((uint32_t)(id) >> {P}_{n}_SHIFT) & {P}_{n}_MASK)")
    a("")

    def enum(typename: str, entries: list[tuple[str, int]], comment: str = "") -> None:
        if comment:
            a(f"/* {comment} */")
        a("typedef enum {")
        for name, val in entries:
            a(f"  {name} = 0x{val:02X},")
        a(f"}} {p}_{typename}_t;")
        a("")

    enum("func", [(f"{P}_FUNC_{f['name']}", f["value"]) for f in c["functions"]],
         "Klasy komunikatow — mniejsza wartosc = wyzszy priorytet na magistrali")

    # Kanaly telemetrii == wielkosci z globalnego rejestru.
    if dev.telemetry:
        enum("channel", [(f"{P}_CH_{q['name']}", q["id"]) for q in dev.telemetry],
             "Kanaly telemetrii (pole OBJ przy FUNC=TELEMETRY) — id z globalnego rejestru wielkosci")

    if dev.sensors:
        enum("sensor", [(f"{P}_SENSOR_{s['name']}", s["id"]) for s in dev.sensors],
             "Czujniki — id z globalnego rejestru typow czujnikow")

    if dev.quantities:
        enum("quantity", [(f"{P}_QTY_{q['name']}", q["id"]) for q in dev.quantities],
             "Wielkosci fizyczne — id z globalnego rejestru")

    enum("reqop", [(f"{P}_REQ_{o['name']}", o["value"]) for o in dev.all_opcodes],
         "Opcode'y REQUEST (pole OBJ)")

    enum("status", [(f"{P}_{s['name']}", s["value"]) for s in c["status_codes"]],
         "Kody statusu (byte0 ramki RESPONSE)")

    enum("evtsrc", [(f"{P}_EVTSRC_{s['name']}", s["value"]) for s in c["event_sources"]],
         "Zrodla zdarzen (pole OBJ przy FUNC=EVENT); pozostale = id czujnika")

    enum("event", [(f"{P}_EVT_{e['name']}", e["value"]) for e in dev.all_events],
         "Kody zdarzen (pole ARG przy FUNC=EVENT)")

    enum("reading_status", [(f"{P}_RSTAT_{s['name']}", s["value"])
                            for s in c["reading_status_codes"]],
         "Status odczytu wzgledem limitow (LPL/UPL, LTL/UTL)")

    enum("sensor_status", [(f"{P}_SSTAT_{s['name']}", s["value"])
                           for s in c["sensor_status_codes"]],
         "Status czujnika w odpowiedzi LIST_SENSORS")

    # --- guard bytes: komendy destrukcyjne ---------------------------------
    a("/* ---- Bajty zabezpieczajace komend destrukcyjnych ---- */")
    for op in dev.all_opcodes:
        if "guard" in op:
            a(f"#define {P}_GUARD_{op['name']} 0x{op['guard']:02X}u")
    a("")

    # --- telemetria ---------------------------------------------------------
    a("/* ---- Uklad pola danych ramki TELEMETRY ---- */")
    for f in c["telemetry_payload"]:
        a(f"#define {P}_TLM_OFF_{f['name'].upper()} {f['offset']}u")
    for f in c["telemetry_flags"]:
        a(f"#define {P}_TLM_FLAG_{f['name']} (1u << {f['bit']}u)")
    src = c["telemetry_source_count"]
    a(f"#define {P}_TLM_SRC_SHIFT {src['shift']}u")
    a(f"#define {P}_TLM_SRC_MASK  0x{src['mask']:02X}u")
    a("")

    a("/* ---- Naglowek segmentu FUNC=STREAM (byte0) ---- */")
    a(f"#define {P}_STREAM_LAST  (1u << {c['stream_header']['last_bit']}u)")
    a(f"#define {P}_STREAM_IMASK 0x{c['stream_header']['index_mask']:02X}u")
    a("")

    # --- uklady pol ---------------------------------------------------------
    def layout(prefix: str, name: str, fields: list[dict], flags: list | None = None,
               flag_prefix: str = "") -> None:
        total = spec_mod.layout_len(fields)
        a(f"#define {P}_{prefix}_LEN {total}u")
        # Uklad z polami dopisanymi w pozniejszej rewizji: dlugosc sprzed nich.
        # Wezel starszej rewizji zwraca dokladnie tyle — odbiorca rozpoznaje
        # go po dlugosci, zamiast brac krotszy uklad za uszkodzony.
        if any(f.get("since") for f in fields):
            base = spec_mod.layout_len(fields, base_only=True)
            a(f"#define {P}_{prefix}_LEN_BASE {base}u  /* bez pol od rewizji "
              f"{', '.join(sorted({f['since'] for f in fields if f.get('since')}))} */")
        # Uklad z polem opcjonalnym (od rewizji 2.2): najkrotsza dopuszczalna
        # dlugosc. Odbiorca przyjmuje kazda od _LEN_MIN do _LEN.
        if any(f.get("optional") for f in fields):
            a(f"#define {P}_{prefix}_LEN_MIN {spec_mod.layout_min_len(fields)}u"
              f"  /* bez pol opcjonalnych */")
        for f in fields:
            a(f"#define {P}_{prefix}_OFF_{f['name']} {f['offset']}u")
        for fl in flags or []:
            cm = f"  /* {fl['desc']} */" if fl.get("desc") else ""
            a(f"#define {P}_{flag_prefix}_{fl['name']} (1u << {fl['bit']}u){cm}")
        a("")

    a("/* ---- Status podsystemow (odpowiedz GET_STATUS) ---- */")
    layout("STATUS", "status", c["status_layout"])
    for fl in c["status_sys_flags"]:
        a(f"#define {P}_STATUS_SYS_{fl['name']} (1u << {fl['bit']}u)  /* {fl['desc']} */")
    for fl in c["status_err_flags"]:
        a(f"#define {P}_STATUS_ERR_{fl['name']} (1u << {fl['bit']}u)  /* {fl['desc']} */")
    a("")

    if "STATUS_EXT" in dev.device.get("capabilities", []):
        a("/* ---- Status rozszerzony (odpowiedz GET_STATUS_EXT) ---- */")
        layout("STATUS_EXT", "status_ext", c["status_ext_layout"])
        for fl in c["status_err2_flags"]:
            a(f"#define {P}_STATUS_ERR2_{fl['name']} (1u << {fl['bit']}u)  /* {fl['desc']} */")
        a("")

    if "COUNTERS" in dev.device.get("capabilities", []):
        a("/* ---- Liczniki diagnostyczne (odpowiedz GET_COUNTERS) ---- */")
        layout("COUNTERS", "counters", c["counters_layout"])

    a("/* ---- Ramka identyfikacyjna (odpowiedz GET_INFO) ---- */")
    layout("INFO", "info", c["info_layout"])
    for fl in c["info_build_flags"]:
        a(f"#define {P}_INFO_FLAG_{fl['name']} (1u << {fl['bit']}u)  /* {fl['desc']} */")
    a("")

    # Uklady ladunkow zdarzen, odpowiedzi READ_AVG i rekordow transferow
    # segmentowanych. Do 2026-09-20 zyly wylacznie jako proza w polach 'desc',
    # wiec firmware powtarzalo je u siebie jako stale — a kazdy odbiorca mogl
    # policzyc inaczej. Emitowane, zeby wezel skladal ramke z tych samych
    # liczb, wedlug ktorych bada go tester.
    # Nazwy wartosci pol wyliczeniowych i bitmapowych. Do 2026-09-23 offsety
    # byly dana maszynowa, ale ZNACZENIE ich zawartosci nadal prozą — firmware
    # obu wezlow musial nazwac u siebie 0/1/2 zrodla CONFIG_CHANGED, czyli
    # dokladnie to powielenie, ktore ADR 0003 mial usunac, tyle ze o poziom
    # nizej. Patrz zgloszenie Z6.
    def field_values(prefix: str, fields: list[dict]) -> None:
        for f in fields:
            bits = f.get("bits")
            if isinstance(bits, list):
                for b in bits:
                    cm = f"  /* {b['desc']} */" if b.get("desc") else ""
                    a(f"#define {P}_{prefix}_{f['name']}_{b['name']} "
                      f"(1u << {b['bit']}u){cm}")
            elif isinstance(bits, str):
                a(f"/* {prefix}_{f['name']}: bitmapa {bits} — znaczenie bitow "
                  f"nalezy do device.yaml */")
            for v in f.get("values") or []:
                cm = f"  /* {v['desc']} */" if v.get("desc") else ""
                a(f"#define {P}_{prefix}_{f['name']}_{v['name']} "
                  f"{v['value']}u{cm}")

    a("/* ---- Uklady ladunkow zdarzen uniwersalnych ---- */")
    # Pola oznaczone w common.yaml jako 'bits: device_specific' dostaja bity
    # dopiero tutaj, z device.yaml — warstwa wspolna nie moze ich nadac, bo
    # zaleza od peryferiow wezla. Patrz DeviceSpec.resolved_event_payloads.
    resolved = dev.resolved_event_payloads()
    for ev_name, fields in (c.get("event_payloads") or {}).items():
        fields = resolved.get(ev_name, fields)
        layout(f"EVT_{ev_name}", ev_name.lower(), fields)
        field_values(f"EVT_{ev_name}", fields)

    if c.get("events_without_payload"):
        names = ", ".join(c["events_without_payload"])
        a(f"/* Zdarzenia bez ladunku: {names} */")
        a("")

    if dev.device_event_payloads:
        a("/* ---- Uklady ladunkow zdarzen wlasnych urzadzenia ---- */")
        for ev_name, fields in dev.device_event_payloads.items():
            layout(f"EVT_{ev_name}", ev_name.lower(), fields)
            field_values(f"EVT_{ev_name}", fields)

    if dev.device_events_without_payload:
        names = ", ".join(dev.device_events_without_payload)
        a(f"/* Zdarzenia wlasne bez ladunku: {names} */")
        a("")

    a("/* ---- Odpowiedz jednoramkowa: ladunek po bajcie statusu ---- */")
    a(f"#define {P}_RESPONSE_MAX_DATA {c['response_max_data']}u")
    a("")

    if c.get("read_avg_layout"):
        a("/* ---- Odpowiedz READ_AVG ---- */")
        layout("READ_AVG", "read_avg", c["read_avg_layout"])

    # Czas: GET_TIME / SET_TIME (pola binarne) i SET_TIME_SYNC (ADR 0007).
    if c.get("time_layout"):
        a("/* ---- Zegar: GET_TIME / SET_TIME (pola BINARNE, nie BCD) ---- */")
        layout("TIME", "time", c["time_layout"])
    if c.get("time_sync_layout"):
        a("/* ---- Wspolna os czasu: ladunek SET_TIME_SYNC ---- */")
        layout("TIME_SYNC", "time_sync", c["time_sync_layout"])
        field_values("TIME_SYNC", c["time_sync_layout"])
        a("")
    ts = c.get("time_sync") or {}
    if ts:
        a("/* ARG ramki SET_TIME_SYNC = adres zrodla; wartosci szczegolne */")
        for s in ts.get("source_arg") or []:
            cm = f"  /* {s['desc']} */" if s.get("desc") else ""
            a(f"#define {P}_TIME_SOURCE_{s['name']} 0x{s['value']:02X}u{cm}")
        for key in ("legacy_min_len", "silence_periods", "valid_s",
                    "follow_up_window_ms"):
            if key in ts:
                a(f"#define {P}_TIME_SYNC_{key.upper()} {int(ts[key])}u")
        a("")

    if "CAL_POINT" in dev.device.get("capabilities", []):
        a("/* ---- CAL_POINT: kalibracja torow liczona w wezle (rewizja 2.2) ---- */")
        layout("CAL_POINT_REQ", "cal_point_request", c["cal_point_request_layout"])
        field_values("CAL_POINT_REQ", c["cal_point_request_layout"])
        layout("CAL_POINT_RESP", "cal_point_response", c["cal_point_response_layout"])
        cc = c.get("cal_coefficients") or {}
        if "pair_expiry_s" in cc:
            a(f"#define {P}_CAL_PAIR_EXPIRY_S {int(cc['pair_expiry_s'])}u")
        a("")

    a("/* ---- Rekordy transferow segmentowanych ---- */")
    a(f"#define {P}_STREAM_MAX_PAYLOAD {c['stream_header']['max_payload']}u")
    for rec_name, fields in (c.get("record_layouts") or {}).items():
        layout(f"REC_{rec_name.upper()}", rec_name, fields)
        size = sum(spec_mod.CTYPE_SIZE[f["ctype"]] * f.get("len", 1)
                   for f in fields)
        per = c["stream_header"]["max_payload"] // size
        a(f"/* Segment miesci {per} rekordow = {size * per} B; konczenie segmentu")
        a(" * na granicy rekordu jest zalecane, patrz common.yaml/stream_header. */")
        a(f"#define {P}_REC_{rec_name.upper()}_PER_SEG {per}u")
        a("")

    a("/* ---- Kodowanie bajtu typu parametru (pole TYPE w param_entry) ---- */")
    a("/* Kolejnosc ZAMROZONA — jedzie na magistrali. */")
    a("")

    a("/* ---- Bity CAPABILITIES ---- */")
    for cap in c["capabilities"]:
        cm = f"  /* {cap['desc']} */" if cap.get("desc") else ""
        a(f"#define {P}_CAP_{cap['name']} (1u << {cap['bit']}u){cm}")
    a("")

    # --- skale --------------------------------------------------------------
    a("/* ---- Skale (wartosc_fizyczna = raw * skala) ---- */")
    for q in dev.quantities:
        a(f"#define {P}_SCALE_{q['name']} {cfloat(q['scale'])}")
    a("")

    # --- limity -------------------------------------------------------------
    if dev.raw.get("quantity_process_limits"):
        a("/* ---- Zakres podstawowy (LPL/UPL) — przekroczenie = WARNING ---- */")
        a("typedef struct {")
        a(f"  uint8_t qty;      /* {p}_quantity_t */")
        a("  int32_t lpl;")
        a("  int32_t upl;")
        a(f"}} {p}_process_limit_t;")
        n = len(dev.raw["quantity_process_limits"])
        a(f"#define {P}_PROCESS_LIMIT_COUNT {n}u")
        a(f"extern const {p}_process_limit_t {p}_process_limits[{P}_PROCESS_LIMIT_COUNT];")
        a("")

    if dev.raw.get("transducer_limits"):
        a("/* ---- Zakres transduktora (LTL/UTL) — przekroczenie = ERROR (odrzucone) ---- */")
        a("typedef struct {")
        a(f"  uint8_t sensor;   /* {p}_sensor_t   */")
        a(f"  uint8_t qty;      /* {p}_quantity_t */")
        a("  int32_t ltl;")
        a("  int32_t utl;")
        a(f"}} {p}_transducer_limit_t;")
        n = len(dev.raw["transducer_limits"])
        a(f"#define {P}_TRANSDUCER_LIMIT_COUNT {n}u")
        a(f"extern const {p}_transducer_limit_t {p}_transducer_limits[{P}_TRANSDUCER_LIMIT_COUNT];")
        a("")

    # --- parametry ----------------------------------------------------------
    params = dev.all_params
    a("/* ---- Identyfikatory parametrow ---- */")
    a("typedef enum {")
    for prm in params:
        a(f"  {P}_PARAM_{prm['name']} = 0x{prm['id']:02X},")
    a(f"}} {p}_param_id_t;")
    a("")
    # Kodowanie jedzie na magistrali w odpowiedzi LIST_PARAMS, wiec jego
    # zrodlem jest common.yaml, a nie kolejnosc literalow w tym pliku.
    # Przestawienie ich tutaj zmienialoby znaczenie bajtu juz wyslanego przez
    # modul zalany.
    a("typedef enum {")
    for t in c["param_type_codes"]:
        a(f"  {P}_PTYPE_{t['name'].upper()} = {t['value']},")
    a(f"}} {p}_ptype_t;")
    a("")
    a(f"typedef enum {{ {P}_ACC_RO = 0, {P}_ACC_RW = 1 }} {p}_access_t;")
    a(f"typedef enum {{ {P}_STORE_RAM = 0, {P}_STORE_NV = 1 }} {p}_storage_t;")
    a("")
    a("/* Flagi parametru. CALIBRATION => zapis blokowany, dopoki CAL_LOCK = 1. */")
    a(f"#define {P}_PFLAG_CALIBRATION (1u << 0u)")
    a(f"#define {P}_PFLAG_MANDATORY   (1u << 1u)")
    a("")
    a("typedef struct {")
    a("  uint8_t id;")
    a(f"  uint8_t type;     /* {p}_ptype_t   */")
    a(f"  uint8_t access;   /* {p}_access_t  */")
    a(f"  uint8_t storage;  /* {p}_storage_t */")
    a(f"  uint8_t flags;    /* {P}_PFLAG_*   */")
    a("  /* Granice i wartosc domyslna w polu int32_t. Interpretacja wg typu:")
    a("   *   u8/u16/u32 - porownywac jako uint32_t (u32 > INT32_MAX ma tu")
    a("   *                wzorzec (int32_t)0x...u, czyli wartosc ujemna),")
    a("   *   i16/i32    - ze znakiem,")
    a("   *   f32        - wzorzec bitowy float (memcpy). */")
    a("  int32_t min;")
    a("  int32_t max;")
    a("  int32_t def;")
    a(f"}} {p}_param_desc_t;")
    a("")
    a(f"#define {P}_PARAM_COUNT {len(params)}u")
    a(f"extern const {p}_param_desc_t {p}_param_table[{P}_PARAM_COUNT];")
    a("")
    if dev.sensors:
        a(f"#define {P}_SENSOR_COUNT {len(dev.sensors)}u")
        a(f"extern const uint8_t {p}_sensor_ids[{P}_SENSOR_COUNT];")
        a("")
    if dev.telemetry:
        a(f"#define {P}_CHANNEL_COUNT {len(dev.telemetry)}u")
        a(f"extern const uint8_t {p}_channel_ids[{P}_CHANNEL_COUNT];")
        a("")
    if dev.calibration_channels:
        a("/* Tory kalibrowane przez CAL_POINT: y = C1 * y_nom + C0 (ADR 0010). */")
        a("typedef struct {")
        a("  uint8_t qty;      /* id wielkosci = ARG komendy CAL_POINT */")
        a("  uint8_t c0_id;    /* parametr C0, f32, jednostka SI wielkosci */")
        a("  uint8_t c1_id;    /* parametr C1, f32, bez wymiaru */")
        a("  float   scale;    /* jednostka SI na jednostke wielkosci (rejestr) */")
        a(f"}} {p}_cal_channel_t;")
        a(f"#define {P}_CAL_CHANNEL_COUNT {len(dev.calibration_channels)}u")
        a(f"extern const {p}_cal_channel_t {p}_cal_channels[{P}_CAL_CHANNEL_COUNT];")
        a("")

    a("#ifdef __cplusplus")
    a("}")
    a("#endif")
    a("#endif /* PROTOCOL_GEN_H */")
    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- #
#  Zrodlo C
# --------------------------------------------------------------------------- #
def gen_c(dev: spec_mod.DeviceSpec) -> str:
    out = [banner(dev, "c"), '#include "protocol_gen.h"', ""]
    a = out.append

    params = dev.all_params
    a(f"const {p}_param_desc_t {p}_param_table[{P}_PARAM_COUNT] = {{")
    for prm in params:
        flags = []
        if prm.get("calibration"):
            flags.append(f"{P}_PFLAG_CALIBRATION")
        if prm.get("mandatory"):
            flags.append(f"{P}_PFLAG_MANDATORY")
        fl = " | ".join(flags) if flags else "0"
        desc = " ".join(str(prm.get("desc", "")).split())
        a(f"  {{ {P}_PARAM_{prm['name']}, {P}_PTYPE_{prm['type'].upper()}, "
          f"{P}_ACC_{prm['access'].upper()}, {P}_STORE_{prm['storage'].upper()}, {fl}, "
          f"{param_c(prm, 'min')}, {param_c(prm, 'max')}, {param_c(prm, 'default')} }},"
          + (f"  /* {desc} */" if desc else ""))
    a("};")
    a("")

    if dev.sensors:
        ids = ", ".join(f"{P}_SENSOR_{s['name']}" for s in dev.sensors)
        a(f"const uint8_t {p}_sensor_ids[{P}_SENSOR_COUNT] = {{ {ids} }};")
        a("")
    if dev.telemetry:
        ids = ", ".join(f"{P}_CH_{q['name']}" for q in dev.telemetry)
        a(f"const uint8_t {p}_channel_ids[{P}_CHANNEL_COUNT] = {{ {ids} }};")
        a("")
    if dev.calibration_channels:
        a(f"const {p}_cal_channel_t {p}_cal_channels[{P}_CAL_CHANNEL_COUNT] = {{")
        for cc in dev.calibration_channels:
            q = cc["quantity"]
            a(f"  {{ 0x{q['id']:02X}u /* {q['name']} */, {P}_PARAM_{cc['c0']}, "
              f"{P}_PARAM_{cc['c1']}, {cfloat(q['scale'])} }},")
        a("};")
        a("")

    scales = {q["name"]: q["scale"] for q in dev.quantities}

    if dev.raw.get("quantity_process_limits"):
        a(f"const {p}_process_limit_t {p}_process_limits[{P}_PROCESS_LIMIT_COUNT] = {{")
        for lim in dev.raw["quantity_process_limits"]:
            sc = scales[lim["qty"]]
            a(f"  {{ {P}_QTY_{lim['qty']}, {to_raw(lim['lpl'], sc)}, {to_raw(lim['upl'], sc)} }},"
              f"  /* {lim['lpl']} .. {lim['upl']} */")
        a("};")
        a("")

    if dev.raw.get("transducer_limits"):
        a(f"const {p}_transducer_limit_t {p}_transducer_limits[{P}_TRANSDUCER_LIMIT_COUNT] = {{")
        for lim in dev.raw["transducer_limits"]:
            sc = scales[lim["qty"]]
            a(f"  {{ {P}_SENSOR_{lim['sensor']}, {P}_QTY_{lim['qty']}, "
              f"{to_raw(lim['ltl'], sc)}, {to_raw(lim['utl'], sc)} }},"
              f"  /* {lim['ltl']} .. {lim['utl']} */")
        a("};")
        a("")

    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- #
#  Modul Python
# --------------------------------------------------------------------------- #
def gen_py(dev: spec_mod.DeviceSpec) -> str:
    b, c = dev.base, dev.base.common
    info = dev.raw["info"]
    out = [banner(dev, "py"), "from __future__ import annotations", "import enum",
           "import struct", "from dataclasses import dataclass", ""]
    a = out.append

    a(f"PROFILE_VERSION = {b.profile_version}")
    a(f"PROTO_VERSION = {b.proto_version}")
    a(f'STANDARD_REVISION = "{b.revision}"')
    a(f'COMMON_BASE_HASH = "{b.base_hash}"')
    a(f"DEVICE_TYPE = 0x{dev.device_type:04X}")
    a(f'DEVICE_NAME = "{dev.name}"')
    a(f"FW_VERSION_MAJOR = {info['fw_version_major']}")
    a(f"FW_VERSION_MINOR = {info['fw_version_minor']}")
    a(f"HW_VERSION_MAJOR = {info['hw_version_major']}")
    a(f"HW_VERSION_MINOR = {info['hw_version_minor']}")
    a(f"BUILD_REVISION = {info['build_revision']}")
    a(f"CAPABILITIES = 0x{dev.capabilities_mask:08X}")
    can = c["meta"]["can"]
    a(f"CAN_BITRATE = {can['bitrate']}")
    a(f"CAN_ID_BITS = {can['id_bits']}")
    a(f"CAN_MAX_DLC = {can['max_dlc']}")
    a("")
    a(f"NODE_BROADCAST = 0x{c['nodes']['broadcast']:02X}")
    a(f"NODE_UNCONFIGURED = 0x{c['nodes']['unconfigured']:02X}")
    a(f"NODE_HOST = 0x{c['nodes']['host']:02X}")
    a(f"NODE_DEFAULT = 0x{int(dev.device['node_default']):02X}")
    a("")

    a("# ---- Uklad 29-bitowego identyfikatora ----")
    for f in c["id_layout"]:
        a(f"{f['name']}_SHIFT = {f['shift']}")
        a(f"{f['name']}_MASK = 0x{(1 << f['bits']) - 1:02X}")
    a("")
    a("def id_pack(func: int, node: int, obj: int, arg: int) -> int:")
    a("    return (((func & FUNC_MASK) << FUNC_SHIFT) | ((node & NODE_MASK) << NODE_SHIFT)")
    a("            | ((obj & OBJ_MASK) << OBJ_SHIFT) | ((arg & ARG_MASK) << ARG_SHIFT))")
    a("")
    a("def id_unpack(ident: int) -> tuple[int, int, int, int]:")
    a("    return ((ident >> FUNC_SHIFT) & FUNC_MASK, (ident >> NODE_SHIFT) & NODE_MASK,")
    a("            (ident >> OBJ_SHIFT) & OBJ_MASK, (ident >> ARG_SHIFT) & ARG_MASK)")
    a("")

    def pyenum(name: str, entries: list[tuple[str, int]], doc: str = "") -> None:
        a(f"class {name}(enum.IntEnum):")
        if doc:
            a(f'    """{doc}"""')
        for k, v in entries:
            a(f"    {k} = 0x{v:02X}")
        a("")

    pyenum("Func", [(f["name"], f["value"]) for f in c["functions"]],
           "Klasy komunikatow; mniejsza wartosc = wyzszy priorytet.")
    if dev.telemetry:
        pyenum("Channel", [(q["name"], q["id"]) for q in dev.telemetry],
               "Kanaly telemetrii — id z globalnego rejestru wielkosci.")
    if dev.sensors:
        pyenum("Sensor", [(s["name"], s["id"]) for s in dev.sensors])
    if dev.quantities:
        pyenum("Quantity", [(q["name"], q["id"]) for q in dev.quantities])
    pyenum("ReqOp", [(o["name"], o["value"]) for o in dev.all_opcodes])
    pyenum("Status", [(s["name"], s["value"]) for s in c["status_codes"]])
    pyenum("EventSrc", [(s["name"], s["value"]) for s in c["event_sources"]],
           "Zrodla zdarzen (pole OBJ przy FUNC=EVENT); pozostale wartosci to id czujnika.")
    # Nazwa EventCode, nie Event — kodek ma dataclasse Event na zdekodowane
    # zdarzenie i kolizja nazw byla juz zrodlem pomylek.
    pyenum("EventCode", [(e["name"], e["value"]) for e in dev.all_events])
    pyenum("ReadingStatus", [(s["name"], s["value"]) for s in c["reading_status_codes"]])
    pyenum("SensorStatus", [(s["name"], s["value"]) for s in c["sensor_status_codes"]])
    pyenum("Capability", [(cp["name"], 1 << cp["bit"]) for cp in c["capabilities"]],
           "Bitmapa zglaszana w GET_INFO / GET_CAPABILITIES.")

    a("# ---- Bajty zabezpieczajace komend destrukcyjnych ----")
    a("GUARD = {")
    for op in dev.all_opcodes:
        if "guard" in op:
            a(f"    ReqOp.{op['name']}: 0x{op['guard']:02X},")
    a("}")
    a("")

    a("# ---- Uklad pola danych ramki TELEMETRY ----")
    for f in c["telemetry_payload"]:
        a(f"TLM_OFF_{f['name'].upper()} = {f['offset']}")
    for f in c["telemetry_flags"]:
        a(f"TLM_FLAG_{f['name']} = 1 << {f['bit']}")
    src = c["telemetry_source_count"]
    a(f"TLM_SRC_SHIFT = {src['shift']}")
    a(f"TLM_SRC_MASK = 0x{src['mask']:02X}")
    a("")
    a(f"STREAM_LAST = 1 << {c['stream_header']['last_bit']}")
    a(f"STREAM_IMASK = 0x{c['stream_header']['index_mask']:02X}")
    a(f"STREAM_MAX_PAYLOAD = {c['stream_header']['max_payload']}")
    a(f"RESPONSE_MAX_DATA = {c['response_max_data']}")
    a("")

    # Uklady ladunkow zdarzen i rekordow — jako dane, zeby host nie musial
    # parsowac ich z opisu slownego.
    def emit_map(name: str, source: dict) -> None:
        a(f"{name} = {{")
        for key, fields in source.items():
            total = sum(spec_mod.CTYPE_SIZE[f["ctype"]] * f.get("len", 1)
                        for f in fields)
            entries = ", ".join(
                f"({f['name']!r}, {f['offset']}, {f['ctype']!r})" for f in fields)
            meanings = {}
            for f in fields:
                if isinstance(f.get("bits"), list):
                    meanings[f["name"]] = {"bits": {b["name"]: b["bit"]
                                                    for b in f["bits"]}}
                elif f.get("values"):
                    meanings[f["name"]] = {"values": {v["name"]: v["value"]
                                                      for v in f["values"]}}
            a(f"    {key!r}: {{'len': {total}, 'fields': [{entries}], "
              f"'meanings': {meanings!r}}},")
        a("}")
        a("")

    emit_map("EVENT_PAYLOADS", dev.resolved_event_payloads())
    a(f"EVENTS_WITHOUT_PAYLOAD = "
      f"{list(c.get('events_without_payload') or []) + list(dev.device_events_without_payload)!r}")
    a("")
    emit_map("RECORD_LAYOUTS", c.get("record_layouts") or {})
    a("RECORD_OF_OPCODE = {")
    for o in c["universal_opcodes"] + c["common_practice_opcodes"]:
        if o.get("record"):
            a(f"    0x{o['value']:02X}: {o['record']!r},   # {o['name']}")
    a("}")
    a("")
    a("PARAM_TYPE_CODES = {"
      + ", ".join(f"{t['value']}: {t['name']!r}" for t in c["param_type_codes"])
      + "}")
    a("")

    for label, key, flagsets in (
        ("STATUS", "status_layout", [("SYS", "status_sys_flags"), ("ERR", "status_err_flags")]),
        ("STATUS_EXT", "status_ext_layout", [("ERR2", "status_err2_flags")]),
        ("COUNTERS", "counters_layout", []),
        ("INFO", "info_layout", [("FLAG", "info_build_flags")]),
        ("READ_AVG", "read_avg_layout", []),
        ("TIME", "time_layout", []),
        ("TIME_SYNC", "time_sync_layout", []),
        ("CAL_POINT_REQ", "cal_point_request_layout", []),
        ("CAL_POINT_RESP", "cal_point_response_layout", []),
    ):
        fields = c.get(key)
        if not fields:
            continue
        a(f"{label}_LEN = {spec_mod.layout_len(fields)}")
        if any(f.get("since") for f in fields):
            a(f"{label}_LEN_BASE = {spec_mod.layout_len(fields, base_only=True)}")
        if any(f.get("optional") for f in fields):
            a(f"{label}_LEN_MIN = {spec_mod.layout_min_len(fields)}")
        for f in fields:
            a(f"{label}_OFF_{f['name']} = {f['offset']}")
        for prefix, fkey in flagsets:
            for fl in c.get(fkey, []):
                a(f"{label}_{prefix}_{fl['name']} = 1 << {fl['bit']}")
        a("")

    # Flagi jako IntFlag — czytelniejsze niz luzne stale przy dekodowaniu statusu.
    # Wraz z mapami opisow: interfejs uzytkownika pokazuje znaczenie flagi, a
    # opis pochodzi z tego samego zrodla co sama flaga, wiec nie moze sie z nia
    # rozjechac.
    for f in c.get("time_sync_layout") or []:
        for bt in f.get("bits") if isinstance(f.get("bits"), list) else []:
            a(f"TIME_SYNC_{f['name']}_{bt['name']} = 1 << {bt['bit']}")
    ts = c.get("time_sync") or {}
    for s in ts.get("source_arg") or []:
        a(f"TIME_SOURCE_{s['name']} = 0x{s['value']:02X}")
    for key in ("legacy_min_len", "silence_periods", "valid_s", "follow_up_window_ms"):
        if key in ts:
            a(f"TIME_SYNC_{key.upper()} = {int(ts[key])}")
    a("")
    a("# Tory kalibrowane przez CAL_POINT (rewizja 2.2): id wielkosci -> (C0, C1).")
    a("CAL_CHANNELS = {")
    for cc in dev.calibration_channels:
        q = cc["quantity"]
        a(f"    0x{q['id']:02X}: ({cc['c0']!r}, {cc['c1']!r}),   # {q['name']}")
    a("}")
    a("")
    a("# Status kazdego numeru zakresu bootloadera (ADR 0006).")
    a("BOOTLOADER_OPCODES = {")
    for o in c.get("bootloader_opcodes") or []:
        a(f"    0x{o['value']:02X}: ({o.get('name')!r}, {o['status']!r}),")
    a("}")
    a("")

    for cls, fkey, desc_name in (
        ("StatusSys",  "status_sys_flags",  "STATUS_SYS_DESC"),
        ("StatusErr",  "status_err_flags",  "STATUS_ERR_DESC"),
        ("StatusErr2", "status_err2_flags", "STATUS_ERR2_DESC"),
        ("InfoFlags",  "info_build_flags",  "INFO_FLAGS_DESC"),
    ):
        flags = c.get(fkey)
        if not flags:
            continue
        a(f"class {cls}(enum.IntFlag):")
        for fl in flags:
            a(f"    {fl['name']} = 1 << {fl['bit']}")
        a("")
        a(f"{desc_name} = {{")
        for fl in flags:
            d = " ".join(str(fl.get("desc", fl["name"])).split()).replace("'", "\\'")
            a(f"    {cls}.{fl['name']}: '{d}',")
        a("}")
        a("")

    a("# ---- Skale (wartosc_fizyczna = raw * skala) ----")
    a("SCALES = {")
    for q in dev.quantities:
        a(f"    0x{q['id']:02X}: {float(q['scale'])!r},  # {q['name']} [{q['unit']}]")
    a("}")
    a("")
    a("UNITS = {")
    for q in dev.quantities:
        a(f"    0x{q['id']:02X}: {q['unit']!r},")
    a("}")
    a("")
    a("def scale_of(qty: int) -> float:")
    a("    return SCALES.get(int(qty), 1.0)")
    a("")
    a("def unit_of(qty: int) -> str:")
    a("    return UNITS.get(int(qty), '?')")
    a("")

    a("def telemetry_unpack(data: bytes) -> dict:")
    a('    """Rozpakowuje pole danych ramki TELEMETRY (8 B)."""')
    a("    buf = bytes(data).ljust(8, b'\\x00')")
    a("    flags = buf[TLM_OFF_FLAGS]")
    a("    return {")
    a("        'seq': buf[TLM_OFF_SEQ],")
    a("        'flags': flags,")
    a("        'value': int.from_bytes(buf[TLM_OFF_VALUE:TLM_OFF_VALUE + 4], 'little', signed=True),")
    a("        'qual': int.from_bytes(buf[TLM_OFF_QUAL:TLM_OFF_QUAL + 2], 'little'),")
    a("        'valid': bool(flags & TLM_FLAG_VALID),")
    a("        'clamped': bool(flags & TLM_FLAG_CLAMPED),")
    a("        'range_warn': bool(flags & TLM_FLAG_RANGE_WARN),")
    a("        'range_err_dropped': bool(flags & TLM_FLAG_RANGE_ERR_DROPPED),")
    a("        'n_sensors': (flags >> TLM_SRC_SHIFT) & TLM_SRC_MASK,")
    a("    }")
    a("")
    a("def telemetry_pack(seq: int, value: int, n_sensors: int = 0, valid: bool = True,")
    a("                   clamped: bool = False, range_warn: bool = False,")
    a("                   range_err_dropped: bool = False, qual: int = 0) -> bytes:")
    a('    """Buduje pole danych ramki TELEMETRY (8 B). Uzywane przez symulatory."""')
    a("    flags = ((n_sensors & TLM_SRC_MASK) << TLM_SRC_SHIFT)")
    a("    if valid:             flags |= TLM_FLAG_VALID")
    a("    if clamped:           flags |= TLM_FLAG_CLAMPED")
    a("    if range_warn:        flags |= TLM_FLAG_RANGE_WARN")
    a("    if range_err_dropped: flags |= TLM_FLAG_RANGE_ERR_DROPPED")
    a("    return (bytes([seq & 0xFF, flags & 0xFF])")
    a("            + int(value).to_bytes(4, 'little', signed=True)")
    a("            + int(qual).to_bytes(2, 'little'))")
    a("")

    a("@dataclass(frozen=True)")
    a("class ParamDesc:")
    a("    id: int")
    a("    name: str")
    a("    type: str")
    a("    access: str")
    a("    storage: str")
    a("    min: float")
    a("    max: float")
    a("    default: float")
    a("    unit: str")
    a("    calibration: bool")
    a("    desc: str")
    a("")
    a("    @property")
    a("    def struct_fmt(self) -> str:")
    a('        """Format struct dla wartosci tego parametru (little-endian)."""')
    a("        return '<' + PY_STRUCT[self.type]")
    a("")
    a("    @property")
    a("    def size(self) -> int:")
    a('        """Rozmiar wartosci w bajtach."""')
    a("        return struct.calcsize(self.struct_fmt)")
    a("")
    a("PARAMS: list[ParamDesc] = [")
    for prm in dev.all_params:
        desc = " ".join(str(prm.get("desc", "")).split()).replace("'", "\\'")
        a(f"    ParamDesc(0x{prm['id']:02X}, {prm['name']!r}, {prm['type']!r}, "
          f"{prm['access']!r}, {prm['storage']!r}, {param_py(prm, 'min')}, "
          f"{param_py(prm, 'max')}, {param_py(prm, 'default')}, {prm.get('unit', '-')!r}, "
          f"{bool(prm.get('calibration'))}, '{desc}'),")
    a("]")
    a("PARAM_BY_ID = {p.id: p for p in PARAMS}")
    a("PARAM_BY_NAME = {p.name: p for p in PARAMS}")
    a("")
    a("PY_STRUCT = {'u8': 'B', 'u16': 'H', 'u32': 'I', 'i16': 'h', 'i32': 'i', 'f32': 'f'}")
    a("")
    a("def pack_param(p: ParamDesc, value) -> bytes:")
    a("    fmt = '<' + PY_STRUCT[p.type]")
    a("    return struct.pack(fmt, float(value) if p.type == 'f32' else int(value))")
    a("")
    a("def unpack_param(p: ParamDesc, data: bytes):")
    a("    fmt = '<' + PY_STRUCT[p.type]")
    a("    return struct.unpack(fmt, data[:struct.calcsize(fmt)])[0]")
    a("")

    if dev.sensors:
        a("SENSOR_IDS = [" + ", ".join(f"0x{s['id']:02X}" for s in dev.sensors) + "]")
        a("SENSOR_NAMES = {" + ", ".join(f"0x{s['id']:02X}: {s['name']!r}"
                                         for s in dev.sensors) + "}")
        a("")
    if dev.telemetry:
        a("CHANNEL_IDS = [" + ", ".join(f"0x{q['id']:02X}" for q in dev.telemetry) + "]")
        a("")

    if dev.raw.get("quantity_process_limits"):
        a("QUANTITY_PROCESS_LIMITS = {")
        for lim in dev.raw["quantity_process_limits"]:
            q = b.quantities[lim["qty"]]
            a(f"    0x{q['id']:02X}: ({to_raw(lim['lpl'], q['scale'])}, "
              f"{to_raw(lim['upl'], q['scale'])}),  # {lim['qty']}")
        a("}")
        a("")
    if dev.raw.get("transducer_limits"):
        a("TRANSDUCER_LIMITS = {")
        for lim in dev.raw["transducer_limits"]:
            q = b.quantities[lim["qty"]]
            s = b.sensors[lim["sensor"]]
            a(f"    (0x{s['id']:02X}, 0x{q['id']:02X}): "
              f"({to_raw(lim['ltl'], q['scale'])}, {to_raw(lim['utl'], q['scale'])}),"
              f"  # {lim['sensor']}/{lim['qty']}")
        a("}")
        a("")

    # Mapy zgodnosci wstecznej — host musi umiec zdekodowac wezly w profilach 0/1.
    a("# ---- Zgodnosc wsteczna: jak dekodowac wezly sprzed ujednolicenia ----")
    a("# Profil rozpoznaje sie po dlugosci odpowiedzi GET_INFO:")
    a("#   4 B -> profil 0,  21 B -> profil 1,  28 B -> profil 2")
    a("LEGACY_OPCODES = {")
    for m in c["legacy_opcode_map"]:
        a(f"    ({m['profile']}, {m['device']!r}, 0x{m['value']:02X}): "
          f"({m['name']!r}, 0x{m['moved_to']:02X}),")
    a("}")
    a("LEGACY_EVENTS = {")
    for m in c["legacy_event_map"]:
        a(f"    ({m['profile']}, {m['device']!r}, 0x{m['value']:02X}): "
          f"({m['name']!r}, 0x{m['moved_to']:02X}),")
    a("}")
    a("RETIRED_OPCODES = [" + ", ".join(f"0x{r['value']:02X}"
                                        for r in c["retired_opcodes"]) + "]")
    a("RETIRED_EVENTS = [" + ", ".join(f"0x{r['value']:02X}"
                                       for r in c["retired_events"]) + "]")
    a("")

    return "\n".join(out) + "\n"


# --------------------------------------------------------------------------- #
def main() -> int:
    check_only = "--check" in sys.argv
    args = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not args:
        print(__doc__)
        return 2

    base = spec_mod.load_common()
    rc = 0
    for arg in args:
        device_yaml = pathlib.Path(arg).resolve()
        dev = spec_mod.load_device(device_yaml, base)
        repo_root = device_yaml.parent.parent

        targets = {
            "h": (repo_root / dev.raw["outputs"]["h"], gen_h(dev)),
            "c": (repo_root / dev.raw["outputs"]["c"], gen_c(dev)),
            "py": (repo_root / dev.raw["outputs"]["py"], gen_py(dev)),
        }

        print(f"\n{dev.name}  (profil {base.profile_version}, baza {base.base_hash})")
        for kind, (path, text) in targets.items():
            existing = path.read_text(encoding="utf-8") if path.is_file() else None
            same = existing is not None and existing.replace("\r\n", "\n") == text
            if check_only:
                mark = "aktualny" if same else "ROZNI SIE"
                print(f"  [{mark:>9}] {path.relative_to(repo_root)}")
                if not same:
                    rc = 1
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
                print(f"  [{'bez zmian' if same else '   zapisano'}] "
                      f"{path.relative_to(repo_root)}  ({len(text)} B)")
    return rc


if __name__ == "__main__":
    sys.exit(main())
