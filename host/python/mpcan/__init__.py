"""
mpcan — wspolna biblioteka hosta dla magistrali CAN.

Warstwa uniwersalna protokolu, jedna dla wszystkich wezlow. Kazda aplikacja
(GUI MPCC, GUI MPSWP, logger na Raspberry Pi, CanSensorHub) wiaze ja z
wygenerowanym protocol_gen swojego urzadzenia:

    from mpcan import Codec, StreamAssembler, Frame
    from . import protocol_gen as proto

    codec = Codec(proto)
    msg = codec.decode(frame)

Zawartosc:
    frame.py      reprezentacja ramki CAN, niezalezna od backendu
    transport.py  transporty: slcan (python-can) i wirtualny do symulacji
    codec.py      dekodowanie/budowanie ramek, skladanie STREAM
    profile.py    rozpoznawanie profilu wezla i zgodnosc wsteczna (0/1/2)

Komendy DEVICE SPECIFIC (OBJ >= 0x80) nie naleza tutaj — buduje je cienka
warstwa w aplikacji urzadzenia, przez codec.request(...).
"""
from .frame import Frame
from .codec import (
    Codec, StreamAssembler,
    Telemetry, Response, StreamFrame, Event, Request,
    DeviceStatus, DeviceInfo, Message,
)
from . import profile

__all__ = [
    "Frame", "Codec", "StreamAssembler",
    "Telemetry", "Response", "StreamFrame", "Event", "Request",
    "DeviceStatus", "DeviceInfo", "Message", "profile",
]
