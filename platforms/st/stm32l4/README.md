# Realizacja STM32L4 (nienormatywna)

Przykład realizacji standardu CanBusCommon na STM32L4 (wzorzec: STM32L432KC,
kontroler bxCAN, HAL STM32CubeL4). Używają jej MPCC, CanGnssNode
i CanGeigerProbe.

Dokumentacja na stronie: [Realizacja STM32L4](../../../docs/platforms/st/stm32l4/index.md),
z tabelą, jak wymagania standardu przekładają się na rejestry i konfigurację.

| Katalog | Zawartość | Opis |
|---|---|---|
| [`bootloader/`](bootloader/) | `bl_*.c`, `bl.h`, szablon `bl_board.h` | [kontrakt bootloadera](../../../docs/bootloader.md), [realizacja](../../../docs/platforms/st/stm32l4/bootloader.md), [README](bootloader/README.md) |
| [`firmware/`](firmware/) | moduły `wsc_*`, szablon `wsc_port.h`, testy | [wspólna baza firmware](../../../docs/platforms/st/stm32l4/firmware.md), [README](firmware/README.md) |
| [`tools/test_firmware.py`](tools/test_firmware.py) | testy modułów na PC i kompilacja krzyżowa | — |

Kod nie zawiera sterowników ST, tylko wywołuje HAL. Sterowniki dostarcza
projekt węzła (CubeMX/CubeIDE).

Testy:

```bash
python platforms/st/stm32l4/tools/test_firmware.py
```

Kompilacja krzyżowa wymaga `arm-none-eabi-gcc` (PATH albo `ARM_GCC`) i
projektu z HAL STM32L4 (`WSC_HAL_PROJECT`, domyślnie `../MPCC/firmware/MPCC`
obok repozytorium). Bez nich krok jest pomijany z komunikatem.

Ścieżki w projekcie węzła (podmoduł `common/`):

- nagłówki: `common/platforms/st/stm32l4/firmware/Inc`;
- źródła (linked folder): `common/platforms/st/stm32l4/firmware/Src`;
- bootloader: `common/platforms/st/stm32l4/bootloader`.
