"""
Suity kontrolne w kolejnosci wykonania.

Kolejnosc nie jest dowolna — kazda suita korzysta z obrazu wezla zbudowanego
przez poprzednie:

    identity      ramka identyfikacyjna; bez niej nie wiadomo, jaki to profil,
                  a wiec ktore kontrole w ogole maja zastosowanie
    commands      skan zakresu opcode'ow; wypelnia mape obslugiwanych komend,
                  z ktorej korzystaja wszystkie nastepne suity
    params        LIST_PARAMS i odczyty; dostarcza wartosci CAL_LOCK,
                  TELEMETRY_PERIOD i HEARTBEAT_PERIOD, potrzebnych pozniej
    sensors       LIST_SENSORS zestawiony z bitmapami GET_STATUS
    channels      LIST_CHANNELS i READ_AVG
    capabilities  zestawienie bitmapy z tym, co ustalily suity powyzej
    errors        bajty zabezpieczajace i kody bledow
    stream        postac transferow i zachowanie pod obciazeniem
    addressing    filtracja adresu i wykrywanie konfliktu
    writes        zapisy z przywroceniem (poziom WRITE)
    calibration   CAL_POINT i CAL_DATE (rewizja 2.2), tylko przy zdolnosci
    disruptive    operacje nieodwracalne (poziom FULL)
    passive       telemetria, zdarzenia i czasy — na materiale zebranym przez
                  CALY przebieg, uzupelnionym oknem obserwacji na koncu

Suita pasywna jest ostatnia celowo: watek odbiorczy zbiera telemetrie i
zdarzenia od chwili otwarcia lacznosci, wiec im dluzej trwa czesc czynna, tym
wiecej materialu ma czesc bierna — bez wydluzania calosci.
"""
from __future__ import annotations

from . import (addressing, calibration, capabilities, channels, commands,
               disruptive, errors, identity, params, passive, sensors, stream,
               writes)

SUITES = [
    identity,
    commands,
    params,
    sensors,
    channels,
    capabilities,
    errors,
    stream,
    addressing,
    writes,
    calibration,
    disruptive,
]

# Wykonywana po oknie obserwacji, osobno od powyzszych.
PASSIVE_SUITE = passive

__all__ = ["SUITES", "PASSIVE_SUITE"]
