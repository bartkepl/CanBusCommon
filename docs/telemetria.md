# Telemetria i zdarzenia

## Telemetria

Węzeł rozgłasza wartości cyklicznie, bez udziału hosta, z okresem
`TELEMETRY_PERIOD`.

```
ID = PACK(TELEMETRY, node, OBJ = quantity_id, ARG = 0)
```

Pole `OBJ` przenosi **globalny identyfikator wielkości fizycznej**
z [rejestru wielkości](rejestry.md#wielkosci-fizyczne). Ta sama liczba oznacza
tę samą wielkość niezależnie od nadawcy — to właśnie ta własność pozwala
zbudować rejestrator niezależny od typu urządzenia.

### Ładunek

| Offset | Pole | Typ | Opis |
|---|---|---|---|
| 0 | `seq` | u8 | licznik sekwencji dla kanału |
| 1 | `flags` | u8 | znaczniki, patrz niżej |
| 2 | `value` | i32 | wartość skalowana według wielkości |
| 6 | `qual` | u16 | miara jakości lub rozrzutu (0 = nieużywane) |

Licznik `seq` jest prowadzony osobno dla każdego kanału i pozwala hostowi
wykryć ramki zgubione.

!!! warning "Indeksowanie licznika sekwencji"
    Licznik należy indeksować **pozycją kanału** na liście kanałów węzła, a nie
    identyfikatorem wielkości. Identyfikatory pochodzą z rejestru globalnego
    i sięgają 0x26 w bloku napięciowym; tablica adresowana identyfikatorem
    musiałaby rosnąć razem z rejestrem. Implementacja MPCC sprzed migracji
    używała tablicy 16-elementowej adresowanej identyfikatorem, co po zmianie
    numeracji kanałów dawało zapis poza tablicą.

### Znaczniki

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 0 | `VALID` | 0 oznacza brak danych; host interpretuje jako wartość nieoznaczoną |
| [4:1] | — | liczba źródeł w uśrednieniu (0–15) |
| 5 | `CLAMPED` | wartość ograniczona do zakresu typu |
| 6 | `RANGE_WARN` | co najmniej jeden wkład poza zakresem podstawowym |
| 7 | `RANGE_ERR_DROPPED` | co najmniej jeden wkład odrzucony jako poza zakresem transduktora |

Pola [4:1] czynią fuzję czujników przezroczystą dla hosta: wartość pochodząca
z siedmiu źródeł jest odróżnialna od wartości pochodzącej z jednego, bez
dodatkowego zapytania.

## `STREAM` — transfery segmentowane

Odpowiedzi dłuższe niż 7 bajtów są dzielone na segmenty. Bajt zerowy każdej
ramki to nagłówek segmentu:

| Bity | Znaczenie |
|---|---|
| 7 | ostatni segment |
| [6:0] | indeks segmentu, liczony od zera |

Pozostałe bajty przenoszą ładunek, najwyżej 7 na segment.

!!! note "Segment kończony na granicy rekordu"
    Nadawca **nie musi** wypełniać segmentu do siedmiu bajtów. Gdy transfer
    składa się z rekordów o stałym rozmiarze (`record_layouts` w `common.yaml`),
    wolno — i zaleca się — kończyć segment na granicy rekordu:

    | Rekord | Rekordów w segmencie | Wypełnienie |
    |---|---|---|
    | 2 B (`sensor_entry`, `channel_entry`) | 3 | 6 z 7 B |
    | 3 B (`param_entry`) | 2 | 6 z 7 B |
    | 6 B (`sensor_reading`) | 1 | 6 z 7 B |

    Kosztem jest jeden segment więcej na każde sześć bajtów. Zyskiem — żaden
    rekord nie jest dzielony między ramki, więc odbiorca składa transfer bez
    pamiętania ogona z poprzedniego segmentu. Transfer bez struktury rekordowej
    (`GET_INFO`, `GET_COUNTERS`, `GET_STATUS_EXT`) wypełnia segmenty do końca.
    Decyzja: [ADR 0003](adr/0003-uklady-ladunkow.md).

### Wymagania wobec nadawcy

Segmenty są kolejkowane szybciej, niż magistrala zdąży je wysłać. Nadawca musi
**czekać na miejsce w kolejce**, a nie porzucać nadmiar: transfer z brakującym
segmentem dociera do hosta jako dane, a nie jako błąd transmisji.

Kolejność nadawania musi odpowiadać kolejności zgłoszenia. Kontroler
z kilkoma skrzynkami nadawczymi nadaje ramki o jednakowych identyfikatorach
według numeru skrzynki, dopóki nie włączy się trybu FIFO (w STM32 bxCAN:
`TransmitFifoPriority`).

### Wymagania wobec odbiorcy

Odbiorca **nie może** finalizować transferu na segmencie oznaczonym jako
ostatni. Segment końcowy wyznacza liczbę segmentów, ale nie kończy transferu —
kolejność odbioru nie musi odpowiadać kolejności nadania. Transfer jest
kompletny dopiero wtedy, gdy zebrane zostały wszystkie indeksy od zera.

Transfer niekompletny musi zostać **porzucony z sygnałem błędu**, nigdy
sklejony w krótszy bufor. Uzasadnienie i przebieg wykrycia obu usterek opisuje
[Walidacja](walidacja.md#usterki-wykryte-podczas-migracji).

## Zdarzenia

```
ID = PACK(EVENT, node, OBJ = źródło, ARG = kod zdarzenia)
```

Źródło `0x00` oznacza system; wartość niezerowa jest identyfikatorem czujnika.
Zdarzenia mają najwyższy priorytet arbitrażu spośród wszystkich klas
komunikatów.

### Zdarzenia uniwersalne

Układy ładunków są danymi maszynowymi w `common.yaml`
(sekcja `event_payloads`), nie opisem słownym — generator i tester wyprowadzają
je stamtąd. Powód: dopóki istniały wyłącznie jako proza, każdy odbiorca parsował
je z tekstu i każdy mógł policzyć inaczej. Szczegóły:
[ADR 0003](adr/0003-uklady-ladunkow.md).

| Kod | Nazwa | Ładunek |
|---|---|---|
| 0x01 | `BOOT` | 6 B — `event_payloads.BOOT` |
| 0x03 | `SENSOR_ALERT` | — (źródło = identyfikator czujnika) |
| 0x04 | `SENSOR_FAULT` | — |
| 0x05 | `SENSOR_BACK` | — |
| 0x06 | `BUS_RECOVERED` | — |
| 0x07 | `HEARTBEAT` | **7 B** — `event_payloads.HEARTBEAT` |
| 0x08 | `SENSOR_IRQ` | 1 B — `event_payloads.SENSOR_IRQ` |
| 0x09 | `CRITICAL_ALARM` | 2 B — `event_payloads.CRITICAL_ALARM` |
| 0x0C | `SENSOR_RANGE` | 6 B — `event_payloads.SENSOR_RANGE` |
| 0x0D | `ADDR_CONFLICT` | 1 B — `event_payloads.ADDR_CONFLICT` |
| 0x0E | `CONFIG_CHANGED` | 2 B — `event_payloads.CONFIG_CHANGED` |

Numery 0x02, 0x0A i 0x0B są wycofane — patrz
[Kody zdarzeń wycofane](warstwy.md#kody-zdarzen-wycofane).

### Zdarzenia powszechnej praktyki

Od rewizji 2.1 (`common.yaml: common_practice_events`). Opcjonalne, ale
z narzuconą semantyką; pole `capability` wskazuje **nadawcę**.

| Kod | Nazwa | Nadawca | Ładunek |
|---|---|---|---|
| 0x20 | `TIME_SYNC` | `TIME_SOURCE` | 2 B — `SEQ`, `QUALITY` |
| 0x21 | `TIME_FOLLOW_UP` | `TIME_SOURCE` | 8 B — `SEQ`, `UNIX` u32, `USEC` u24 |

Oba mają status **provisional**: numery są zamrożone, układ może się jeszcze
zmienić do pomiaru na sprzęcie. To nie są alarmy — host nie wpisuje ich do
dziennika zdarzeń (`Codec.is_time_sync_event`). Opis mechanizmu:
[Wspólna oś czasu](czas.md#poziom-2-synchronizacja-precyzyjna).

#### `BOOT` (0x01)

Przyczyna resetu jest bitmapą: bit 0 `LPWR` (reset z trybu niskiego poboru),
bit 1 `WWDG` (watchdog okienkowy), bit 2 `IWDG` (watchdog niezależny),
bit 3 `SOFT` (reset programowy), bit 4 `BOR/POR` (zasilanie), bit 5
`PIN (NRST)` (pin resetu), bit 6 `OBL` (przeładowanie konfiguracji układu).
Nazwy pochodzą od pierwszej realizacji (STM32, rejestr `RCC_CSR`). Inna
platforma ustawia bit odpowiadający znaczeniu, a przyczyn, których nie
rozróżnia, nie ustawia. Bit `SOFT` odróżnia reset zamierzony, na przykład po
wyjściu z bootloadera, od resetu niezamierzonego.

!!! warning "Sprostowanie: bajt 1 niesie wersję protokołu"
    Wcześniejszy opis podawał w bajcie 1 `fw_ver`. **Oba węzły wysyłają tam
    wersję protokołu** (`PROTO_VERSION`, tę samą co `GET_INFO` offset 0) i robią
    to od początku. Nazwa została doprowadzona do zgodności z magistralą, nie
    odwrotnie: pole jest już w służbie w module zalanym.

#### `SENSOR_ALERT` (0x03)

Uogólnienie dawnego `STS31_ALERT`. Numer pozostaje ten sam, znaczenie jest
szersze: dowolny czujnik zgłaszający alarm progowy własną linią sygnałową.

#### `HEARTBEAT` (0x07)

Cykliczna diagnostyka o okresie `HEARTBEAT_PERIOD`. Host uznaje węzeł za
utracony po braku zdarzenia przez trzy okresy. Flagi ładunku: bit 0 `LSE`
(zewnętrzny wzorzec zegara pracuje; nazwa od STM32),
bit 1 `VDD_LOW`, bit 2 `STACK_LOW`, bit 3 `RESET_LOOP`, bit 4 `SELFTEST`,
bit 5 `TIME_SYNCED` (od rewizji 2.1: od ostatniej przyjętej synchronizacji
minęło mniej niż `time_sync.valid_s`, czyli godzina). Węzły rewizji 2.0
nadają tam 0, co jest zgodne z prawdą.

#### `ADDR_CONFLICT` (0x0D)

Węzeł, który wykrył inny węzeł o tym samym adresie, **wstrzymuje telemetrię**,
lecz nadal odpowiada na zapytania — dzięki czemu pozostaje możliwe jego
przeadresowanie. Węzeł **nie zmienia adresu samodzielnie**: automatyczna zmiana
adresu w instalacji pomiarowej zerwałaby powiązanie danych historycznych
z fizycznym urządzeniem.

#### `CONFIG_CHANGED` (0x0E)

Zgłasza zapis parametru wraz ze źródłem zmiany: 0 — magistrala CAN, 1 — menu
lokalne, 2 — automatyka. Pozwala drugiemu hostowi zauważyć zmianę dokonaną nie
przez niego.
