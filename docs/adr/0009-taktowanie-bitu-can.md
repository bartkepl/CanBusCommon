# 0009. Taktowanie bitu CAN z marginesem na zegar RC

**Stan:** przyjęta · **Data:** 2026-12-13
**Dotyczy:** CanBusCommon (bootloader), MPCC, MPSWP, CanGnssNode, CanGeigerProbe

## Kontekst

Zgłoszenie sesji CanGeigerProbe z 2026-12-13. Standard określał dotąd tylko
szybkość magistrali (`meta.can.bitrate` = 500 kbit/s). Nie określał układu
bitu ani punktu próbkowania. Wszystkie bootloadery rodziny mają ten sam
układ z CubeMX:

- SYSCLK = MSI 4 MHz (range 6) **bez korekty z LSE**: bootloader nie
  konfiguruje MCP79410, więc LSE nie ma;
- Prescaler 1, BS1 6 TQ, BS2 1 TQ, SJW 1 TQ, czyli 8 TQ i punkt próbkowania
  87,5 %.

Dopuszczalna odchyłka zegara węzła (Bosch, NBT w TQ, PS1/PS2/SJW w TQ):

    df = min( SJW / (20·NBT),  min(PS1, PS2) / (2·(13·NBT − PS2)) )

| Układ | SJW/(20·NBT) | min(PS1,PS2)/(2·(13·NBT−PS2)) | df |
|---|---|---|---|
| BS1 6 / BS2 1 / SJW 1 | 1/160 | 1/206 | **0,48 %** |
| BS1 5 / BS2 2 / SJW 2 | 2/160 | 2/204 | **0,98 %** |

Dokładność fabryczna MSI 4 MHz wynosi ±0,5 % w 30 °C i do tego dochodzi
dryf temperaturowy. Adapter hosta ma kwarc, więc cały margines przypada na
węzeł. Margines 0,48 % jest więc mniej więcej równy błędowi samego
oscylatora.

Na pierwszym egzemplarzu CanGeigerProbe bootloader odpowiadał na
pojedyncze ramki (`HELLO`, `ERASE`, `PROG_START`, `PROG_END`), ale nie
odebrał żadnej z serii 8-bajtowych ramek `PROG_DATA` (`BL_ST_SEQ`, brak
ramki #0). Zmiana samego układu bitu na BS1 5 / BS2 2 / SJW 2 usunęła
błąd: aplikacja wgrała się za pierwszym razem (CanGeigerProbe `f5a8db2`).
Objaw zależy od egzemplarza i temperatury, więc ten sam mechanizm
prawdopodobnie tłumaczy otwarty w CanSensorHub problem „Brak odpowiedzi
PROG_END” z MPSWP.

## Decyzja

1. **Wymaganie standardu.** Węzeł taktowany oscylatorem RC bez korekty
   (bootloader na MSI, aplikacja w pracy awaryjnej bez LSE) używa układu
   bitu o tolerancji zegara **df ≥ 0,9 %**. Węzeł z kwarcem albo MSI
   korygowanym z LSE może zostać przy dotychczasowym układzie.
2. **Układ zalecany** przy 4 MHz (Prescaler 1, 8 TQ, 500 kbit/s):
   **BS1 5 TQ, BS2 2 TQ, SJW 2 TQ**, punkt próbkowania 75 %. Przy innym
   PCLK1 — ten sam podział 1 + 5 + 2 TQ z prescalerem PCLK1 / 4 MHz.
3. **Wymuszenie we wspólnych źródłach bootloadera.** `bl_can_setup()`
   wpisuje ten układ do `CAN_BTR` przed `HAL_CAN_Start()`, gdy PCLK1 jest
   całkowitą wielokrotnością 4 MHz. Bity `SILM`/`LBKM` zostają. Przy innym
   PCLK1 obowiązuje `.ioc`. Działa to tak samo jak wymuszenie `NART`
   z [ADR 0008](0008-retransmisja-can.md): bootloader ma margines
   niezależnie od konfiguracji projektu.
4. **Bootloader MPSWP v1.0 pozostaje bez zmian**
   ([ADR 0002](0002-wspolne-zrodla-bootloadera.md)). Hosty powtarzają tam
   transfer bloku, a problem z CanSensorHub zostaje zapisany w `STATUS.md`
   jako prawdopodobnie ten sam mechanizm.
5. **Aplikacje.** Węzeł, który może pracować bez korekty MSI (brak LSE,
   awaria MCP79410), przechodzi na układ zalecany przy najbliższym obrazie.
   Wymaganie wchodzi do [Integracji](../integracja.md) i do listy kontrolnej
   `CONFORMANCE.md` (przegląd ręczny).

## Rozważane warianty

- *Konkretne wartości BS1/BS2/SJW jako jedyne dozwolone.* Odrzucone. Węzeł
  z kwarcem albo inną częstotliwością PCLK1 ma inne możliwości, a o
  odporności decyduje tolerancja, nie konkretne liczby.
- *Korekta MSI z LSE w bootloaderze.* Odrzucone. Wymagałaby konfiguracji
  MCP79410 (I²C, wyjście MFP) we wspólnych źródłach bootloadera, czyli
  zależności od płytki, a bootloader ma pozostać minimalny.
- *Wspólny punkt próbkowania 75 % dla całej rodziny.* Niepotrzebne. Na
  krótkiej magistrali 500 kbit/s węzły z 75 % i 87,5 % współpracują
  (CanGeigerProbe z hostem; wspólny test z MPSWP i MPCC to krok E1/8
  sondy).

## Skutki

- **Zgodność:** to konfiguracja peryferium, a nie protokół. Ramki, numery
  i szybkość się nie zmieniają, a węzły z różnymi punktami próbkowania
  współpracują.
- **Długość magistrali:** punkt 75 % skraca dopuszczalne opóźnienie
  propagacji. Przy 500 kbit/s (bit 2 µs, 8 TQ po 250 ns) i stopniu
  propagacji 1 TQ: 2 · t_prop ≤ 250 ns minus opóźnienia transceiverów.
  Dla magistral rodziny (pojedyncze metry) jest to bez znaczenia, ale przy
  magistrali dłuższej niż ok. 20 m trzeba to policzyć.
- **MPCC_BL i CanGnssNode_BL** dostają margines przy najbliższej
  przebudowie ze wspólnych źródeł, bez zmian w `.ioc`.
- **Tester zgodności:** układu bitu nie widać z magistrali (ramki
  przechodzą albo nie), więc wymaganie należy do przeglądu ręcznego.
