# Status i diagnostyka

## `GET_STATUS` — status podsystemów

Odpowiednik polecenia 48 w HART. Układ ma **dokładnie 7 bajtów** po bajcie
statusu, dzięki czemu mieści się w jednej ramce CAN. Własność ta jest
zamrożona.

| Offset | Pole | Typ | Opis |
|---|---|---|---|
| 0 | `SYS` | u8 | flagi sprawności podsystemów |
| 1 | `ERR` | u8 | flagi błędów |
| 2 | `PRESENT` | u16 | bitmapa czujników sprawnych, pozycyjnie według listy czujników |
| 4 | `FAULT` | u16 | bitmapa czujników w awarii |
| 6 | `NHEALTHY` | u8 | liczba czujników dostarczających dane |

### Flagi `SYS`

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 0 | `LSE_ACTIVE` | zewnętrzny wzorzec zegara pracuje i koryguje zegar główny (STM32: LSE i autotrim MSI) |
| 1 | `RTC_OK` | RTC obecny, oscylator wystartował |
| 2 | `CAN_OK` | sterownik CAN zainicjowany |
| 3 | `I2C_OK` | magistrala I2C zainicjowana |
| 4 | `ADC_OK` | wewnętrzny przetwornik sprawny |
| 5 | `FPU_OK` | jednostka zmiennoprzecinkowa włączona |
| 6 | `CONFIG_OK` | konfiguracja załadowana i ważna |
| 7 | `SENSORS_OK` | przynajmniej jedno źródło dostarcza dane |

### Flagi `ERR`

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 0 | `CRITICAL` | błąd krytyczny aktywny — wyzwala zdarzenie `CRITICAL_ALARM` |
| 1 | `SENSOR_FAULT` | co najmniej jeden czujnik w awarii |
| 2 | `NO_SENSORS` | żadne źródło nie dostarcza danych |
| 3 | `WDT_RESET` | ostatni reset pochodził od watchdoga |
| 4 | `NVM_ERROR` | błąd zapisu lub odczytu pamięci nieulotnej |
| 5 | `CAN_BUSOFF` | wystąpił i został odzyskany stan bus-off |
| 6 | `I2C_RECOVERED` | wykonano odzysk zawieszonej magistrali I2C |
| 7 | `VBAT_LOW` | napięcie podtrzymania poniżej progu |

Flagi 5 i 6 są **historyczne**: zapamiętują, że zdarzenie wystąpiło i zostało
obsłużone. Węzeł, który sam odzyskał sprawność, nie staje się przez to węzłem
bez historii — informacja ta jest potrzebna przy ocenie jakości instalacji.

## `GET_STATUS_EXT` — status rozszerzony

Komenda powszechnej praktyki (`OBJ` 0x20, capability `STATUS_EXT`). Zawiera to,
co nie zmieściło się w jednej ramce.

| Offset | Pole | Typ |
|---|---|---|
| 0 | `SYS2` | u8 |
| 1 | `ERR2` | u8 |
| 2 | `UPTIME_S` | u32 |
| 6 | `BOOT_COUNT` | u16 |
| 8 | `LAST_FAULT` | u8 |
| 9 | `POST_MASK` | u8 |
| 10 | `TIME_SOURCE` | u8 — od rewizji 2.1 |
| 11 | `TIME_AGE_S` | u16 — od rewizji 2.1 |

Układ rośnie wyłącznie przez dopisywanie pól na końcu (znacznik `since` przy
polu w `common.yaml`). Węzeł rewizji 2.0 zwraca 10 B, węzeł rewizji 2.1 —
13 B; host rozpoznaje rewizję po długości, a tester ocenia 10 B jako
ostrzeżenie (wcześniejsza rewizja), nie niezgodność.

| Pole | Znaczenie |
|---|---|
| `TIME_SOURCE` | `ARG` ostatniej przyjętej synchronizacji: `0xFE` host, adres węzła — wzorzec czasu, `0x00` — nadawca sprzed 2.1; `0xFF` — brak synchronizacji od startu |
| `TIME_AGE_S` | sekundy od ostatniej przyjętej synchronizacji, nasycane na `0xFFFF`; `0xFFFF` także przy braku synchronizacji |

!!! warning "Sama regeneracja `protocol_gen` nie wystarcza"
    Po regeneracji `MPC_STATUS_EXT_LEN` rośnie z 10 do 13. Węzeł, który
    składa odpowiedź z wyzerowanej tablicy tej długości i nie wypełni nowych
    pól, nada `TIME_SOURCE = 0x00` i `TIME_AGE_S = 0` — czyli
    „zsynchronizowany przed chwilą”. Kontrola `CMD-016` zgłasza to, gdy
    jednocześnie ustawiona jest flaga `TIME_UNSYNCED`.

