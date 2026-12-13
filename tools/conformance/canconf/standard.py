"""
Model standardu — wczytywany z YAML-a w czasie dzialania.

Tester NIE ma wlasnej kopii protokolu. Wszystko, wedlug czego ocenia wezel,
pochodzi z:

    protocol/common.yaml          warstwa uniwersalna i powszechnej praktyki
    protocol/registry/*.yaml      wielkosci, czujniki, typy urzadzen, adresy,
                                  zakresy przestrzeni nazw
    host/python/mpcan/universal   kodek zbudowany z powyzszych, niezalezny od
                                  typu urzadzenia

Powod jest ten sam, dla ktorego istnieje samo CanBusCommon: trzy kopie kodeka
zdazyly sie juz rozjechac mimo naglowka "NIE EDYTOWAC RECZNIE". Tester z
wkompilowana tablica komend bylby czwarta kopia — i w dodatku taka, ktora orzeka
o zgodnosci, wiec jej rozjazd ze standardem produkowalby falszywe werdykty w obie
strony.

Skutek praktyczny: dopisanie komendy albo wielkosci do YAML-a rozszerza zakres
testu bez zmiany kodu testera, a kazdy raport niesie `base_hash` warstwy
wspolnej, wedlug ktorej powstal.
"""
from __future__ import annotations

import pathlib
import sys
from dataclasses import dataclass, field

from .verdict import Level


def _find_root() -> pathlib.Path:
    """Korzen repozytorium CanBusCommon.

    tools/conformance/canconf/standard.py -> parents[3] == korzen repo.
    Szukanie po znaczniku, a nie po samej liczbie poziomow, zeby przeniesienie
    katalogu konczylo sie czytelnym bledem zamiast wczytaniem czegos innego.
    """
    here = pathlib.Path(__file__).resolve()
    for candidate in here.parents:
        if (candidate / "protocol" / "common.yaml").is_file():
            return candidate
    raise SystemExit(
        "Nie odnaleziono korzenia CanBusCommon (pliku protocol/common.yaml).\n"
        "Tester musi pracowac wewnatrz repozytorium wspolnej bazy — standard "
        "jest wczytywany z YAML-a, nie wkompilowany.")


ROOT = _find_root()

