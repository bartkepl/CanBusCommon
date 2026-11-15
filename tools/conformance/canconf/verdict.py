"""
Model wyniku: werdykt pojedynczej kontroli, dowod rzeczowy, przebieg calego testu.

Rozdzial werdyktow jest celowy i wynika z tego, co raport ma rozstrzygac:

    PASS  wymaganie spelnione
    FAIL  wymaganie naruszone — wezel NIE jest zgodny ze standardem
    WARN  zachowanie dopuszczalne przez standard, ale watpliwe w instalacji
          docelowej (build Debug, TELEMETRY_SYNTH=1, adres z puli testowej)
    SKIP  kontrola nie zostala wykonana — brak capability, za niski poziom
          ingerencji, brak danych wejsciowych. NIE jest to wynik pozytywny.
    INFO  pomiar bez kryterium (czasy odpowiedzi, mapa obslugiwanych komend).

WARN nie odbiera zgodnosci, ale pojawia sie w raporcie w sekcji "do rozwazenia".
SKIP musi miec podany powod: kontrola pominieta bez uzasadnienia jest nie do
odroznienia od kontroli, ktora nie zadzialala.
"""
from __future__ import annotations

import enum
from dataclasses import dataclass, field


class Verdict(enum.Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    WARN = "WARN"
    SKIP = "SKIP"
    INFO = "INFO"

    def __str__(self) -> str:
        return self.value


class Level(enum.IntEnum):
    """Poziom ingerencji w badany wezel.

    Kazda kontrola deklaruje najnizszy poziom, na ktorym wolno ja wykonac.
    Uruchomienie na poziomie nizszym konczy sie SKIP z podanym powodem, nie
    cichym pominieciem.

    PASSIVE   Tester nie nadaje ANI JEDNEJ ramki. Wylacznie nasluch: telemetria,
              zdarzenia, ruch obcy. Jedyny poziom dopuszczalny wobec wezla
              pracujacego w instalacji pomiarowej bez zgody jej operatora.

    READONLY  Komendy odczytu oraz sondy, ktore na wezle ZGODNYM ze standardem
              nie zmieniaja jego stanu. Naleza tu sondy bajtow zabezpieczajacych
              RESET i ENTER_BOOTLOADER: wezel zgodny odpowiada ERR_BAD_PARAM,
              a wezel niezgodny co najwyzej sie zresetuje albo zatrzyma
              w bootloaderze — oba stany sa odwracalne zdjeciem i podaniem
              zasilania. Sonda LOAD_DEFAULTS tu NIE nalezy, bo jej skutkiem na
              wezle niezgodnym jest utrata kalibracji, ktorej zasilanie nie
              cofnie.

    WRITE     Zapisy z przywroceniem wartosci pierwotnej, zerowanie licznikow,
              autotest, sonda LOAD_DEFAULTS. Wezel zmienia stan, ale tester
              doprowadza go z powrotem i sprawdza, ze wrocil.

    FULL      Operacje, po ktorych wezel nie wraca sam do stanu wyjsciowego:
              zapis konfiguracji do pamieci nieulotnej, ustawienie zegara,
              wykonany reset, wejscie w bootloader, opcode'y wycofane
              i opcode'y z zakresu bootloadera.
    """
    PASSIVE = 0
    READONLY = 1
    WRITE = 2
    FULL = 3

    @property
    def label(self) -> str:
        return {
            Level.PASSIVE: "pasywny (bez nadawania)",
            Level.READONLY: "odczyt (bez zmiany stanu)",
            Level.WRITE: "zapis z przywroceniem",
            Level.FULL: "pelny (operacje nieodwracalne)",
        }[self]


@dataclass
class FrameRecord:
    """Ramka zapamietana jako dowod rzeczowy dla kontroli."""
    t_ms: float                 # od startu sesji
    direction: str              # "TX" albo "RX"
    can_id: int
    data: bytes
    note: str = ""

    def format(self) -> str:
        hexd = " ".join(f"{b:02X}" for b in self.data)
        line = f"{self.t_ms:9.2f} ms  {self.direction}  0x{self.can_id:08X} [{len(self.data)}] {hexd}"
        return f"{line}   {self.note}" if self.note else line


@dataclass
class CheckResult:
    """Wynik jednej kontroli z katalogu."""
    id: str
    verdict: Verdict
    detail: str = ""
    expected: str | None = None
    observed: str | None = None
    evidence: list[FrameRecord] = field(default_factory=list)
    elapsed_ms: float | None = None
    # Wypelniane przy scalaniu z katalogiem — zeby raport i GUI nie musialy
    # siegac do katalogu osobno.
    title: str = ""
    group: str = ""
    level: Level = Level.READONLY
    refs: list[str] = field(default_factory=list)
    rationale: str = ""

    @property
    def is_failure(self) -> bool:
        return self.verdict is Verdict.FAIL


@dataclass
class Measurement:
    """Pomiar czasu — raportowany jako dana, bez kryterium zgodnosci.

    Standard nie okresla dopuszczalnych czasow odpowiedzi, wiec tester ich nie
    ocenia. Podaje rozklad, zeby dalo sie porownac wezly miedzy soba i kolejne
    wersje firmware tego samego wezla.
    """
    name: str
    unit: str
    samples: list[float] = field(default_factory=list)
    note: str = ""

    def add(self, value: float) -> None:
        self.samples.append(value)

    @property
    def n(self) -> int:
        return len(self.samples)

    def _pct(self, p: float) -> float:
        if not self.samples:
            return float("nan")
        s = sorted(self.samples)
        k = (len(s) - 1) * p
        lo, hi = int(k), min(int(k) + 1, len(s) - 1)
        return s[lo] + (s[hi] - s[lo]) * (k - lo)

    @property
    def min(self) -> float:
        return min(self.samples) if self.samples else float("nan")

    @property
    def max(self) -> float:
        return max(self.samples) if self.samples else float("nan")

    @property
    def median(self) -> float:
        return self._pct(0.5)

    @property
    def p95(self) -> float:
        return self._pct(0.95)

    @property
    def mean(self) -> float:
        return sum(self.samples) / len(self.samples) if self.samples else float("nan")


@dataclass
class DeviceSnapshot:
    """Obraz wezla, jaki tester zbudowal metoda czarnej skrzynki.

    Wszystko tu pochodzi z odpowiedzi wezla albo z rejestrow globalnych — nic
    nie jest wpisane z gory dla konkretnego typu urzadzenia.
    """
    node: int
    responded: bool = False
    info_raw: bytes | None = None
    profile: int | None = None
    device_type: int | None = None
    device_name: str | None = None
    fw: tuple | None = None
    hw: tuple | None = None
    build_revision: int | None = None
    build_flags: int | None = None
    uid: bytes | None = None
    capabilities: int | None = None
    capability_names: list[str] = field(default_factory=list)
    supported_opcodes: dict = field(default_factory=dict)   # opcode -> "present"/"absent"/"unknown"
    params: list[dict] = field(default_factory=list)        # z LIST_PARAMS + READ_PARAM
    channels: list[dict] = field(default_factory=list)      # z LIST_CHANNELS
    sensors: list[dict] = field(default_factory=list)       # z LIST_SENSORS
    status: dict | None = None
    status_ext: dict | None = None
    counters: dict | None = None
    telemetry_seen: dict = field(default_factory=dict)      # kanal -> licznik ramek
    events_seen: list = field(default_factory=list)
    time_syncs_seen: list = field(default_factory=list)  # SET_TIME_SYNC od innych (2.1)
    foreign_nodes: set = field(default_factory=set)


@dataclass
class RunResult:
    """Kompletny przebieg testu — to, z czego powstaje raport."""
    started: str = ""
    finished: str = ""
    tool_version: str = ""
    standard_hash: str = ""
    standard_profile: int = 0
    transport: str = ""
    level: Level = Level.READONLY
    node: int = 0
    options: dict = field(default_factory=dict)
    device: DeviceSnapshot | None = None
    results: list[CheckResult] = field(default_factory=list)
    measurements: list[Measurement] = field(default_factory=list)
    frames: list[FrameRecord] = field(default_factory=list)
    aborted_reason: str | None = None

    def count(self, verdict: Verdict) -> int:
        return sum(1 for r in self.results if r.verdict is verdict)

    @property
    def failures(self) -> list[CheckResult]:
        return [r for r in self.results if r.verdict is Verdict.FAIL]

    @property
    def warnings(self) -> list[CheckResult]:
        return [r for r in self.results if r.verdict is Verdict.WARN]

    @property
    def conclusion(self) -> str:
        """Jednozdaniowe rozstrzygniecie, ktore idzie na gore raportu."""
        if self.aborted_reason:
            return "NIEROZSTRZYGNIETY"
        if not self.results:
            return "NIEROZSTRZYGNIETY"
        if self.count(Verdict.FAIL):
            return "NIEZGODNY"
        if self.count(Verdict.WARN):
            return "ZGODNY Z ZASTRZEZENIAMI"
        return "ZGODNY"

    @property
    def conclusion_note(self) -> str:
        return {
            "ZGODNY": "Wszystkie wykonane kontrole wypadly pozytywnie.",
            "ZGODNY Z ZASTRZEZENIAMI": (
                "Zadne wymaganie standardu nie zostalo naruszone, ale czesc "
                "zachowan wymaga decyzji przed wdrozeniem — patrz sekcja "
                "„Do rozwazenia”."),
            "NIEZGODNY": (
                "Co najmniej jedno wymaganie standardu jest naruszone — patrz "
                "sekcja „Do poprawy”."),
            "NIEROZSTRZYGNIETY": (
                "Przebieg nie dostarczyl podstawy do rozstrzygniecia "
                "(brak lacznosci albo przerwanie testu)."),
        }[self.conclusion]
