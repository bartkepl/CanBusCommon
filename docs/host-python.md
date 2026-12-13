# Biblioteka hosta (Python)

Pakiet `host/python/mpcan` zawiera warstwę uniwersalną protokołu po stronie
hosta — jedną dla wszystkich węzłów. Każda aplikacja wiąże ją z kodem
wygenerowanym dla swojego urządzenia.

```python
from mpcan import Codec, StreamAssembler, Frame
from . import protocol_gen as proto

codec = Codec(proto)
msg = codec.decode(frame)
```

| Moduł | Zawartość |
|---|---|
| `frame.py` | reprezentacja ramki CAN, niezależna od sterownika |
| `transport.py` | transport slcan (przez `python-can`) i transport wirtualny do symulacji |
| `codec.py` | dekodowanie i budowanie ramek, składanie transferów segmentowanych |
| `profile.py` | rozpoznawanie profilu węzła i zgodność wsteczna |
| `universal.py` | protokół budowany z rejestrów, bez wiedzy o typie urządzenia |

Komendy specyficzne (`OBJ` ≥ 0x80) nie należą do biblioteki. Buduje je cienka
warstwa w aplikacji urządzenia, przez `codec.request(...)`.

## `Codec`

Klasa wiązana z modułem protokołu urządzenia. Udostępnia konstruktory żądań dla
całej warstwy uniwersalnej — `ping`, `get_info`, `read_avg`, `read_sensor`,
`read_param`, `write_param`, `list_sensors`, `save_config`, `load_defaults`,
`get_status`, `get_time`, `set_time`, `reset`, `enter_bootloader`,
`get_capabilities`, `list_params`, `list_channels`, `get_counters`,
`set_time_sync` — oraz dekodery odpowiedzi.