for _p in (ROOT / "protocol", ROOT / "host" / "python"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import spec as _spec                                        # noqa: E402
from mpcan.codec import Codec, StreamAssembler, StreamFrame  # noqa: E402
from mpcan.frame import Frame                               # noqa: E402
from mpcan.transport import VirtualBus                      # noqa: E402
from mpcan.universal import protocol as proto               # noqa: E402
from mpcan import profile as profile_mod                    # noqa: E402

# Re-eksport calej powierzchni mpcan. Ten modul jest jedynym miejscem, ktore
# ustawia sys.path pod wspolna baze, wiec pozostale moduly testera siegaja po
# kodek przez niego — inaczej kolejnosc importow decydowalaby o tym, czy
# program w ogole wstanie.
__all__ = ["ROOT", "Standard", "load", "Codec", "StreamAssembler", "StreamFrame",
           "Frame", "VirtualBus", "proto", "profile_mod"]


# --------------------------------------------------------------------------- #
#  Polityka sondowania opcode'ow
# --------------------------------------------------------------------------- #
#  Tester ustala, ktore komendy wezel obsluguje, wysylajac je z PUSTYM ladunkiem
#  i patrzac, czy odpowiedzia jest ERR_UNKNOWN_CMD. Dla wiekszosci komend jest
#  to zabieg bez skutkow ubocznych, ale nie dla wszystkich — i ta roznica jest
#  tu zapisana jawnie, zamiast wynikac z kolejnosci instrukcji w kodzie.
#
#  Kluczowa obserwacja: bajt zabezpieczajacy czyni sonde BEZPIECZNA. Komenda
#  chroniona guardem, wywolana bez niego, MUSI odpowiedziec ERR_BAD_PARAM —
#  i wlasnie ta odpowiedz dowodzi, ze komenda istnieje, nie wykonujac jej.
#  Odpowiedz ERR_UNKNOWN_CMD dowodzi, ze jej nie ma. Sonda rozstrzyga obecnosc
#  RESET-u, wejscia w bootloader i przywrocenia ustawien fabrycznych, nie
#  resetujac, nie wchodzac w bootloader i nie kasujac kalibracji.
#
#  Poziom przypisany komendzie wynika z tego, co sie stanie, gdy wezel OKAZE SIE
#  NIEZGODNY i sonde mimo wszystko wykona:
#     odwracalne zasilaniem      -> READONLY  (RESET, ENTER_BOOTLOADER)
#     odwracalne przez tester    -> WRITE     (CLEAR_COUNTERS, SELF_TEST)
#     nieodwracalne              -> WRITE/FULL z jawna flaga (LOAD_DEFAULTS,
#                                   SAVE_CONFIG)
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class ProbePolicy:
    level: Level
    note: str


PROBE_POLICY: dict = {
    # --- czysty odczyt ------------------------------------------------------
    "PING": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "GET_INFO": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "READ_AVG": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "READ_SENSOR": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "READ_PARAM": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "LIST_SENSORS": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "GET_TIME": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "GET_STATUS": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "GET_CAPABILITIES": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "LIST_PARAMS": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "LIST_CHANNELS": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "GET_COUNTERS": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    "GET_STATUS_EXT": ProbePolicy(Level.READONLY, "odczyt bez skutkow ubocznych"),
    # --- zapis odrzucany z powodu braku danych ------------------------------
    "WRITE_PARAM": ProbePolicy(
        Level.READONLY,
        "pusty ladunek nie niesie wartosci do zapisania — wezel musi odrzucic"),
    "CAL_POINT": ProbePolicy(
        Level.READONLY,
        "pusty ladunek (wymagane 5 B) — wezel musi odrzucic kodem "
        "ERR_BAD_PARAM, zanim sprawdzi cokolwiek innego (rewizja 2.2)"),
    "SET_TIME": ProbePolicy(
        Level.READONLY,
        "pusty ladunek nie niesie chwili do ustawienia — wezel musi odrzucic"),
    # --- chronione bajtem zabezpieczajacym ----------------------------------
    "RESET": ProbePolicy(
        Level.READONLY,
        "brak bajtu 0xA5 wymusza odmowe; skutek ewentualnego wykonania "
        "(restart) cofa sie sam"),
    "ENTER_BOOTLOADER": ProbePolicy(
        Level.READONLY,
        "brak bajtu 0xB0 wymusza odmowe; skutek ewentualnego wykonania "
        "(bootloader) cofa sie zdjeciem zasilania"),
    "LOAD_DEFAULTS": ProbePolicy(
        Level.WRITE,
        "brak bajtu 0x5A wymusza odmowe, ale skutek ewentualnego wykonania — "
        "utrata kalibracji — jest nieodwracalny"),
    # --- wykonywane natychmiast, bez ochrony --------------------------------
    "SAVE_CONFIG": ProbePolicy(
        Level.FULL,
        "brak bajtu zabezpieczajacego: sonda JEST wykonaniem zapisu do pamieci "
        "nieulotnej"),
    "SELF_TEST": ProbePolicy(
        Level.WRITE,
        "brak bajtu zabezpieczajacego: sonda JEST uruchomieniem autotestu, "
        "ktory moze wstrzymac pomiary"),
    "CLEAR_COUNTERS": ProbePolicy(
        Level.WRITE,
        "brak bajtu zabezpieczajacego: sonda JEST wyzerowaniem licznikow"),
    # --- nieodpowiadajace ----------------------------------------------------
    "SET_TIME_SYNC": ProbePolicy(
        Level.FULL,
        "komenda rozgloszeniowa bez odpowiedzi — obecnosci nie da sie ustalic "
        "sonda, a wyslanie ustawia zegar wszystkim wezlom magistrali"),
}

# --------------------------------------------------------------------------- #
#  Pokrycie bitow CAPABILITIES
# --------------------------------------------------------------------------- #
#  Ktora komenda dowodzi ktorej zdolnosci — to jest w common.yaml (pole
#  `capability:` przy komendach uniwersalnych od rewizji 2.1, przy komendach
#  powszechnej praktyki od poczatku). Tester czyta je stamtad: do rewizji 2.0
#  przypisanie komend uniwersalnych bylo tu tablica pisana z reki, jedynym
#  miejscem, w ktorym tester wiedzial o standardzie cos, czego nie bylo
#  w YAML-u.
#
#  Ponizej zostaje WYLACZNIE to, czego YAML nie mowi: jak rozstrzygnac
#  zdolnosc bez komendy (parametr, obserwacja bierna) i dlaczego czasem sie
#  nie da. Kolejnosc sond wynika z kolejnosci w YAML-u; komendy bez odpowiedzi
#  (SET_TIME_SYNC) nie sa sondowane, bo brak odpowiedzi niczego nie dowodzi.
# --------------------------------------------------------------------------- #
@dataclass(frozen=True)
class CapCoverage:
    capability: str
    opcodes: tuple = ()          # komendy, ktorych obecnosc dowodzi capability
    param_ids: tuple = ()        # parametry, ktorych obecnosc dowodzi capability
    passive: str = ""            # obserwacja pasywna, gdy sondy nie ma
    undetectable: str = ""       # powod, dla ktorego nie da sie rozstrzygnac


_COVERAGE_NOTES = [
    CapCoverage("TELEMETRY", passive="ramki TELEMETRY z adresu wezla"),
    CapCoverage("PARAMS_NV",
                undetectable="SAVE_CONFIG nie ma bajtu zabezpieczajacego, wiec "
                             "sondy nie da sie wykonac bez zapisu; LOAD_DEFAULTS "
                             "sonduje sie dopiero na poziomie zapisu"),
    CapCoverage("TIME_SYNC",
                undetectable="komenda rozgloszeniowa bez odpowiedzi — brak "
                             "obserwowalnego objawu obslugi"),
    CapCoverage("CAL_LOCK", param_ids=(0x09,)),
    CapCoverage("RANGE_LIMITS",
                passive="status odczytu rozny od OK albo flagi zakresu "
                        "w telemetrii",
                undetectable="brak objawu nie dowodzi braku funkcji — wszystkie "
                             "odczyty moga byc w zakresie"),
    CapCoverage("ADDR_CONFLICT_DETECT",
                undetectable="objawem jest zdarzenie ADDR_CONFLICT, ktorego "
                             "wywolanie wymagaloby drugiego wezla o tym samym "
                             "adresie"),
    CapCoverage("STATUS_EXT", opcodes=("GET_STATUS_EXT",)),
    CapCoverage("SENSOR_FUSION",
                passive="liczba zrodel > 1 w ladunku telemetrii",
                undetectable="wezel z jednym czujnikiem na kanal nie da objawu"),
    CapCoverage("OUTPUTS", undetectable="funkcja device-specific"),
    CapCoverage("DISPLAY", undetectable="funkcja device-specific"),
    CapCoverage("GNSS", undetectable="funkcja device-specific"),
    CapCoverage("RADIOMETRY", undetectable="funkcja device-specific"),
    CapCoverage("LIGHTNING", undetectable="funkcja device-specific"),
    CapCoverage("TIME_SOURCE", param_ids=(0x0B,),
                passive="rozgloszenia SET_TIME_SYNC z ARG rownym adresowi wezla "
                        "(kontrole SYN)"),
    CapCoverage("TIME_SYNC_PRECISE",
                undetectable="odbior synchronizacji precyzyjnej nie ma objawu "
                             "na magistrali; zdolnosc ma status provisional"),
]


def _build_coverage(common: dict) -> list:
    """Pokrycie zdolnosci: komendy z YAML-a + uwagi z _COVERAGE_NOTES."""
    notes = {n.capability: n for n in _COVERAGE_NOTES}
    ops: dict = {}
    for entry in list(common["universal_opcodes"]) + list(common["common_practice_opcodes"]):
        cap = entry.get("capability")
        # Sonda komendy poziomu FULL (SAVE_CONFIG) JEST jej wykonaniem — nie
        # nadaje sie na dowod obecnosci zdolnosci. Komenda bez odpowiedzi
        # (SET_TIME_SYNC) niczego nie dowodzi.
        policy = PROBE_POLICY.get(entry["name"])
        if (cap and entry.get("response") != "none"
                and not (policy and policy.level >= Level.FULL)):
            ops.setdefault(cap, []).append(entry["name"])
    out = []
    for cap in common["capabilities"]:
        name = cap["name"]
        n = notes.get(name, CapCoverage(name))
        out.append(CapCoverage(name, opcodes=tuple(ops.get(name, ())),
                               param_ids=n.param_ids, passive=n.passive,
                               undetectable=n.undetectable))
    return out


CAPABILITY_COVERAGE = _build_coverage(_spec.load_common().common)



# --------------------------------------------------------------------------- #
#  Bajt flag parametru w odpowiedzi LIST_PARAMS
# --------------------------------------------------------------------------- #
#  Znaczenie bitow opisuje common.yaml (record_layouts.param_entry, pole FLAGS).
#  Same numery bitow sa tu stalymi, bo YAML podaje je proza w opisie pola —
#  jedyna pozostalosc tej klasy w testerze.
#
#  Kodowanie bajtu TYPU (nie flag) bylo do 2026-09-20 powtorzone w tym pliku
#  jako kopia kolejnosci literalow z generate.py. Po zgloszeniu Z2 zostalo
#  przeniesione do common.yaml (sekcja param_type_codes) i jest stamtad
#  odczytywane — patrz Standard.param_type_codes.
PARAM_FLAG_WRITABLE = 1 << 0
PARAM_FLAG_NONVOLATILE = 1 << 1
PARAM_FLAG_CALIBRATION = 1 << 2


def _layout(fields: list) -> dict:
    """Uklad pol z YAML-a: laczna dlugosc i lista (nazwa, offset, typ)."""
    total = sum(_spec.CTYPE_SIZE[f["ctype"]] * f.get("len", 1) for f in fields)
    return {"len": total,
            "fields": [(f["name"], int(f["offset"]), f["ctype"]) for f in fields],
            "offsets": {f["name"]: int(f["offset"]) for f in fields},
            "ctypes": {f["name"]: f["ctype"] for f in fields}}


@dataclass
class Standard:
    """Wszystko, wedlug czego tester ocenia wezel."""
    common: object                      # spec.Common
    proto: object = proto               # mpcan.universal.protocol
    base_hash: str = ""
    root: pathlib.Path = ROOT

    # --- wyprowadzone widoki -------------------------------------------------
    opcodes: dict = field(default_factory=dict)          # name -> wpis YAML
    opcode_by_value: dict = field(default_factory=dict)  # value -> wpis YAML
    universal_params: dict = field(default_factory=dict)  # id -> wpis YAML
    capability_bits: dict = field(default_factory=dict)   # name -> bit
    retired_opcodes: list = field(default_factory=list)
    retired_events: list = field(default_factory=list)
    status_codes: dict = field(default_factory=dict)      # value -> name
    # --- uklady odczytane z YAML-a, nie powtorzone w kodzie ------------------
    event_payloads: dict = field(default_factory=dict)    # nazwa -> {len, fields}
    events_without_payload: list = field(default_factory=list)
    record_layouts: dict = field(default_factory=dict)    # nazwa -> {len, fields}
    record_of_opcode: dict = field(default_factory=dict)  # nazwa komendy -> nazwa rekordu
    read_avg: dict = field(default_factory=dict)          # {len, fields}
    param_type_codes: dict = field(default_factory=dict)  # wartosc -> nazwa typu
    response_max_data: int = 7
    stream_max_payload: int = 7
    # --- rewizja 2.1 ---------------------------------------------------------
    events_by_value: dict = field(default_factory=dict)  # kod -> nazwa (uniw. + powsz.)
    provisional: set = field(default_factory=set)        # nazwy o statusie provisional
    time_sync: dict = field(default_factory=dict)        # common.yaml: time_sync
    time_sync_layout: dict = field(default_factory=dict) # {len, fields, ...}
    status_ext_len: int = 0
    status_ext_len_base: int = 0

    def __post_init__(self):
        c = self.common.common
        self.base_hash = self.common.base_hash
        for entry in list(c["universal_opcodes"]) + list(c["common_practice_opcodes"]):
            self.opcodes[entry["name"]] = entry
            self.opcode_by_value[int(entry["value"])] = entry
        self.universal_params = {int(p["id"]): p for p in c["universal_params"]}
        self.capability_bits = {cap["name"]: int(cap["bit"]) for cap in c["capabilities"]}
        self.retired_opcodes = [int(r["value"]) for r in c["retired_opcodes"]]
        self.retired_events = [int(r["value"]) for r in c["retired_events"]]
        self.status_codes = {int(s["value"]): s["name"] for s in c["status_codes"]}

        self.event_payloads = {name: _layout(fields)
                               for name, fields in (c.get("event_payloads") or {}).items()}
        self.events_without_payload = list(c.get("events_without_payload") or [])
        self.record_layouts = {name: _layout(fields)
                               for name, fields in (c.get("record_layouts") or {}).items()}
        self.record_of_opcode = {e["name"]: e["record"]
                                 for e in self.opcodes.values() if e.get("record")}
        self.read_avg = _layout(c["read_avg_layout"]) if c.get("read_avg_layout") else {}
        self.param_type_codes = {int(t["value"]): t["name"]
                                 for t in (c.get("param_type_codes") or [])}
        self.response_max_data = int(c.get("response_max_data", 7))
        self.stream_max_payload = int(c.get("stream_header", {}).get("max_payload", 7))

        events = list(c["universal_events"]) + list(c.get("common_practice_events") or [])
        self.events_by_value = {int(e["value"]): e["name"] for e in events}
        self.provisional = ({e["name"] for e in events if e.get("status") == "provisional"}
                            | {cp["name"] for cp in c["capabilities"]
                               if cp.get("status") == "provisional"})
        self.time_sync = dict(c.get("time_sync") or {})
        if c.get("time_sync_layout"):
            self.time_sync_layout = _layout(c["time_sync_layout"])
            self.time_sync_layout["len_base"] = _spec.layout_len(c["time_sync_layout"],
                                                                 base_only=True)
        if c.get("status_ext_layout"):
            self.status_ext_len = _spec.layout_len(c["status_ext_layout"])
            self.status_ext_len_base = _spec.layout_len(c["status_ext_layout"],
                                                        base_only=True)

    # --- metadane ------------------------------------------------------------
    @property
    def profile_version(self) -> int:
        return self.common.profile_version

    @property
    def proto_version(self) -> int:
        return self.common.proto_version

    @property
    def revision(self) -> str:
        return self.common.revision

    def time_source_arg(self, name: str) -> int:
        """Wartosc szczegolna ARG ramki SET_TIME_SYNC (time_sync.source_arg)."""
        for s in self.time_sync.get("source_arg") or []:
            if s["name"] == name:
                return int(s["value"])
        raise KeyError(name)

    @property
    def bitrate(self) -> int:
        return int(self.common.common["meta"]["can"]["bitrate"])

    def nominal_frame_time_us(self, data_len: int = 8, bitrate: int | None = None) -> float:
        """Czas nadania ramki rozszerzonej na magistrali, w mikrosekundach.

        Liczony z samej ramki, nie z zadnego wymagania: 67 bitow narzutu ramki
        29-bitowej z polem CRC i przerwa miedzyramkowa, plus dane, plus
        pesymistyczny narzut wypelniania bitowego (jeden bit na piec). Sluzy
        wylacznie do odniesienia zmierzonych czasow odpowiedzi — standard
        czasow nie okresla, wiec nie jest to kryterium.
        """
        bits = 67 + 8 * data_len
        bits += bits // 5
        return bits / (bitrate or self.bitrate) * 1_000_000

    # --- opcode'y ------------------------------------------------------------
    def opcode(self, name: str) -> int:
        return int(self.opcodes[name]["value"])

    def guard_of(self, name: str) -> int | None:
        g = self.opcodes.get(name, {}).get("guard")
        return int(g) if g is not None else None

    def opcode_name(self, value: int) -> str | None:
        entry = self.opcode_by_value.get(int(value))
        return entry["name"] if entry else None

    def probe_policy(self, name: str) -> ProbePolicy:
        return PROBE_POLICY.get(
            name, ProbePolicy(Level.FULL, "komenda nieopisana w polityce sondowania"))

    def tier_of_opcode(self, value: int) -> str:
        for r in self.common.opcode_ranges["request_opcodes"]:
            if int(r["first"]) <= value <= int(r["last"]):
                return r["tier"]
        return "unknown"

    def range_of_tier(self, space: str, tier: str) -> tuple:
        return self.common.range_for(space, tier)

    def unassigned_opcodes(self, tier: str) -> list:
        """Numery z danej warstwy, ktorym standard nie nadal znaczenia."""
        first, last = self.range_of_tier("request_opcodes", tier)
        used = set(self.opcode_by_value) | set(self.retired_opcodes)
        return [v for v in range(first, last + 1) if v not in used]

    def profile2_only_opcodes(self) -> list:
        """Komendy uniwersalne, ktorych w profilach 0 i 1 byc nie moglo.

        Wyprowadzone z samego ukladu numeracji, nie z listy wpisanej z reki:
        numery 0x0E-0x11 byly w uzyciu w profilach 0 i 1 i zostaly wycofane,
        wiec KAZDY numer uniwersalny powyzej najwyzszego wycofanego pochodzi
        dopiero ze wspolnej bazy. Obecnosc takiej komendy dowodzi, ze wezel
        zostal zbudowany na profilu 2 — nawet jesli jego ramka identyfikacyjna
        tego nie potwierdza.
        """
        first, last = self.range_of_tier("request_opcodes", "universal")
        threshold = max(self.retired_opcodes) if self.retired_opcodes else first
        return [entry["name"] for value, entry in sorted(self.opcode_by_value.items())
                if first <= value <= last and value > threshold]

    # --- rejestry ------------------------------------------------------------
    def quantity(self, qid: int) -> dict | None:
        return self.common.quantities_by_id.get(int(qid))

    def sensor(self, sid: int) -> dict | None:
        return self.common.sensors_by_id.get(int(sid))

    def device_type(self, dtid: int) -> dict | None:
        return self.common.device_types.get(int(dtid))

    def node_range_for_type(self, dtid: int) -> tuple | None:
        for r in self.common.node_addresses["ranges"]:
            if r.get("device_type") == int(dtid):
                return int(r["first"]), int(r["last"])
        return None

    def range_containing_node(self, node: int) -> dict | None:
        for r in self.common.node_addresses["ranges"]:
            if int(r["first"]) <= node <= int(r["last"]):
                return r
        return None

    def is_test_pool(self, node: int) -> bool:
        r = self.range_containing_node(node)
        return bool(r and r.get("device_type") is None and int(r["first"]) >= 0xC0)

    def capability_names(self, bitmap: int) -> list:
        return [name for name, bit in sorted(self.capability_bits.items(),
                                             key=lambda kv: kv[1])
                if bitmap & (1 << bit)]

    def undefined_capability_bits(self, bitmap: int) -> list:
        defined = set(self.capability_bits.values())
        return [b for b in range(32) if (bitmap >> b) & 1 and b not in defined]

    def status_name(self, value: int) -> str:
        return self.status_codes.get(int(value), f"0x{value:02X}")

    # --- uklady ladunkow -----------------------------------------------------
    def event_payload(self, name: str | None) -> dict | None:
        """Uklad ladunku zdarzenia albo None, gdy standard go nie rozstrzyga.

        Zdarzenie wymienione w `events_without_payload` zwraca uklad o dlugosci
        zero — to jest rozstrzygniecie ("brak danych"), w odroznieniu od None
        ("standard milczy"). Mylenie tych dwoch stanow bylo przyczyna
        zgloszenia Z2.
        """
        if name is None:
            return None
        if name in self.event_payloads:
            return self.event_payloads[name]
        if name in self.events_without_payload:
            return {"len": 0, "fields": []}
        return None

    def record_for(self, opcode_name: str) -> dict | None:
        """Uklad rekordu transferu segmentowanego danej komendy."""
        key = self.record_of_opcode.get(opcode_name)
        return self.record_layouts.get(key) if key else None

    def records_per_segment(self, record: dict) -> int:
        """Ile calych rekordow miesci sie w ladunku segmentu."""
        size = record.get("len", 0)
        return (self.stream_max_payload // size) if size else 0

    def segment_fill(self, record: dict | None) -> int:
        """Docelowe wypelnienie segmentu posredniego dla danego rekordu.

        Transfer bez struktury rekordowej wypelnia segment do konca; transfer
        rekordowy moze konczyc segment na granicy rekordu — patrz komentarz
        przy stream_header w common.yaml.
        """
        if not record or not record.get("len"):
            return self.stream_max_payload
        return record["len"] * self.records_per_segment(record)

    # --- czujniki i wielkosci ------------------------------------------------
    def sensor_provides(self, sid: int) -> list:
        entry = self.sensor(sid)
        if not entry:
            return []
        out = []
        for qname in entry.get("provides") or []:
            q = self.common.quantities.get(qname)
            if q:
                out.append(int(q["id"]))
        return out


_cache: Standard | None = None


def load(force: bool = False) -> Standard:
    global _cache
    if _cache is None or force:
        _cache = Standard(common=_spec.load_common())
    return _cache
