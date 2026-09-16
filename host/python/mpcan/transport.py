"""
Warstwa transportu: abstrakcja nad magistrala, niezalezna od backendu.

Backendy:
  - VirtualTransport / VirtualBus  — wewnatrzprocesowa magistrala (testy, symulator)
  - CanTransport                   — python-can (slcan / inny), import leniwy

Slcan (WeActStudio USB2CANFDV1 jako port COM):
    CanTransport(interface="slcan", channel="COM5", bitrate=500000)
"""
from __future__ import annotations
import queue
import threading
from typing import Callable, Optional

from .frame import Frame


class Transport:
    """Wspolny interfejs transportu + opcjonalny watek nasluchu."""

    def __init__(self):
        self._listener: Optional[threading.Thread] = None
        self._stop = threading.Event()

    # --- do nadpisania ---
    def send(self, frame: Frame) -> None:
        raise NotImplementedError

    def recv(self, timeout: Optional[float] = None) -> Optional[Frame]:
        raise NotImplementedError

    def close(self) -> None:
        pass

    # --- asynchroniczny nasluch ---
    def start_listener(self, callback: Callable[[Frame], None]) -> None:
        def run():
            while not self._stop.is_set():
                fr = self.recv(timeout=0.2)
                if fr is not None:
                    try:
                        callback(fr)
                    except Exception:  # callback nie moze zabic watku
                        pass

        self._stop.clear()
        self._listener = threading.Thread(target=run, daemon=True, name="wsc-rx")
        self._listener.start()

    def stop_listener(self) -> None:
        self._stop.set()
        if self._listener is not None:
            self._listener.join(timeout=1.0)
            self._listener = None

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        self.stop_listener()
        self.close()


# --------------------------------------------------------------------------- #
#  Wirtualna magistrala (bez sprzetu)
# --------------------------------------------------------------------------- #
class VirtualBus:
    """Hub rozsylajacy ramki do wszystkich podlaczonych endpointow (poza nadawca)."""

    def __init__(self):
        self._eps: list[VirtualTransport] = []
        self._lock = threading.Lock()

    def attach(self, ep: "VirtualTransport") -> None:
        with self._lock:
            self._eps.append(ep)

    def detach(self, ep: "VirtualTransport") -> None:
        with self._lock:
            if ep in self._eps:
                self._eps.remove(ep)

    def publish(self, sender: "VirtualTransport", frame: Frame) -> None:
        with self._lock:
            targets = [e for e in self._eps if e is not sender]
        for ep in targets:
            ep._inbox.put(frame)

    def endpoint(self) -> "VirtualTransport":
        return VirtualTransport(self)


class VirtualTransport(Transport):
    def __init__(self, bus: VirtualBus):
        super().__init__()
        self._bus = bus
        self._inbox: "queue.Queue[Frame]" = queue.Queue()
        bus.attach(self)

    def send(self, frame: Frame) -> None:
        self._bus.publish(self, frame)

    def recv(self, timeout: Optional[float] = None) -> Optional[Frame]:
        try:
            return self._inbox.get(timeout=timeout)
        except queue.Empty:
            return None

    def close(self) -> None:
        self._bus.detach(self)


# --------------------------------------------------------------------------- #
#  Backend python-can (slcan itp.)
# --------------------------------------------------------------------------- #
class CanTransport(Transport):
    def __init__(self, interface: str = "slcan", channel: str = "COM5",
                 bitrate: int = 500000, **kwargs):
        super().__init__()
        try:
            import can  # import leniwy — nie wymagamy go dla testow/symulatora
        except ImportError as e:
            raise RuntimeError(
                "Backend CAN wymaga pakietu 'python-can' (pip install python-can)."
            ) from e
        self._can = can
        self.bus = can.Bus(interface=interface, channel=channel, bitrate=bitrate, **kwargs)

    def send(self, frame: Frame) -> None:
        self.bus.send(self._can.Message(
            arbitration_id=frame.can_id,
            is_extended_id=frame.is_extended,
            data=frame.data,
        ))

    def recv(self, timeout: Optional[float] = None) -> Optional[Frame]:
        m = self.bus.recv(timeout=timeout)
        if m is None:
            return None
        return Frame(m.arbitration_id, bytes(m.data),
                     is_extended=m.is_extended_id, timestamp=m.timestamp)

    def close(self) -> None:
        try:
            self.bus.shutdown()
        except Exception:
            pass
