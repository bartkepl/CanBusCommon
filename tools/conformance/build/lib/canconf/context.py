"""
Kontekst wykonania — to, co dostaje kazda suita kontrolna.

Suita opisuje wymaganie, nie obsluge magistrali. Wszystko, co powtarzalne —
wysylanie zadan, sondowanie obecnosci komendy, wystawianie werdyktu, pilnowanie
poziomu ingerencji — jest tutaj.

Sondowanie obecnosci komendy zasluguje na osobne slowo, bo jest podstawa
dzialania testera wobec wezla nieznanego typu. Tester wysyla komende z PUSTYM
ladunkiem i patrzy na kod odpowiedzi:

    ERR_UNKNOWN_CMD (0x01)  komendy nie ma
    cokolwiek innego        komenda jest — i wlasnie ODMOWILA wykonania,
                            bo zabraklo jej bajtu zabezpieczajacego albo danych
    brak odpowiedzi         nierozstrzygniete

Dzieki temu obecnosc RESET-u stwierdza sie nie resetujac, obecnosc wejscia
w bootloader — nie wchodzac w bootloader, a obecnosc przywrocenia ustawien
fabrycznych — nie kasujac kalibracji. Bajt zabezpieczajacy, wprowadzony jako
ochrona przed przypadkowym wykonaniem, okazuje sie przy okazji jedynym
bezpiecznym sposobem zapytania wezla "czy umiesz to zrobic".
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import catalog
from .session import Exchange, Session
from .standard import Standard
from .verdict import CheckResult, DeviceSnapshot, FrameRecord, Level, Verdict

STATUS_UNKNOWN_CMD = 0x01
STATUS_OK = 0x00


@dataclass
class Options:
    """Ustawienia przebiegu, ktore nie sa czescia standardu."""
    observe_s: float = 30.0          # okno obserwacji pasywnej
    timeout_s: float = 0.5           # limit oczekiwania na odpowiedz
    stress_repeats: int = 20         # powtorzenia transferu w STR-006
    allow_load_defaults: bool = False
    allow_reset: bool = False
    allow_save_config: bool = False
    allow_set_time: bool = False
    allow_self_test: bool = False
    allow_clear_counters: bool = False
    allow_retired: bool = False
    skip_timing: bool = False
    full_opcode_scan: bool = False
    probe_node: int | None = None    # adres uzyty w ADR-001
    # Profil, ktorego operator OCZEKUJE. Domyslnie None: tester rozpoznaje
    # profil sam. Podanie wartosci zamienia rozpoznanie w wymaganie — potrzebne
    # tam, gdzie wezel milczy o swoim profilu, a wiadomo, jaki miec powinien.
    expect_profile: int | None = None


class Context:
    def __init__(self, session: Session, std: Standard, level: Level,
                 options: Options):
        self.s = session
        self.std = std
        self.level = level
        self.opt = options
        self.device = DeviceSnapshot(node=session.node)
        self._emitted: set = set()

    # ------------------------------------------------------------ werdykty --
    def _result(self, check_id: str, verdict: Verdict, detail: str = "",
                expected=None, observed=None, evidence=None,
                elapsed_ms=None) -> CheckResult:
        chk = catalog.get(check_id)
        self._emitted.add(check_id)
        return CheckResult(
            id=check_id, verdict=verdict, detail=detail,
            expected=None if expected is None else str(expected),
            observed=None if observed is None else str(observed),
            evidence=list(evidence or []), elapsed_ms=elapsed_ms,
            title=chk.title, group=chk.group, level=chk.level,
            refs=list(chk.refs), rationale=chk.rationale)

    def ok(self, cid, detail="", **kw):
        return self._result(cid, Verdict.PASS, detail, **kw)

    def fail(self, cid, detail="", **kw):
        return self._result(cid, Verdict.FAIL, detail, **kw)

    def warn(self, cid, detail="", **kw):
        return self._result(cid, Verdict.WARN, detail, **kw)

    def info(self, cid, detail="", **kw):
        return self._result(cid, Verdict.INFO, detail, **kw)

    def skip(self, cid, reason: str):
        return self._result(cid, Verdict.SKIP, reason)

    def verdict(self, cid, condition: bool, ok_detail="", fail_detail="",
                expected=None, observed=None, evidence=None, elapsed_ms=None,
                soft=False):
        """Skrot na kontrole dwustanowa. `soft` zamienia FAIL na WARN."""
        verdict = Verdict.PASS if condition else (
            Verdict.WARN if soft else Verdict.FAIL)
        return self._result(cid, verdict, ok_detail if condition else fail_detail,
                            expected=expected, observed=observed,
                            evidence=evidence, elapsed_ms=elapsed_ms)

    # -------------------------------------------------------------- poziom --
    def allows(self, level: Level) -> bool:
        return self.level >= level

    def gate(self, cid: str, needed: Level, flag: bool = True,
             flag_name: str = "") -> CheckResult | None:
        """Zwraca wynik SKIP, gdy kontroli nie wolno wykonac; inaczej None."""
        if not self.s.can_transmit and needed > Level.PASSIVE:
            return self.skip(cid, "transport pasywny — kontrola wymaga nadawania")
        if not self.allows(needed):
            return self.skip(
                cid, f"poziom ingerencji '{self.level.name.lower()}' nie obejmuje "
                     f"kontroli wymagajacej poziomu '{needed.name.lower()}'")
        if not flag:
            return self.skip(
                cid, f"kontrola wymaga jawnej zgody: {flag_name}")
        return None

    # -------------------------------------------------------------- zadania --
    def req(self, opcode_name: str, arg: int = 0, data: bytes = b"",
            **kw) -> Exchange:
        return self.s.request(self.std.opcode(opcode_name), arg, data, **kw)

    def req_raw(self, opcode: int, arg: int = 0, data: bytes = b"",
                **kw) -> Exchange:
        return self.s.request(opcode, arg, data, **kw)

    # ------------------------------------------------------------ sondowanie --
    def probe(self, opcode_name: str) -> str:
        """Obecnosc komendy: 'present', 'absent', 'silent' albo 'unknown'.

        Wynik jest zapamietywany — sonda kosztuje ramke i czas, a kilka kontroli
        pyta o te sama komende.
        """
        cache = self.device.supported_opcodes
        if opcode_name in cache:
            return cache[opcode_name]

        policy = self.std.probe_policy(opcode_name)
        if not self.s.can_transmit or not self.allows(policy.level):
            cache[opcode_name] = "unknown"
            return "unknown"
        if opcode_name == "LOAD_DEFAULTS" and not self.opt.allow_load_defaults:
            cache[opcode_name] = "unknown"
            return "unknown"
        if opcode_name == "SELF_TEST" and not self.opt.allow_self_test:
            cache[opcode_name] = "unknown"
            return "unknown"
        if opcode_name == "CLEAR_COUNTERS" and not self.opt.allow_clear_counters:
            cache[opcode_name] = "unknown"
            return "unknown"
        if opcode_name == "SAVE_CONFIG" and not self.opt.allow_save_config:
            cache[opcode_name] = "unknown"
            return "unknown"

        ex = self.req(opcode_name, note=f"sonda obecnosci {opcode_name}")
        if ex.status == STATUS_UNKNOWN_CMD:
            state = "absent"
        elif ex.answered:
            state = "present"
        else:
            state = "silent"
        cache[opcode_name] = state
        return state

    def is_present(self, opcode_name: str) -> bool:
        return self.probe(opcode_name) == "present"

    def cap_known(self) -> bool:
        """Czy bitmapa CAPABILITIES zostala w ogole odczytana.

        Na przebiegu pasywnym nie zostaje — tester nie nadaje, wiec nie ma jak
        o nia zapytac. Kontrola, ktora zestawia zachowanie z deklaracja, musi
        wtedy zostac POMINIETA, a nie rozstrzygnieta na niekorzysc wezla:
        "nie zglasza" i "nie wiadomo, czy zglasza" to dwa rozne stany, a mylenie
        ich produkuje falszywe alarmy dokladnie tam, gdzie tester ma najmniej
        danych.
        """
        return self.device.capabilities is not None

    def has_cap(self, name: str) -> bool:
        bit = self.std.capability_bits.get(name)
        caps = self.device.capabilities
        return bit is not None and caps is not None and bool(caps & (1 << bit))

    # ------------------------------------------------------------- pomocne --
    def ev(self, *exchanges: Exchange) -> list:
        """Dowod rzeczowy z podanych wymian — ramki w kolejnosci czasu."""
        out: list[FrameRecord] = []
        for ex in exchanges:
            out.extend(ex.frames)
        return sorted(out, key=lambda f: f.t_ms)[:24]

    def status_text(self, ex: Exchange) -> str:
        if ex.status is None:
            return ex.describe()
        return f"{self.std.status_name(ex.status)} (0x{ex.status:02X})"

    @property
    def emitted(self) -> set:
        return set(self._emitted)
