# Realizacje platformowe (nienormatywne)

Standard CanBusCommon opisuje to, co przesyłane jest po magistrali. Jest nim
korzeń repozytorium: `protocol/`, `host/`, `tools/` i normatywne `docs/`.
Ten katalog zawiera **przykłady realizacji** standardu na konkretnych
platformach ([ADR 0012](../docs/adr/0012-standard-i-realizacje-platformowe.md)).

## Struktura

```
platforms/<producent>/<rodzina>/
├─ README.md      obsługiwane układy, wymagania, sterowniki
├─ bootloader/    bootloader CAN (realizacja kontraktu z docs/bootloader.md)
├─ firmware/      wspólne moduły aplikacji węzła
└─ tools/         testy realizacji
```

| Katalog | Producent | Rodzina | Stan |
|---|---|---|---|
| [`st/stm32l4/`](st/stm32l4/) | STMicroelectronics | STM32L4 (bxCAN) | używany: MPCC, CanGnssNode, CanGeigerProbe |

Kolejne rodziny i producenci (np. `st/stm32g4`, `ti/msp430`, `ti/mspm0`,
`nxp/lpc`) dostają własne katalogi. Pełna nazwa rodziny w drugim poziomie
daje ścieżkę jednoznaczną także poza kontekstem. Kod wspólny kilku rodzin
jednego producenta może trafić do `<producent>/common/`, gdy faktycznie
będzie co dzielić.

## Reguły

1. **Zależność tylko w jedną stronę.** Realizacja korzysta ze standardu
   (generator, `protocol_gen.h`). Standard nie korzysta z realizacji.
   Walidator sprawdza zgodność każdej realizacji ze standardem (dziś:
   `bootloader/bl.h` względem `bootloader_opcodes`).
2. **Normatywny jest standard.** Gdy realizacja i standard się różnią,
   poprawia się realizację.
3. **Wydzielenie do osobnego repozytorium jest dopuszczalne**, gdy realizacja
   ma innego opiekuna, licencję albo rytm wydań. Reguła 1 obowiązuje wtedy
   dalej.
