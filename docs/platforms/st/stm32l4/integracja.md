# Integracja węzła STM32L4

Kroki specyficzne dla STM32L4 (CubeMX/CubeIDE, HAL). Wymagania
standardu, które te kroki realizują, opisuje
[Integracja nowego węzła](../../../integracja.md).

Ścieżki w projekcie węzła (podmoduł `common/`):

| Co | Ścieżka |
|---|---|
| bootloader: źródła i nagłówki | `common/platforms/st/stm32l4/bootloader` |
| baza firmware: nagłówki | `common/platforms/st/stm32l4/firmware/Inc` |
| baza firmware: źródła (folder połączony) | `common/platforms/st/stm32l4/firmware/Src` |

Do 2026-12-15 były to `common/bootloader` i `common/firmware/...`. Tabela
zmian jest w `CHANGELOG.md` w korzeniu repozytorium.

## Bootloader

1. Skopiować `common/platforms/st/stm32l4/bootloader/bl_board.h.template`
   do projektu jako `bl_board.h` i uzupełnić:

    | Stała | Znaczenie |
    |---|---|
    | `BL_NODE_ID` | adres, na którym nasłuchuje bootloader, niezależny od `NODE_ID` aplikacji |
    | `BL_DEVICE_TYPE` | wartość z rejestru typów urządzeń |
    | `BL_VER_MINOR` | `1` dla nowych węzłów |

2. Pozostałe pliki bootloadera dołączyć bez modyfikacji. Nowy węzeł dostaje
   w ten sposób poprawkę okna rozpoznania od pierwszej budowy.
3. W CubeMX nie konfigurować żadnego USART. W `USER CODE 2` wywołać
   `bl_core_run(&hcan1);`.

Retransmisję i układ bitu bootloader ustawia sam, niezależnie od `.ioc`
([Bootloader STM32L4](bootloader.md#konfiguracja-can-wymuszana-przez-bootloader)).

## Aplikacja

Konfiguracja peryferium CAN w CubeMX:

- `TransmitFifoPriority = ENABLE`, żeby ramki o jednakowym identyfikatorze
  szły w kolejności zgłoszenia;
- `AutoRetransmission = ENABLE` (`NART` = 0)
  ([ADR 0008](../../../adr/0008-retransmisja-can.md));
- jeśli aplikacja może pracować na MSI bez korekty z LSE (brak LSE, awaria
  MCP79410), układ bitu o tolerancji ≥ 0,9 %: przy 4 MHz Prescaler 1,
  BS1 5, BS2 2, SJW 2 ([ADR 0009](../../../adr/0009-taktowanie-bitu-can.md)).

Moduły aplikacji (harmonogram, konfiguracja, NVM, transport CAN, status,
autotest, odbiornik osi czasu, `CAL_POINT`, tryb „sam na magistrali”) daje
[wspólna baza firmware](firmware.md), konfigurowana dla płytki w jednym
pliku `wsc_port.h`. Okres sondy trybu „sam” ustawia się wywołaniem
`wsc_can_set_probe_period(HEARTBEAT_PERIOD)` przy starcie i po zmianie
parametru ([ADR 0013](../../../adr/0013-wezel-bez-potwierdzen.md)).
