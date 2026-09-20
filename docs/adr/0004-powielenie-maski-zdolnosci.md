# 0004. Powielenie maski zdolności po stronie C# — dług przyjęty świadomie

**Stan:** propozycja — do akceptacji · **Data:** 2026-09-20
**Dotyczy:** CanBusCommon, CanSensorHub

## Kontekst

[ADR 0001](0001-capabilities-odpowiada-implementacji.md) odnotował, że zbiór
zdolności węzła istnieje w czterech miejscach:

```
device.yaml  →  protocol_gen.h  →  stała w C#  →  symulator
```

Migracja modułu MPCC w CanSensorHub (punkt E planu migracji) wymagała dodania
`MpccCapabilities.Mask` obok istniejącego `MpswpCapabilities.Mask` — czyli
**piątej kopii**, i drugiej utrzymywanej ręcznie.

Kopia nie jest ozdobna. Symulator buduje z niej sztuczną ramkę identyfikacyjną,
więc rozejście się z `device.yaml` sprawia, że **węzeł symulowany opisuje się
inaczej niż rzeczywisty** — a narzędzie służące do pracy bez sprzętu przestaje
odwzorowywać sprzęt.

Precedens jest znany: dokładnie ta klasa powielenia doprowadziła do rozejścia
się `protocol_gen.py` w rejestratorze o całą generację protokołu, mimo nagłówka
zabraniającego ręcznej edycji. To zdarzenie było bezpośrednim powodem
wprowadzenia podmodułu.

## Dlaczego C# jest inny niż reszta

Pozostali odbiorcy protokołu biorą definicje z jednego źródła:

| Odbiorca | Droga |
|---|---|
| Firmware węzłów | `generate.py` → `protocol_gen.h` |
| Aplikacje PC, rejestrator | `generate.py` → `protocol_gen.py`, albo `mpcan.universal` wczytujący YAML w czasie działania |
| Tester zgodności | wczytuje `common.yaml` i rejestry w czasie działania |
| **CanSensorHub (C#/.NET)** | **przepisane ręcznie** |

CanSensorHub jako jedyny nie korzysta z podmodułu — warstwa protokołu jest tam
reimplementowana w `CanSensorHub.Core.Protocol`. Powodem było to, że generator
nie ma zaplecza dla C#, a repozytorium `common/` nie jest wpinane do projektu
.NET.

## Rozważane warianty

**A. Zaplecze C# w generatorze.** `generate.py` emituje
`ProtocolGen.cs` obok `.h`, `.c` i `.py`. Rozwiązanie u źródła: znika piąta
kopia i znika czwarta. Koszt — nowe zaplecze generatora, wpięcie podmodułu do
repozytorium .NET i włączenie regeneracji do budowy rozwiązania.

**B. Wczytywanie YAML w czasie działania**, wzorem `mpcan.universal` i testera.
Nie wymaga generatora, ale wprowadza do aplikacji pulpitowej zależność od
parsera YAML i od obecności plików `common/` obok binariów — co przy
dystrybucji pojedynczego pliku wykonywalnego jest kłopotliwe.

**C. Kontrola zgodności zamiast usunięcia kopii.** Test jednostkowy
w `CanSensorHub.Core.Tests` wczytuje `device.yaml` obu węzłów i porównuje
z maskami w C#. Kopia zostaje, ale jej rozejście się przestaje być ciche.

**D. Status quo** — kopia utrzymywana ręcznie, bez kontroli.

## Decyzja

**Na teraz przyjęty jest wariant D, świadomie i na czas określony.**

Uzasadnienie: punkt E planu migracji miał doprowadzić MPCC do stanu
zdatnego do badania zgodności. Wariant A jest właściwym rozwiązaniem, lecz
otwiera zaplecze generatora, zmianę struktury repozytorium .NET i zmianę
procesu budowy — zakres nieproporcjonalny do kroku, w którym się pojawił, i
obarczony ryzykiem dla ścieżki wgrywania firmware, która jest w tej chwili
krytyczna.

**Rekomendacja do akceptacji: wariant C jako krok najbliższy, wariant A jako
docelowy.**

Wariant C kosztuje jeden test i usuwa najgroźniejszą własność długu — ciszę.
Rozejście się maski przestaje czekać na to, aż ktoś zauważy różnicę w zachowaniu
symulatora. Test wymaga jedynie parsera YAML w projekcie testowym, nie
w aplikacji, więc nie dotyka dystrybucji.

## Konsekwencje przyjęcia wariantu D

Przy każdej zmianie sekcji `capabilities` w `device.yaml` któregokolwiek węzła
należy **ręcznie** zaktualizować odpowiadającą stałą w CanSensorHub, w tym
samym zakresie zmian. Pominięcie nie zostanie wykryte ani przez kompilator, ani
przez walidator ekosystemu, ani przez tester zgodności — ten ostatni bada węzeł
rzeczywisty, nie symulowany.

Obie stałe są opatrzone komentarzem wskazującym ten dokument.

W chwili przyjęcia decyzji maski są zgodne z opisami:

| Moduł | Maska | Zgodna z |
|---|---|---|
| `MpswpCapabilities.Mask` | `0x00087FFF` | `MPSWP/protocol/device.yaml` |
| `MpccCapabilities.Mask` | `0x0001B7FF` | `MPCC/protocol/device.yaml` |
