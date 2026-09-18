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

### Wymagania wobec nadawcy

Segmenty są kolejkowane szybciej, niż magistrala zdąży je wysłać. Nadawca musi
**czekać na miejsce w kolejce**, a nie porzucać nadmiar: transfer z brakującym
segmentem dociera do hosta jako dane, a nie jako błąd transmisji.

Kolejność nadawania musi odpowiadać kolejności zgłoszenia. W kontrolerze bxCAN
wymaga to włączenia `TransmitFifoPriority`; przy ustawieniu domyślnym ramki
o jednakowych identyfikatorach są nadawane według numeru skrzynki nadawczej.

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

| Kod | Nazwa | Ładunek |
|---|---|---|
| 0x01 | `BOOT` | `[przyczyna_resetu u8, wersja_fw u8, ostatnia_usterka u8, licznik_usterek u8, licznik_bootów u8, maska_POST u8]` |
| 0x03 | `SENSOR_ALERT` | — (źródło = identyfikator czujnika) |
| 0x04 | `SENSOR_FAULT` | — |
| 0x05 | `SENSOR_BACK` | — |
| 0x06 | `BUS_RECOVERED` | — |
| 0x07 | `HEARTBEAT` | `[uptime_s u16, busoff u8, i2c_err u8, can_drop u8, czujniki u8, flagi u8]` |
| 0x08 | `SENSOR_IRQ` | bitmapa aktywnych linii |
| 0x09 | `CRITICAL_ALARM` | `[SYS u8, ERR u8]` |
| 0x0C | `SENSOR_RANGE` | `[qty u8, reading_status u8, value i32 LE]` |
| 0x0D | `ADDR_CONFLICT` | `[node u8]` |
| 0x0E | `CONFIG_CHANGED` | `[param_id u8, źródło u8]` |

Numery 0x02, 0x0A i 0x0B są wycofane — patrz
[Kody zdarzeń wycofane](warstwy.md#kody-zdarzen-wycofane).

#### `BOOT` (0x01)

Przyczyna resetu jest bitmapą: bit 0 `LPWR`, bit 1 `WWDG`, bit 2 `IWDG`,
bit 3 `SOFT`, bit 4 `BOR/POR`, bit 5 `PIN (NRST)`, bit 6 `OBL`. Bit `SOFT`
odróżnia reset zamierzony — na przykład po wyjściu z bootloadera — od resetu
niezamierzonego.

#### `SENSOR_ALERT` (0x03)

Uogólnienie dawnego `STS31_ALERT`. Numer pozostaje ten sam, znaczenie jest
szersze: dowolny czujnik zgłaszający alarm progowy własną linią sygnałową.

#### `HEARTBEAT` (0x07)

Cykliczna diagnostyka o okresie `HEARTBEAT_PERIOD`. Host uznaje węzeł za
utracony po braku zdarzenia przez trzy okresy. Flagi ładunku: bit 0 `LSE`,
bit 1 `VDD_LOW`, bit 2 `STACK_LOW`, bit 3 `RESET_LOOP`, bit 4 `SELFTEST`.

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
