"""
Transporty — jedyne miejsce zalezne od sprzetu.

    slcan   adapter Lawicel na porcie szeregowym (WeAct USB2CANFDV1 i zgodne)
    replay  odtwarzanie nagranego ruchu; pasywny, nie nadaje
    sim     wezel wzorcowy w tym samym procesie, z opcjonalna usterka

Transport deklaruje `can_transmit`. Runner czyta te wlasnosc i sam obniza
poziom ingerencji do pasywnego, zamiast probowac nadawac i przewracac sie na
wyjatku.
"""
from __future__ import annotations


def open_transport(kind: str, std, **kwargs):
    """Otwiera transport wskazanego rodzaju.

    kind:
        "slcan"  wymaga `channel`; opcjonalnie `bitrate`, `btr`, `tty_baudrate`
        "replay" wymaga `path`; opcjonalnie `speed`
        "sim"    opcjonalnie `node`, `fault`
    """
    kind = (kind or "").lower()
    if kind == "slcan":
        from .slcan import SlcanTransport
        return SlcanTransport(**kwargs)
    if kind == "replay":
        from .replay import ReplayTransport
        return ReplayTransport(**kwargs)
    if kind in ("sim", "simulated", "symulator"):
        from .simulated import SimulatedTransport
        return SimulatedTransport(std, **kwargs)
    raise SystemExit(f"Nieznany transport '{kind}'. Dostepne: slcan, replay, sim.")
