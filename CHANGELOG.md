# Zmiany

Dziennik zmian, które dotykają węzłów i hostów. Szczegóły i uzasadnienia
są w ADR (`docs/adr/`) i w `STATUS.md`.

## 2026-12-15 — dokumentacja: standard i realizacje (ADR 0012, seria 2)

Strony realizacji STM32L4 są w `docs/platforms/st/stm32l4/`. Stare adresy
zostały jako odsyłacze.

| Stara strona | Nowa strona |
|---|---|
| `docs/firmware.md` | `docs/platforms/st/stm32l4/firmware.md` |
| `docs/UPDATE_SEALED.md` | `docs/platforms/st/stm32l4/UPDATE_SEALED.md` |
| — | `docs/platforms/st/stm32l4/index.md` (mapowanie wymagań), `integracja.md`, `bootloader.md` |

Dokumenty normatywne opisują wymagania przez zachowanie na magistrali,
a szczegóły STM32 (rejestry, CubeMX, mapa pamięci) podają jako przykład.
Treść wymagań się nie zmieniła. Doszło tylko wymaganie ADR 0013
w `integracja.md` §6. Węzły nie muszą nic robić.

## 2026-12-15 — podział na standard i realizacje platformowe (ADR 0012, seria 1)

Realizacja STM32L4 przeniesiona do `platforms/st/stm32l4/`. Standard
(ramki, `base_hash`, kod generowany) **bez zmian**. Obiekty skompilowane
z nowych ścieżek są bajtowo identyczne z poprzednimi.

| Stara ścieżka | Nowa ścieżka |
|---|---|
| `bootloader/` | `platforms/st/stm32l4/bootloader/` |
| `firmware/` (`Inc/`, `Src/`, `tests/`, `wsc_port.h.template`) | `platforms/st/stm32l4/firmware/` |
| `tools/test_firmware.py` | `platforms/st/stm32l4/tools/test_firmware.py` |

Bez zmian: `protocol/`, `host/python/mpcan`, `tools/` (walidator, canconf,
testy kodeka i walidatora).

Co zrobić w węźle przy podbiciu podmodułu `common/`:

- **CanGnssNode, CanGeigerProbe:** w `.project` aplikacji folder połączony
  `common/firmware/Src` → `common/platforms/st/stm32l4/firmware/Src`
  i ścieżka nagłówków `common/firmware/Inc` →
  `common/platforms/st/stm32l4/firmware/Inc`. W `.project` bootloadera
  `common/bootloader` → `common/platforms/st/stm32l4/bootloader`.
- **MPCC:** `.project` bootloadera jak wyżej.
- **MPSWP, CanSensorLoggerPi, aplikacje w Pythonie:** nic.
- **Kontrola:** `app_len` i CRC obrazu przed zmianą ścieżek i po niej są
  identyczne.

W starych `bootloader/` i `firmware/` zostały tylko pliki `README.md`
z informacją o przeniesieniu. Węzeł, który podbije podmoduł bez poprawki
ścieżek, dostanie błąd kompilacji, a nie cichą zmianę zachowania.

## Wcześniej

Rewizje standardu 2.0, 2.1 i 2.2 oraz zmiany testera: `STATUS.md`
i rejestr ADR.
