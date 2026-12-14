# Aktualizacja zalanego modułu przez CAN — procedura

Dotyczy węzłów w obudowach nieotwieralnych, gdzie **jedyną drogą wgrania
firmware jest bootloader CAN**. Obecnie: MPSWP #1, UID
`4F001C000A50305853353120`, NODE `0x01`.

> Procedura jest odwracalna na każdym kroku. Nie jest odwracalne wyłącznie
> naruszenie stron flasha 0–7. Żaden krok poniżej ich nie dotyka.

## Dlaczego to jest bezpieczne

Bootloader ma **trzy niezależne drogi** wejścia w tryb programowania
([`bl_core.c`](https://github.com/bartkepl/CanBusCommon/blob/main/platforms/st/stm32l4/bootloader/bl_core.c)):

1. `ENTER_BOOTLOADER` z aplikacji → magic `0xB00710AD` w SRAM2 → miękki reset
2. **okno „knock" 250 ms przy każdym załączeniu zasilania** — działa również
   wtedy, gdy aplikacja jest uszkodzona
3. **niepoprawna CRC/metadane aplikacji → bootloader zostaje w trybie
   programowania w nieskończoność**

Przerwana aktualizacja daje złą CRC, czyli ścieżkę 3 — węzeł czeka na kolejną
próbę. **Nie ma scenariusza, w którym aktualizacja aplikacji blokuje moduł.**

## Warunki wstępne

| Warunek | Jak sprawdzić |
|---|---|
| Obraz wycofania zarchiwizowany i zweryfikowany | `MPSWP/releases/*/MANIFEST.txt` — status weryfikacji `[x]` |
| `GET_INFO` z żywego węzła zgodny z manifestem | proto, fw, build, hw, typ builda |
| Nowy obraz zbudowany w konfiguracji **Release** | `BUILD_FLAGS` bit0 = 0 |
| Znane `app_len` i `app_crc32` nowego obrazu | patrz niżej |
| Stabilne zasilanie węzła na czas operacji | — |
| Węzeł jest jedynym w trybie bootloadera na magistrali | patrz „Wiele węzłów" |

### Wyznaczenie `app_len` i `app_crc32`

Bootloader liczy CRC32 (zlib/IEEE) nad obrazem binarnym od `APP_BASE`:

```bash
arm-none-eabi-objcopy -O binary firmware.elf firmware.bin
python -c "import zlib,pathlib; b=pathlib.Path('firmware.bin').read_bytes(); \
           print('app_len =',len(b)); print('app_crc32 = 0x%08X'%(zlib.crc32(b)&0xFFFFFFFF))"
```

`app_len` musi być wielokrotnością 8 (STM32L4 programuje doubleword'ami) i
mieścić się w `APP_MAX` = 243 712 B.

## Przebieg

### Krok 1 — weryfikacja bajtowa obrazu, który zaraz nadpiszemy

**Wykonać przed kasowaniem.** `GET_INFO` potwierdza tylko wersję źródła, nie
tożsamość bajtową. Definitywnej odpowiedzi udziela `BL_OP_VERIFY`, który liczy
CRC32 nad faktyczną zawartością flasha:

```
BL_OP_VERIFY  app_len   = 54520      (0xD4F8)
              app_crc32 = 0x8EDCF727
```

- `BL_ST_OK` → obraz w module jest bajt w bajt tym z archiwum. Droga wycofania
  potwierdzona, można kontynuować.
- `BL_ST_CRC` → **przerwać**. To, co pracuje w module, nie jest tym, co mamy
  w `releases/`. Najpierw odtworzyć właściwy build.

`bl_cmd_verify()` sprawdza CRC **przed** zapisem metadanych i przy niezgodności
nie modyfikuje flasha — jest więc bezpieczny jako kontrola.

### Krok 2 — wejście w bootloader

Aplikacja profilu 1 (obecny MPSWP) słucha `ENTER_BOOTLOADER` na **`0x0D`**,
z bajtem guard `0xB0`. Po ACK węzeł zapisuje magic w SRAM2 i resetuje się.

Ścieżka zapasowa, gdy aplikacja nie odpowiada: zdjąć i podać zasilanie,
wysyłając `BL_OP_HELLO` w pętli — trafi w okno 250 ms.

### Krok 3 — handshake

```
BL_OP_HELLO  →  [ver_major, ver_minor, app_valid, node_id,
                 block_size u16, device_type u16]
```

Potwierdzić: `ver_major` = 1, `block_size` = **512**.

> `ver_minor` = 0 dla zalanego MPSWP — bajty `node_id` i `device_type` są wtedy
> zerami i należy je zignorować. To normalne, nie błąd.

### Krok 4 — kasowanie

`BL_OP_ERASE` kasuje slot aplikacji (strony 8–126) i metadane (strona 7).
Od tej chwili aplikacja jest nieważna, więc **bootloader nie wyskoczy sam** —
zostaje w trybie programowania aż do skutecznego `BL_OP_VERIFY`.

### Krok 5 — transfer

Blokami po 512 B: `BL_OP_PROG_START` (offset u32, len u16) → 64 ramki
`BL_OP_PROG_DATA` (8 B, `ARG` = numer sekwencji) → `BL_OP_PROG_END` z CRC16
(CCITT-FALSE) bloku.

Odpowiedź na `PROG_END`:
- `BL_ST_OK` — blok zweryfikowany i zaprogramowany
- `BL_ST_SEQ` + numer pierwszej brakującej ramki → **powtórzyć cały blok**
- `BL_ST_CRC` — blok doszedł uszkodzony → powtórzyć

To jedyne miejsce w całym protokole z prawdziwym ARQ. Szacunkowa przepustowość
przy 500 kbit/s: ~29 kB/s, czyli ~2 s na obraz rzędu 55 kB.

### Krok 6 — weryfikacja i zapis metadanych

```
BL_OP_VERIFY  app_len, app_crc32   (nowego obrazu)
```

`BL_ST_OK` → CRC zgodna, metadane zapisane, aplikacja oznaczona jako ważna.
`BL_ST_CRC` → obraz we flashu nie zgadza się z oczekiwaniem — **nie skakać do
aplikacji**, powtórzyć od kroku 4.

### Krok 7 — start i potwierdzenie

`BL_OP_GO` z bajtem guard `0xA5`. Następnie sprawdzić:

- przyszedł `EVENT BOOT` (przyczyna resetu = SOFT),
- `GET_INFO` zwraca oczekiwane `fw`, `build_revision`, `DEVICE_TYPE`,
  `PROFILE_VERSION`,
- `GET_STATUS`: brak `ERR.CRITICAL`, sensowna liczba sprawnych czujników,
- telemetria wraca na spodziewanych kanałach.

### Krok 8 — zamknięcie

Zaktualizować `MANIFEST.txt` nowego obrazu w `releases/` o wynik weryfikacji
i datę. **Poprzedniego katalogu nie usuwać** — jest drogą wycofania.

## Wycofanie

Identycznie jak wyżej, z obrazem z poprzedniego katalogu `releases/`, z jego
`app_len` i `app_crc32` z manifestu.

## Wiele węzłów na magistrali

Bootloader odpowiada na **swój `BL_NODE_ID` oraz na broadcast `0xFF`**. Przy
kilku węzłach w trybie bootloadera broadcast oznacza, że odpowiedzą wszystkie
naraz. **Adresować zawsze konkretnym `BL_NODE_ID`**, nie broadcastem.

`BL_NODE_ID` jest wkompilowany w obraz bootloadera i **niezależny od `NODE_ID`
aplikacji** — dla MPSWP oba wynoszą 0x01, ale nie musi tak być zawsze.
Wartości: `registry/device_types.yaml`, pole `bootloader_node`.

Od BL v1.1 odpowiedź `HELLO` niesie `device_type`, co pozwala narzędziu upewnić
się, że nie wgrywa obrazu MPCC do stacji pogodowej. Dla v1.0 takiego
zabezpieczenia **nie ma** — odpowiedzialność jest po stronie operatora.

## Uwaga sprzętowa

Bootloader załącza terminację 120 Ω **bezwarunkowo** na czas swojej pracy.
Dla węzła w **środku** magistrali oznacza to trzecie zakończenie na czas
programowania. Przy długiej magistrali warto sprawdzić przebieg oscyloskopem
przed pierwszym zdalnym flashowaniem.

## Czego nie robić

- **Nie wysyłać `BL_OP_ERASE` bez wykonanego kroku 1.** Utrata potwierdzenia,
  że archiwum odpowiada temu, co było w module.
- **Nie adresować broadcastem**, gdy na magistrali jest więcej niż jeden węzeł.
- **Nie skakać do aplikacji po `BL_ST_CRC`** z kroku 6.
- **Nie zapisywać stron 0–7.** Nigdy, żadnym narzędziem.
