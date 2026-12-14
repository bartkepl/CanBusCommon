# Integracja nowego węzła

Procedura wprowadzenia kolejnego typu urządzenia na wspólną magistralę.
Kolejność kroków jest istotna: przydział numerów poprzedza implementację,
ponieważ numer nadany poza rejestrem nie daje się później wycofać bez kosztu.

## 1. Przydział numerów w rejestrach

Zmiany wykonywane są w repozytorium wspólnym, **przed** rozpoczęciem prac nad
węzłem.

| Rejestr | Co dopisać |
|---|---|
| `device_types.yaml` | nowy `DEVICE_TYPE`, zakres adresów, wersja bootloadera |
| `node_addresses.yaml` | zakres 16 adresów z puli wolnej `0x40`–`0xBF` |
| `quantities.yaml` | wielkości fizyczne, których jeszcze nie ma w rejestrze |
| `sensor_types.yaml` | typy czujników, których jeszcze nie ma w rejestrze |

!!! tip "Wielkość już istniejąca nie dostaje nowego numeru"
    Jeżeli węzeł mierzy temperaturę, używa identyfikatora `0x01`. Nowy numer dla
    tej samej wielkości fizycznej zniweczyłby cel rejestru — host generyczny
    przestałby rozpoznawać kanał.

Przy wyborze zakresu adresów należy uwzględnić, że niższy adres oznacza wyższy
priorytet arbitrażu. Węzły istotniejsze dla bezpieczeństwa powinny otrzymywać
zakresy niższe.

## 2. Wpięcie podmodułu

```bash
git submodule add https://github.com/bartkepl/CanBusCommon common
git submodule update --init --recursive
```

Adres podmodułu wskazuje URL publiczny, więc zmiana widoczności repozytorium
wspólnego nie wymusza modyfikacji w projektach zależnych.

## 3. Opis urządzenia

