# 0005. Układy ładunków po stronie urządzenia

**Stan:** przyjęty · **Data:** 2026-09-23
**Dotyczy:** CanBusCommon, MPSWP, MPCC
**Rozszerza:** [ADR 0003](0003-uklady-ladunkow.md)

## Kontekst

ADR 0003 uczynił daną maszynową układ bajtów ładunków zdarzeń **warstwy
wspólnej**, a domknięcie zgłoszenia `Z6` — znaczenie ich zawartości. Obie
zmiany zatrzymały się na granicy warstwy wspólnej. Po stronie urządzenia
pozostał stan sprzed ADR 0003:

| Miejsce | Stan przed tą decyzją |
|---|---|
| Ładunki `device_events` | proza w polu `desc`, bez `offset` i `ctype` |
| Pola `bits: device_specific` | warstwa wspólna odsyłała je do `device.yaml`, gdzie nie było ich czym zapisać |
| Bity autotestu startowego | `WSC_ST_*` w `wsc_selftest.h`, osobno w każdym węźle |

Odesłanie bez adresu jest gorsze od prozy: proza przynajmniej opisuje, a
odesłanie do miejsca, w którym nic nie ma, wygląda na rozstrzygnięte.

Przegląd przy okazji tej decyzji wykazał, czego brak opisu kosztuje. Opis
zdarzenia `LIGHTNING` w `MPSWP/protocol/device.yaml` podawał energię jako
`u32`, czyli ładunek pięciobajtowy. Firmware wysyła cztery bajty, bo energia
AS3935 jest 24-bitowa. Rozbieżność przetrwała od powstania zdarzenia:
walidator nie miał czego sprawdzić, a tester zgodności nie bada zdarzeń
device-specific, bo standard ich nie opisuje.

## Decyzja

**`device.yaml` opisuje układy swoich ładunków tym samym kształtem, którego
warstwa wspólna używa dla własnych.** Wprowadzone zostają trzy sekcje:

| Sekcja | Zakres |
|---|---|
| `device_event_payloads` | układy ładunków zdarzeń własnych urządzenia |
| `device_events_without_payload` | zdarzenia własne bez danych, wymienione jawnie |
| `universal_event_field_bits` | bity pól, które warstwa wspólna oznaczyła jako `bits: device_specific` |

Klucz w `universal_event_field_bits` ma postać `ZDARZENIE.POLE` i musi
odpowiadać polu faktycznie odesłanemu przez warstwę wspólną. Generator emituje
dla wszystkich trzech sekcji te same rodzaje stałych co dla warstwy wspólnej:
`_LEN`, `_OFF_*`, nazwy bitów i nazwy wartości.

### Dlaczego ten sam kształt, a nie osobny

Rozważono zapis prostszy, bez `offset` i `ctype` — sama lista nazw pól.
Odrzucony: to właśnie brak długości i przesunięć pozwolił opisowi `LIGHTNING`
rozejść się z implementacją. Kształt wspólny kosztuje kilka znaków więcej
w pliku i daje walidatorowi to samo, co po stronie warstwy wspólnej.

Rozważono też przeniesienie tych pól do `common.yaml`. Odrzucone: bity POST są
dziś identyczne w obu węzłach, lecz wynikają z zestawu testów wykonywanych
przez konkretne firmware, a `SENSOR_IRQ.LINES` różni się między węzłami już
teraz. Ujednolicenie ich centralnie zamroziłoby przypadkową zbieżność jako
regułę.

## Egzekwowanie

Walidator ekosystemu sprawdza (kontrole dodane wraz z tą decyzją):

- każde pole odesłane przez warstwę wspólną ma bity w `device.yaml` — **brak
  jest błędem**, nie ostrzeżeniem;
- `universal_event_field_bits` nie opisuje pól, których warstwa wspólna nie
  odsyła;
- każde zdarzenie własne ma układ ładunku albo figuruje jako bezdanowe;
- offsety są ciągłe od zera, a ładunek mieści się w ramce CAN — zdarzenia nie
  są segmentowane, więc limit wynosi 8 B;
- numery bitów są unikalne i mieszczą się w szerokości pola;
- nazwy i wartości wyliczeniowe są unikalne;
- **nazwy są łańcuchami.** YAML 1.1 czyta gołe `ON`, `OFF`, `YES` i `NO` jako
  wartości logiczne. Pułapka zadziałała przy pierwszym podejściu do tej
  zmiany: generator wyemitował `MPC_EVT_OUTPUT_CHANGED_STATE_True`. Plik
  wyglądał poprawnie, więc bez kontroli wyszłoby to dopiero z nagłówka.

Każda z tych kontroli ma przypadek w teście negatywnym walidatora
(`tools/test_validator.py`) — kontrola, której nikt nie widział odrzucającej
błędnej specyfikacji, zawsze przepuszcza.

## Konsekwencje

**`base_hash` się nie zmienia.** Decyzja nie dotyka `common.yaml` ani
rejestrów — dokłada sekcje po stronie urządzenia i rozszerza generator.
Raporty zgodności sprzed niej i po niej pozostają porównywalne.

**Wartości na magistrali pozostają te same.** Firmware obu węzłów przechodzi na
stałe generowane, lecz ich wartości są identyczne z dotychczasowymi literałami.
Jedyną zmianą treści jest sprostowanie opisu `LIGHTNING`, który i tak był
sprzeczny z implementacją — poprawiono opis, nie ramkę.

**Bity autotestu przestają być kopią.** `WSC_ST_*` w obu węzłach są teraz
aliasami `MPC_EVT_BOOT_POST_MASK_*`. Nazwy lokalne zostały, bo używa ich kod
autotestu w kilkunastu miejscach, ale ich wartości pochodzą z jednego źródła.

**Tester zgodności nie bada zdarzeń device-specific i badać nie będzie.**
Opis istnieje już jako dana, więc kontrola stała się technicznie możliwa —
rozstrzygnięto jednak, że pozostaje poza zakresem. Tester bada zgodność ze
wspólnym drzewem `CanBusCommon`, czyli z tym, co obowiązuje każdy węzeł
magistrali; warstwa specyficzna z definicji dotyczy jednego urządzenia.

Przesądza cel narzędzia: ma być możliwe zbadanie węzła, **który dopiero
powstanie**, bez zmiany testera i bez dostarczania mu czegokolwiek poza samym
węzłem. Wczytywanie `device.yaml` badanego urządzenia odwróciłoby tę własność.

Poprawności warstwy specyficznej pilnuje zatem walidator ekosystemu, który
czyta `device.yaml` i sprawdza spójność układów, numerów i zakresów — czyli
dokładnie kontrole wprowadzone tą decyzją.
