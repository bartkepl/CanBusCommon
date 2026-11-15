"""
Sesja testowa — jedyne miejsce, w ktorym tester dotyka magistrali.

Suity kontrolne nie widza transportu ani ramek surowych: dostaja `Exchange`,
czyli zadanie wraz z tym, co na nie przyszlo, i z pomiarem czasu. Dzieki temu
kontrola opisuje wymaganie, a nie obsluge magistrali, i ta sama suita dziala na
adapterze slcan i na odtwarzanym zapisie.

Trzy wlasnosci, ktore sa tu zaimplementowane celowo i ktorych nie widac po
sygnaturach:

1. Nasluch jest ciagly. Watek odbiorczy zapisuje KAZDA ramke od chwili
   otwarcia sesji, nie tylko w oknie oczekiwania na odpowiedz. Telemetria
   i zdarzenia odebrane "przy okazji" wykonywania komend sa pelnoprawnym
   materialem dowodowym — inaczej test pasywny musialby dublowac czas testu
   czynnego.

2. Transfer segmentowany NIE jest domykany na segmencie oznaczonym jako
   ostatni. Segment koncowy wyznacza liczbe segmentow; transfer jest kompletny
   dopiero, gdy zebrane sa wszystkie indeksy od zera. Powod: kolejnosc odbioru
   nie musi odpowiadac kolejnosci nadania. Sklejenie tego, co dotarlo, daloby
   przy ramce identyfikacyjnej bufor 21-bajtowy, nieodrozninalny od poprawnej
   odpowiedzi profilu 1.

3. Transfer niekompletny konczy sie sygnalem bledu z lista brakujacych
   indeksow, nigdy krotszym buforem. To wymaganie standardu wobec hosta, wiec
   tester, ktory sam by je naruszal, raportowalby cudze usterki jako wlasne.
"""
from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field

from .standard import Codec, Frame, StreamAssembler, StreamFrame, Standard
from .verdict import FrameRecord, Measurement


class PassiveTransportError(RuntimeError):
    """Proba nadania na transporcie, ktory nadawac nie moze (odtwarzanie zapisu)."""


@dataclass
class Segment:
    index: int
    last: bool
    payload: bytes
    t_ms: float


@dataclass
class Exchange:
    """Zadanie i wszystko, co po nim przyszlo."""
    opcode: int
    arg: int
    node: int
    sent: bytes = b""
    # --- odpowiedz jednoramkowa ---
    status: int | None = None
    data: bytes = b""
    # --- odpowiedz wieloramkowa ---
    payload: bytes | None = None
    segments: list = field(default_factory=list)      # w kolejnosci ODBIORU
    missing: list = field(default_factory=list)
    # --- pomiary i dowod ---
    t_send_ms: float = 0.0
    latency_ms: float | None = None                   # do pierwszej ramki
    complete_ms: float | None = None                  # do domkniecia transferu
    frames: list = field(default_factory=list)
    extra_responses: int = 0                          # nadmiarowe odpowiedzi

    @property
    def answered(self) -> bool:
        return self.status is not None or self.payload is not None

    @property
    def is_stream(self) -> bool:
        return self.payload is not None or bool(self.segments)

    @property
    def timed_out(self) -> bool:
        return not self.answered

    @property
    def ordered(self) -> bool:
        """Czy segmenty doszly w kolejnosci indeksow."""
        idx = [s.index for s in self.segments]
        return idx == sorted(idx)

    def describe(self) -> str:
        if self.status is not None:
            return f"RESPONSE status=0x{self.status:02X} dane={len(self.data)} B"
        if self.payload is not None:
            return f"STREAM {len(self.payload)} B w {len(self.segments)} segmentach"
        if self.segments:
            return (f"STREAM NIEKOMPLETNY: {len(self.segments)} segmentow, "
                    f"brakuje {self.missing}")
        return "brak odpowiedzi"


@dataclass
class ObservedTelemetry:
    t_ms: float
    node: int
    channel: int
    seq: int
    flags: int
    raw: int
    qual: int
    dlc: int


@dataclass
class ObservedEvent:
    t_ms: float
    node: int
    source: int
    code: int
    data: bytes


@dataclass
class ObservedTimeSync:
    """Rozgloszenie SET_TIME_SYNC nadane PRZEZ KOGOS INNEGO niz tester.

    Od rewizji 2.1 nadaje je takze wzorzec czasu (ARG = jego adres). Ramki
    wlasne testera nie trafiaja tutaj — nie przechodza przez odbior.
    """
    t_ms: float
    source: int             # ARG: adres zrodla (0x00 = nadawca sprzed 2.1)
    data: bytes


