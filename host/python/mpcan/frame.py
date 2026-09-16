"""Lekka reprezentacja ramki CAN, niezalezna od backendu (python-can / wirtualny)."""
from __future__ import annotations
import time
from dataclasses import dataclass, field


@dataclass
class Frame:
    can_id: int                 # rozszerzony identyfikator 29-bit
    data: bytes = b""           # 0..8 bajtow
    is_extended: bool = True
    timestamp: float = field(default_factory=time.time)

    def __post_init__(self):
        if not (0 <= self.can_id < (1 << 29)):
            raise ValueError(f"can_id 0x{self.can_id:X} poza zakresem 29-bit")
        if len(self.data) > 8:
            raise ValueError("ramka CAN 2.0B: maks. 8 bajtow danych")
        self.data = bytes(self.data)

    def __str__(self) -> str:
        return f"0x{self.can_id:08X} [{len(self.data)}] " + " ".join(f"{b:02X}" for b in self.data)
