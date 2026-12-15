# Rdzeń protokołu — karta referencyjna

Jednoekranowe zestawienie warstwy uniwersalnej, do wglądu bez budowania strony
dokumentacji. Zawiera wyłącznie elementy **zamrożone** (numer raz nadany nie
zmienia znaczenia). Rozszerzone omówienie z uzasadnieniem każdej decyzji:
[`docs/warstwy.md`](docs/warstwy.md), [`docs/model.md`](docs/model.md),
[`docs/komendy.md`](docs/komendy.md), [`docs/telemetria.md`](docs/telemetria.md),
[`docs/status.md`](docs/status.md).

Źródło prawdy jest jedno: [`protocol/common.yaml`](protocol/common.yaml).
Ten plik jest pochodną do szybkiego wglądu — przy rozbieżności rozstrzyga YAML.

**Rewizja standardu: 2.3** (profil 2). Historia rewizji:
[`CHANGELOG.md`](CHANGELOG.md). W skrócie: 2.1 — bootloader wyłącznie CAN
([ADR 0006](docs/adr/0006-bootloader-wylacznie-can.md)), wspólna oś czasu
([ADR 0007](docs/adr/0007-wspolna-os-czasu.md), [`docs/czas.md`](docs/czas.md));
2.2 — `CAL_POINT` i `CAL_DATE` ([ADR 0010](docs/adr/0010-kalibracja-w-wezle.md));
2.3 — opisy niezależne od platformy, `base_hash` z treści.

## Identyfikator (29 bitów, od MSB)

```
[28:24] FUNC (5b)   [23:16] NODE (8b)   [15:8] OBJ (8b)   [7:0] ARG (8b)
```

Niższa wartość pola wygrywa arbitraż CAN. `FUNC` leży najwyżej, więc klasa
komunikatu decyduje o priorytecie przed adresem nadawcy.

| `FUNC` | Nazwa | Kierunek |
|---|---|---|
| 0x01 | `EVENT` | węzeł → magistrala |
| 0x08 | `REQUEST` | host → węzeł |
| 0x09 | `RESPONSE` | węzeł → host |
| 0x0A | `STREAM` | węzeł → host |
| 0x10 | `TELEMETRY` | węzeł → magistrala |

Adresy szczególne: `0x00` nieskonfigurowany, `0xFE` host, `0xFF` rozgłoszenie.

## Komendy uniwersalne (`OBJ` 0x00–0x1F)

| Opcode | Nazwa | Guard | Odpowiedź |
|---|---|---|---|
| 0x00 | `PING` | — | RESPONSE |
| 0x01 | `GET_INFO` | — | STREAM (28 B) |
| 0x02 | `READ_AVG` | — | RESPONSE |
| 0x03 | `READ_SENSOR` | — | STREAM |
| 0x04 | `READ_PARAM` | — | RESPONSE |
| 0x05 | `WRITE_PARAM` | — | RESPONSE |
| 0x06 | `LIST_SENSORS` | — | STREAM |
| 0x07 | `SAVE_CONFIG` | — | RESPONSE |
| 0x08 | `LOAD_DEFAULTS` | `0x5A` | RESPONSE |
| 0x09 | `GET_TIME` | — | RESPONSE (7 B binarnie) |
| 0x0A | `SET_TIME` | — | RESPONSE |
| 0x0B | `GET_STATUS` | — | RESPONSE (7 B) |
| 0x0C | `RESET` | `0xA5` | RESPONSE |
| 0x0D | `ENTER_BOOTLOADER` | `0xB0` | RESPONSE |
| 0x12 | `GET_CAPABILITIES` | — | RESPONSE |
| 0x13 | `LIST_PARAMS` | — | STREAM |
| 0x14 | `LIST_CHANNELS` | — | STREAM |
| 0x15 | `SET_TIME_SYNC` | — | brak (rozgłoszenie; `ARG` = adres źródła, 7 B) |
| 0x16 | `GET_COUNTERS` | — | STREAM |

**Wycofane na trwałe:** 0x0E, 0x0F, 0x10, 0x11 — nigdy nieużywalne ponownie.

## Zdarzenia uniwersalne (`ARG` przy `FUNC=EVENT`)

