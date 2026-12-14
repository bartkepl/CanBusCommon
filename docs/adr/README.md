# Rejestr decyzji architektonicznych

Decyzje, które wiążą więcej niż jedno repozytorium rodziny CANbusSensors albo
których uzasadnienie przestałoby być oczywiste po kilku miesiącach.

Zapis obejmuje **kontekst i konsekwencje**, nie samą treść decyzji. Decyzja bez
zapisanego powodu bywa po czasie odwracana przez kogoś, kto nie zna ograniczenia,
które ją wymusiło — a w tej rodzinie część ograniczeń wynika ze sprzętu, którego
nie da się już zmienić.

| Nr | Decyzja | Stan |
|---|---|---|
| [0001](0001-capabilities-odpowiada-implementacji.md) | `CAPABILITIES` zgłasza dokładnie to, co zaimplementowane — obsługi dopisywane w obu węzłach | przyjęta |
| [0002](0002-wspolne-zrodla-bootloadera.md) | Wspólne źródła bootloadera: MPCC wpięty, MPSWP_BL pozostaje zamrożony | przyjęta |
| [0003](0003-uklady-ladunkow.md) | Układy ładunków jako dane w `common.yaml`, nie proza w opisach; układ odpowiedzi `READ_AVG` | przyjęta |
| [0004](0004-powielenie-maski-zdolnosci.md) | Powielenie maski zdolności po stronie C# | przyjęty |
| [0005](0005-ladunki-po-stronie-urzadzenia.md) | Układy ładunków po stronie urządzenia | przyjęty |
| [0006](0006-bootloader-wylacznie-can.md) | Bootloader wyłącznie CAN — transport UART usunięty, opcode 0x78 wycofany | przyjęta |
| [0007](0007-wspolna-os-czasu.md) | Wspólna oś czasu i węzeł wzorcowy czasu (rewizja 2.1) | przyjęta; poziom precyzyjny provisional |
| [0008](0008-retransmisja-can.md) | Automatyczna retransmisja CAN obowiązkowa, wymuszona w bootloaderze | przyjęta |
| [0009](0009-taktowanie-bitu-can.md) | Taktowanie bitu CAN z marginesem na zegar RC (tolerancja ≥ 0,9 %), wymuszone w bootloaderze | przyjęta |
| [0010](0010-kalibracja-w-wezle.md) | Kalibracja torów liczona w węźle: `CAL_POINT` 0x23, `CAL_DATE` 0x0D, `calibration_channels` (rewizja 2.2) | przyjęta |
| [0011](0011-wspolna-baza-firmware.md) | Wspólna baza firmware węzła: moduły `wsc_*` (dziś `platforms/st/stm32l4/firmware/`), konfiguracja płytki w `wsc_port.h` | przyjęta; umiejscowienie zastąpione przez 0012 |
| [0012](0012-standard-i-realizacje-platformowe.md) | Podział repozytorium: standard w korzeniu, realizacje platformowe w `platforms/<producent>/<rodzina>/` | przyjęta; seria 1 zrealizowana, seria 2 czeka |
| [0013](0013-wezel-bez-potwierdzen.md) | Węzeł bez potwierdzeń: tryb „sam na magistrali”, jedna sonda na `HEARTBEAT_PERIOD`, zaległości porzucane | przyjęta |

Decyzje dotyczące pojedynczego urządzenia zapisuje się w jego repozytorium.
