# 0001. `CAPABILITIES` zgłasza dokładnie to, co zaimplementowane

**Stan:** przyjęta · **Data:** 2026-09-20
**Dotyczy:** MPCC, MPSWP, CanSensorHub

## Kontekst

Bitmapa `CAPABILITIES` jest zgłaszana w ramce identyfikacyjnej i przez komendę
`GET_CAPABILITIES`. Jej przeznaczeniem jest umożliwienie hostowi generycznemu
skonfigurowania się **bez wkompilowanej wiedzy o typie urządzenia** — to
fundament, na którym opiera się rejestrator obsługujący dowolny węzeł magistrali.

Przegląd kodu wykonany 2026-09-20 wykazał, że **oba istniejące węzły deklarują
cztery zdolności, których firmware nie implementuje**:

| Zdolność | Element | MPCC | MPSWP |
|---|---|---|---|
| `SELF_TEST` | komenda `0x21` | deklaruje, brak obsługi | deklaruje, brak obsługi |
| `STATUS_EXT` | komenda `0x20` | deklaruje, brak obsługi | deklaruje, brak obsługi |
| `COUNTERS` → `CLEAR_COUNTERS` | komenda `0x22` | deklaruje, brak obsługi | deklaruje, brak obsługi |
| `ADDR_CONFLICT_DETECT` | zdarzenie `0x0D` + logika startowa | deklaruje, brak obsługi | deklaruje, brak obsługi |

MPSWP ma autotest POST i okresowy, lecz **nie komendę** `SELF_TEST`; bit
zdolności odnosi się do komendy, nie do mechanizmu wewnętrznego. Rozróżnienie
łatwo przeoczyć i było źródłem pierwotnego błędu.

Odstępstwo nie powodowało awarii, ponieważ żaden host nie rozgałęział się
jeszcze na bitmapie: w CanSensorHub metoda `Supports()` jest zdefiniowana, lecz
nigdzie nie wywoływana, a rejestrator dekodował ramkę identyfikacyjną bez
podejmowania decyzji na jej podstawie. Usterka była zatem **utajona** — ujawniłby
ją pierwszy host, który zacząłby bitmapie ufać, czyli dokładnie ten scenariusz,
dla którego bitmapa powstała.

## Rozważane warianty

**A. Zdjąć nadmiarowe bity z `device.yaml` obu węzłów.** Deklaracja staje się
prawdziwa natychmiast i bez dopisywania kodu.

**B. Dopisać cztery brakujące obsługi w obu węzłach.** Deklaracja staje się
prawdziwa, a funkcje zostają dostarczone.

Rozstrzygnęły dwa ustalenia faktyczne:

1. **Trzy z czterech obsług są opakowaniami na kod już obecny i działający
   w obu modułach** — `wsc_selftest_post()`, `wsc_selftest_fail()`,
   `wsc_safety_boot_count()`, `wsc_safety_last_fault()`, `wsc_status_snapshot()`.
   Realnie nową logiką jest wyłącznie wykrywanie konfliktu adresu. Różnica
   nakładu między wariantami okazała się znacznie mniejsza, niż zakładano.
2. **Zdjęcie bitu `ADDR_CONFLICT_DETECT` wymagałoby zmiany w specyfikacji
   wspólnej.** `registry/node_addresses.yaml` określa wykrywanie konfliktu
   adresu jako **obowiązkowe** i podaje gotowy mechanizm. Wariant A oznaczałby
   więc albo udokumentowane odstępstwo od własnego standardu, albo złagodzenie
   wymagania — czyli dopasowanie specyfikacji do implementacji zamiast
   odwrotnie.

Koszt wgrania jest w obu wariantach identyczny: jeden cykl przez bootloader CAN
wraz z procedurą odbiorczą. Wariant A nie oszczędza zatem najdroższej części
operacji.

## Decyzja

**Wariant B — dopisać wszystkie cztery obsługi w obu węzłach.**

Zakres jednakowy dla MPCC i MPSWP: ten sam kod, dwa węzły. MPCC jest poligonem,
ponieważ ma dostęp przez SWD; wgranie do zalanego MPSWP następuje osobnym cyklem
dopiero po weryfikacji na MPCC.

Wykrywanie konfliktu adresu realizowane zgodnie z `node_addresses.yaml`: PING na
własny adres przed pierwszą telemetrią, okno `addr_probe_ms` = 250 ms,
`EVENT ADDR_CONFLICT`, wstrzymanie telemetrii przy zachowaniu odpowiedzi na
`REQUEST`, bit `ERR2.ADDR_CONFLICT`. Węzeł **nie zmienia adresu samoczynnie** —
milcząca autonegocjacja w instalacji pomiarowej jest gorsza niż jawny alarm.

## Konsekwencje

Maska zdolności po stronie CanSensorHub (`MpswpCapabilities.Mask` i przyszły
odpowiednik dla MPCC) jest **zapisaną na sztywno kopią**, z której korzysta
symulator przy budowaniu sztucznej ramki identyfikacyjnej. Musi wchodzić
**w tym samym commicie** co zmiana `device.yaml` — inaczej symulowany węzeł
opisuje się inaczej niż rzeczywisty, czyli narzędzie do pracy bez sprzętu
przestaje odwzorowywać sprzęt.

Metoda `Supports()` w CanSensorHub pozostaje nieużywana. Do rozstrzygnięcia
osobno: podpiąć ją pod interfejs albo usunąć. Pozostawienie jej stwarza wrażenie,
że aplikacja respektuje bitmapę, choć tego nie robi.

Kontrole `CAP-010` i `CAP-011` testera zgodności odrzucały oba węzły przy
poprzednim firmware; po wykonaniu decyzji powinny przechodzić.

## Dług wskazany przy okazji

Zbiór zdolności istnieje w **czterech miejscach**: `device.yaml` →
`protocol_gen.h` → stała w C# → symulator. Powielenie tej samej klasy
doprowadziło wcześniej do rozejścia się `protocol_gen.py` w rejestratorze
o całą generację protokołu — co było bezpośrednim powodem wprowadzenia
podmodułu. Domknięciem byłoby wyprowadzenie maski po stronie C# z tego samego
źródła co reszta, zamiast przepisywania jej ręcznie.