Plik `protocol/device.yaml` zawiera wyłącznie to, czym węzeł różni się od
warstwy wspólnej. Układ sekcji opisuje
[Generator kodu](generator.md#opis-urzadzenia-deviceyaml).

Zestaw `capabilities` musi odpowiadać temu, co firmware rzeczywiście
implementuje. Bitmapa zgłoszona ponad stan prowadzi hosta generycznego do
wysłania komendy, której węzeł nie obsłuży.

## 4. Generacja i walidacja

```bash
python common/protocol/generate.py protocol/device.yaml
python common/tools/validate_ecosystem.py
```

Walidator uruchomiony bez argumentów sprawdza wszystkie znalezione węzły, więc
wykryje kolizję znaczeń z urządzeniem już istniejącym.

## 5. Bootloader

Skopiować `common/platforms/st/stm32l4/bootloader/bl_board.h.template` do projektu jako
`bl_board.h` i uzupełnić:

| Stała | Znaczenie |
|---|---|
| `BL_NODE_ID` | adres, na którym nasłuchuje bootloader — niezależny od `NODE_ID` aplikacji |
| `BL_DEVICE_TYPE` | wartość z rejestru typów urządzeń |
| `BL_VER_MINOR` | `1` dla nowych węzłów |

Pozostałe pliki bootloadera dołącza się do projektu bez modyfikacji. Nowy węzeł
otrzymuje w ten sposób poprawkę okna rozpoznania od pierwszej budowy.

Bootloader pracuje **wyłącznie po CAN** ([ADR 0006](adr/0006-bootloader-wylacznie-can.md)).
Projekt bootloadera nie konfiguruje w CubeMX żadnego USART, a w `USER CODE 2`
wywołuje `bl_core_run(&hcan1);`. Drogą odzysku poza CAN jest SWD.
Automatyczną retransmisję CAN bootloader włącza sam, niezależnie od `.ioc`
([ADR 0008](adr/0008-retransmisja-can.md)). Tak samo ustawia układ bitu
z marginesem na niekorygowany MSI ([ADR 0009](adr/0009-taktowanie-bitu-can.md)).

## 6. Aplikacja firmware

Zakres obowiązkowy to warstwa uniwersalna w całości. Elementy, których
implementacja bywa pomijana, a które są wymagane:

- ramka identyfikacyjna **28 B z jawnie wyzerowanym buforem**;
- bajty zabezpieczające dla `RESET`, `ENTER_BOOTLOADER` i `LOAD_DEFAULTS`;
- egzekwowanie `CAL_LOCK` przy zapisie parametrów kalibracyjnych;
- porównanie granic `WRITE_PARAM` **w dziedzinie typu parametru** (u8, u16
  i u32 bez znaku; i16 i i32 ze znakiem; f32 jako `float`). Pole `int32_t`
  tablicy `mpc_param_table` przechowuje granicę u32 powyżej `INT32_MAX`
  jako wzorzec bitowy `(int32_t)0x…u`, który jako liczba ze znakiem jest
  ujemny. Porównanie ze znakiem odrzuca wtedy każdy zapis (sprawdza to
  kontrola canconf `WR-010`; szczegóły w ramce poniżej);
- nadawanie segmentów **z oczekiwaniem na miejsce w kolejce**;
- `TransmitFifoPriority` włączone w konfiguracji peryferium CAN;
- automatyczna retransmisja sprzętowa włączona (`AutoRetransmission =
  ENABLE`, `NART = 0`) — w aplikacji i w bootloaderze; wspólne źródła
  bootloadera wymuszają ją same ([ADR 0008](adr/0008-retransmisja-can.md));
- układ bitu CAN o tolerancji zegara **≥ 0,9 %**, jeśli aplikacja może
  pracować na MSI bez korekty z LSE (brak LSE, awaria MCP79410). Przy
  4 MHz zalecany jest Prescaler 1, BS1 5, BS2 2, SJW 2
  ([ADR 0009](adr/0009-taktowanie-bitu-can.md));
- licznik sekwencji telemetrii indeksowany **pozycją kanału**, nie
  identyfikatorem wielkości;
- brak odpowiedzi na rozgłoszeniowe `SET_TIME_SYNC`;
- od rewizji 2.1: przyjęcie `SET_TIME_SYNC` od **dowolnego** źródła z regułą
  wyboru ([Wspólna oś czasu](czas.md#odbiorca)), zapamiętanie `ARG` i chwili
  synchronizacji, pola `TIME_SOURCE` i `TIME_AGE_S` w `GET_STATUS_EXT`
  wypełnione jawnie (nie zerami z bufora) oraz bit `TIME_SYNCED` w
  `HEARTBEAT`;
- węzeł deklarujący `TIME_SOURCE` implementuje parametry `TIME_SYNC_PERIOD`
  i `TIME_HOLDOVER` oraz wymagania [wzorca czasu](czas.md#wzorzec-czasu);
- od rewizji 2.2 węzeł kalibrujący tory w sobie deklaruje `CAL_POINT`,
  sekcję `calibration_channels` i parametr `CAL_DATE` (0x0D). Komendę
  obsługuje w [normatywnej kolejności kontroli](komendy.md#cal_point-0x23-od-rewizji-22)
  ([ADR 0010](adr/0010-kalibracja-w-wezle.md)).

Każdy z tych punktów (poza retransmisją, wykrytą przeglądem konfiguracji
w 2026-11) odpowiada usterce wykrytej podczas migracji pierwszego
węzła — patrz [Walidacja](walidacja.md#usterki-wykryte-podczas-migracji).

!!! example "Porównanie granic parametru w dziedzinie typu"
    ```c
    const mpc_param_desc_t *pd = &mpc_param_table[idx];
    if (pd->type == MPC_PTYPE_F32) {
        float v, lo, hi;
        memcpy(&v, &val, 4); memcpy(&lo, &pd->min, 4); memcpy(&hi, &pd->max, 4);
        if (v < lo || v > hi) { return MPC_ERR_OUT_OF_RANGE; }
    } else if (pd->type == MPC_PTYPE_U8 || pd->type == MPC_PTYPE_U16 ||
               pd->type == MPC_PTYPE_U32) {
        const uint32_t u = (uint32_t)val;
        if (u < (uint32_t)pd->min || u > (uint32_t)pd->max) {
            return MPC_ERR_OUT_OF_RANGE;
        }
    } else if (val < pd->min || val > pd->max) {      /* i16, i32 */
        return MPC_ERR_OUT_OF_RANGE;
    }
    ```

    Walidator ostrzega o każdym parametrze bez znaku z granicą powyżej
    `INT32_MAX`. Węzły rodziny skopiowały wcześniej `wsc_config_set()`
    z porównaniem ze znakiem, więc przy takim ostrzeżeniu trzeba sprawdzić
    kopię w węźle.

Moduły aplikacji (harmonogram, konfiguracja, NVM, transport CAN, status,
autotest, odbiornik osi czasu, `CAL_POINT`) nie muszą powstawać od zera.
Węzeł może je wziąć z [wspólnej bazy firmware](firmware.md) (`common/platforms/st/stm32l4/firmware`,
ADR 0011) i skonfigurować dla płytki w jednym pliku `wsc_port.h`.

Iterowanie po czujnikach i kanałach powinno odwoływać się do tablic
generowanych (`mpc_sensor_ids`, `mpc_channel_ids`), a nie do kopii list
w kodzie aplikacji.

!!! warning "Czujnik zadeklarowany musi być czujnikiem obsługiwanym"
    Każdy wpis w sekcji `sensors` pliku `device.yaml` musi mieć pokrycie
    w rejestrze sterowników firmware. W przeciwnym razie `LIST_SENSORS` zgłosi
    czujnik jako nieobecny, a `READ_SENSOR` odpowie kodem `ERR_BAD_PARAM` —
    opis protokołu rozejdzie się z implementacją w sposób, którego walidator
    nie wykryje, ponieważ działa na plikach YAML, nie na kodzie.

## 7. Aplikacja hosta

Warstwa uniwersalna pochodzi z biblioteki `mpcan`; aplikacja dokłada wyłącznie
komendy specyficzne, przez `codec.request(...)`. Rejestrator i inne hosty
generyczne nie wymagają żadnych zmian — obsłużą nowy węzeł na podstawie samych
rejestrów.

## 8. Ewidencja egzemplarza

Po uruchomieniu pierwszego egzemplarza należy dopisać go do sekcji
`assignments` rejestru adresów: adres, typ, etykieta, numer UID odczytany
z ramki identyfikacyjnej, rodzaj obudowy i wersja firmware.

UID jednoznacznie identyfikuje płytkę niezależnie od nadanego adresu, co pozwala
potwierdzić, że obraz firmware trafił do właściwego urządzenia.
