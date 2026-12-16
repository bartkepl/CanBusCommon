# Bootloader STM32L4

Realizacja [kontraktu bootloadera](../../../bootloader.md) dla STM32L432KC.
Źródła: `platforms/st/stm32l4/bootloader/`. Per projekt pozostaje
**wyłącznie plik `bl_board.h`**: adres węzła, `DEVICE_TYPE` i opis pinów.
Kod jest niezależny od przypisania wyprowadzeń, bo makra pinów pochodzą
z nagłówka generowanego przez CubeMX.

| Plik | Rola |
|---|---|
| `bl.h` | mapa pamięci, opcode'y, kody statusu, API |
| `bl_core.c` | decyzja startowa, okno rozpoznania, skok do aplikacji, pętla główna |
| `bl_flash.c` | kasowanie, programowanie, sumy kontrolne, metadane |
| `bl_can.c` | transport CAN, odpytywanie kolejki bez przerwań |
| `bl_board.h.template` | szablon do uzupełnienia w projekcie |

Walidator porównuje wyliczenie opcode'ów w `bl.h` z sekcją
`bootloader_opcodes` standardu. Numer obecny w źródłach bez wpisu
w standardzie (albo wycofany w standardzie, a obecny w źródłach) zatrzymuje
walidację.

## Mapa pamięci

| Obszar | Adres | Rozmiar | Strony |
|---|---|---|---|
| Bootloader | `0x08000000` | 16 KB | 0–6 |
| Metadane aplikacji | `0x08003800` | 2 KB | 7 |
| Aplikacja | `0x08004000` | 238 KB | 8–126 |
| Pamięć nieulotna aplikacji | `0x0803F800` | 2 KB | 127 |

Maksymalny rozmiar aplikacji wynosi `0x3B800`, czyli 243 712 B.

Pamięć Flash STM32L4 programowana jest słowami podwójnymi (8 B). Stąd
wymóg kontraktu, żeby długość obrazu była wielokrotnością ośmiu.

Jedyną operacją nieodwracalną jest zapis stron 0–7. Żadna procedura
aktualizacji ich nie wykonuje, więc węzeł pozostaje odzyskiwalny na każdym
etapie (patrz [Przebieg aktualizacji aplikacji](../../../bootloader.md#przebieg-aktualizacji-aplikacji)).

## Wejście na żądanie aplikacji

Komenda `ENTER_BOOTLOADER` (opcode 0x0D, bajt `0xB0`) zapisuje znacznik
`0xB00710AD` w SRAM2 pod adresem `0x10000000` i wykonuje reset programowy.
SRAM2 jest zerowana dopiero w autoteście startowym aplikacji, więc znacznik
przetrwa reset opóźniony. Wartość i adres znacznika należą do zamrożonej
wersji 1.0 (MPSWP).

## Wywołanie w projekcie

```c
bl_core_run(&hcan1);   /* USER CODE 2 — nie wraca */
```

Do rewizji 2.0 funkcja przyjmowała dodatkowo uchwyt UART. Projekt, który
podbije podmoduł bez dostosowania wywołania, celowo dostanie błąd
kompilacji zamiast cichej zmiany zachowania. Projekt bootloadera nie
konfiguruje w CubeMX żadnego USART
([ADR 0006](../../../adr/0006-bootloader-wylacznie-can.md)). Drogą odzysku
węzła poza CAN jest SWD, a w MPSWP w ostateczności pin BOOT0 i fabryczny
bootloader STM32.

## Konfiguracja CAN wymuszana przez bootloader

`bl_can_setup()` przed `HAL_CAN_Start()` ustawia peryferium niezależnie od
`.ioc`:

- **retransmisja:** czyści `NART`, czyli włącza automatyczną retransmisję
  ([ADR 0008](../../../adr/0008-retransmisja-can.md));
- **układ bitu:** gdy PCLK1 jest wielokrotnością 4 MHz, wpisuje do `CAN_BTR`
  BS1 5 / BS2 2 / SJW 2 (punkt próbkowania 75 %, tolerancja zegara ok.
  0,98 %). Bootloader pracuje na MSI bez korekty z LSE, a układ domyślny
  CubeMX (BS1 6 / BS2 1 / SJW 1) toleruje tylko ok. 0,48 %, czyli tyle, ile
  wynosi dokładność samego MSI
  ([ADR 0009](../../../adr/0009-taktowanie-bitu-can.md)).

Zamrożony bootloader MPSWP v1.0 tego nie robi i zostaje z układem 87,5 %.