| Kod | Nazwa | Kod | Nazwa |
|---|---|---|---|
| 0x01 | `BOOT` | 0x08 | `SENSOR_IRQ` |
| 0x03 | `SENSOR_ALERT` | 0x09 | `CRITICAL_ALARM` |
| 0x04 | `SENSOR_FAULT` | 0x0C | `SENSOR_RANGE` |
| 0x05 | `SENSOR_BACK` | 0x0D | `ADDR_CONFLICT` |
| 0x06 | `BUS_RECOVERED` | 0x0E | `CONFIG_CHANGED` |
| 0x07 | `HEARTBEAT` | | |

**Wycofane na trwałe:** 0x02, 0x0A, 0x0B.

## Zdarzenia powszechnej praktyki (od rewizji 2.1)

| Kod | Nazwa | Nadawca | Status |
|---|---|---|---|
| 0x20 | `TIME_SYNC` | `TIME_SOURCE` | provisional |
| 0x21 | `TIME_FOLLOW_UP` | `TIME_SOURCE` | provisional |

## Parametry uniwersalne (id 0x01–0x0F)

| Id | Nazwa | Typ | Zakres | Domyślnie | Obowiązkowy |
|---|---|---|---|---|---|
| 0x01 | `NODE_ID` | u8 | 1–254 | 1 | tak |
| 0x02 | `TELEMETRY_PERIOD` | u16 | 100–60000 ms | 2000 | tak |
| 0x03 | `MEASURE_PERIOD` | u16 | 100–60000 ms | 1000 | nie |
| 0x04 | `CAN_TERMINATION` | u8 | 0–1 | 1 | nie |
| 0x05 | `CAN_SILENT` | u8 | 0–1 | 0 | nie |
| 0x06 | `TELEMETRY_SYNTH` | u8 | 0–1 | 0 | nie |
| 0x07 | `LOW_POWER` | u8 | 0–1 | 1 | nie |
| 0x08 | `IRQ_MODE` | u8 | 0–2 | 1 | nie |
| 0x09 | `CAL_LOCK` | u8 | 0–1 | 1 | nie |
| 0x0A | `HEARTBEAT_PERIOD` | u16 | 1000–60000 ms | 10000 | nie |
| 0x0B | `TIME_SYNC_PERIOD` | u16 | 0–3600 s | 10 | przy `TIME_SOURCE` |
| 0x0C | `TIME_HOLDOVER` | u16 | 0–65535 s | 600 | przy `TIME_SOURCE` |

## Kody statusu (bajt 0 ramki `RESPONSE`)

| Kod | Nazwa | Kod | Nazwa |
|---|---|---|---|
| 0x00 | `OK` | 0x06 | `ERR_BUSY` |
| 0x01 | `ERR_UNKNOWN_CMD` | 0x07 | `ERR_READONLY` |
| 0x02 | `ERR_BAD_PARAM` | 0x08 | `ERR_NOT_READY` |
| 0x03 | `ERR_OUT_OF_RANGE` | 0x09 | `ERR_CRC` (zarezerwowany) |
| 0x04 | `ERR_SENSOR_ABSENT` | | |
| 0x05 | `ERR_SENSOR_FAULT` | | |

## Bajty zabezpieczające

| Komenda | Bajt |
|---|---|
| `RESET` | `0xA5` |
| `ENTER_BOOTLOADER` | `0xB0` |
| `LOAD_DEFAULTS` | `0x5A` |
| `BL_OP_GO` (bootloader) | `0xA5` |

Bootloader pracuje wyłącznie po CAN; opcode 0x78 (dawny `PROG_BLOCK`
transportu UART) jest wycofany na trwałe.

## Warstwy przestrzeni nazw

| Warstwa | `OBJ` (opcode/zdarzenie) |
|---|---|
| Universal | 0x00–0x1F |
| Common Practice | 0x20–0x5F |
| Rezerwa | 0x60–0x6F |
| Bootloader (zamrożone) | 0x70–0x7F |
| Device Specific | 0x80–0xFF |

Pełny kontrakt bootloadera: [`docs/bootloader.md`](docs/bootloader.md).
Bitmapa `CAPABILITIES` (22 bity) i rozpoznawanie profilu po długości
`GET_INFO`: [`docs/profile.md`](docs/profile.md).
