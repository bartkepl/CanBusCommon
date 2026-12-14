"""
Odtwarzanie zapisu ruchu — transport pasywny.

Sluzy do oceny wezla z nagranej sesji: telemetrii, zdarzen, ciaglosci licznikow
sekwencji i okresow. Nadawanie jest niemozliwe z zalozenia, wiec runner wykonuje
wylacznie kontrole poziomu pasywnego, a pozostale oznacza jako pominiete
z podanym powodem.

Odtwarzanie idzie w CZASIE RZECZYWISTYM: transport odtwarza oryginalne odstepy
miedzy ramkami. Inaczej pomiar okresu telemetrii mierzylby szybkosc dysku,
a nie zachowanie wezla. Mnoznik `speed` pozwala to przyspieszyc, ale wtedy
runner pomija pomiary czasowe — przyspieszony zapis nie jest juz swiadectwem
o czasach.

Obslugiwane formaty:
  * wszystkie, ktore czyta `can.LogReader` (.asc, .blf, .csv, .log, .trc, .mf4),
  * wlasny zapis tekstowy testera (.txt z raportu) i wyjscie `candump -L`,
    odczytywane wbudowanym parserem, gdy python-can nie jest zainstalowany.
"""
from __future__ import annotations

import pathlib
import re
import threading
import time

from ..standard import Frame

# candump -L:  (1690000000.123456) can0 18FE0102#0011223344556677
_CANDUMP = re.compile(
    r"^\((?P<t>\d+\.\d+)\)\s+\S+\s+(?P<id>[0-9A-Fa-f]+)#(?P<data>[0-9A-Fa-f]*)\s*$")
# zapis testera:  "  1234.56 ms  RX  0x18FE0102 [8] 00 11 22 ..."
_CANCONF = re.compile(
    r"^\s*(?P<t>[\d.]+)\s*ms\s+(?P<dir>RX|TX)\s+0x(?P<id>[0-9A-Fa-f]{1,8})\s+"
    r"\[(?P<dlc>\d)\]\s*(?P<data>[0-9A-Fa-f ]*)")


def _parse_text(path: pathlib.Path) -> list:
    out = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m = _CANDUMP.match(line)
        if m:
            try:
                data = bytes.fromhex(m.group("data"))
            except ValueError:
                continue
            out.append((float(m.group("t")), int(m.group("id"), 16), data))
            continue
        m = _CANCONF.match(line)
        if m:
            # Liczba bajtow bierze sie z DLC, nie z tego, dokad siegnie
            # wyrazenie regularne. Linia zapisu testera konczy sie notatka,
            # a notatka potrafi zaczynac sie znakiem szesnastkowym
            # ("ENTER_BOOTLOADER", "CLEAR_COUNTERS", "BOOT") i wtedy wpada
            # do pola danych.
            dlc = int(m.group("dlc"))
            try:
                data = bytes(int(tok, 16) for tok in m.group("data").split()[:dlc])
            except ValueError:
                continue
            if len(data) != dlc:
                continue
            out.append((float(m.group("t")) / 1000.0, int(m.group("id"), 16), data))
    return out


def _load(path: pathlib.Path) -> list:
    """Lista (timestamp_s, can_id, data), posortowana po czasie."""
    frames: list = []
    if path.suffix.lower() in (".txt", ".log", ".csv") or not path.suffix:
        frames = _parse_text(path)
    if not frames:
        try:
            import can
        except ImportError:
            raise SystemExit(
                f"Nie udalo sie odczytac zapisu {path}.\n"
                f"Formaty binarne i .asc wymagaja pakietu python-can "
                f"(pip install python-can); wbudowany parser obsluguje wyjscie "
                f"`candump -L` i zapis tekstowy testera.")
        with can.LogReader(str(path)) as reader:
            for msg in reader:
                if getattr(msg, "is_error_frame", False):
                    continue
                frames.append((float(msg.timestamp), int(msg.arbitration_id),
                               bytes(msg.data)))
    if not frames:
        raise SystemExit(f"Zapis {path} nie zawiera ani jednej ramki mozliwej "
                         f"do odczytania.")
    frames.sort(key=lambda f: f[0])
    return frames


class ReplayTransport:
    """Odtwarza zapis jako strumien ramek. Nadawanie niedostepne."""

    can_transmit = False

    def __init__(self, path: str, speed: float = 1.0):
        self.path = pathlib.Path(path)
        if not self.path.is_file():
            raise SystemExit(f"Nie ma pliku zapisu: {self.path}")
        self.speed = float(speed) if speed and speed > 0 else 1.0
        self._frames = _load(self.path)
        self._i = 0
        self._t0_log = self._frames[0][0]
        self._t0_wall: float | None = None
        self._lock = threading.Lock()
        span = self._frames[-1][0] - self._t0_log
        self.description = (f"zapis {self.path.name}: {len(self._frames)} ramek, "
                            f"{span:.1f} s"
                            + (f", odtwarzanie x{self.speed:g}" if self.speed != 1 else ""))

    @property
    def realtime(self) -> bool:
        return self.speed == 1.0

    @property
    def exhausted(self) -> bool:
        return self._i >= len(self._frames)

    def send(self, frame: Frame) -> None:
        raise RuntimeError("Transport odtwarzajacy zapis nie moze nadawac.")

    def recv(self, timeout: float | None = None) -> Frame | None:
        with self._lock:
            if self._i >= len(self._frames):
                if timeout:
                    time.sleep(min(timeout, 0.05))
                return None
            if self._t0_wall is None:
                self._t0_wall = time.perf_counter()
            t_log, can_id, data = self._frames[self._i]
            due = self._t0_wall + (t_log - self._t0_log) / self.speed

        wait = due - time.perf_counter()
        if wait > 0:
            if timeout is not None and wait > timeout:
                time.sleep(timeout)
                return None
            time.sleep(wait)

        with self._lock:
            self._i += 1
        return Frame(can_id, data, is_extended=can_id > 0x7FF, timestamp=t_log)

    def close(self) -> None:
        pass
