# 0010. Kalibracja torów liczona w węźle: `CAL_POINT` i `CAL_DATE` (rewizja 2.2)

**Stan:** przyjęta · **Data:** 2026-12-13
**Dotyczy:** CanBusCommon, CanGnssNode, CanGeigerProbe; opcjonalnie każdy węzeł
z torami pomiarowymi MCU

## Kontekst

Zgłoszenie z projektu CanGnssNode (2026-12-13). Dwa węzły rodziny niezależnie
przyjęły tę samą kalibrację dwupunktową liczoną w węźle (CanGeigerProbe
ADR 0004, CanGnssNode ADR 0006). Model to `y = c1 · y_nom + c0`, a operator
podaje wskazanie miernika w dwóch punktach. Ta sama funkcja ma jednak
w każdym węźle inny numer:

| Element | CanGeigerProbe | CanGnssNode |
|---|---|---|
| Komenda | 0x83 (urządzenia) | 0x85 (urządzenia; 0x83 = `GNSS_RESTART`) |
| Odpowiedź OK | 4 B: `X` | 6 B: `X`, `SPREAD` |
| `CAL_DATE` | 0x38 (urządzenia) | 0x38 (urządzenia) |

Host (CanSensorHub, `mpcan`, `canconf`) musi przez to obsługiwać każdy
moduł osobno i nie może sprawdzić kalibracji w sposób ogólny. Kolejne
węzły z torami zasilania powtórzyłyby ten wzorzec pod jeszcze innymi
numerami.

## Decyzja

Rewizja **2.2** profilu 2. Same dodatki: numery dotąd wolne, nowa zdolność,
nowe układy.

1. **Komenda powszechnej praktyki `CAL_POINT` = 0x23**, zdolność
   `CAL_POINT` (bit 22).
   - `ARG` = id wielkości toru kalibrowanego.
   - Żądanie 5 B: `POINT` u8 (0 = A, 1 = B), `REF` i32 — wskazanie wzorca
     w jednostkach wielkości (skala z rejestru).
   - Odpowiedź OK: `X` i32, średnia nominalna okna bez korekcji, oraz
     **opcjonalne** `SPREAD` u16, czyli rozrzut okna. Host przyjmuje 4 albo
     6 B. Układy `cal_point_request_layout` i `cal_point_response_layout`
     są w `common.yaml`; pole opcjonalne leży na końcu układu (`optional:
     true`), a generator emituje dla niego `_LEN_MIN`.
   - Po punkcie B węzeł liczy `C1 = (REF_B − REF_A)/(X_B − X_A)` oraz
     `C0 = REF_A − C1·X_A`. Następnie sprawdza zakresy, wpisuje C1, C0
     i `CAL_DATE` i dla każdego nadaje `CONFIG_CHANGED`. Gdy którykolwiek
     współczynnik wychodzi poza zakres, nic nie jest zapisywane. Zmiany są
     trwałe dopiero po `SAVE_CONFIG`.
   - Para A/B wygasa przy restarcie. Zalecenie: także po 600 s
     (`cal_coefficients.pair_expiry_s`).
2. **Kolejność kontroli jest normatywna:**
   1. `ERR_BAD_PARAM`: `ARG` spoza torów, długość ≠ 5 B, `POINT` > 1;
   2. `ERR_READONLY`: `CAL_LOCK` = 1;
   3. `ERR_NOT_READY`: okno niepełne albo nasycone, punkt B bez A;
   4. `ERR_OUT_OF_RANGE`: punkty za blisko albo współczynnik poza
      zakresem.

   Dzięki temu host odróżnia „nie ten tor” od „zablokowane”, a tester bada
   odmowy, nie zmieniając stanu węzła.
3. **Parametr uniwersalny `CAL_DATE` = 0x0D:** u32, s, rw, nv,
   kalibracyjny.
   - Obowiązkowy przy `CAL_POINT` i niedozwolony bez tej zdolności, tak samo
     jak parametry wzorca czasu.
   - Węzeł wpisuje 0, gdy RTC nie był ustawiony od startu.
   - Rezerwa warstwy uniwersalnej zawęża się do 0x0E–0x0F.
4. **Sekcja `calibration_channels` w `device.yaml`:**
   `{ quantity, c0, c1 }`, przy czym `c0` i `c1` to nazwy parametrów
   urządzenia. Konwencja:
   - C0 to f32 w jednostce SI wielkości, C1 to f32 bez wymiaru z zakresem
     w 0,5–1,5 obejmującym 1,0;
   - oba współczynniki są kalibracyjne, rw, nv.

   Generator emituje z tej sekcji:
   - `mpc_cal_channels[]` (C);
   - `CAL_CHANNELS` (Python).

   Host grupuje dzięki temu współczynniki bez wiedzy o urządzeniu.
5. **Walidacja i testy.**
   - Walidator ekosystemu sprawdza:
     - zgodność zdolności z sekcją;
     - typ, flagę i dostęp współczynników;
     - zakres C1 (ostrzeżenie);
     - położenie pól opcjonalnych.
   - canconf ma kontrole `CAL-001`–`CAL-004`:
     - `CAL-002` i `CAL-003` wysyłają tylko punkt A;
     - `CAL-004` (poziom FULL, `CAL_LOCK` = 0) robi migawkę parametrów
       kalibracyjnych i je przywraca.

## Zgodność wstecz

- Węzeł bez zdolności `CAL_POINT` się nie zmienia. MPSWP, MPCC oraz obecne
  obrazy CanGnssNode i CanGeigerProbe pozostają zgodne, a host pyta
  o `CAL_POINT` dopiero po bicie zdolności. Węzeł starszej rewizji odpowie
  `ERR_UNKNOWN_CMD`.
- Komendy urządzeń 0x83 (CanGeigerProbe) i 0x85 (CanGnssNode) oraz parametry
  0x38 pozostają poprawne jako elementy device-specific. Po przejściu na
  rewizję 2.2 węzeł deklaruje `CAL_POINT`, przenosi komendę na 0x23,
  a `CAL_DATE` na 0x0D, i usuwa wpisy własne. Nazwa `CAL_POINT` nie może
  wtedy pozostać wśród komend urządzenia.
- `base_hash` się zmienia, więc `generate --check` węzłów pokazuje
  nieaktualny `protocol_gen` do czasu regeneracji. Tak samo było przy
  rewizji 2.1.
- Host C# (CanSensorHub) dopisuje `DeviceCapability.CalPoint = 1u << 22`.
  Zdolności nowej rewizji, której nie deklaruje jeszcze żaden węzeł, walidator
  zgłasza jako ostrzeżenie. Staje się ona błędem w chwili, gdy węzeł ją
  zadeklaruje ([ADR 0004](0004-powielenie-maski-zdolnosci.md)).

## Rozważane warianty

- *Zostawić komendę jako device-specific i ujednolicić tylko numer
  w rodzinie.* Odrzucone. Numery 0x80+ są niejednoznaczne bez
  `DEVICE_TYPE` i zajęte różnie w różnych węzłach.
- *`CAL_DATE` jako konwencja w zakresie urządzenia (0x38).* Odrzucone. Host
  generyczny i tester nie znają `device.yaml`, a wolny numer uniwersalny
  istnieje.
- *Współczynniki jako parametry uniwersalne.* Odrzucone. Liczba torów zależy
  od urządzenia, a 0x0E–0x0F to cała pozostała rezerwa.
- *Kalibracja liczona na hoście i wpisywana `WRITE_PARAM`.* Odrzucone
  w ADR obu węzłów. Operator musiałby znać wartości nominalne węzła.
