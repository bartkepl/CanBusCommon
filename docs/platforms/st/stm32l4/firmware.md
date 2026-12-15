# Wspólna baza firmware (`platforms/st/stm32l4/firmware/`)

Katalog `platforms/st/stm32l4/firmware/` (do 2026-12-15 `firmware/`, ADR 0012) zawiera wspólne moduły aplikacji węzła (`wsc_*`).
Wcześniej każdy węzeł trzymał własne kopie tych modułów. Decyzja:
[ADR 0011](../../../adr/0011-wspolna-baza-firmware.md).

Moduły realizują standard, ale nie są jego częścią: nie wchodzą do
`base_hash` i nie zmieniają ramek. Węzeł z własnym kodem pozostaje zgodny,
jeśli przechodzi [tester zgodności](../../../conformance-tester.md).

!!! warning "Nie edytuj kopii"
    Każdy plik ma w nagłówku znacznik „ZRODLO: CanBusCommon/firmware”.
    Poprawki wprowadza się w CanBusCommon; zgłoszenia według
    [`CONTRIBUTING.md`](https://github.com/bartkepl/CanBusCommon/blob/main/CONTRIBUTING.md).

## Moduły

| Moduł | HAL | Rola |
|---|---|---|
| `wsc_sched` | nie | harmonogram zadań okresowych, odporny na przepełnienie ticka |
| `wsc_config` | nie | parametry z `mpc_params[]`: odczyt, zapis z kontrolą granic w dziedzinie typu, `CAL_LOCK`, zapis do NVM |
| `wsc_nvm_flash` | tak | trwały zapis parametrów na stronie Flash (`WSC_NVM_*`) |
| `wsc_timesync` | nie | odbiornik [wspólnej osi czasu](../../../czas.md): wybór źródła, `TIME_SYNCED`, zapis RTC do pełnej sekundy |
| `wsc_cal` | nie | silnik `CAL_POINT` / `CAL_DATE` ([rewizja 2.2](../../../komendy.md)) dla torów z `calibration_channels` |
| `wsc_can` | tak | transport CAN: filtry NODE/0xFF, kolejki RX/TX, liczniki ramek, `send_wait` z odświeżaniem IWDG, tryb „sam na magistrali” (ADR 0013; `wsc_can_set_probe_period()` wołać z `HEARTBEAT_PERIOD`) |
| `wsc_status` | tak | ramka STATUS i bity zdrowia, okno `grace_ms` po starcie |
| `wsc_selftest` | tak | POST i test okresowy: RAM (marsz), CRC32 Flash, ALU, zegar |
| `wsc_safety` | tak | wyjątki CPU z czystym resetem, rekord diagnostyczny przeżywający reset (`.noinit`), PVD, zapas stosu |
| `wsc_watchdog` | tak | IWDG |
| `wsc_clock` | tak | opcjonalny LSE z MCP79410 i autotrim MSI (MSIPLL); brak LSE nie jest błędem |
| `wsc_mcp79410` | tak | RTC MCP79410 przez I2C |

Każdy moduł ma w nagłówku `Inc/wsc_*.h` pełny opis API. Moduły oznaczone
„nie” w kolumnie HAL nie zależą od sprzętu i mają testy na PC.

## Włączenie do węzła

1. Podmoduł `common/` wskazuje na CanBusCommon. W projekcie CubeIDE dodaj:
    - ścieżkę nagłówków `common/platforms/st/stm32l4/firmware/Inc`;
    - folder połączony (linked folder) `common/platforms/st/stm32l4/firmware/Src` jako źródła.

    Lokalne kopie `wsc_*` usuń z `Core/`.
2. Skopiuj `common/platforms/st/stm32l4/firmware/wsc_port.h.template` do `Core/Inc/wsc_port.h`
   i uzupełnij:

    | Makro | Znaczenie |
    |---|---|
    | `WSC_NVM_ADDR`, `WSC_NVM_PAGE` | strona Flash parametrów; linker aplikacji musi kończyć się przed nią |
    | `WSC_APP_BASE`, `WSC_APP_END` | obszar CRC programu |
    | `WSC_SELFTEST_BL_META` | 1 = CRC porównywane z metadanymi wspólnego bootloadera; 0 = wzorzec ustalany przy starcie (węzeł bez wspólnego BL) |
    | `WSC_BL_META_ADDR` | adres metadanych bootloadera |
    | `WSC_SRAM2_BASE`, `WSC_SRAM2_BYTES` | SRAM2 testowana destrukcyjnie; linker nie może jej używać |
    | `WSC_CAN_RX_DEPTH`, `WSC_CAN_TX_DEPTH` | głębokości kolejek, potęgi dwójki |

3. W `device.yaml`:
    - przy `wsc_selftest` zadeklaruj w `universal_event_field_bits`
      bity `BOOT.POST_MASK` o nazwach `RAM`, `FLASH`, `CPU`, `CLOCK`;
    - przy `wsc_cal` zadeklaruj zdolność `CAL_POINT`, parametr `CAL_DATE`
      i sekcję `calibration_channels` (zob. [Komendy](../../../komendy.md)).

## Porty węzła

Wiedzę o czujnikach i sprzęcie moduły dostają przez wywołania zwrotne:

- **`wsc_cal_port_t`** (`wsc_cal_init`):
    - `nominal(qty, &avg, &spread)` — średnia okna toru bez korekcji,
      w jednostkach wielkości z rejestru (np. mV). Zwraca `false`, gdy
      okno jest niepełne albo nasycone; wtedy komenda kończy się
      `ERR_NOT_READY`;
    - `rtc_unix()` — czas UNIX dla `CAL_DATE`; 0, gdy RTC nie był
      ustawiony od startu;
    - `changed(qty)` — opcjonalnie, sygnał do przeładowania korekcji;
    - `with_spread` — odpowiedź 6 B z `SPREAD` albo 4 B.

    Węzeł wysyła `CONFIG_CHANGED` dla identyfikatorów zwróconych
    w `changed[]`. Współczynniki toru odczytuje `wsc_cal_coeffs()`.
- **`wsc_timesync_rtc_set_fn`** (`wsc_timesync_init`) — zapis czasu do RTC,
  np. `wsc_mcp79410_set_unix`. Moduł wywołuje go na granicy pełnej
  sekundy.

## Testy

```
python platforms/st/stm32l4/tools/test_firmware.py
```

1. **Testy na PC.** Moduły bez HAL i `protocol_gen` z testowego
   `platforms/st/stm32l4/firmware/tests/protocol/device.yaml` są kompilowane gcc hosta
   z `-Wall -Wextra -Werror`, a potem uruchamiane. Na Windows bez gcc
   w PATH skrypt używa `wsl gcc`. Testy obejmują:
    - granice u32 powyżej `INT32_MAX`, typy ze znakiem i f32;
    - harmonogram przy przepełnieniu ticka;
    - reguły źródła czasu i odroczony zapis RTC;
    - kolejność odmów `CAL_POINT`, współczynniki, `CAL_DATE` i wygasanie
      pary.
2. **Kompilacja krzyżowa** wszystkich modułów arm-none-eabi-gcc
   z nagłówkami HAL STM32L4, bez ostrzeżeń. Skrypt bierze kompilator
   z PATH albo ze zmiennej `ARM_GCC`. Sterowniki pochodzą z projektu
   CubeIDE wskazanego zmienną `WSC_HAL_PROJECT`; domyślnie jest to
   `../MPCC/firmware/MPCC`. Gdy narzędzi brak, krok jest pomijany
   z komunikatem.

Testy na PC nie zastępują sprzętu. Moduły zależne od HAL są sprawdzane tylko
kompilacją.
