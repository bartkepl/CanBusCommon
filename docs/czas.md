# Wspólna oś czasu

Od rewizji 2.1 ([ADR 0007](adr/0007-wspolna-os-czasu.md)) czas na magistrali
może pochodzić od hosta **albo od węzła wzorcowego czasu** — węzła, który ma
własny wzorzec (np. CanGnssNode: czas UTC z GNSS i impuls PPS) i rozgłasza go
bez pośrednictwa hosta. Dzięki temu instalacja ma wspólną oś czasu także
wtedy, gdy host pracuje bez dostępu do sieci albo nie pracuje wcale.

Liczby przywołane na tej stronie są danymi w `common.yaml` (sekcje
`time_sync`, `time_sync_layout`, `time_layout`, `common_practice_events`).
Przy rozbieżności rozstrzyga YAML.

## Dwa poziomy

| | Poziom 1 — zgrubny | Poziom 2 — precyzyjny |
|---|---|---|
| Status | **normatywny** | **provisional** — numery zamrożone, układ do potwierdzenia pomiarem |
| Ramki | `SET_TIME_SYNC` (0x15), rozgłoszenie | zdarzenia `TIME_SYNC` (0x20) i `TIME_FOLLOW_UP` (0x21) |
| Nadawca | host albo wzorzec czasu | wyłącznie wzorzec czasu |
| Odbiorca | każdy węzeł z `TIME_SYNC` | węzeł z `TIME_SYNC_PRECISE` |
| Cel dokładności | milisekundy (węzeł korzystający z `MS`); ±1 s gwarantowane dla węzłów rewizji 2.0 | ≤ 50 µs (p99) — warunek zatwierdzenia |
| MPSWP, MPCC bez aktualizacji | przyjmują (czytają sekundy) | pomijają (obsługują wyłącznie `REQUEST`) |

## Poziom 1 — `SET_TIME_SYNC`

```
ID = PACK(REQUEST, NODE = 0xFF, OBJ = 0x15, ARG = adres źródła)
```

| Bajt | Pole | Typ | Od rewizji |
|---|---|---|---|
| 0–3 | `UNIX` | u32 — sekundy UTC od 1970-01-01 | 2.0 |
| 4–5 | `MS` | u16 — milisekundy w tej sekundzie, 0–999 | 2.0 |
| 6 | `QUALITY` | u8 — bity `FIX` (0), `PPS` (1), `HOLDOVER` (2) | 2.1 |

| `ARG` | Źródło |
|---|---|
| `0x00` | nadawca sprzed rewizji 2.1 — `ARG` zawsze 0 |
| `0x01`–`0xFD` | węzeł wzorcowy czasu o tym adresie |
| `0xFE` | host |

**Adres źródła w `ARG`** rozwiązuje dwa problemy naraz. Pole `NODE` ramki
`REQUEST` oznacza adresata, więc bez `ARG` ramka od węzła byłaby
nieodróżnialna od ramki hosta. A ponieważ `ARG` jest częścią identyfikatora,
każde źródło nadaje ramkę o **innym ID** — dwa źródła nadające w tej samej
chwili rozstrzyga zwykły arbitraż CAN, zamiast kolizji ramek o identycznym ID
i różnych danych.

!!! note "Wyjątek od kierunku klasy `REQUEST`"
    Klasa `REQUEST` oznacza komunikat host → węzeł. `SET_TIME_SYNC` nadawane
    przez węzeł z `TIME_SOURCE` jest jedynym wyjątkiem, zapisanym wprost przy
    definicji klasy w `common.yaml`. Wybór padł na istniejącą komendę, bo
    węzły rewizji 2.0 przyjmują ją bez aktualizacji firmware.

**Prefiks `UNIX` + `MS` jest zamrożony.** MPSWP i MPCC (rewizja 2.0) czytają
sekundy z offsetu 0 przy długości od 4 B, pomijają `ARG` i resztę ładunku —
walidator nie przepuści zmiany, która by to naruszyła.

### Wzorzec czasu

Węzeł deklarujący `TIME_SOURCE`:

1. Implementuje parametry uniwersalne `TIME_SYNC_PERIOD` (0x0B, s, 0 =
   wyłączony, domyślnie 10) i `TIME_HOLDOVER` (0x0C, s, domyślnie 600).
2. Nadaje `SET_TIME_SYNC` co `TIME_SYNC_PERIOD` sekund, z **własnym adresem
   w `ARG`** i pełnym, 7-bajtowym ładunkiem.
3. Nadaje tuż po zboczu impulsu sekundowego, z `MS` równym czasowi, jaki
   upłynął od zbocza. Węzeł rewizji 2.0, który bierze tylko sekundy, ustawia
   wtedy zegar na początku właściwej sekundy z opóźnieniem rzędu
   milisekund.
4. Nadaje **wyłącznie mając wzorzec** (`FIX`, a jeśli dostępny — `PPS`).
   Zegar własny niezdyscyplinowany nie jest wzorcem: bez wzorca od startu
   węzeł milczy.
5. Po utracie wzorca nadaje dalej z bitem `HOLDOVER` przez `TIME_HOLDOVER`
   sekund, a potem milknie.
6. Stosuje regułę wyboru źródła (niżej): milknie, gdy przez
   `silence_periods` (2) własnych okresów słyszy źródło lepsze.

### Wybór źródła

Źródła porównuje się w tej kolejności:

1. Wyższa jakość wygrywa: źródło z `FIX` przed źródłem bez niego, z `PPS`
   przed bez `PPS`, bez `HOLDOVER` przed źródłem w holdover.
