# 0007. Wspólna oś czasu i węzeł wzorcowy czasu

**Stan:** przyjęta (poziom 1) · provisional (poziom 2) · **Data:** 2026-11-15
**Dotyczy:** CanBusCommon, CanGnssNode, CanGeigerProbe, MPSWP, MPCC,
CanSensorHub, CanSensorLoggerPi

## Kontekst

Do rewizji 2.0 wspólna oś czasu mogła powstać wyłącznie z inicjatywy hosta:
`SET_TIME_SYNC` (0x15) było rozgłoszeniem z hosta, a węzły ustawiały zegar
bez odpowiedzi. Przegląd z 2026-11-15 ustalił trzy fakty:

1. **Żaden host nie nadaje dziś `SET_TIME_SYNC` w pracy normalnej** — robią
   to wyłącznie testy akceptacyjne. Wspólnej osi czasu w praktyce nie ma,
   a korelacja zapisów z wielu węzłów opiera się na niezależnych RTC.
2. CanGnssNode ma wzorzec czasu (UTC z GNSS, impuls PPS). Notatka z jego
   repozytorium (`NOTATKA_SYNC_CZASU_WEZEL.md`) zaproponowała, by węzeł
   przekazywał czas pozostałym bez pośrednictwa hosta.
3. Obsługa w węzłach rewizji 2.0 (MPSWP, MPCC — `wsc_app.c`):
   - `SET_TIME_SYNC` przyjmowane przy `dlc >= 4`, czytane są **tylko
     sekundy**, pole `ARG` i nadawca nie są sprawdzane;
   - obsługiwane są wyłącznie ramki `REQUEST` (i `RESPONSE` przy próbie
     adresu) — zdarzenia od innych węzłów są pomijane;
   - filtry CAN przyjmują wszystko.

Do rozstrzygnięcia notatka wskazała: tożsamość nadawcy (pole `NODE` ramki
`REQUEST` oznacza adresata), numerację, współistnienie źródeł, rozdzielczość
odbiorcy (MCP79410 — 1 s) oraz obciążenie magistrali.

## Rozważane warianty

**Kanał poziomu zgrubnego.**

- *Nowa komenda albo nowa klasa `FUNC`.* Węzły rewizji 2.0 by jej nie
  przyjęły — wymagałaby wgrania firmware do zalanego MPSWP tylko po to, żeby
  dostał czas.
- *Istniejące `SET_TIME_SYNC`, nadawane także przez węzeł.* Działa z MPSWP
  i MPCC bez aktualizacji. Wymaga wyjątku od kierunku klasy `REQUEST` —
  **zaakceptowany przez operatora**.
- *Pozostawienie poziomu zgrubnego hostowi* (host przepisuje odczyt
  z węzła GNSS na `SET_TIME_SYNC`). Bez hosta nie ma osi czasu — odrzucone.

**Tożsamość nadawcy.** Adres źródła w `ARG`. `ARG` jest częścią
identyfikatora, więc każde źródło ma **inny ID**: dwa źródła nadające w tej
samej chwili rozstrzyga zwykły arbitraż, zamiast kolizji ramek o tym samym ID
i różnych danych. Węzły 2.0 `ARG` pomijają. Odrzucony wariant: adres źródła
w ładunku — kolizja identycznych ID zostałaby.

**Synchronizacja precyzyjna — każdy węzeł z osobna czy rozgłoszenie.**
Notatka proponowała synchronizację kolejno każdego węzła. Na CAN wszyscy
odbiorcy widzą SOF tej samej ramki praktycznie jednocześnie (propagacja
około 5 ns/m przy czasie bitu 2 µs), więc dwufazowe rozgłoszenie daje każdemu
ten sam punkt odniesienia. Synchronizacja z osobna wymagałaby `REQUEST` od
węzła do węzła — dokładnie tego, czego identyfikator nie odróżnia od żądania
hosta. Potwierdzenie per węzeł daje status. **Rozgłoszenie przyjęte.**

**Klasa ramek poziomu precyzyjnego.** Zdarzenia powszechnej praktyki
(`FUNC = EVENT`, `NODE` = nadawca z definicji, kody 0x20–0x7F dotąd wolne).
Nie zmieniają zamrożonej listy `FUNC` ani układu identyfikatora; węzły 2.0
je pomijają.

## Decyzja

### Poziom 1 — normatywny

- `SET_TIME_SYNC` nadaje host **albo węzeł z nową zdolnością `TIME_SOURCE`**
  (bit 20). `ARG` = adres źródła: `0xFE` host, `0x00` nadawca sprzed 2.1.
- Ładunek `time_sync_layout`: `UNIX` u32, `MS` u16 (prefiks zamrożony) +
  `QUALITY` u8 dopisany na końcu (`FIX`, `PPS`, `HOLDOVER`).
- Reguła wyboru źródła: wyższa jakość, przy równej — niższy adres. Źródło
  milknie po dwóch okresach słyszenia lepszego; host nie nadaje, słysząc
  źródło węzłowe z `FIX`.
- Wzorzec nadaje wyłącznie mając wzorzec; po utracie — `HOLDOVER` przez
  `TIME_HOLDOVER`, potem milczy. Nadaje tuż po zboczu PPS, więc węzeł 2.0
  ustawia sekundy na początku właściwej sekundy (rozwiązuje kwestię
  rozdzielczości MCP79410 bez zmian w tych węzłach).
