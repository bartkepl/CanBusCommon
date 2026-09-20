# 0002. Wspólne źródła bootloadera: MPCC wpięty, MPSWP_BL zamrożony

**Stan:** przyjęta · **Data:** 2026-09-20
**Dotyczy:** MPCC, MPSWP, CanBusCommon

## Kontekst

Katalog `common/bootloader/` powstał w etapie 1 jako wspólne źródło bootloadera
CAN/UART dla wszystkich węzłów. Przegląd wykonany 2026-09-20 ujawnił, że
**nie korzystał z niego żaden węzeł**:

| Projekt | Stan przed decyzją |
|---|---|
| `MPCC/firmware/MPCC_BL` | pięć lokalnych kopii, `BL_VER_MINOR` 0, brak `bl_board.h` |
| `MPSWP/firmware/MPSWP_BL` | pięć lokalnych kopii, `BL_VER_MINOR` 0, brak `bl_board.h` |

Wspólne źródła były zatem wyciągiem z MPSWP, którego nikt nie konsumował —
dokładnie ta konfiguracja, z której biorą się rozjazdy. Kopia w MPCC zdążyła
się już rozejść: zawierała usterkę okna „knock", naprawioną w MPSWP i przeniesioną
do wersji wspólnej, lecz nigdy nie wracającą do MPCC.

## Usterka, o którą chodzi

Kopia MPCC odpowiadała kodem `BL_ST_BAD_PARAM` na opcode spoza zakresu
bootloadera (`0x70`–`0x7F`) i zwracała `true`, co liczyło się jako rozpoznanie
w oknie „knock". Ponieważ na magistrali trwa normalny ruch aplikacyjny, część
startów kończyła się pozostaniem w trybie programowania zamiast uruchomieniem
aplikacji. Wersja wspólna zwraca w tym miejscu `false` i nie odpowiada.

## Decyzja

**MPCC_BL sięga po `common/bootloader/`.** Wpięcie przez katalog dowiązany
Eclipse `Core/Common` → `PARENT-2-PROJECT_LOC/common/bootloader`. W repozytorium
urządzenia pozostaje jeden plik bootloadera: `Core/Inc/bl_board.h` z adresem
węzła, typem urządzenia i wersją wire.

**MPSWP_BL pozostaje przy lokalnych kopiach i nie jest wpinany.** Jest to
świadome odstępstwo od zasady „jedno źródło prawdy", nie zaniedbanie.

**Polityka wersji wire** (potwierdzona przez operatora 2026-09-20):

| Węzeł | Wersja | Podstawa |
|---|---|---|
| MPSWP | **1.0, zamrożona** | brak drogi wymiany bootloadera w zalanym module |
| MPCC | **1.1 lub nowsza** | dostęp przez SWD, brak ograniczenia |
| węzły przyszłe | 1.1 lub nowsza | wpinają wspólne źródła od pierwszej budowy |

Wersja wspólnych źródeł może rosnąć ponad 1.1, o ile każda kolejna zachowa
kontrakt 1.0 po stronie formatu wymiany — pola wersji 1.0 pozostają
nietknięte, a rozszerzenia zajmują bajty dotąd zerowe.

## Uzasadnienie odstępstwa dla MPSWP

Egzemplarz nr 1 pracuje w obudowie zalanej. Bootloader jest w nim **zamrożony
w wersji 1.0** i nie podlega aktualizacji drogą rutynową — wymagałaby ona pinu
BOOT0 i fabrycznego bootloadera STM32, ścieżki traktowanej jako ostateczność.

Projekt `MPSWP_BL` pełni wobec tego inną rolę niż `MPCC_BL`: nie jest źródłem
obrazu do wgrania, lecz **odwzorowaniem tego, co fizycznie pracuje w module**.
Wartość tego odwzorowania polega na wierności. Wpięcie go do wspólnych źródeł
sprawiłoby, że budowa wytwarzałaby obraz w wersji 1.1 — różny od tego w module
— i tworzyłaby ryzyko wgrania go przez pomyłkę.

Zamrożenie jest więc własnością pożądaną, a asymetria między węzłami odwzorowuje
asymetrię rzeczywistą: jeden moduł da się przeprogramować, drugi nie.

## Konsekwencje

Wersja 1.1 odpowiedzi `HELLO` wypełnia dotąd zerowe bajty `[3]` i `[6:7]`
adresem węzła i typem urządzenia. Pola wersji 1.0 pozostają nietknięte, więc
starszy host działa dalej, a zalany MPSWP nadal zwraca tam zera — jedno
narzędzie obsługuje oba warianty, rozpoznając je po `ver_minor`. Dzięki temu
zabezpieczenie przed wgraniem obrazu niewłaściwego typu węzła zaczyna działać
dla MPCC, nie naruszając zgodności z MPSWP.

Węzły powstające w przyszłości wpinają `common/bootloader/` od pierwszej budowy
i otrzymują poprawkę okna „knock" bez osobnego działania.

Przy każdej zmianie we wspólnych źródłach należy sprawdzić, czy nie narusza
kontraktu wersji 1.0 — ograniczenie opisuje `bootloader/README.md`. Wymóg
dotyczy narzędzi hosta i formatu wymiany, nie samego kodu bootloadera, który
może być rozwijany.

## Zakres niezweryfikowany

Katalog dowiązany jest konstrukcją Eclipse i nie daje się sprawdzić
kompilatorem. Potwierdzono lokalnie wyłącznie, że wspólne źródła kompilują się
składniowo z docelowymi ścieżkami nagłówków i że stałe z `bl_board.h`
rozwiązują się poprawnie. Otwarcie projektu w STM32CubeIDE i pełna budowa
pozostają do potwierdzenia przez operatora.
