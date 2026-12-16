# 0013. Węzeł bez potwierdzeń na magistrali (tryb „sam na magistrali”)

**Stan:** przyjęta · **Data:** 2026-12-15
**Dotyczy:** CanBusCommon, MPSWP (aplikacja), MPCC, CanGnssNode, CanGeigerProbe
**Zmienia:** ADR 0008, sekcja „Skutki” → „Węzeł sam na magistrali”.

## Kontekst

Zgłoszenie z projektu CanGeigerProbe (2026-12-14). Sonda była jedynym węzłem na
magistrali (obraz `app-v0.0-build8`, ATA6561, terminacja 120 Ω w sondzie).

- **Prąd i magistrala.** Prąd wzrósł z ok. 3 mA do ponad 12 mA, a magistrala
  była zajęta niemal w 100 %.
  - ADR 0008 wymaga automatycznej retransmisji (NART = 0).
  - Ramka bez ACK jest ponawiana. Węzeł przechodzi w stan error-passive
    i w nim zostaje: według ISO 11898-1 brak ACK w tym stanie nie podnosi TEC,
    więc nie ma bus-off ani odzysku. Retransmisja trwa bez końca.
- **Stare ramki.** Po podłączeniu odbiorcy kolejka i skrzynki wysłały
  18 ramek telemetrii sprzed ok. 30 s, jako dane bieżące.
- **Fałszywa diagnoza w canconf.** `TLM-005` zgłosiła wynikającą z tego lukę
  SEQ jako błąd indeksowania liczników.

ADR 0008 uznał ten stan za dopuszczalny. Nie uwzględnił prądu węzła
zasilanego z magistrali lub baterii, zajętości magistrali ani nieaktualności
danych.

## Decyzja

**Reguła widoczna na magistrali** (normatywna, niezależna od platformy):

1. **Wykrycie.** Węzeł uznaje brak odbiorców, gdy kontroler jest w stanie
   error-passive, a ostatnim błędem nadawania jest brak ACK.
2. **Wejście w tryb.** Węzeł przerywa nadawanie bieżących ramek i porzuca
   zaległe ramki autonomiczne (telemetria, zdarzenia okresowe). Porzucone
   ramki liczy do `TX_DROPPED`.
3. **W trybie.** Węzeł nadaje najwyżej **jedną ramkę sondującą na okres
   `T_PROBE`**, przy czym `T_PROBE` = bieżący `HEARTBEAT_PERIOD` (0x0A:
   1–60 s, domyślnie 10 s).
   - Sonda nie jest ponawiana bez końca: brak ACK w krótkim czasie przerywa
     ją do następnego okresu.
   - Zalecane jest, żeby sondą była ramka HEARTBEAT.
4. **Wyjście.** Węzeł wraca do zwykłej pracy po pierwszej ramce potwierdzonej
   (ACK) albo po odebraniu dowolnej ramki adresowanej do niego lub
   rozgłoszeniowej. Zalecane jest natychmiastowe nadanie HEARTBEAT.
5. **Liczniki.** Liczniki SEQ telemetrii rosną dalej również w trybie, więc
   odbiorca widzi stratę jako lukę, a nie jako ciągłe dane.

**Wartość `T_PROBE`.**

- Węzeł nadaje w tym tempie co najwyżej tyle ramek, ile w zwykłej pracy
  nadałby sam HEARTBEAT. Host, który wraca na magistralę, zauważa węzeł
  najpóźniej po tym samym czasie, po którym w zwykłej pracy oceniał jego
  żywotność.
- Węzeł nie dostaje nowego parametru, a `base_hash` się nie zmienia.
- Host zwykle wysyła zapytanie wcześniej, a każda odebrana ramka kończy tryb
  natychmiast (pkt 4).

**Moc wymagania.**

- **Wymagane od aplikacji każdego węzła**, także MPSWP, w najbliższym
  wydaniu.
- **Bootloader jest zwolniony.** Nadaje tylko odpowiedzi na komendy hosta,
  a bootloader MPSWP jest zamrożony (ADR 0002).
- Dopóki węzeł nie wyda nowej wersji, obowiązuje dotychczasowe zachowanie
  z ADR 0008.

**Realizacja STM32L4** (nienormatywna): `wsc_can` w `firmware/`.

- Wykrycie w `wsc_can_health()`: `ESR.EPVF` i `ESR.LEC` = 0b011 przy ramce
  w skrzynce.
- Wejście: `ABRQ` skrzynek i opróżnienie kolejki.
- Sonda: pierwsza ramka po okresie, przerwana po
  `WSC_CAN_ALONE_PROBE_TMO_MS` (3 ms).
- Wyjście: `TXOK` albo przerwanie RX.
- API: `wsc_can_alone()`, `wsc_can_take_back()`,
  `wsc_can_set_probe_period()` (wołać z `HEARTBEAT_PERIOD`),
  `wsc_can_alone_count()`.
- Wyłączenie: `WSC_CAN_ALONE_ENABLE` 0 w `wsc_port.h`.
- Wartości domyślne obowiązują także bez nowych makr w `wsc_port.h`.

## Konsekwencje

- **Bez zmian:** format ramek, `base_hash`, kod generowany; NART = 0 zostaje.
  Różnica w zachowaniu występuje tylko wtedy, gdy na magistrali nie ma innego
  węzła.
- **Zgodność wsteczna.** Węzły bez tego trybu współpracują z nowymi bez zmian.
- **W trybie** węzeł zajmuje magistralę jedną krótką próbą na okres
  HEARTBEAT, a nie stałą retransmisją. Prąd wraca w pobliże zwykłej pracy.
  Głębsze oszczędzanie (transceiver w standby) to decyzja węzła.
- **Po powrocie odbiorcy** nie trafiają na magistralę dane sprzed awarii, tylko
  bieżące.
- **canconf.** `TLM-005` ocenia ciągłość od pierwszej odpowiedzi węzła na
  zapytanie testera. Zaległości z bufora węzła sprzed sesji nie są błędem
  testowanego węzła i są opisywane jako INFO.
- **`CONFORMANCE.md`** dostaje pozycję przeglądu ręcznego. Kontrolę
  automatyczną, z testerem w trybie listen-only, odłożono: wymaga magistrali
  tylko z testerem i węzłem oraz adaptera, który ten tryb obsługuje.
- **Do zweryfikowania na sprzęcie** w projektach węzłów: prąd i zajętość
  magistrali w trybie oraz pierwsze ramki po podłączeniu hosta.

## Rozważone i odrzucone

- **NART = 1 (bez retransmisji).** Odrzucone w ADR 0008: ramki po przegranym
  arbitrażu lub zakłóceniu byłyby gubione przy zwykłej pracy.
- **Osobny parametr `T_PROBE`.** Zmieniałby `base_hash` i dodawał wartość,
  która i tak powinna odpowiadać okresowi HEARTBEAT.
- **Stałe 5 s.** Przy krótkim `HEARTBEAT_PERIOD` sonda byłaby rzadsza niż
  zwykły HEARTBEAT. Przy długim zakłócałaby rytm, który operator
  świadomie ustawił.
