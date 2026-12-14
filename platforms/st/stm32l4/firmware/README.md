# Wspólna baza firmware węzła (`wsc_*`)

Jedno źródło modułów aplikacji dla węzłów rodziny (STM32L432KC):
[ADR 0011](../../../../docs/adr/0011-wspolna-baza-firmware.md). Opis modułów, sposób
włączenia do węzła i porty: [docs/platforms/st/stm32l4/firmware.md](../../../../docs/platforms/st/stm32l4/firmware.md).

| Ścieżka | Zawartość |
|---|---|
| `Inc/`, `Src/` | moduły `wsc_*`; **nie edytować kopii w węzłach** |
| `wsc_port.h.template` | konfiguracja płytki, kopiowana do `Core/Inc/wsc_port.h` węzła |
| `tests/` | testy na PC i testowy `device.yaml` (urządzenie FwTest, poza rejestrem) |

Testy uruchamia się z katalogu głównego repozytorium:

```
python platforms/st/stm32l4/tools/test_firmware.py
```
