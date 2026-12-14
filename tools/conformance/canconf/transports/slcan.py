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

import time

from ..standard import Frame

# Predkosci nazwane protokolu Lawicel. Zrodlo: specyfikacja slcan; ta sama
# tablica jest w python-can i w CanSensorHub.Core.Can.SlcanTransport.
NAMED_BITRATES = [10_000, 20_000, 50_000, 100_000, 125_000,
                  250_000, 500_000, 800_000, 1_000_000]

# Przerwy po kolejnych nieudanych probach otwarcia portu.
OPEN_RETRY_PAUSES_S = (0.5, 1.0, 2.0)


def reset_adapter(channel: str, tty_baudrate: int = 115_200) -> bool:
    """
    Przywraca adapter do stanu wyjsciowego: konczy urwane polecenie (CR),
    zamyka kanal CAN (C) i czysci bufory portu. Linii DTR/RTS celowo nie
    rusza — w adapterach na ESP32/CH340 ich przelaczenie restartuje uklad albo
    wprowadza go w bootloader.

    Zwraca False, gdy portu nie dalo sie otworzyc (blad zglosi wlasciwe
    otwarcie, z pelnym komunikatem).
    """
    try:
        import serial
    except ImportError:                                  # pragma: no cover
        return False
    try:
        with serial.Serial(channel, tty_baudrate, timeout=0.2,
                           write_timeout=0.5) as port:
            port.reset_input_buffer()
            port.write(b"\r\r\rC\r")
            port.flush()
            time.sleep(0.1)
            port.reset_input_buffer()
            port.reset_output_buffer()
    except Exception:
        return False
    time.sleep(0.2)
    return True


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

        # Adapter po przerwanej sesji (inne narzedzie, zabity proces) potrafi
        # zostac z otwartym kanalem albo urwanym poleceniem w buforze i wtedy
        # odrzuca konfiguracje portu (Windows: OSError 121, limit czasu
        # semafora). Dlatego przed kazdym otwarciem reset, a otwarcie z kilkoma
        # probami.
        last_exc = None
        for attempt, pause in enumerate(OPEN_RETRY_PAUSES_S):
            reset_adapter(channel, tty_baudrate)
            try:
                self.bus = can.Bus(interface="slcan", **opts)
                break
            except Exception as exc:
                last_exc = exc
                time.sleep(pause)
        else:
            raise SystemExit(
                f"Nie udalo sie otworzyc adaptera slcan na {channel} "
                f"({len(OPEN_RETRY_PAUSES_S)} proby z resetem): {last_exc}\n"
                f"Sprawdz, czy port jest wolny (zamknij inne narzedzia "
                f"korzystajace z magistrali) i czy nazwa portu jest poprawna.\n"
                f"Jesli port nadal jest zajety: odlacz adapter od USB "
                f"i podlacz ponownie.") from last_exc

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
