# 0006. Bootloader wyłącznie CAN — transport UART usunięty

**Stan:** przyjęta · **Data:** 2026-11-15
**Dotyczy:** CanBusCommon, MPCC, CanGeigerProbe, CanGnssNode, aplikacje hosta
MPSWP i MPCC, CanSensorHub
**Zastępuje:** CanGeigerProbe ADR 0001 (bootloader bez UART — obejście zaślepką)

## Kontekst

Wspólny bootloader obsługiwał dwa transporty: CAN i UART. UART pochodził
z MPSWP i MPCC, gdzie pełnił rolę zapasowego kanału programowania, a źródła
zakładały jego obecność w każdym węźle: `bl_core_run()` przyjmowała
`UART_HandleTypeDef *`, a pętla wywoływała `HAL_UART_DeInit()`,
`bl_uart_setup()` i `bl_uart_poll()` bezwarunkowo.

Przegląd z 2026-11-15 wykazał, że **żaden węzeł nie ma dostępu do tego
transportu**:

| Węzeł | UART w bootloaderze | Dostęp |
|---|---|---|
| MPSWP | obecny w obrazie v1.0 (lokalne kopie, ADR 0002) | brak — moduł zalany, port niewyprowadzony |
| MPCC | obecny (wspólne źródła) | zbędny — SWD dostępne, bootloader wymienialny |
| CanGeigerProbe | brak wolnego USART | — |
| CanGnssNode | brak wolnego USART (USART2 — odbiornik GNSS) | — |

Oba nowe węzły musiały kompilować wspólne źródła z obejściem: `bl_uart.c`
wyłączony z budowy, lokalna zaślepka, `bl_core_run(&hcan1, NULL)` i symbol
`HAL_UART_MODULE_ENABLED` w ustawieniach preprocesora projektu. Dwie
identyczne zaślepki w dwóch repozytoriach to zaczątek tej samej klasy
rozjazdu, co okno „knock” w MPCC sprzed ADR 0002.

Notatki z repozytoriów nowych węzłów (`NOTATKA_BOOTLOADER_UART.md`) zgłosiły
sprawę do rewizji standardu.

## Rozważane warianty

**A. Usunąć transport UART ze źródeł wspólnych.** Standard dotyczy CAN.

**B. Przełącznik `BL_TRANSPORT_UART` w `bl_board.h`.** Zachowuje UART dla
MPCC, usuwa obejście w nowych węzłach.

**C. Status quo** — zaślepki w węzłach.

Wariant B był rekomendacją pierwszego szkicu. Rozstrzygnęło ustalenie
operatora: **UART jako kanał programowania jest martwy w całej rodzinie**.
MPSWP nie ma dostępu do portu, MPCC ma SWD i może dostać nowy bootloader,
nowe węzły UART nie mają. Przełącznik utrzymywałby kod, którego nikt nie
użyje, i drugą ścieżkę budowy do sprawdzania przy każdej zmianie.

## Decyzja

**Wariant A.** Od rewizji 2.1 jedynym transportem bootloadera jest CAN.

- `bootloader/bl_uart.c` usunięty; z `bl.h` znikają `bl_uart_*`,
  `BL_HELLO_U_OFF_*` i `BL_OP_PROG_BLOCK`.
- **Nowa sygnatura: `bl_core_run(CAN_HandleTypeDef *hcan)`.** Zmiana jest
  celowo przełamująca: projekt, który podbije podmoduł bez dostosowania
  wywołania, zobaczy błąd kompilacji, a nie cichą zmianę zachowania.
- **Opcode 0x78 (`PROG_BLOCK`) wycofany na stałe.** Nie wraca w żadnym
  znaczeniu; zakres 0x70–0x7F nadal należy do bootloadera.
- **Status każdego opcode'u bootloadera jest daną** — sekcja
  `bootloader_opcodes` w `common.yaml` (`in_service`, `reserved`, `retired`).
  Walidator ekosystemu porównuje ją z wyliczeniem `BL_OP_*` w `bl.h`.
  Wycofanie 0x78 jest przez to faktem sprawdzalnym, a nie zdaniem w
  dokumentacji.
- **Wersja wire zostaje 1.1.** Po CAN nie zmienił się ani bit: te same
  opcode'y 0x70–0x76, ta sama odpowiedź `HELLO`, ta sama mapa pamięci.
- Drogą odzysku poza CAN jest SWD; w MPSWP — w ostateczności — BOOT0
  i fabryczny bootloader STM32.

## Konsekwencje

| Repozytorium | Skutek |
|---|---|
| CanBusCommon | źródła, szablon `bl_board.h`, `bootloader/README.md`, `docs/bootloader.md` |
| MPSWP | **bez zmian** w bootloaderze (lokalne kopie, ADR 0002). UART w obrazie v1.0 nieosiągalny i niegroźny. Aplikacja PC: obsługa UART we flasherze do usunięcia |
| MPCC | przy podbitce podmodułu: `bl_core_run(&hcan1)` w `MPCC_BL/main.c`, USART1 usunięty z `.ioc` bootloadera, przebudowa, wgranie przez SWD, nowe archiwum w `releases/`. Wgrany bootloader 1.1 działa dalej bez zmian. `milpsucan`: `UartLink`, `--uart`, `uart_encode` do usunięcia |
| CanGeigerProbe, CanGnssNode | zaślepka `bl_uart_none.c` i definicja `HAL_UART_MODULE_ENABLED` zbędne; projekt bootloadera wraca do samych źródeł wspólnych |
| CanSensorHub | stała `BlOpcodes.ProgBlockUart` usunięta (nieużywana) |

Wymóg „każde narzędzie hosta obsługuje bootloader v1.0” pozostaje — **po
CAN**. Programowanie po UART nie jest już częścią standardu.

`base_hash` zmienia się, bo `common.yaml` zyskuje sekcję
`bootloader_opcodes`.

## Weryfikacja

- Wspólne źródła skompilowane `arm-none-eabi-gcc -Os -Wall -Wextra`
  z nagłówkami MPCC_BL i **wyłączonym modułem HAL UART** — bez błędów
  i ostrzeżeń. Zajętość źródeł wspólnych spadła o około 600 B flasha
  i 612 B RAM, a linker nie dołącza już sterownika HAL UART.
- Test negatywny walidatora: przywrócenie 0x78 w `bl.h` oraz oznaczenie go
  w standardzie jako `in_service` — oba wykryte.

**Niezweryfikowane:** pełna budowa w STM32CubeIDE i praca na sprzęcie. To
należy do repozytoriów węzłów (MPCC przy najbliższej przebudowie
bootloadera, nowe węzły przy pierwszej budowie).