class Session:
    """Polaczenie z magistrala na czas jednego przebiegu testu."""

    def __init__(self, transport, node: int, standard: Standard,
                 timeout: float = 0.5, capture_limit: int = 50_000):
        self.transport = transport
        self.node = int(node)
        self.std = standard
        self.proto = standard.proto
        self.codec = Codec(standard.proto)
        self.timeout = timeout
        self.capture_limit = capture_limit

        self.t0 = time.perf_counter()
        self.frames: list[FrameRecord] = []
        self.telemetry: list[ObservedTelemetry] = []
        self.events: list[ObservedEvent] = []
        self.time_syncs: list[ObservedTimeSync] = []
        self.foreign_nodes: set = set()
        self.status_codes_seen: set = set()
        self.decode_errors: list = []

        self.m_latency = Measurement("Czas odpowiedzi jednoramkowej", "ms")
        self.m_stream = Measurement("Czas domkniecia transferu segmentowanego", "ms")
        self.m_seggap = Measurement("Odstep miedzy segmentami", "ms")
        self.timeouts = 0
        self.requests_sent = 0

        self._asm = StreamAssembler()
        self._lock = threading.Lock()
        self._cv = threading.Condition(self._lock)
        self._pending_key: tuple | None = None
        self._pending: list = []
        self._stop = threading.Event()
        self._reader = threading.Thread(target=self._read_loop, daemon=True,
                                        name="canconf-rx")
        self._reader.start()

    # --------------------------------------------------------------- czas --
    def now_ms(self) -> float:
        return (time.perf_counter() - self.t0) * 1000.0

    @property
    def can_transmit(self) -> bool:
        return getattr(self.transport, "can_transmit", True)

    # ------------------------------------------------------------ odbior --
    def _read_loop(self) -> None:
        while not self._stop.is_set():
            try:
                fr = self.transport.recv(timeout=0.1)
            except Exception:                        # transport zamkniety w trakcie
                break
            if fr is None:
                continue
            self._ingest(fr)

    def _ingest(self, fr: Frame) -> None:
        t = self.now_ms()
        rec = FrameRecord(t_ms=t, direction="RX", can_id=fr.can_id, data=bytes(fr.data))
        p = self.proto
        func, node, obj, arg = p.id_unpack(fr.can_id)

        with self._cv:
            if len(self.frames) < self.capture_limit:
                self.frames.append(rec)

            if node != self.node and func in (int(p.Func.TELEMETRY), int(p.Func.EVENT),
                                              int(p.Func.RESPONSE), int(p.Func.STREAM)):
                self.foreign_nodes.add(node)

            if func == int(p.Func.TELEMETRY) and node == self.node:
                u = p.telemetry_unpack(bytes(fr.data))
                self.telemetry.append(ObservedTelemetry(
                    t_ms=t, node=node, channel=obj, seq=u["seq"], flags=u["flags"],
                    raw=u["value"], qual=u["qual"], dlc=len(fr.data)))
            elif func == int(p.Func.EVENT) and node == self.node:
                self.events.append(ObservedEvent(t_ms=t, node=node, source=obj,
                                                 code=arg, data=bytes(fr.data)))
            elif func == int(p.Func.RESPONSE) and node == self.node and fr.data:
                self.status_codes_seen.add(fr.data[0])
            elif (func == int(p.Func.REQUEST) and node == int(p.NODE_BROADCAST)
                  and obj == int(self.std.opcode("SET_TIME_SYNC"))):
                self.time_syncs.append(ObservedTimeSync(t_ms=t, source=arg,
                                                        data=bytes(fr.data)))

            if self._pending_key is not None:
                key_node, key_obj = self._pending_key
                if node == key_node and obj == key_obj and func in (
                        int(p.Func.RESPONSE), int(p.Func.STREAM)):
                    self._pending.append((t, func, obj, arg, bytes(fr.data), rec))
                    self._cv.notify_all()

    # ------------------------------------------------------------ nadanie --
    def send_raw(self, frame: Frame, note: str = "") -> None:
        if not self.can_transmit:
            raise PassiveTransportError(
                "Transport pracuje w trybie pasywnym — nadawanie jest niemozliwe.")
        with self._lock:
            if len(self.frames) < self.capture_limit:
                self.frames.append(FrameRecord(self.now_ms(), "TX", frame.can_id,
                                               bytes(frame.data), note))
        self.transport.send(frame)

    def request(self, opcode: int, arg: int = 0, data: bytes = b"",
                node: int | None = None, timeout: float | None = None,
                note: str = "", settle: float = 0.0) -> Exchange:
        """Wysyla zadanie i zbiera odpowiedz — jednoramkowa albo segmentowana.

        `settle` to dodatkowe okno nasluchu PO otrzymaniu odpowiedzi, uzywane
        tam, gdzie interesuje nas takze to, czy po domknieciu transferu nie
        przyjdzie cos jeszcze (STR-007, ADR-002).
        """
        node = self.node if node is None else int(node)
        timeout = self.timeout if timeout is None else timeout
        opcode, arg = int(opcode), int(arg)

        ex = Exchange(opcode=opcode, arg=arg, node=node, sent=bytes(data))
        frame = self.codec.request(node, opcode, arg, bytes(data))

        with self._cv:
            self._pending_key = (node, opcode)
            self._pending = []
        self._asm.reset()

        t_send = time.perf_counter()
        ex.t_send_ms = self.now_ms()
        self.send_raw(frame, note or f"REQUEST opcode=0x{opcode:02X} arg=0x{arg:02X}")
        self.requests_sent += 1
        ex.frames.append(FrameRecord(ex.t_send_ms, "TX", frame.can_id,
                                     bytes(frame.data), note))

        deadline = t_send + timeout
        last_seg_t: float | None = None
        stream_arg: int | None = None
        done = False

        with self._cv:
            while True:
                while self._pending:
                    t, func, obj, arg_rx, payload, rec = self._pending.pop(0)
                    ex.frames.append(rec)
                    if ex.latency_ms is None:
                        ex.latency_ms = (time.perf_counter() - t_send) * 1000.0

                    if func == int(self.proto.Func.RESPONSE):
                        if ex.status is not None:
                            ex.extra_responses += 1
                        else:
                            ex.status = payload[0] if payload else 0
                            ex.data = payload[1:] if len(payload) > 1 else b""
                            done = True
                    else:  # STREAM
                        hdr = payload[0] if payload else 0
                        seg = Segment(index=hdr & self.proto.STREAM_IMASK,
                                      last=bool(hdr & self.proto.STREAM_LAST),
                                      payload=payload[1:], t_ms=t)
                        if last_seg_t is not None:
                            self.m_seggap.add(t - last_seg_t)
                        last_seg_t = t
                        stream_arg = arg_rx
                        ex.segments.append(seg)
                        assembled = self._asm.push(StreamFrame(
                            node=node, obj=obj, arg=arg_rx,
                            index=seg.index, last=seg.last, payload=seg.payload))
                        if assembled is not None and ex.payload is None:
                            ex.payload = assembled
                            # Czas domkniecia mierzony TU, a nie po wyjsciu
                            # z petli: dalej moze jeszcze trwac okno
                            # domykajace, ktore nie nalezy do czasu odpowiedzi
                            # wezla.
                            ex.complete_ms = (time.perf_counter() - t_send) * 1000.0
                            done = True

                remaining = deadline - time.perf_counter()
                if done and settle <= 0:
                    break
                if done:
                    # Okno domykajace: czekamy mimo kompletnej odpowiedzi, zeby
                    # zobaczyc ramki nadmiarowe. Trwa DOKLADNIE `settle`, a nie
                    # do konca limitu oczekiwania — inaczej kazda wymiana
                    # z oknem domykajacym trwalaby pelny limit.
                    deadline = time.perf_counter() + settle
                    settle = 0.0
                    remaining = deadline - time.perf_counter()
                if remaining <= 0:
                    break
                self._cv.wait(remaining)

            self._pending_key = None
            self._pending = []

        if ex.payload is not None:
            self.m_stream.add(ex.complete_ms)
        elif ex.status is not None:
            self.m_latency.add(ex.latency_ms or 0.0)
        elif ex.segments:
            # Transfer niekompletny: porzucamy go i odnotowujemy, czego zabraklo.
            # Nigdy nie sklejamy tego, co dotarlo — patrz komentarz na gorze pliku.
            incomplete = self._asm.expire(node, opcode, stream_arg or 0)
            if incomplete is not None:
                ex.missing = list(incomplete.missing)
            else:
                got = {s.index for s in ex.segments}
                ex.missing = [i for i in range(max(got) + 1) if i not in got]
            self.timeouts += 1
        else:
            self.timeouts += 1

        return ex

    # ----------------------------------------------------------- pomocnicze --
    def sniff(self, seconds: float) -> None:
        """Bierny nasluch — ramki zbiera watek odbiorczy."""
        end = time.perf_counter() + seconds
        while time.perf_counter() < end:
            time.sleep(min(0.05, max(0.0, end - time.perf_counter())))

    def alive(self, attempts: int = 3, timeout: float = 0.4) -> bool:
        """Czy wezel odpowiada na PING. Uzywane po sondach ryzykownych."""
        if not self.can_transmit:
            return False
        for _ in range(attempts):
            ex = self.request(self.std.opcode("PING"), timeout=timeout,
                              note="PING (kontrola zywotnosci)")
            if ex.status is not None:
                return True
        return False

    def telemetry_by_channel(self) -> dict:
        out: dict = {}
        for t in self.telemetry:
            out.setdefault(t.channel, []).append(t)
        return out

    def events_of(self, code: int) -> list:
        return [e for e in self.events if e.code == code]

    def measurements(self) -> list:
        return [self.m_latency, self.m_stream, self.m_seggap]

    def close(self) -> None:
        self._stop.set()
        self._reader.join(timeout=1.5)
        try:
            self.transport.close()
        except Exception:
            pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.close()
