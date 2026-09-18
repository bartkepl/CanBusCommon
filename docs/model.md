# Identyfikator i klasy komunikatów

## Warstwa fizyczna i łącza

| Parametr | Wartość |
|---|---|
| Standard | klasyczny CAN 2.0B |
| Przepływność | 500 kbit/s |
| Identyfikator | 29-bitowy (rozszerzony) |
| Maksymalna długość danych | 8 B |
| Kolejność bajtów | little-endian |

Wybór klasycznego CAN zamiast CAN FD wynika z dostępności sprzętu i z tego,
że żaden komunikat protokołu nie przekracza 8 bajtów w pojedynczej ramce.
Transfery dłuższe realizuje warstwa segmentacji (`STREAM`), opisana
w [Telemetria i zdarzenia](telemetria.md#stream-transfery-segmentowane).

## Układ 29-bitowego identyfikatora

Układ jest **zamrożony**. Zmiana znaczenia pól wymagałaby podniesienia
`proto_version`.

```
 bit  28      24 23        16 15         8 7          0
     ┌──────────┬────────────┬────────────┬────────────┐
     │  FUNC 5b │  NODE 8b   │   OBJ 8b   │   ARG 8b   │
     └──────────┴────────────┴────────────┴────────────┘
```

| Pole | Bity | Znaczenie |
|---|---|---|
| `FUNC` | [28:24] | klasa komunikatu |
| `NODE` | [23:16] | adres węzła (`0xFF` = rozgłoszenie) |
| `OBJ` | [15:8] | obiekt: kanał telemetrii, opcode komendy albo źródło zdarzenia |
| `ARG` | [7:0] | argument: identyfikator czujnika, parametru albo kod zdarzenia |

Porządek pól nie jest dowolny. Arbitraż CAN rozstrzyga na korzyść niższego
identyfikatora, więc pole umieszczone wyżej ma większy wpływ na priorytet.
Stąd `FUNC` na szczycie: klasa komunikatu decyduje o pierwszeństwie przed
adresem nadawcy.

!!! note "Priorytet a adres węzła"
    Ponieważ `NODE` leży bezpośrednio pod `FUNC`, przy tej samej klasie
    komunikatu **niższy adres oznacza wyższy priorytet**. Przydzielając zakresy
    adresów nowym klasom urządzeń, należy rezerwować niższe numery dla węzłów
    istotniejszych dla bezpieczeństwa.

    Stacja pogodowa zajmuje zakres 0x01–0x0F, czyli najwyższy priorytet, mimo
    że jest węzłem najmniej krytycznym. Wynika to z adresu 0x01 wkompilowanego
    w bootloader modułu zalanego. Przy 500 kbit/s i telemetrii co 2 s
    obciążenie magistrali pozostaje na poziomie ułamków procenta, więc skutek
    jest wyłącznie formalny.

## Klasy komunikatów

| `FUNC` | Nazwa | Kierunek | Przeznaczenie |
|---|---|---|---|
| 0x01 | `EVENT` | węzeł → magistrala | zdarzenia i alarmy asynchroniczne |
| 0x08 | `REQUEST` | host → węzeł | zapytanie lub komenda |
| 0x09 | `RESPONSE` | węzeł → host | odpowiedź jednoramkowa |
| 0x0A | `STREAM` | węzeł → host | odpowiedź wieloramkowa |
| 0x10 | `TELEMETRY` | węzeł → magistrala | cykliczne rozgłaszanie wartości |

Numeracja odwzorowuje priorytet wprost: zdarzenia wygrywają arbitraż
z zapytaniami, a telemetria przegrywa ze wszystkim. Jest to własność pożądana —
alarm nie może czekać na zakończenie cyklu telemetrii, natomiast telemetria
opóźniona o kilka milisekund nie traci wartości.

```mermaid
sequenceDiagram
    participant H as Host
    participant N as Węzeł
    Note over N: cyklicznie, bez udziału hosta
    N-->>H: TELEMETRY (kanał 0x01)
    N-->>H: TELEMETRY (kanał 0x02)
    H->>N: REQUEST GET_STATUS
    N->>H: RESPONSE [status + 7 B]
    H->>N: REQUEST GET_INFO
    N->>H: STREAM seg 0
    N->>H: STREAM seg 1
    N->>H: STREAM seg 2
    N->>H: STREAM seg 3 (last)
    Note over N: asynchronicznie, priorytet nad wszystkim
    N-->>H: EVENT SENSOR_FAULT
```

## Adresy szczególne

| Adres | Znaczenie |
|---|---|
| `0x00` | węzeł bez nadanego adresu — nie nadaje telemetrii |
| `0xFE` | stanowisko hosta (rejestrator, aplikacja PC) |
| `0xFF` | rozgłoszenie |

Plan przydziału zakresów adresów poszczególnym typom urządzeń opisuje
[rejestr adresów](rejestry.md#plan-adresacji).

## Budowa ramek

### `REQUEST`

`OBJ` przenosi opcode, `ARG` — argument zależny od komendy (identyfikator
parametru, czujnika albo wielkości). Dane ramki zawierają wartość zapisywaną
lub bajt zabezpieczający.

### `RESPONSE`

Bajt zerowy danych to **kod statusu**; pozostałe bajty to ładunek odpowiedzi.
Ładunek jednoramkowy ma zatem najwyżej 7 bajtów.

| Kod | Nazwa | Znaczenie |
|---|---|---|
| 0x00 | `OK` | wykonano |
| 0x01 | `ERR_UNKNOWN_CMD` | nieznany opcode |
| 0x02 | `ERR_BAD_PARAM` | zły argument lub brak bajtu zabezpieczającego |
| 0x03 | `ERR_OUT_OF_RANGE` | wartość poza zakresem parametru |
| 0x04 | `ERR_SENSOR_ABSENT` | czujnik nieobecny |
| 0x05 | `ERR_SENSOR_FAULT` | czujnik w awarii |
| 0x06 | `ERR_BUSY` | węzeł zajęty operacją krytyczną |
| 0x07 | `ERR_READONLY` | parametr tylko do odczytu lub zapis zablokowany przez `CAL_LOCK` |
| 0x08 | `ERR_NOT_READY` | dane jeszcze niedostępne |
| 0x09 | `ERR_CRC` | **zarezerwowany, nieużywany** |

!!! info "Dlaczego `ERR_CRC` pozostaje nieużywany"
    Klasyczny CAN ma własne CRC-15 i sprzętową retransmisję ramek błędnych.
    Suma kontrolna na poziomie aplikacji byłaby powieleniem mechanizmu warstwy
    łącza. Numer zachowano w rejestrze wyłącznie po to, by nie został użyty
    w innym znaczeniu.

### `EVENT`

`OBJ` przenosi źródło zdarzenia: `0x00` oznacza system, wartość niezerowa —
identyfikator czujnika. `ARG` przenosi kod zdarzenia. Ramka zdarzenia bywa
bezładunkowa.

### Bajty zabezpieczające

Komendy o skutkach nieodwracalnych wymagają jawnego bajtu w danych. Pojedyncza
ramka powstała z zakłócenia magistrali nie może wywołać takiego skutku
przypadkiem.

| Komenda | Bajt | Skutek bez bajtu |
|---|---|---|
| `RESET` | `0xA5` | `ERR_BAD_PARAM` |
| `ENTER_BOOTLOADER` | `0xB0` | `ERR_BAD_PARAM` |
| `LOAD_DEFAULTS` | `0x5A` | `ERR_BAD_PARAM` |
| `BL_OP_GO` (bootloader) | `0xA5` | ramka ignorowana |

`LOAD_DEFAULTS` otrzymał ochronę w profilu 2. Komenda kasuje całą konfigurację
wraz z kalibracją, więc jej skutki dla metrologii węzła są porównywalne
z resetem — a w instalacji pomiarowej trwalsze.
