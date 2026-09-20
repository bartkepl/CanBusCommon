"""
canconf — tester zgodnosci wezla ze wspolna baza protokolu CanBusCommon.

Bada wezel metoda czarnej skrzynki: nie zna jego typu, nie ma jego device.yaml
i nie potrzebuje ich, bo caly zakres sprawdzenia wyprowadza z warstwy
uniwersalnej i rejestrow globalnych, wczytywanych z YAML-a w czasie dzialania.

    from canconf import standard, runner, transports
    from canconf.verdict import Level

    std = standard.load()
    tr = transports.open_transport("slcan", std, channel="COM5")
    wynik = runner.run(tr, node=0x01, std=std, level=Level.READONLY)
    print(wynik.conclusion)
"""
from .version import VERSION

__all__ = ["VERSION"]
