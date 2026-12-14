# Wspólny bootloader CAN (STM32L432KCU6)

Jedno źródło dla wszystkich węzłów. Per projekt zostaje **wyłącznie
`bl_board.h`** — adres węzła, `DEVICE_TYPE` i opis pinów. Kod jest
pin-agnostyczny: makra pinów (`CAN_R_CTRL_Pin`, `CAN_S_Pin`, …) pochodzą
z `main.h` generowanego przez CubeMX.

| Plik | Rola |
|---|---|
| `bl.h` | kontrakt: mapa pamięci, opcode'y, kody statusu, API |
| `bl_core.c` | decyzja startowa, okno „knock", skok do aplikacji, pętla |
| `bl_flash.c` | kasowanie, programowanie, CRC, metadane |
| `bl_can.c` | transport CAN (polling FIFO0, bez przerwań) — jedyny transport |
| `bl_board.h.template` | **szablon** do skopiowania i uzupełnienia w projekcie |

Od rewizji 2.1 standardu jedynym transportem jest CAN
([ADR 0006](../../../../docs/adr/0006-bootloader-wylacznie-can.md)). Transport UART
usunięto, bo żaden węzeł nie miał do niego dostępu. Droga odzysku poza CAN:
SWD.

## Kontrakt wire v1.0 — zamrożony

Bootloader v1.0 pracuje w **zalanym, nieotwieralnym** egzemplarzu MPSWP. Nie ma
dostępu do SWD, a bootloader nie aktualizuje sam siebie. Te wartości nie mogą
się zmienić nigdy:

```
opcode'y (OBJ)    0x70..0x76 po CAN (0x77 rezerwa, 0x78 wycofany)
blok transferu    512 B / 64 ramki po 8 B
CRC obrazu        CRC32 zlib/IEEE
CRC bloku         CRC16/CCITT-FALSE
magic SRAM2       0xB00710AD @ 0x10000000
guard BL_OP_GO    0xA5
okno "knock"      250 ms po każdym załączeniu zasilania
mapa pamięci      BL 16 KB @ 0x08000000, META @ 0x08003800,
                  APP @ 0x08004000, NVM @ 0x0803F800
```

Zakres `OBJ` 0x70–0x7F jest zarezerwowany globalnie w
`protocol/registry/opcode_ranges.yaml` — walidator nie przepuści opcode'u
aplikacji, który by w niego wszedł.

### Rozszerzenie v1.1

Wypełnia **wolne** bajty odpowiedzi `HELLO`, nie ruszając żadnego pola v1.0:

| Bajt | v1.0 | v1.1 |
|---|---|---|
| [0] | `ver_major` | bez zmian |
| [1] | `ver_minor` | bez zmian |
| [2] | `app_valid` | bez zmian |
| [3] | 0 | **`node_id`** — przy odpytaniu broadcastem wiadomo, kto odpowiedział |
| [4:5] | `block_size` u16 | bez zmian |
| [6:7] | 0 | **`device_type`** u16 — zabezpieczenie przed wgraniem obrazu do niewłaściwego typu urządzenia |

Host czytający wg v1.0 ignoruje te bajty. Zalany MPSWP zwraca tam zera, więc
jeden flasher obsługuje oba warianty — rozpoznaje po `ver_minor`.

Ustawiane przez `BL_VER_MINOR` w `bl_board.h`. Nowe węzły: zostaw `1`.

## Poprawka przeniesiona z MPSWP

Wersja w MPCC odpowiadała `BL_ST_BAD_PARAM` na opcode spoza zakresu
bootloadera i zwracała `true` — co liczyło się jako „knock" i **zatrzymywało
bootloader w trybie programowania**. Zwykły cykliczny polling magistrali z GUI
(`GET_STATUS`, `READ_SENSOR`, `GET_TIME`) trafiał w okno 250 ms i mniej więcej
co piąty start aplikacja nie wstawała.

MPSWP to zdiagnozował i naprawił — `return false` dla opcode'ów aplikacyjnych.
Poprawka nigdy nie wróciła do MPCC. **Wspólne źródło bierze wersję z MPSWP**
i problem przestaje móc się powtórzyć w którymkolwiek węźle.

> MPCC wymaga przez to **przebudowy i ponownego wgrania bootloadera przez SWD**.
> Jest otwieralny, więc to bezpieczne. MPSWP — nigdy, jego BL zostaje jaki jest.

## Wpięcie do projektu

1. Podmoduł `common/` już wpięty (patrz `README.md` w korzeniu repo).
2. Skopiuj szablon i uzupełnij:
   ```
   cp common/platforms/st/stm32l4/bootloader/bl_board.h.template \
      firmware/<PROJEKT>_BL/Core/Inc/bl_board.h
   ```
   Wypełnij `BL_NODE_ID` i `BL_DEVICE_TYPE` wartościami z
   `registry/device_types.yaml` (walidator sprawdza zgodność).
3. W CubeIDE dodaj do projektu bootloadera ścieżki:
   - źródła: `common/platforms/st/stm32l4/bootloader` (linked folder albo ścieżka względna)
   - nagłówki: `common/platforms/st/stm32l4/bootloader`, `Core/Inc`
4. Skrypt linkera: `FLASH ORIGIN = 0x08000000, LENGTH = 16K`.
   Ograniczenie długości jest celowe — linker zgłosi błąd, gdy bootloader
   przerośnie swój slot, zamiast po cichu wejść w obszar aplikacji.
5. Aplikacja linkowana od `0x08004000`, `LENGTH = 0x3B800`.
6. W `main()` bootloadera, w `USER CODE 2`:
   ```c
   bl_core_run(&hcan1);   /* nie wraca */
   ```
   Do rewizji 2.0 funkcja przyjmowała też uchwyt UART. Stare wywołanie
   kończy się błędem kompilacji — celowo. Projekt bootloadera nie potrzebuje
   w CubeMX żadnego USART. Automatyczną retransmisję CAN (ADR 0008) i układ
   bitu z marginesem na niekorygowany MSI, BS1 5 / BS2 2 / SJW 2 przy PCLK1
   = N × 4 MHz (ADR 0009), wspólne źródła ustawiają same, niezależnie
   od `.ioc`.

### Zajętość

Referencyjny build (MPSWP, `Release`): **13 548 B z 16 384** — zapas ~2,8 KB.
Po dołożeniu pól v1.1 zapas pozostaje w tym rzędzie.

## Zasada nienaruszalna

**Żadna procedura aktualizacji aplikacji nie zapisuje stron flasha 0–7.**
To jedyna rzecz, która dzieli zalany moduł od nieodwracalnego bricka.

Trzy niezależne drogi wejścia w tryb programowania dają redundancję odzysku:

1. `ENTER_BOOTLOADER` z aplikacji → magic w SRAM2 → miękki reset
2. okno „knock" 250 ms przy każdym starcie — działa też, gdy aplikacja jest
   uszkodzona
3. niepoprawna CRC/metadane aplikacji → bootloader zostaje w trybie
   programowania w nieskończoność

Przerwana aktualizacja aplikacji **nie jest w stanie** zablokować węzła.

## Uwaga sprzętowa

Bootloader załącza terminację 120 Ω **bezwarunkowo** na czas swojej pracy
(`bl_core.c` / `enable_bus`). Dla węzła w **środku** magistrali oznacza to
trzecie zakończenie na czas programowania. Przy długiej magistrali warto to
sprawdzić oscyloskopem przed pierwszym zdalnym flashowaniem.
