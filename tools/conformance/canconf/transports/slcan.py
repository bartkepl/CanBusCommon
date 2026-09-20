"""
Transport slcan — adapter CAN widoczny jako port szeregowy.

Obejmuje kazdy adapter mowiacy protokolem Lawicel ASCII (slcan), a wiec takze
WeActStudio USB2CANFDV1, ktorego uzywaja pozostale narzedzia tego ekosystemu.
Kanal to nazwa portu: "COM5" na Windowsie, "/dev/ttyACM0" na Linuksie.

Predkosci
---------
Protokol Lawicel ma dziewiec predkosci nazwanych (S0..S8): 10, 20, 50, 100,
125, 250, 500, 800 kbit/s i 1 Mbit/s. Wartosc spoza tej listy adapter przyjmie
tylko jako para rejestrow BTR ("sXXYY"), ktora zalezy od jego kwarcu — dlatego
predkosc niestandardowa trzeba podac wprost jako `btr`, a tester nie probuje jej
wyliczac. Wyliczona blednie dawalaby polaczenie, ktore pozornie dziala i gubi
ramki, co jest gorsze od odmowy.
"""
from __future__ import annotations

from ..standard import Frame

# Predkosci nazwane protokolu Lawicel. Zrodlo: specyfikacja slcan; ta sama
# tablica jest w python-can i w CanSensorHub.Core.Can.SlcanTransport.
NAMED_BITRATES = [10_000, 20_000, 50_000, 100_000, 125_000,
                  250_000, 500_000, 800_000, 1_000_000]


class SlcanTransport:
    """Cienka warstwa nad backendem slcan biblioteki python-can."""

    can_transmit = True

    def __init__(self, channel: str, bitrate: int = 500_000,
                 btr: str | None = None, tty_baudrate: int = 115_200,
                 **kwargs):
        try:
            import can
        except ImportError as exc:                       # pragma: no cover
            raise SystemExit(
                "Transport slcan wymaga pakietu python-can:\n"
                "    pip install python-can") from exc

        if btr is None and bitrate not in NAMED_BITRATES:
            raise SystemExit(
                f"Predkosc {bitrate} bit/s nie nalezy do predkosci nazwanych "
                f"protokolu Lawicel.\n"
                f"Dostepne: {', '.join(str(b) for b in NAMED_BITRATES)}.\n"
                f"Dla predkosci niestandardowej podaj rejestry BTR adaptera "
                f"opcja --btr (np. --btr 031C).")

        self._can = can
        opts = dict(channel=channel, ttyBaudrate=tty_baudrate)
        if btr is not None:
            opts["btr"] = btr
        else:
            opts["bitrate"] = bitrate
        opts.update(kwargs)

        try:
            self.bus = can.Bus(interface="slcan", **opts)
        except Exception as exc:
            raise SystemExit(
                f"Nie udalo sie otworzyc adaptera slcan na {channel}: {exc}\n"
                f"Sprawdz, czy port jest wolny (zamknij inne narzedzia "
                f"korzystajace z magistrali) i czy nazwa portu jest poprawna.") from exc

        rate = f"BTR {btr}" if btr else f"{bitrate // 1000} kbit/s"
        self.description = f"slcan {channel} @ {rate}"

    def send(self, frame: Frame) -> None:
        self.bus.send(self._can.Message(
            arbitration_id=frame.can_id,
            is_extended_id=frame.is_extended,
            data=frame.data))

    def recv(self, timeout: float | None = None) -> Frame | None:
        msg = self.bus.recv(timeout=timeout)
        if msg is None or msg.is_error_frame:
            return None
        return Frame(msg.arbitration_id, bytes(msg.data),
                     is_extended=msg.is_extended_id, timestamp=msg.timestamp)

    def close(self) -> None:
        try:
            self.bus.shutdown()
        except Exception:
            pass


def list_ports() -> list:
    """Porty szeregowe widoczne w systemie — do listy wyboru w GUI."""
    try:
        from serial.tools import list_ports as _lp
    except ImportError:
        return []
    return [(p.device, p.description or "") for p in _lp.comports()]
