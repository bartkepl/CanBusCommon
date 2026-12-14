# Walidacja

Opis protokołu jest sprawdzany maszynowo. Kontrola obejmuje nie tylko
poprawność pojedynczego urządzenia, lecz także **spójność znaczeń pomiędzy
węzłami** — czyli tę własność, której brak był bezpośrednią przyczyną
ujednolicenia.

## Polecenia

```bash
python tools/validate_ecosystem.py            # zgodność całej magistrali
python tools/test_validator.py                # test negatywny walidatora
python tools/test_host_codec.py               # kontrakt generator ↔ kodek
python protocol/generate.py --check <device>  # aktualność plików generowanych
```

## `validate_ecosystem.py`

Wykonuje **55 kontroli** dla pojedynczego urządzenia i **82** przy sprawdzaniu
wszystkich węzłów jednocześnie. Kontrole dzielą się na cztery grupy.

### Zakresy numerów

Każdy opcode, kod zdarzenia, identyfikator parametru i identyfikator kanału
musi leżeć w zakresie przypisanym swojej warstwie. Definicja wychodząca poza
zakres jest odrzucana — również w plikach `device.yaml`.

### Numery wycofane

Żadna definicja nie może użyć numeru oznaczonego jako wycofany, w żadnym
znaczeniu.

### Odwołania do rejestrów

Każdy czujnik, każda wielkość i każdy kanał telemetrii musi mieć wpis
w odpowiednim rejestrze globalnym. Nazwa nieobecna w rejestrze jest błędem, a
nie nową definicją.

### Spójność międzywęzłowa

Kontrola najważniejsza:

!!! quote "Kontrola kluczowa"
    Ten sam numer kanału telemetrii znaczy to samo na każdym węźle.

Sprawdzane jest również, czy zakresy adresów przypisane typom urządzeń są
rozłączne, czy `DEVICE_TYPE` są unikalne oraz czy zawężenia parametrów
uniwersalnych mieszczą się w zakresach warstwy wspólnej.

## `test_validator.py`

Walidator, który niczego nie wykrywa, przechodzi każdy test. Dlatego sam
walidator podlega testowi negatywnemu: do poprawnej specyfikacji wprowadzanych
jest **14 mutacji**, z których każda musi zostać wykryta — i wykryta **z
właściwego powodu**.

Wymóg zgodności powodu jest istotny. Mutacja przypisująca kanałowi numer
wycofany mogłaby zostać zgłoszona jako naruszenie zakresu; test uznaje taki
wynik za niepowodzenie, ponieważ oznaczałby, że reguła numerów wycofanych
w rzeczywistości nie działa.

## `test_host_codec.py`

**43 kontrole** kontraktu między kodem generowanym a biblioteką hosta:
pakowanie i rozpakowywanie identyfikatora, ładunku telemetrii, ramki
identyfikacyjnej, statusu i liczników, kodowanie wartości parametrów według
typu oraz składanie transferów segmentowanych — w tym **odbiór segmentów
w kolejności innej niż nadana**.

## `archive_release.py`

Narzędzie archiwizacji obrazu firmware. Buduje plik `.bin` poleceniem
`arm-none-eabi-objcopy -O binary --gap-fill 0xFF` (krok zależny od toolchainu
ARM GCC, czyli realizacji STM32L4), uzupełnia obraz do
wielokrotności ośmiu bajtów, porównuje postać binarną z postacią `.hex`,
wyznacza `app_len` oraz `app_crc32` i zapisuje manifest.

Narzędzie **odmawia** pozostawienia manifestu opisującego inny obraz niż ten,
który znajduje się w katalogu.

!!! danger "Wypełnienie przerw musi być jawne"
    Między sekcją wektorów przerwań a sekcją kodu powstaje przerwa wyrównująca.
    Program `objcopy` wypełnia ją bajtami `0x00`, natomiast parsery formatu
    `.hex` — bajtami `0xFF`. Ta sama aplikacja miała zatem **różną sumę
    kontrolną zależnie od formatu pliku**, co bootloader wykrywał dopiero na
    etapie weryfikacji, po skasowaniu pamięci. Przełącznik `--gap-fill 0xFF`
    usuwa rozbieżność, a narzędzie porównuje oba formaty przy każdej
    archiwizacji.

## Usterki wykryte podczas migracji

Migracja pierwszego węzła ujawniła cztery defekty. Żaden nie ujawniał się
wcześniej, ponieważ dotychczasowe transfery segmentowane były krótsze.

### 1. Gubienie segmentów odpowiedzi wieloramkowej

Kolejka nadawcza przepełniała się, ponieważ segmenty są kolejkowane szybciej,
niż magistrala zdąży je wysłać. Komenda `LIST_PARAMS` nadawała 39 segmentów,
docierało 35; licznik `TX_DROPPED` wskazywał 4.

**Rozwiązanie:** nadawanie segmentów z oczekiwaniem na miejsce w kolejce,
zamiast porzucania nadmiaru.

### 2. Przestawiona kolejność nadawania

Przy wyłączonym `TransmitFifoPriority` kontroler bxCAN (STM32) nadaje ramki
o jednakowych identyfikatorach według numeru skrzynki nadawczej, a nie według
kolejności zgłoszenia. Zaobserwowano odbiór w kolejności 0, 1, 3, 2.

**Rozwiązanie:** włączenie `TransmitFifoPriority` w konfiguracji peryferium
oraz uodpornienie obu asemblerów hosta na kolejność odbioru.

### 3. Sklejanie transferu niekompletnego

Defekt najpoważniejszy. Oba asemblery hosta — w bibliotece `mpcan` i
w CanSensorHub — finalizowały transfer na segmencie oznaczonym jako ostatni
i zwracały sklejony wynik **bez sygnału błędu**.

Dla ramki identyfikacyjnej dawało to bufor 21-bajtowy, czyli wartość
nieodróżnialną od poprawnej odpowiedzi profilu 1. Węzeł profilu 2 zostałby
rozpoznany jako starszy, a host użyłby wobec niego niewłaściwej tablicy
znaczeń.

Usterka zamieniała błąd transmisji w dane wyglądające na poprawne — co jest
trybem awarii gorszym niż brak odpowiedzi. Wykryto ją dlatego, że numer UID
kończył się sekwencją `FF 7F 08 00`, będącą w istocie bitmapą `CAPABILITIES`
zapisaną w kolejności little-endian.

**Rozwiązanie:** segment końcowy wyznacza liczbę segmentów, ale nie kończy
transferu; transfer niekompletny jest porzucany z sygnałem błędu.

### 4. Nieaktualny manifest obrazu

Narzędzie archiwizujące nadpisywało artefakty, pozostawiając manifest opisujący
obraz, którego w katalogu już nie było.

**Rozwiązanie:** kontrola zgodności manifestu z zawartością katalogu,
sprawdzona w obu kierunkach.

## Wniosek

Trzy z czterech usterek dotyczyły transferów segmentowanych, a ujawniło je
dopiero wydłużenie odpowiedzi w profilu 2. Jest to argument za utrzymywaniem
w procedurze odbiorczej kontroli obejmującej **najdłuższy** transfer, jaki
węzeł potrafi nadać — a nie wyłącznie transferów typowych.
