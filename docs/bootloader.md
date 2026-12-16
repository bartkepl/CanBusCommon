# Kontrakt bootloadera

Kontrakt bootloadera na magistrali: opcode'y, kody statusu, przebieg
transferu, odpowiedź `HELLO` i drogi wejścia. Jest niezależny od platformy.
Przykładem realizacji jest
[Bootloader STM32L4](platforms/st/stm32l4/bootloader.md) (źródła
`platforms/st/stm32l4/bootloader/`, mapa pamięci, konfiguracja CAN).

!!! info "Wyłącznie CAN od rewizji 2.1"
    Transport UART został usunięty ze standardu
    ([ADR 0006](adr/0006-bootloader-wylacznie-can.md)). Żaden węzeł nie miał do
    niego dostępu: MPSWP jest zalany, MPCC ma SWD, a CanGnssNode
    i CanGeigerProbe nie mają wolnego USART. Kontrakt po CAN nie zmienił się ani
    o bit. Drogą odzysku węzła poza CAN jest interfejs programowania układu
    (w realizacji STM32L4: SWD).

## Wersja 1.0 — zamrożona

Bootloader wersji 1.0 pracuje w zalanym, nieotwieralnym egzemplarzu MPSWP. Nie
ma tam dostępu do SWD, a bootloader nie aktualizuje sam siebie. Poniższe
wartości nie mogą się zmienić.

| Element | Wartość |
|---|---|
| Opcode'y (`OBJ`) po CAN | 0x70–0x76 (0x77 rezerwa, 0x78 wycofany) |
| Blok transferu | 512 B, czyli 64 ramki po 8 B |
| Suma kontrolna obrazu | CRC32 zgodne z zlib/IEEE |
| Suma kontrolna bloku | CRC16/CCITT-FALSE |
| Bajt zabezpieczający `BL_OP_GO` | `0xA5` |
| Okno rozpoznania | 250 ms po każdym załączeniu zasilania |

Zakres `OBJ` 0x70–0x7F jest zarezerwowany globalnie w rejestrze zakresów.
Walidator nie przepuści opcode'u aplikacji, który by w niego wszedł.

Status każdego numeru z tego zakresu jest daną w `common.yaml` (sekcja
`bootloader_opcodes`). Walidator porównuje ją ze źródłami każdej realizacji
platformowej (`platforms/*/*/bootloader/bl.h`).

## Obraz aplikacji

