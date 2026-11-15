# Notatka — transport UART bootloadera

**Data:** 2026-11-15 · **Charakter:** materiał do przyszłej rewizji standardu;
nie zmienia obowiązujących źródeł ani kontraktu.

## Stan

Wspólny bootloader (`bootloader/`) obsługuje transport CAN i transport UART.
Transport UART jest zaszłością węzłów MPSWP i MPCC, w których pełnił rolę
zapasowego kanału programowania. Nie jest częścią kontraktu wire bootloadera
po CAN.

Źródła zakładają obecność UART w każdym węźle: `bl_core_run()` przyjmuje
`UART_HandleTypeDef *`, a `bl_core.c` wywołuje `HAL_UART_DeInit()`,
`bl_uart_setup()` i `bl_uart_poll()` bezwarunkowo. Węzeł bez skonfigurowanego
USART nie kompiluje się bez obejścia po stronie projektu.

## Węzeł bez UART

CanGeigerProbe nie ma wolnego USART; jego bootloader pracuje wyłącznie po
CAN. Obejście bez zmian w źródłach wspólnych opisuje
[ADR 0001 CanGeigerProbe](https://github.com/bartkepl/CanGeigerProbe/blob/main/docs/adr/0001-bootloader-bez-uart.md):
`bl_uart.c` wyłączony z budowy i zastąpiony zaślepką, `bl_core_run(&hcan1, NULL)`,
`HAL_UART_MODULE_ENABLED` w ustawieniach preprocesora projektu.

## Kierunek rewizji

Usunięcie transportu UART ze źródeł wspólnych (albo uczynienie go opcjonalnym)
przy najbliższej rewizji standardu. Do rozstrzygnięcia przy tej rewizji:

- narzędzia hosta korzystające z UART (programowanie po UART w CLI
  `app/milpsucan` MPCC);
- węzły, w których transport UART jest dziś skonfigurowany (MPSWP, MPCC);
  zalany MPSWP i tak nie otrzyma nowego bootloadera, więc zmiana nie dotyczy
  pracującego w nim obrazu v1.0;
- zachowanie zgodności sygnatury `bl_core_run()` z istniejącymi projektami.