- Parametry uniwersalne `TIME_SYNC_PERIOD` (0x0B) i `TIME_HOLDOVER` (0x0C) —
  obowiązkowe przy `TIME_SOURCE`, niedozwolone bez niej. Uniwersalne, a nie
  własne urządzenia: host generyczny konfiguruje każdy wzorzec czasu tak
  samo, niezależnie od tego, skąd wzorzec bierze czas.
- Potwierdzenie per węzeł: pola `TIME_SOURCE` i `TIME_AGE_S` dopisane na
  końcu `status_ext_layout` (10 → 13 B), bit `HEARTBEAT.FLAGS.TIME_SYNCED`
  (5). Istniejąca flaga `ERR2.TIME_UNSYNCED` zostaje i ma odpowiednik:
  `TIME_SOURCE = 0xFF`.

### Poziom 2 — provisional

- Zdarzenia `TIME_SYNC` (0x20: `SEQ`, `QUALITY`) i `TIME_FOLLOW_UP` (0x21:
  `SEQ`, `UNIX` u32, `USEC` u24), nadawca z `TIME_SOURCE`; odbiorca
  deklaruje `TIME_SYNC_PRECISE` (bit 21, wymaga `TIME_SYNC`).
- Punkt odniesienia: SOF ramki `TIME_SYNC`, znakowany sprzętowo przez bxCAN
  (TTCM). `FOLLOW_UP` później niż 100 ms od `SYNC` jest odrzucany.
- **Status provisional:** numery i bity zamrożone na zawsze, układ może się
  zmienić do pomiaru. Cel do zatwierdzenia: ≤ 50 µs (p99) na sprzęcie.
  Zatwierdzenie zapisze uzupełnienie tego ADR.

### Uzupełnienia tej samej rewizji

- **`GET_TIME`/`SET_TIME` — sprostowanie.** Standard podawał „7 B BCD”;
  oba węzły od początku przesyłają pola **binarnie**, a na BCD przelicza
  sterownik MCP79410. Układ jest teraz daną (`time_layout`), poprawiony
  opis, nie ramka.
- **Pole `capability:` przy komendach uniwersalnych.** Zamyka lukę
  wpisaną w STATUS: przypisanie bitów do komend było tylko w
  `docs/profile.md` i w tablicy pisanej z ręki w testerze. Tester
  wyprowadza je teraz z YAML-a.
- **`meta.revision: "2.1"`** — rewizja standardu w obrębie profilu 2,
  stemplowana w `protocol_gen`. Nie jedzie na magistrali.

## Konsekwencje

**Zgodność.** MPSWP i MPCC bez żadnej aktualizacji przyjmują czas od
wzorca. Stare hosty działają ze starymi i nowymi węzłami (pola dopisane na
końcu). `profile_version` zostaje 2.

**`base_hash`** zmienia się — raporty zgodności sprzed rewizji 2.1 nie są
porównywalne wprost z późniejszymi.

**Pułapka przy aktualizacji starych węzłów.** Oba składają `GET_STATUS_EXT`
z wyzerowanej tablicy `d[MPC_STATUS_EXT_LEN]`. Po samej regeneracji
`protocol_gen` długość rośnie do 13 B, a nowe pola wychodzą jako zera:
`TIME_SOURCE = 0x00`, `TIME_AGE_S = 0` — „zsynchronizowany przed chwilą”.
Regeneracja wymaga więc jednoczesnego wypełnienia pól. Kontrola `CMD-016`
wykrywa ten przypadek, gdy węzeł nie był synchronizowany (flaga
`TIME_UNSYNCED` przy `TIME_SOURCE ≠ 0xFF`).

**Tester zgodności (1.1.0, 121 kontroli).** Nowe: grupa `SYN` (001–005),
`CMD-016`, `DIS-007`. `CMD-010` ocenia 13 B jako zgodne, a 10 B jako
ostrzeżenie (wcześniejsza rewizja). Zdarzenia provisional — najwyżej WARN.
Selftest: 42 usterki, w tym 6 nowych.

**Walidator.** Kontrole zamrożonego prefiksu `SET_TIME_SYNC`, długości
`time_layout`, kolejności pól `since`, zakresu i układów zdarzeń
powszechnej praktyki, odwołań `capability`, parametrów warunkowanych
zdolnością i `TIME_SYNC_PRECISE ⇒ TIME_SYNC` — każda z przypadkiem w teście
negatywnym.

**Hosty.** `mpcan`: `set_time_sync(source=, quality=)`,
`decode_time_sync`, `decode_status_ext` (po długości), `is_time_sync_event`,
dekodery zdarzeń synchronizacji. CanSensorHub: bity 20 i 21
w `DeviceCapability`. Host nadający czas stosuje regułę wyboru źródła.

**Obciążenie magistrali.** Poziom 1: jedna ramka na okres (domyślnie 10 s).
Poziom 2: dwie ramki na okres (proponowany 1 s) — poniżej 0,1 % pasma przy
500 kbit/s.

## Zakres niezweryfikowany

Sprawdzone na węźle wzorcowym testera (wzorzec czasu z obu poziomami, 42
usterki) i w teście kontraktu kodeka. **Na sprzęcie nie sprawdzono niczego**
— płytki CanGnssNode i CanGeigerProbe czekają na dostawę. Do zmierzenia:
dokładność poziomu 1 na MPSWP/MPCC (czy zapis rejestru sekund MCP79410
zeruje dzielnik sekundy), przyporządkowanie zdania NMEA L76-L do zbocza PPS,
dokładność poziomu 2.
