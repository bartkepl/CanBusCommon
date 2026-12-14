# Przeniesione: `platforms/st/stm32l4/bootloader/`

Źródła bootloadera STM32L4 są od 2026-12-15 w
[`platforms/st/stm32l4/bootloader/`](../platforms/st/stm32l4/bootloader/)
([ADR 0012](../docs/adr/0012-standard-i-realizacje-platformowe.md)).
Kontrakt bootloadera na magistrali (normatywny) opisuje
[`docs/bootloader.md`](../docs/bootloader.md).

Ten katalog celowo nie zawiera źródeł. Projekt węzła z folderem połączonym
`common/bootloader` po podbiciu podmodułu nie zbuduje się (brak `bl_*.c`).
Ścieżkę trzeba zmienić na `common/platforms/st/stm32l4/bootloader`. Obraz
wychodzi identyczny.

Węzły przypięte do commitów sprzed przeniesienia działają bez zmian.
Tabela ścieżek: [`CHANGELOG.md`](../CHANGELOG.md).
