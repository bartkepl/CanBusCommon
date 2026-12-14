# Przeniesione: `platforms/st/stm32l4/firmware/`

Wspólna baza firmware STM32L4 (moduły `wsc_*`, szablon `wsc_port.h`) jest od
2026-12-15 w [`platforms/st/stm32l4/firmware/`](../platforms/st/stm32l4/firmware/)
([ADR 0012](../docs/adr/0012-standard-i-realizacje-platformowe.md)).

Ten katalog celowo nie zawiera źródeł. Projekt węzła z folderami połączonymi
`common/firmware/Inc` i `common/firmware/Src` po podbiciu podmodułu nie
zbuduje się. Ścieżki trzeba zmienić na
`common/platforms/st/stm32l4/firmware/Inc` i `.../Src`. Obraz wychodzi
identyczny.

Węzły przypięte do commitów sprzed przeniesienia działają bez zmian.
Tabela ścieżek: [`CHANGELOG.md`](../CHANGELOG.md).