Slot aplikacji, jego rozmiar i położenie metadanych określa realizacja
(dla STM32L4: [mapa pamięci](platforms/st/stm32l4/bootloader.md#mapa-pamieci)).
Offset w `BL_OP_PROG_START` mieści się w slocie, a wykroczenie poza niego
daje `BL_ST_RANGE`.

!!! warning "Długość obrazu musi być wielokrotnością ośmiu"
    Bootloader odrzuca obraz o długości niebędącej wielokrotnością ośmiu,
    zarówno przy rozpoczęciu bloku, jak i przy weryfikacji. Wymóg pochodzi
    od jednostki zapisu Flash pierwszej realizacji (STM32L4, słowo podwójne)
    i jest zamrożony w wersji 1.0. Narzędzie archiwizujące uzupełnia obraz
    bajtami `0xFF`.

## Opcode'y

| Opcode | Nazwa | Przeznaczenie |
|---|---|---|
| 0x70 | `BL_OP_HELLO` | nawiązanie łączności, jednocześnie sygnał zatrzymania w bootloaderze |
| 0x71 | `BL_OP_ERASE` | skasowanie slotu aplikacji i metadanych |
| 0x72 | `BL_OP_PROG_START` | rozpoczęcie bloku: offset u32, długość u16 |
| 0x73 | `BL_OP_PROG_DATA` | 8 B danych, `ARG` przenosi numer kolejny |
| 0x74 | `BL_OP_PROG_END` | zakończenie bloku wraz z CRC16, programowanie |
| 0x75 | `BL_OP_VERIFY` | weryfikacja: `app_len` u32 i `app_crc32` u32, zapis metadanych |
| 0x76 | `BL_OP_GO` | skok do aplikacji, wymaga bajtu `0xA5` |
| 0x77 | — | **zarezerwowane, nieużywane** |
| 0x78 | — | **wycofane na stałe** — dawniej `BL_OP_PROG_BLOCK` transportu UART; nie wraca w żadnym znaczeniu |
| 0x79–0x7F | — | wolne w zakresie bootloadera |

Bootloader zbudowany ze wspólnych źródeł nie odpowiada na 0x77–0x7F i nie
traktuje ich jako rozpoznania w oknie startowym — tak samo jak opcode'ów
aplikacji.

## Kody statusu

| Kod | Nazwa | Znaczenie |
|---|---|---|
| 0x00 | `BL_ST_OK` | wykonano |
| 0x02 | `BL_ST_BAD_PARAM` | zły argument |
| 0x03 | `BL_ST_RANGE` | adres lub długość poza slotem aplikacji |
| 0x09 | `BL_ST_CRC` | niezgodna suma kontrolna |
| 0x20 | `BL_ST_FLASH` | błąd operacji na pamięci |
| 0x21 | `BL_ST_SEQ` | brakująca ramka w bloku |
| 0x22 | `BL_ST_STATE` | operacja niedozwolona w bieżącym stanie |
| 0x24 | `BL_ST_NOAPP` | brak ważnej aplikacji |

## Odpowiedź `HELLO`

### Wersja 1.0 — 8 B

| Bajt | Pole |
|---|---|
| [0] | `ver_major` |
| [1] | `ver_minor` |
| [2] | `app_valid` |
| [3] | 0 |
| [4:5] | `block_size` u16 |
| [6:7] | 0 |

### Wersja 1.1 — wolne bajty wypełnione

Rozszerzenie wypełnia bajty pozostawione zerami, nie ruszając żadnego pola
wersji 1.0.

| Bajt | v1.0 | v1.1 |
|---|---|---|
| [3] | 0 | `node_id` — przy odpytaniu rozgłoszeniowym wiadomo, kto odpowiedział |
| [6:7] | 0 | `device_type` u16 |

Host czytający według wersji 1.0 te bajty ignoruje. Moduł zalany zwraca tam
zera, więc jedno narzędzie obsługuje oba warianty, rozpoznając je po polu
`ver_minor`.

!!! success "Po co `device_type` w odpowiedzi bootloadera"
    Pozwala narzędziu flashującemu odmówić wgrania obrazu przeznaczonego dla
    innego typu węzła — **przed skasowaniem pamięci**, a więc w chwili, gdy
    odmowa nie ma jeszcze żadnych skutków. Po skasowaniu slotu jedyną drogą
    naprawy byłoby wgranie właściwego obrazu, co przy błędnie podłączonym węźle
    nie zawsze jest oczywiste.

## Wejście w tryb programowania

Bootloader ma **trzy niezależne drogi** wejścia:

1. **Żądanie z aplikacji.** Komenda `ENTER_BOOTLOADER` (opcode 0x0D, bajt
   `0xB0`) zostawia bootloaderowi informację, która przetrwa reset, i wykonuje
   reset programowy. Po nim bootloader zostaje w trybie programowania.
   Mechanizm należy do realizacji (STM32L4: znacznik w SRAM2, patrz
   [Bootloader STM32L4](platforms/st/stm32l4/bootloader.md#wejscie-na-zadanie-aplikacji)).
2. **Okno rozpoznania.** Przez 250 ms po każdym załączeniu zasilania bootloader
   nasłuchuje na magistrali. Odebranie `BL_OP_HELLO` zatrzymuje go w trybie
   programowania.
3. **Brak ważnej aplikacji.** Gdy metadane nie opisują poprawnego obrazu,
   bootloader pozostaje aktywny.

Aktualizacja aplikacji nie dotyka obszaru samego bootloadera ani jego
metadanych. Przerwany transfer zostawia obraz z niezgodną sumą CRC32, czyli
drogę 3: węzeł czeka na kolejną próbę. Węzeł pozostaje odzyskiwalny po CAN
na każdym etapie aktualizacji.

## Przebieg aktualizacji aplikacji

Kolejność kroków narzędzia hosta. Numeracja jest stała, bo odwołują się do
niej narzędzia hostów.

Przed rozpoczęciem host zna `app_len` i `app_crc32` nowego obrazu oraz,
dla możliwości wycofania, obrazu obecnego. `app_len` jest długością obrazu
binarnego od początku slotu, uzupełnioną do wielokrotności 8 B bajtami
`0xFF`. `app_crc32` to CRC32 (zlib/IEEE) nad tymi bajtami.

### Krok 1 — weryfikacja obrazu obecnego

Zalecana przed kasowaniem, w trybie bootloadera (po krokach 2 i 3).
`BL_OP_VERIFY` z `app_len` i `app_crc32` obrazu, który ma pracować w węźle,
porównuje je z zawartością pamięci:

- `BL_ST_OK` — w węźle jest dokładnie ten obraz, więc wycofanie do niego
  jest możliwe;
- `BL_ST_CRC` — w węźle jest inny obraz; przed kasowaniem trzeba ustalić,
  czym go zastąpić w razie wycofania.

Przy niezgodności `BL_OP_VERIFY` nie zmienia pamięci, więc nadaje się na
kontrolę.

### Krok 2 — wejście w bootloader

`ENTER_BOOTLOADER` (0x0D, bajt `0xB0`) do aplikacji. Gdy aplikacja nie
odpowiada: wyłączyć i włączyć zasilanie węzła, nadając `BL_OP_HELLO`
w pętli, żeby trafić w okno rozpoznania.

### Krok 3 — nawiązanie łączności

`BL_OP_HELLO` (układ odpowiedzi: [Odpowiedź `HELLO`](#odpowiedz-hello)).
Host sprawdza `ver_major` = 1 i `block_size` = 512. Od wersji 1.1 host
porównuje `device_type` z typem obrazu i przy niezgodności przerywa. Wersja
1.0 zwraca w tych bajtach zera i takiego zabezpieczenia nie ma.

### Krok 4 — kasowanie

`BL_OP_ERASE` kasuje slot aplikacji i metadane. Od tej chwili aplikacja jest
nieważna i bootloader pozostaje w trybie programowania do skutecznego
`BL_OP_VERIFY` (krok 6).

### Krok 5 — transfer

Blokami po 512 B:

1. `BL_OP_PROG_START` — offset u32 i długość u16, obie wielokrotnością 8;
2. ramki `BL_OP_PROG_DATA` po 8 B, `ARG` = numer ramki w bloku (0–63);
3. `BL_OP_PROG_END` z CRC16/CCITT-FALSE bloku.

Odpowiedź na `BL_OP_PROG_END`:

| Odpowiedź | Znaczenie | Działanie hosta |
|---|---|---|
| `BL_ST_OK` | blok sprawdzony i zapisany | następny blok |
| `BL_ST_SEQ` + numer pierwszej brakującej ramki | blok niekompletny | powtórzyć **cały blok** od `BL_OP_PROG_START` |
| `BL_ST_CRC` | blok uszkodzony | powtórzyć cały blok od `BL_OP_PROG_START` |
| `BL_ST_FLASH` | błąd zapisu pamięci | przerwać i zacząć od kroku 4 |

Po każdej odpowiedzi innej niż `BL_ST_OK` bootloader zamyka blok. Samo
ponowne `BL_OP_PROG_END` dostaje wtedy `BL_ST_STATE`. To jedyne miejsce
protokołu z potwierdzaniem i powtarzaniem (ARQ). Przy 500 kbit/s transfer
osiąga około 29 kB/s.

### Krok 6 — weryfikacja i zapis metadanych

`BL_OP_VERIFY` z `app_len` i `app_crc32` nowego obrazu:

- `BL_ST_OK` — suma zgodna, metadane zapisane, aplikacja ważna;
- `BL_ST_CRC` — obraz w pamięci niezgodny; **nie uruchamiać aplikacji**,
  powtórzyć od kroku 4.

### Krok 7 — uruchomienie i potwierdzenie

`BL_OP_GO` z bajtem `0xA5`. Następnie host sprawdza:

- zdarzenie `BOOT` z przyczyną resetu `SOFT`;
- `GET_INFO`: oczekiwane wersje, `BUILD_REVISION`, `DEVICE_TYPE`, profil;
- `GET_STATUS` bez `CRITICAL`;
- telemetrię na spodziewanych kanałach.

Wycofanie przebiega tak samo, z obrazem poprzednim.

### Wiele węzłów na magistrali

Bootloader odpowiada na swój adres `BL_NODE_ID` oraz na adres rozgłoszeniowy
`0xFF`. Kilka węzłów w trybie bootloadera odpowiedziałoby na rozgłoszenie
naraz, więc host **adresuje zawsze konkretny `BL_NODE_ID`**. Adres
bootloadera jest wkompilowany w jego obraz i nie zależy od `NODE_ID`
aplikacji. Wartości: `registry/device_types.yaml`, pole `bootloader_node`.

### Terminacja

Realizacja może załączać terminację magistrali na czas pracy bootloadera
(STM32L4: bezwarunkowo, 120 Ω). Węzeł w środku magistrali staje się wtedy
trzecim zakończeniem na czas programowania. Przy długiej magistrali warto
sprawdzić przebieg przed pierwszym zdalnym programowaniem.

## Poprawka okna rozpoznania

Wersja pracująca w MPCC odpowiadała kodem `BL_ST_BAD_PARAM` na opcode spoza
zakresu bootloadera i zaliczała taką ramkę jako rozpoznanie. Ponieważ na
magistrali trwa normalny ruch aplikacyjny, część startów kończyła się
pozostaniem w trybie programowania zamiast uruchomieniem aplikacji.

Wersja MPSWP zawiera poprawkę: rozpoznaniem jest wyłącznie opcode należący do
zakresu bootloadera. Wspólne źródła bazują na wersji poprawionej, więc każdy
węzeł zbudowany z tego repozytorium jest od tej usterki wolny.

## Wymóg wobec narzędzi hosta

Każde narzędzie komunikujące się z bootloaderem musi zachować obsługę wersji
1.0 **po CAN**. Wymóg dotyczy narzędzi, nie samego bootloadera — ten może być
rozwijany, o ile rozwój nie narusza kontraktu wersji 1.0.

Programowanie po UART nie jest już częścią standardu. Narzędzia hosta nie
muszą go obsługiwać, a ich kod obsługi UART może zostać usunięty.

## Realizacja

Wywołanie w projekcie, konfigurację CAN wymuszaną przez bootloader
(retransmisja, układ bitu) i mapę pamięci dla STM32L4 opisuje
[Bootloader STM32L4](platforms/st/stm32l4/bootloader.md).
