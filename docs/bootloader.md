# Kontrakt bootloadera

Wspólne źródła bootloadera CAN/UART dla STM32L432KCU6. Per projekt pozostaje
**wyłącznie plik `bl_board.h`** — adres węzła, `DEVICE_TYPE` i opis pinów.
Kod jest niezależny od przypisania wyprowadzeń: makra pinów pochodzą
z nagłówka generowanego przez CubeMX.

| Plik | Rola |
|---|---|
| `bl.h` | kontrakt: mapa pamięci, opcode'y, kody statusu, API |
| `bl_core.c` | decyzja startowa, okno rozpoznania, skok do aplikacji, pętla główna |
| `bl_flash.c` | kasowanie, programowanie, sumy kontrolne, metadane |
| `bl_can.c` | transport CAN, odpytywanie kolejki bez przerwań |
| `bl_uart.c` | transport UART, zapasowy kanał programowania |
| `bl_board.h.template` | szablon do uzupełnienia w projekcie |

## Wersja 1.0 — zamrożona

Bootloader wersji 1.0 pracuje w zalanym, nieotwieralnym egzemplarzu MPSWP. Nie
ma tam dostępu do SWD, a bootloader nie aktualizuje sam siebie. Poniższe
wartości nie mogą się zmienić.

| Element | Wartość |
|---|---|
| Opcode'y (`OBJ`) | 0x70–0x78 |
| Blok transferu | 512 B, czyli 64 ramki po 8 B |
| Suma kontrolna obrazu | CRC32 zgodne z zlib/IEEE |
| Suma kontrolna bloku | CRC16/CCITT-FALSE |
| Znacznik w SRAM2 | `0xB00710AD` pod adresem `0x10000000` |
| Bajt zabezpieczający `BL_OP_GO` | `0xA5` |
| Okno rozpoznania | 250 ms po każdym załączeniu zasilania |

Zakres `OBJ` 0x70–0x7F jest zarezerwowany globalnie w rejestrze zakresów.
Walidator nie przepuści opcode'u aplikacji, który by w niego wszedł.

## Mapa pamięci

| Obszar | Adres | Rozmiar | Strony |
|---|---|---|---|
| Bootloader | `0x08000000` | 16 KB | 0–6 |
| Metadane aplikacji | `0x08003800` | 2 KB | 7 |
| Aplikacja | `0x08004000` | 238 KB | 8–126 |
| Pamięć nieulotna aplikacji | `0x0803F800` | 2 KB | 127 |

Maksymalny rozmiar aplikacji wynosi `0x3B800`, czyli 243 712 B.

!!! warning "Długość obrazu musi być wielokrotnością ośmiu"
    Pamięć flash STM32L4 programowana jest słowami podwójnymi. Obraz o długości
    niebędącej wielokrotnością ośmiu jest odrzucany przez bootloader — zarówno
    przy rozpoczęciu bloku, jak i przy weryfikacji. Narzędzie archiwizujące
    uzupełnia obraz bajtami `0xFF`.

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
| 0x77 | — | **zarezerwowane, nieużywane** — luka między `BL_OP_GO` a `BL_OP_PROG_BLOCK` |
| 0x78 | `BL_OP_PROG_BLOCK` | UART: cały blok w jednej ramce |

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

Transport UART używa innego układu odpowiedzi, przesuniętego o jeden bajt
(pole opcode na początku), opisanego osobnymi stałymi `BL_HELLO_U_OFF_*`.

## Wejście w tryb programowania

Bootloader ma **trzy niezależne drogi** wejścia:

1. **Żądanie z aplikacji.** Komenda `ENTER_BOOTLOADER` (opcode 0x0D, bajt
   `0xB0`) zapisuje znacznik `0xB00710AD` w SRAM2 i wykonuje reset programowy.
   Pamięć SRAM2 jest zerowana dopiero w autoteście startowym aplikacji, więc
   znacznik przetrwa reset opóźniony.
2. **Okno rozpoznania.** Przez 250 ms po każdym załączeniu zasilania bootloader
   nasłuchuje na magistrali. Odebranie `BL_OP_HELLO` zatrzymuje go w trybie
   programowania.
3. **Brak ważnej aplikacji.** Gdy metadane nie opisują poprawnego obrazu,
   bootloader pozostaje aktywny.

Jedyną operacją nieodwracalną jest zapis stron 0–7. Żadna procedura
aktualizacji ich nie wykonuje, więc węzeł pozostaje odzyskiwalny na każdym
etapie — patrz [Aktualizacja modułu zalanego](UPDATE_SEALED.md).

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
1.0. Wymóg dotyczy narzędzi, nie samego bootloadera — ten może być rozwijany,
o ile rozwój nie narusza kontraktu wersji 1.0.