2. Przy równej jakości wygrywa niższy adres źródła.

Host nadaje `QUALITY = 0`, więc przegrywa z każdym wzorcem mającym fix.
**Host nie nadaje `SET_TIME_SYNC`, jeśli w ciągu ostatnich dwóch swoich
okresów usłyszał źródło węzłowe z bitem `FIX`.**

### Odbiorca

Węzeł z `TIME_SYNC`:

- przyjmuje ramkę od 4 B; ramka 6 B (sprzed 2.1) ma jakość 0;
- przyjmuje czas ze źródła o jakości nie gorszej od bieżącego albo wtedy,
  gdy bieżące źródło milczy dłużej niż dwa jego okresy;
- **nie odpowiada** — ani na rozgłoszenie hosta, ani wzorca;
- zapamiętuje `ARG` i chwilę przyjęcia: `GET_STATUS_EXT` podaje je w polach
  `TIME_SOURCE` i `TIME_AGE_S`, a `HEARTBEAT.FLAGS` ma bit `TIME_SYNCED`,
  dopóki od przyjęcia minęło mniej niż `valid_s` (3600 s);
- węzeł z zegarem o rozdzielczości 1 s (MCP79410) korzysta z `MS`,
  odkładając zapis rejestru sekund do najbliższej pełnej sekundy.

Węzły MPSWP i MPCC w rewizji 2.0 przyjmują każdą ramkę i nie stosują reguły
wyboru. Jest to bezpieczne, dopóki źródła przestrzegają reguły — wtedy nadaje
jedno z nich.

## Poziom 2 — synchronizacja precyzyjna

!!! warning "Status provisional"
    Numery 0x20 i 0x21, bit `TIME_SYNC_PRECISE` i układy ładunków są
    zarezerwowane na stałe, lecz układ może się jeszcze zmienić do chwili
    pomiaru na sprzęcie. Tester ocenia rozbieżności najwyżej jako
    ostrzeżenie. Zatwierdzenie zapisze uzupełnienie ADR 0007.

Przebieg dwufazowy, na wzór gPTP, rozgłoszeniem:

1. Wzorzec nadaje zdarzenie `TIME_SYNC` (`SEQ`, `QUALITY`). **Punktem
   odniesienia jest początek ramki (SOF) tej ramki** — chwila, którą wszyscy
   odbiorcy widzą jednocześnie: propagacja na magistrali to około 5 ns/m
   przy czasie bitu 2 µs. Odbiorca zapisuje chwilę SOF we własnej podstawie
   czasu.
2. Wzorzec odczytuje znacznik nadania ramki 1 (licznik bxCAN w trybie TTCM),
   przelicza go na UTC i nadaje `TIME_FOLLOW_UP` (`SEQ`, `UNIX` u32, `USEC`
   u24). Odbiorca zestawia go z zapisaną chwilą i wylicza poprawkę.

`TIME_FOLLOW_UP` bez pasującej ramki `TIME_SYNC` o tym samym `SEQ` w ciągu
`follow_up_window_ms` (100 ms) jest odrzucany. Opóźnienie arbitrażu ramki 1
nie wpływa na wynik — liczy się chwila SOF, a nie chwila zlecenia nadania.

Rozgłoszenie zamiast synchronizacji każdego węzła z osobna: na CAN wszyscy
odbiorcy widzą SOF tej samej ramki praktycznie jednocześnie, więc jedna para
ramek synchronizuje całą magistralę. Synchronizacja z osobna wymagałaby
`REQUEST` od węzła do węzła — czyli właśnie tego, czego identyfikator nie
pozwala odróżnić od żądania hosta. Potwierdzenie per węzeł daje status
z poziomu 1.

Zdarzenia synchronizacji **nie są alarmami**: host nie wpisuje ich do
dziennika zdarzeń (`Codec.is_time_sync_event`).

### Wskazówki realizacyjne

Dla STM32L432 (bxCAN), do potwierdzenia pomiarem:

- licznik TTCM tyka co czas bitu i przechwytuje SOF zarówno przy nadaniu
  (`TDTxR.TIME`), jak i przy odbiorze (`RDTxR.TIME`), lecz jego bieżącej
  wartości nie da się odczytać. Powiązanie z timerem MCU robi się w
  przerwaniu „nadanie zakończone” / „ramka odebrana”: tick timera minus
  długość ramki w bitach (z bitami wypychania — obie strony znają treść
  ramki), z filtrem minimum na wielu ramkach do odrzucenia opóźnionych
  przerwań;
- przerwania CAN i przechwytywania PPS mają najwyższy priorytet; odczyt NMEA
  i I2C poza ścieżką czasową;
- podstawą czasu wzorca jest 32-bitowy timer z przechwytywaniem zbocza PPS
  i ciągłym pomiarem liczby ticków na sekundę.

Wymagania i realizację wzorca w CanGnssNode opisuje
`CanGnssNode/docs/WYMAGANIA_CZAS_2.1.md`.

## Weryfikacja

| Co | Jak |
|---|---|
| Postać ramek, reguła źródła, spójność statusu | tester zgodności, grupa `SYN` oraz `CMD-016`, `DIS-007` |
| Poziom 1 na sprzęcie | `GET_TIME` kilku węzłów po synchronizacji od wzorca, zestawione z czasem hosta z NTP |
| Poziom 2 na sprzęcie | odbiorca w trybie pomiaru wystawia impuls na GPIO w obliczonej pełnej sekundzie; analizator logiczny mierzy odchyłkę od PPS wzorca; rozkład odchyłek rozstrzyga o zatwierdzeniu |