### Flagi `ERR2`

| Bit | Nazwa | Znaczenie |
|---|---|---|
| 0 | `ADDR_CONFLICT` | wykryto inny węzeł o tym samym adresie, telemetria wstrzymana |
| 1 | `CAL_LOCKED` | parametry kalibracyjne zablokowane |
| 2 | `TIME_UNSYNCED` | RTC nie był synchronizowany od startu; od rewizji 2.1 dokładnie wtedy `TIME_SOURCE = 0xFF` |
| 3 | `RESET_LOOP` | wykryto pętlę resetów |

## Liczniki diagnostyczne

Komenda `GET_COUNTERS` (`OBJ` 0x16, capability `COUNTERS`). Zerowanie:
`CLEAR_COUNTERS` (`OBJ` 0x22).

| Offset | Pole | Typ | Opis |
|---|---|---|---|
| 0 | `RX_FRAMES` | u32 | ramki odebrane |
| 4 | `TX_FRAMES` | u32 | ramki nadane |
| 8 | `TX_DROPPED` | u16 | ramki odrzucone przy pełnej kolejce nadawczej |
| 10 | `RX_DROPPED` | u16 | ramki odrzucone przy pełnym buforze odbiorczym |
| 12 | `BUSOFF` | u16 | liczba wystąpień stanu bus-off |
| 14 | `I2C_ERR` | u16 | błędy magistrali I2C |

!!! note "Dlaczego liczniki odrzuceń są rozdzielone"
    Przed ujednoliceniem istniał jeden licznik odrzuceń, wspólny dla obu
    kierunków. Rozdzielenie ma znaczenie diagnostyczne: `TX_DROPPED` wskazuje
    na węzeł nadający szybciej, niż magistrala przyjmuje, a `RX_DROPPED` — na
    węzeł nienadążający z obsługą ruchu. To dwie różne usterki o różnych
    środkach zaradczych.

    Niezerowy `TX_DROPPED` doprowadził do wykrycia gubienia segmentów podczas
    weryfikacji migracji.

## Status odczytu względem limitów

Rozwiązanie wzorowane na HART. Każdej wielkości można przypisać dwie pary
limitów:

| Para | Znaczenie | Skutek przekroczenia |
|---|---|---|
| `LPL` / `UPL` | zakres podstawowy — wartości fizycznie wiarygodne | ostrzeżenie; odczyt **nadal bierze udział** w fuzji |
| `LTL` / `UTL` | zakres transduktora według karty katalogowej | błąd; odczyt odrzucony z fuzji, lecz nadal raportowany przez `READ_SENSOR` |

Kolejność sprawdzania: najpierw limity transduktora, potem podstawowe. Odczyt
spoza zakresu transduktora oznacza, że czujnik fizycznie nie mógł takiej
wartości zmierzyć, więc rozstrzygnięcie o wiarygodności jest wtedy bezprzedmiotowe.

| Kod | Nazwa | Znaczenie |
|---|---|---|
| 0x00 | `OK` | w zakresie `LPL`–`UPL` |
| 0x01 | `WARN_LOW` | poniżej `LPL` — podejrzany, nadal używany |
| 0x02 | `WARN_HIGH` | powyżej `UPL` — podejrzany, nadal używany |
| 0x03 | `ERR_LOW` | poniżej `LTL` — odrzucony z fuzji |
| 0x04 | `ERR_HIGH` | powyżej `UTL` — odrzucony z fuzji |

Odczyt odrzucony z fuzji pozostaje dostępny przez `READ_SENSOR`. Rozdzielenie
tych dwóch ról jest celowe: wartość niewiarygodna dla pomiaru bywa istotna dla
diagnostyki czujnika.

Zmiana statusu odczytu generuje zdarzenie `SENSOR_RANGE` na zboczu, a nie
cyklicznie — zdarzenie cykliczne przy trwale uszkodzonym czujniku obciążałoby
magistralę bez wnoszenia informacji.

## Status czujnika

| Kod | Nazwa | Znaczenie |
|---|---|---|
| 0x00 | `PRESENT` | obecny i sprawny |
| 0x01 | `ABSENT` | nieobecny |
| 0x02 | `FAULT` | w awarii |
| 0x03 | `DISABLED` | wyłączony parametrem `EN_*` |

Rozróżnienie `ABSENT` i `DISABLED` jest istotne operacyjnie: pierwszy stan
wskazuje na usterkę instalacji, drugi — na decyzję konfiguracyjną.