`set_time_sync(unix_s, ms=0, source=None, quality=0)` nadaje od rewizji 2.1
pełny układ 7 B, a w `ARG` adres źródła — domyślnie hosta (`0xFE`). Wzorzec
czasu albo jego symulator podaje własny adres i bity `QUALITY`. Przy
`protocol_gen` sprzed 2.1 ramka ma dawne 6 B. Host nadający czas stosuje
regułę wyboru źródła z [Wspólnej osi czasu](czas.md#wybor-zroda).

Bajty zabezpieczające są dokładane przez konstruktory komend; wywołujący nie ma
możliwości wysłania `RESET` albo `ENTER_BOOTLOADER` bez właściwego bajtu.

### Dekodowanie

`decode()` zwraca jeden z typów: `Telemetry`, `Response`, `StreamFrame`,
`Event` albo `Request`. Dostępne są ponadto dekodery układów pól:
`decode_status`, `decode_info`, `decode_sensor_stream`, `decode_sensor_list`,
`decode_counters`, `decode_critical_alarm` oraz `parse_time`.

Od rewizji 2.1 dochodzą:

| Metoda | Co dekoduje |
|---|---|
| `decode_status_ext` | `GET_STATUS_EXT`; rewizję rozpoznaje po długości (10 B → `"2.0"`, 13 B → `"2.1"` z polami `time_source`, `time_age_s`) |
| `decode_time_sync(arg, data)` | ładunek `SET_TIME_SYNC`: źródło, sekunda, milisekundy, jakość; `legacy` dla `ARG = 0` |
| `is_time_sync_event(ev)` | czy zdarzenie należy do synchronizacji precyzyjnej — takie zdarzenia nie trafiają do dziennika alarmów |
| `decode_time_sync_event`, `decode_time_follow_up` | ładunki `TIME_SYNC` i `TIME_FOLLOW_UP` (status provisional) |

Od rewizji 2.2 ([ADR 0010](adr/0010-kalibracja-w-wezle.md)):

| Metoda | Co robi |
|---|---|
| `cal_point(node, quantity, point, ref)` | żądanie `CAL_POINT` (0x23): punkt A (0) albo B (1), `ref` w jednostkach wielkości |
| `decode_cal_point(data)` | odpowiedź OK: `x` zawsze, `spread` tylko w odpowiedzi 6 B |

Węzeł wzorcowy czasu nadaje `SET_TIME_SYNC` jako `REQUEST` — `decode()`
zwraca je jako `Request` z `node = 0xFF` i adresem źródła w `arg`.

`DeviceInfo` udostępnia właściwości pochodne: `uid_hex`, `debug` oraz
`profile` — ten ostatni rozpoznaje profil po długości odebranego bufora.

### Budowanie ramek węzła

Metody `build_response`, `build_stream`, `build_event`, `build_telemetry`
i `stream_segments` służą symulatorom i testom. Dzięki nim symulowany węzeł
korzysta z tego samego kodeka co węzeł rzeczywisty, więc rozbieżność między
nimi nie jest możliwa.

## `StreamAssembler`

Składanie transferów segmentowanych.

```python
data = assembler.push(stream_frame)   # None, dopóki transfer niekompletny
```

Asembler jest **odporny na kolejność odbioru**. Segment oznaczony jako ostatni
wyznacza liczbę segmentów, ale nie kończy transferu; ten jest kompletny dopiero
wtedy, gdy zebrano wszystkie indeksy od zera.

```python
def push(self, sf: StreamFrame) -> bytes | None:
    key = (sf.node, sf.obj, sf.arg)
    segs = self._buf.setdefault(key, {})
    segs[sf.index] = sf.payload
    # Segment koncowy wyznacza liczbe segmentow, ale NIE konczy transferu:
    # kolejnosc odbioru nie musi odpowiadac kolejnosci nadania.
    if sf.last:
        self._expected[key] = sf.index + 1
    expected = self._expected.get(key)
    if expected is None or len(segs) < expected:
        return None
    ...
```

Metoda `expire()` zamyka transfer przeterminowany i zwraca `IncompleteTransfer`
z listą brakujących indeksów. Transfer niekompletny **nigdy** nie jest
zwracany jako dane — uzasadnienie opisuje
[Walidacja](walidacja.md#3-sklejanie-transferu-niekompletnego).

## `universal.py` — protokół bez typu urządzenia

Moduł buduje obiekt protokołu w czasie wykonania, wyłącznie z rejestrów
globalnych. Nie zawiera tablic żadnego konkretnego urządzenia.

```python
from mpcan.universal import protocol as proto, sensor_order_from_list
codec = Codec(proto)
```

Podstawą jest własność ustanowiona przez rejestr wielkości: identyfikator
kanału telemetrii jest identyfikatorem wielkości fizycznej, więc ten sam numer
oznacza tę samą wielkość niezależnie od nadawcy. Host korzystający z tej
warstwy dekoduje telemetrię dowolnego węzła magistrali — także węzła
wprowadzonego później, którego w chwili budowy aplikacji jeszcze nie było.

Rozwiązanie jest wykorzystane w rejestratorze `CanSensorLoggerPi`. Jeden kodek
dekoduje tam `TEMP` ze stacji pogodowej, `VOLTAGE_CH0` ze sterownika zasilania
i `DOSE_RATE` z sondy radiometrycznej, nie znając typów tych urządzeń.

!!! note "Zakres komend hosta generycznego"
    Rejestrator udostępnia wyłącznie komendy odczytujące. Proces działa bez
    nadzoru, więc komendy nieodwracalne — zapis parametru, reset, wejście
    w bootloader — nie mają tam zastosowania, a ich brak wyklucza przypadkowe
    użycie.

## Ciągłość nazw w zapisach historycznych

Rejestr globalny nazywa kanał `0x06` jako `IAQ`, a wielkość `0x0D` jako
`LIGHTNING_DIST`; wcześniejsze nazwy brzmiały `IAQ_BME` i `LIGHTNING`.
Identyfikatory kanałów zachowano właśnie po to, by nie zrywać ciągłości danych
historycznych — a zmiana nagłówka kolumny w pliku CSV zerwałaby ją równie
skutecznie. Warstwa zapisu odwzorowuje zatem nazwy nowe na historyczne.
