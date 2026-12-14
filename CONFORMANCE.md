# Zgodność węzła ze wspólną bazą — lista kontrolna

Wymagania, które firmware węzła musi spełniać, żeby uznać go za zgodny
z warstwą wspólną. W odróżnieniu od [`docs/integracja.md`](docs/integracja.md),
który opisuje procedurę i uzasadnienie, ten dokument jest listą do odhaczenia
podczas przeglądu nowej implementacji albo migracji istniejącej.

Każda pozycja odpowiada wymaganiu wyprowadzonemu z kontraktu warstwy wspólnej
lub z usterki wykrytej podczas migracji pierwszego węzła
([`docs/walidacja.md`](docs/walidacja.md#usterki-wykryte-podczas-migracji)).
Pozycja bez odhaczenia oznacza niezgodność — nie „drobne odstępstwo”.

> **Większość tej listy sprawdza się automatycznie.**
> [`tools/conformance/`](tools/conformance/) zawiera tester badający węzeł metodą
> czarnej skrzynki — bez znajomości jego typu, więc obsługuje także węzły, które
> dopiero powstaną. Wykonuje 121 kontroli wyprowadzonych z tych samych wymagań
> i wystawia raport z werdyktem.
>
> ```bash
> cd tools/conformance && python -m canconf run --port COM5 --node 0x01
> ```
>
> Procedura badania i spis kontroli: [Manual testów](docs/conformance-tests.md).
> Opis narzędzia: [Tester zgodności](docs/conformance-tester.md).
>
> Raport wymienia osobno pozycje, **których metoda czarnej skrzynki nie
> rozstrzyga** — te pozostają do odhaczenia ręcznie i są niżej oznaczone
> jako `[przegląd ręczny]`.

## Warstwa uniwersalna (obowiązkowa bez wyjątku)

- [ ] Węzeł odpowiada na wszystkie komendy uniwersalne, które deklaruje przez
      `CAPABILITIES` — a `CAPABILITIES` zgłasza dokładnie to, co jest
      zaimplementowane, nie więcej.
- [ ] *[częściowo przegląd ręczny]* `GET_INFO` zwraca 28 B, bufor jest **jawnie wyzerowany** przed
      wypełnieniem (brak niezainicjowanych bajtów w ramce identyfikacyjnej).
- [ ] `DEVICE_TYPE`, `PROFILE_VERSION` i `CAPABILITIES` w `GET_INFO` są zgodne
      z wpisem w `protocol/registry/device_types.yaml`.
- [ ] `GET_STATUS` zwraca dokładnie 7 B po bajcie statusu, w jednej ramce CAN.
- [ ] `RESET`, `ENTER_BOOTLOADER` i `LOAD_DEFAULTS` odrzucają żądanie kodem
      `ERR_BAD_PARAM`, gdy brakuje właściwego bajtu zabezpieczającego.
- [ ] `WRITE_PARAM` na parametr oznaczony jako kalibracyjny zwraca
      `ERR_READONLY`, dopóki `CAL_LOCK` ma wartość 1.
- [ ] `WRITE_PARAM` porównuje granice w dziedzinie typu parametru: u8/u16/u32
      jako `uint32_t`, i16/i32 ze znakiem, f32 jako `float`. Zapis wartości
      właśnie odczytanej z węzła jest przyjmowany (canconf `WR-010`; granica
      u32 powyżej `INT32_MAX` porównana ze znakiem odrzuca każdy zapis).
- [ ] Węzeł **nie odpowiada** na rozgłoszeniowe `SET_TIME_SYNC`.
- [ ] *(rewizja 2.1)* `GET_STATUS_EXT` ma 13 B, a pola `TIME_SOURCE`
      i `TIME_AGE_S` są **wypełnione jawnie** — nie zerami z bufora
      o długości `MPC_STATUS_EXT_LEN`. `TIME_SOURCE = 0xFF` dokładnie wtedy,
      gdy ustawione jest `ERR2.TIME_UNSYNCED`.
- [ ] *(rewizja 2.1)* *[częściowo przegląd ręczny]* Węzeł z `TIME_SYNC`
      zapamiętuje `ARG` przyjętej synchronizacji, stosuje regułę wyboru
      źródła ([`docs/czas.md`](docs/czas.md#odbiorca)) i ustawia bit
      `HEARTBEAT.FLAGS.TIME_SYNCED`.
- [ ] *(rewizja 2.1, tylko wzorzec czasu)* Węzeł z `TIME_SOURCE` ma parametry
      `TIME_SYNC_PERIOD` i `TIME_HOLDOVER`, nadaje `SET_TIME_SYNC` z własnym
      adresem w `ARG` i pełnym ładunkiem 7 B, milczy bez wzorca i milknie,
      słysząc lepsze źródło.
- [ ] *(rewizja 2.2, tylko węzeł z `CAL_POINT`)* `CAL_POINT` (0x23)
      sprawdza w kolejności `ERR_BAD_PARAM` → `ERR_READONLY` →
      `ERR_NOT_READY` → `ERR_OUT_OF_RANGE`, a po punkcie B wpisuje C1, C0
      i `CAL_DATE` (0x0D) z `CONFIG_CHANGED`. `calibration_channels`
      w `device.yaml` wskazuje parametry kalibracyjne f32
      (canconf `CAL-001`–`CAL-004`, ADR 0010).
- [ ] Identyfikatory kanałów telemetrii są identyfikatorami wielkości
      z `protocol/registry/quantities.yaml` — żaden kanał nie ma numeru
      nadanego lokalnie, poza rejestrem.
- [ ] Każdy czujnik zadeklarowany w `device.yaml` ma pokrycie w rejestrze
      sterowników firmware — `LIST_SENSORS` nie zgłasza czujnika
      zadeklarowanego jako nieobecny.

## Warstwa transportowa (segmentacja, kolejkowanie)

- [ ] *[przegląd ręczny]* Nadawanie segmentu `STREAM` **czeka na miejsce w kolejce nadawczej**
      zamiast porzucać ramkę przy pełnym buforze.
- [ ] *[przegląd ręczny]* Ramki o jednakowym identyfikatorze nadają się
      w kolejności zgłoszenia, nie według numeru skrzynki nadawczej (tryb
      FIFO kontrolera; STM32 bxCAN: `TransmitFifoPriority`).
- [ ] *[przegląd ręczny]* Automatyczna retransmisja sprzętowa jest włączona
      w aplikacji i w bootloaderze — ramka po przegranym arbitrażu albo
      błędzie transmisji jest ponawiana, nie porzucana (ADR 0008; STM32:
      `AutoRetransmission = ENABLE`, bit `NART` = 0).
- [ ] *[przegląd ręczny]* Aplikacja węzła sama na magistrali (brak ACK
      w stanie error-passive) nie retransmituje bez końca: porzuca zaległe
      ramki autonomiczne (`TX_DROPPED`), nadaje najwyżej jedną sondę na
      `HEARTBEAT_PERIOD` i wraca do pracy po ramce potwierdzonej albo
      odebranej; liczniki SEQ rosną dalej (ADR 0013). Bootloader zwolniony.
- [ ] *[przegląd ręczny]* Asembler transferów segmentowanych po stronie hosta jest odporny na
      odbiór w kolejności innej niż nadana.
- [ ] *[przegląd ręczny]* Asembler **nigdy** nie skleja transferu niekompletnego w krótszy,
      pozornie poprawny bufor — brakujący segment kończy się sygnałem błędu,
      nie danymi.
- [ ] *[częściowo przegląd ręczny]* Licznik sekwencji telemetrii jest indeksowany **pozycją kanału** na
      liście nadawanych kanałów, nie identyfikatorem wielkości.

## Numery i rejestry

- [ ] Żaden opcode, kod zdarzenia ani identyfikator parametru nie leży
      w zakresie oznaczonym jako wycofany (`retired_opcodes`, `retired_events`
      w `protocol/common.yaml`).
- [ ] Żaden opcode aplikacji nie wchodzi w zakres `0x70`–`0x7F`
      (zarezerwowany dla bootloadera).
- [ ] `python tools/validate_ecosystem.py` przechodzi bez błędów dla
      pełnego zestawu węzłów na magistrali, nie tylko dla węzła nowego.

## Bootloader

- [ ] Narzędzie hosta komunikujące się z bootloaderem obsługuje **wersję
      1.0** kontraktu po CAN, niezależnie od wersji zaimplementowanej w nowym
      węźle.
- [ ] *(rewizja 2.1)* Bootloader pracuje wyłącznie po CAN, bez innego
      transportu programowania ([ADR 0006](docs/adr/0006-bootloader-wylacznie-can.md)).
      Węzeł STM32L4: zbudowany z `platforms/st/stm32l4/bootloader/` bez
      zmian, wywołanie `bl_core_run(&hcan1)`, żadnego USART w projekcie
      bootloadera, żadnej lokalnej zaślepki.
- [ ] *[przegląd ręczny]* Węzeł, który może pracować na oscylatorze RC bez
      korekty, ma układ bitu CAN o tolerancji zegara ≥ 0,9 %
      ([ADR 0009](docs/adr/0009-taktowanie-bitu-can.md)). STM32L4: bootloader
      na MSI i aplikacja bez LSE, np. BS1 5 / BS2 2 / SJW 2 przy 4 MHz;
      źródła bootloadera platformy wymuszają to same.
- [ ] Rozpoznaniem trybu programowania (okno „knock”) jest wyłącznie opcode
      należący do zakresu `0x70`–`0x7F` — nie każdy odebrany opcode.
- [ ] Długość obrazu aplikacji jest wielokrotnością 8 B.
- [ ] Narzędzie flashujące odrzuca wgranie obrazu niezgodnego z
      `DEVICE_TYPE` zgłoszonym w `HELLO` (gdy bootloader ma wersję ≥ 1.1) —
      **przed** skasowaniem pamięci.

## Wersjonowanie

- [ ] *[przegląd ręczny]* Numer wersji firmware (`FW_MAJOR`/`FW_MINOR`/`BUILD_REVISION`) jest
      podnoszony przed każdą budową przeznaczoną do wgrania — dwa różne obrazy
      nigdy nie zgłaszają tej samej wersji.
- [ ] Obraz archiwizowany jest budowany narzędziem, które porównuje postać
      `.bin` i `.hex` (rozbieżne wypełnienie przerw wyrównujących) i odrzuca
      manifest niezgodny z zawartością katalogu.

## Weryfikacja końcowa

- [ ] `python -m canconf run --port COM5 --node <adres>` kończy się werdyktem
      **ZGODNY**, a raport zostaje dołączony do dokumentacji egzemplarza.
- [ ] `python protocol/generate.py --check protocol/device.yaml` — pliki
      generowane są aktualne względem opisu.
- [ ] `python tools/test_host_codec.py` przechodzi w całości.
- [ ] Procedura odbiorcza na sprzęcie (wzorem
      [`MPSWP/docs/TEST_PROFILE2.md`](https://github.com/bartkepl/MPSWP/blob/main/docs/TEST_PROFILE2.md))
      potwierdza ramkę identyfikacyjną, status i telemetrię na żywym węźle.
