# 0008. Automatyczna retransmisja CAN obowiązkowa

**Stan:** przyjęta · **Data:** 2026-11-15
**Dotyczy:** CanBusCommon, MPSWP, MPCC, CanGnssNode, CanGeigerProbe

## Kontekst

Zgłoszenie sesji CanGnssNode z 2026-11-15 (lokalna skrzynka zgłoszeń
CanBusCommon) porównało konfigurację bxCAN w projektach rodziny. Pole
`hcan1.Init.AutoRetransmission` (bit `NART` rejestru `CAN_MCR`) ustawia
`MX_CAN1_Init()` każdego projektu osobno. Ani standard, ani wspólne źródła
bootloadera go nie narzucały.

| Projekt | Aplikacja | Bootloader |
|---|---|---|
| MPSWP | `DISABLE` | `DISABLE` (v1.0, zalany) |
| MPCC | `DISABLE` | `DISABLE` |
| CanGnssNode | `ENABLE` | `ENABLE` |
| CanGeigerProbe | `ENABLE` | `ENABLE` |

`DISABLE` jest wartością domyślną CubeMX dla bxCAN, a nie odnotowanym
wyborem. Standard zakładał tymczasem zachowanie przeciwne: uzasadnienie
zarezerwowanego `ERR_CRC` (`protocol/common.yaml`, `docs/model.md`) opiera
się na „sprzętowej retransmisji ramek błędnych”.

Przy `NART = 1` bxCAN nadaje ramkę jeden raz. Ramka, która przegra
arbitraż albo trafi na błąd transmisji (brak ACK, błąd bitu, ramka błędu),
przepada. `wsc_can.c` w MPSWP i MPCC zalicza ramkę do `TX_FRAMES` w chwili
przekazania do skrzynki nadawczej i nie sprawdza flag `TXOK`, `ALST`,
`TERR`, więc utrata nie trafia do żadnego licznika `GET_COUNTERS`.

Ryzyko rośnie od rewizji 2.1: rozgłoszenie `SET_TIME_SYNC` i para
`TIME_SYNC`/`TIME_FOLLOW_UP` startują tuż po zboczu PPS, a więc w chwili,
w której inne węzły mogą nadawać telemetrię. Utracone zdarzenie (`BOOT`,
`ADDR_CONFLICT`, `CRITICAL_ALARM`) nie jest powtarzane przez żadną warstwę,
a utracony segment `STREAM` wygląda po stronie hosta tak samo jak strata
w odbiorniku.

## Decyzja

1. **Wymaganie standardu.** Węzeł nadaje z automatyczną retransmisją
   sprzętową (`AutoRetransmission = ENABLE`, `NART = 0`) w aplikacji
   i w bootloaderze. Wymaganie wchodzi do [Integracji](../integracja.md)
   §6 i do listy kontrolnej `CONFORMANCE.md` (przegląd ręczny) jako
   uzupełnienie rewizji 2.1 — nie zmienia ramek, układów ani numerów.
2. **Wymuszenie we wspólnych źródłach bootloadera.** `bl_can_setup()`
   czyści bit `NART` przed `HAL_CAN_Start()`. Po `HAL_CAN_Init()` peryferium
   pozostaje w trybie inicjalizacji (`INRQ` zdejmuje dopiero
   `HAL_CAN_Start()`), więc zapis `MCR` jest w tym miejscu dozwolony.
   Bootloader ma retransmisję niezależnie od ustawienia w `.ioc`.
3. **Węzły rewizji 2.0.** MPSWP i MPCC zmieniają `DISABLE` → `ENABLE`
   w `.ioc` i `main.c` aplikacji przy najbliższym obrazie, MPCC także
   w projekcie bootloadera (przebudowa wspólnych źródeł i tak daje
   wymuszenie z punktu 2). **Bootloader MPSWP v1.0 pozostaje bez zmian**
   ([ADR 0002](0002-wspolne-zrodla-bootloadera.md)): transfer bloku ma
   własną kontrolę CRC16 z odpowiedzią ACK/NAK i ponowieniem po stronie
   hosta, więc pojedyncza utrata ramki jest tam już obsłużona.
4. **Licznik nieudanych nadań — odłożony.** Dopisek pola na końcu
   `counters_layout` zmieniałby układ wspólny, generator, kodek i tester,
   a przy włączonej retransmisji pole pozostaje w pracy normalnej zerowe.
   Zapisany w `STATUS.md` jako otwarty punkt przyszłej rewizji. Węzeł może
   bez zmiany standardu liczyć `TX_FRAMES` przy zakończeniu nadania
   z `TXOK = 1` zamiast przy zleceniu.

## Rozważane warianty

- *Pozostawić wybór projektom.* Odrzucone — zachowanie magistrali zależałoby
  od domyślnej wartości generatora kodu, a uzasadnienie `ERR_CRC` byłoby
  nieprawdziwe dla części węzłów.
- *Retransmisja programowa w `wsc_can.c` przy `NART = 1`.* Odrzucone —
  powiela mechanizm sprzętowy, wymaga obsługi przerwań zakończenia nadania
  i zmienia kolejność ramek względem `TransmitFifoPriority`.
- *Licznik nieudanych nadań od razu, w rewizji 2.1.* Odłożone (punkt 4).

## Skutki

- **Zgodność:** bez wpływu na format ramek i interoperacyjność; węzeł
  z `NART = 0` współpracuje z węzłem z `NART = 1`. Na magistrali różnica to
  wyłącznie ponowienie ramki nieudanej.
- **Węzeł sam na magistrali** (host odłączony) — **zastąpione przez
  [ADR 0013](0013-wezel-bez-potwierdzen.md)** (2026-12-15): opis niżej był
  stanem pierwotnym, uznanym potem za błędny (prąd, zajęta magistrala,
  nieaktualne dane po powrocie odbiorcy): ramka bez ACK jest
  ponawiana do skutku; TEC rośnie do stanu error-passive, bez bus-off (brak
  ACK nie podnosi TEC powyżej 128). Kolejka nadawcza się zapełnia,
  a `wsc_can_send_wait()` po swoim limicie porzuca ramkę z `TX_DROPPED`,
  odświeżając w tym czasie watchdog. Po powrocie hosta dociera ramka, która
  czekała w skrzynce — dopuszczalne, bo każda ramka niesie pełny kontekst.
- **Wzorzec czasu poziomu 2:** znacznik SOF (`TDTxR.TIME`) dotyczy startu
  ramki udanej, więc retransmisja nie przesuwa punktu odniesienia.
- **Diagnoza strat `STREAM`:** po aktualizacji MPSWP i MPCC znika druga
  możliwa przyczyna niekompletnych transferów obserwowanych przez
  rejestrator — pozostałe straty można przypisać odbiornikowi.
- **Tester zgodności:** ustawienia nie da się jednoznacznie sprawdzić
  z magistrali, dlatego wymaganie należy do przeglądu ręcznego.
