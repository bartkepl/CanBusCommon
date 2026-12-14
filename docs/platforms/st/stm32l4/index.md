# Realizacja STM32L4 (nienormatywna)

Przykład realizacji standardu na STM32L4. Wzorcem jest STM32L432KC
z kontrolerem bxCAN i HAL STM32CubeL4. Bootloadera używają MPCC,
CanGnssNode i CanGeigerProbe, a bazy `wsc_*` CanGnssNode i CanGeigerProbe.
MPSWP ma bootloader v1.0 zamrożony (ADR 0002) i własną aplikację na tym
samym układzie.

Źródła leżą w `platforms/st/stm32l4/` w repozytorium
([ADR 0012](../../../adr/0012-standard-i-realizacje-platformowe.md)):

| Katalog | Zawartość | Opis |
|---|---|---|
| `bootloader/` | `bl_*.c`, `bl.h`, szablon `bl_board.h` | [Bootloader STM32L4](bootloader.md) |
| `firmware/` | moduły `wsc_*`, szablon `wsc_port.h`, testy | [Wspólna baza firmware](firmware.md) |
| `tools/test_firmware.py` | testy modułów na PC i kompilacja krzyżowa | [Wspólna baza firmware](firmware.md#testy) |

Kroki włączenia do projektu węzła (CubeMX, foldery połączone, `bl_board.h`,
`wsc_port.h`) opisuje [Integracja węzła STM32L4](integracja.md).

## Wymagania standardu a ich realizacja na STM32L4

Standard formułuje wymagania przez zachowanie na magistrali. Poniższa tabela
pokazuje, jak realizuje je ta platforma. Inna platforma realizuje te same
wymagania własnymi środkami.

| Wymaganie standardu | Realizacja STM32L4 |
|---|---|
| Automatyczna retransmisja ramki po przegranym arbitrażu albo błędzie ([ADR 0008](../../../adr/0008-retransmisja-can.md)) | `AutoRetransmission = ENABLE`, bit `CAN_MCR.NART` = 0; bootloader czyści `NART` sam w `bl_can_setup()` |
| Ramki o jednakowym identyfikatorze nadawane w kolejności zgłoszenia ([Telemetria](../../../telemetria.md)) | `TransmitFifoPriority = ENABLE`; bez tego bxCAN nadaje według numeru skrzynki |
| Tolerancja zegara układu bitu ≥ 0,9 % przy taktowaniu RC bez korekty ([ADR 0009](../../../adr/0009-taktowanie-bitu-can.md)) | przy 4 MHz: Prescaler 1, BS1 5, BS2 2, SJW 2 (punkt próbkowania 75 %, tolerancja 0,98 %); bootloader (MSI bez korekty z LSE) wpisuje to do `CAN_BTR` sam; aplikacja przy pracy bez LSE ustawia to samo |
| Znacznik chwili SOF ramki synchronizacji ([Wspólna oś czasu](../../../czas.md)) | licznik bxCAN w trybie TTCM, [szczegóły niżej](#wspolna-os-czasu) |
| Węzeł bez potwierdzeń nie retransmituje bez końca ([ADR 0013](../../../adr/0013-wezel-bez-potwierdzen.md)) | `wsc_can`: wykrycie `CAN_ESR.EPVF` i `CAN_ESR.LEC` = 0b011, anulowanie przez `CAN_TSR.ABRQx` |
| Przyczyna resetu w `BOOT` ([Telemetria](../../../telemetria.md#boot-0x01)) | bity `RCC_CSR`: `LPWRRSTF`, `WWDGRSTF`, `IWDGRSTF`, `SFTRSTF`, `BORRSTF`, `PINRSTF`, `OBLRSTF` |
| Flaga zewnętrznego wzorca zegara (`LSE` w `HEARTBEAT`, `LSE_ACTIVE` w `GET_STATUS`) | kwarc 32,768 kHz (LSE) pracuje i koryguje MSI (autotrim, `MSIPLLEN`) |
| Unikalny identyfikator układu (`UID` w ramce identyfikacyjnej) | 96-bitowy UID STM32 spod `UID_BASE` |
| Wejście w bootloader na żądanie (`ENTER_BOOTLOADER`) | znacznik `0xB00710AD` w SRAM2 (`0x10000000`) i reset programowy, [szczegóły](bootloader.md#wejscie-na-zadanie-aplikacji) |
| Długość obrazu wielokrotnością jednostki zapisu ([Kontrakt bootloadera](../../../bootloader.md)) | jednostka zapisu Flash STM32L4 to słowo podwójne (8 B) |

## Wspólna oś czasu

Wskazówki realizacyjne wzorca czasu (do potwierdzenia pomiarem):

- licznik TTCM tyka co czas bitu i przechwytuje SOF zarówno przy nadaniu
  (`TDTxR.TIME`), jak i przy odbiorze (`RDTxR.TIME`), ale jego bieżącej
  wartości nie da się odczytać. Powiązanie z timerem MCU robi się
  w przerwaniu „nadanie zakończone” / „ramka odebrana”: tick timera minus
  długość ramki w bitach (z bitami wypychania; obie strony znają treść
  ramki), z filtrem minimum na wielu ramkach, który odrzuca opóźnione
  przerwania;
- przerwania CAN i przechwytywania PPS mają najwyższy priorytet, a odczyt
  NMEA i I2C jest poza ścieżką czasową;
- podstawą czasu wzorca jest 32-bitowy timer z przechwytywaniem zbocza PPS
  i ciągłym pomiarem liczby ticków na sekundę.

Wymagania i realizację wzorca w CanGnssNode opisuje
`CanGnssNode/docs/WYMAGANIA_CZAS_2.1.md`.

## Narzędzia

`tools/archive_release.py` (w korzeniu repozytorium, bo wołają go procedury
wydań węzłów) buduje obraz `.bin` poleceniem
`arm-none-eabi-objcopy -O binary --gap-fill 0xFF` i dopełnia go do
wielokrotności 8 B. To krok specyficzny dla toolchainu ARM GCC. Manifest
(`app_len`, `app_crc32`) wynika z kontraktu bootloadera i nie zależy od
platformy.
