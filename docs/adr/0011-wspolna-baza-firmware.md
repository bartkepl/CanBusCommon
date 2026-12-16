# 0011. Wspólna baza firmware węzła (`firmware/`, moduły `wsc_*`)

**Stan:** przyjęta; umiejscowienie zastąpione przez [ADR 0012](0012-standard-i-realizacje-platformowe.md) (`firmware/` → `platforms/st/stm32l4/firmware/`, 2026-12-15) · **Data:** 2026-12-14
**Dotyczy:** CanBusCommon, MPCC, MPSWP, CanGnssNode, CanGeigerProbe

## Kontekst

Zgłoszenie z projektu CanGnssNode (2026-12-13). Każdy węzeł rodziny ma własne
kopie tych samych modułów `wsc_*`: harmonogram, watchdog, bezpieczeństwo,
zegar, RTC MCP79410, konfiguracja, NVM, transport CAN, autotest i status.
Porównanie MD5 i diff kopii z MPCC, CanGnssNode i CanGeigerProbe:

- `wsc_sched`, `wsc_safety`, `wsc_watchdog`, `wsc_clock` i `wsc_mcp79410`
  są identyczne;
- `wsc_config`, `wsc_can`, `wsc_selftest` i `wsc_status` rozjechały się.
  Poprawki zrobione w jednym węźle nie trafiły do pozostałych:
  - filtry NODE/0xFF i licznik `TX_FRAMES` przy TXOK są tylko
    w CanGeigerProbe;
  - CRC32 względem metadanych bootloadera jest tylko w CanGnssNode;
- błąd porównania granic u32 ze znakiem (zgłoszenie CanGeigerProbe z tego
  samego dnia) siedzi w każdej kopii `wsc_config.c` i każdy węzeł musi go
  poprawiać osobno.

Odbiornik osi czasu (rewizja 2.1, ADR 0007) i silnik `CAL_POINT` (rewizja
2.2, ADR 0010) powstały jako kod jednego węzła. Każdy następny węzeł
pisałby je od nowa.

Bootloader ma już jedno źródło w `bootloader/` (ADR 0002), a jego
konfigurację płytki daje jeden plik `bl_board.h`. Ten sam układ sprawdza
się w praktyce.

## Decyzja

1. **Jedno źródło.** CanBusCommon ma katalog `firmware/` z modułami
   `Inc/wsc_*.h` i `Src/wsc_*.c`. Źródłem każdego modułu jest najbardziej
   kompletna kopia:

    | Moduł | Źródło | Zmiana przy przeniesieniu |
    |---|---|---|
    | `wsc_sched`, `wsc_safety`, `wsc_watchdog`, `wsc_clock`, `wsc_mcp79410` | kopie identyczne | — |
    | `wsc_config` | CanGeigerProbe | porównanie granic w dziedzinie typu |
    | `wsc_nvm_flash` | CanGeigerProbe | adres i strona z `wsc_port.h` |
    | `wsc_can` | CanGeigerProbe | głębokości kolejek z `wsc_port.h` |
    | `wsc_selftest` | CanGnssNode | adresy z `wsc_port.h`; CRC względem metadanych BL włączane makrem |
    | `wsc_status` | CanGnssNode / CanGeigerProbe | — |
    | `wsc_timesync` | CanGnssNode `node_timesync` | zapis RTC przez wywołanie zwrotne |
    | `wsc_cal` | CanGeigerProbe `node_cal` | uogólniony na `mpc_cal_channels[]` |

2. **Konfiguracja płytki w jednym pliku.** Wszystko, co zależy od płytki,
   jest w `wsc_port.h` węzła, który powstaje z `firmware/wsc_port.h.template`:
   adres i strona NVM, obszar CRC, adres metadanych bootloadera, SRAM2,
   głębokości kolejek CAN. Pozostałe zależności to `main.h` z CubeMX (HAL)
   oraz `protocol_gen.h` z generatora. Wiedzę o czujnikach dają węzły przez
   wywołania zwrotne: okno nominalne dla `wsc_cal` i zapis RTC dla
   `wsc_timesync`.
3. **Kopie nie są edytowane.** Każdy plik ma w nagłówku znacznik „ZRODLO:
   CanBusCommon/firmware — nie edytowac kopii”. Poprawki wracają do
   CanBusCommon zgłoszeniem ([`CONTRIBUTING.md`](https://github.com/bartkepl/CanBusCommon/blob/main/CONTRIBUTING.md)).
4. **Testy.** `tools/test_firmware.py` sprawdza moduły w dwóch krokach:
   - moduły niezależne od HAL (`wsc_config`, `wsc_sched`, `wsc_timesync`,
     `wsc_cal`) przechodzą testy jednostkowe na PC, kompilowane gcc
     z `-Werror`;
   - wszystkie moduły kompilują się krzyżowo arm-none-eabi-gcc
     z nagłówkami HAL STM32L4 bez ostrzeżeń.
5. **Poza standardem.** Moduły realizują standard i nie są jego częścią.
   Nie wchodzą do `base_hash` i nie zmieniają ramek. Węzeł spełnia standard
   także z własnym kodem, a zgodność sprawdza canconf, nie pochodzenie
   źródeł.

## Skutki

- Poprawka wspólnego błędu powstaje raz. Węzeł dostaje ją aktualizacją
  podmodułu `common/` i przebudową.
- Przejście węzła jest dobrowolne i może nastąpić w dowolnym wydaniu.
  Obecne obrazy MPCC, MPSWP, CanGnssNode i CanGeigerProbe pozostają
  poprawne. Węzły przechodzą na wspólne moduły we własnym tempie.
- Węzeł korzystający z `wsc_selftest` musi zadeklarować w `device.yaml`
  bity `BOOT.POST_MASK`: `RAM`, `FLASH`, `CPU`, `CLOCK`. Generator daje
  z nich stałe `MPC_EVT_BOOT_POST_MASK_*`.
- Przy `WSC_SELFTEST_BL_META 1` POST porównuje CRC32 obrazu
  z metadanymi zapisanymi przez bootloader przy `VERIFY`. Obraz wgrany
  przez SWD, bez metadanych, zgłasza wtedy błąd `FLASH`. Węzeł bez
  wspólnego bootloadera (MPSWP v1.0) ustawia 0.
- Testy na PC nie zastępują testów na sprzęcie. Moduły zależne od HAL są
  sprawdzane tylko kompilacją, a działanie potwierdzą przebudowane węzły.
