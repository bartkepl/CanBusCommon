# 0004. Powielenie maski zdolności po stronie C#

**Stan:** przyjęty · **Data:** 2026-09-20, rozstrzygnięty 2026-09-23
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

**Przyjęty jest wariant C.** Kopia zostaje, ale jej rozejście się przestaje
być ciche: kontrolę pełni walidator ekosystemu (`tools/validate_ecosystem.py`,
sekcja „Kopie w hoście C#").

Sprawdzane są dwie rzeczy:

| Kontrola | Zakres |
|---|---|
| Wyliczenie `DeviceCapability` | numery bitów wobec sekcji `capabilities` warstwy wspólnej |
| `Mp{swp,cc}Capabilities.Mask` | zbiór zdolności wobec `capabilities` w `device.yaml` danego węzła |

Obie potwierdzone wstrzyknięciem rozbieżności: przesunięcie bitu `GNSS` i
usunięcie `DISPLAY` z maski MPCC zostały zgłoszone jako `FAIL`.

### Dlaczego nie wariant A

Pierwotna wersja tego dokumentu podawała jako powód nieproporcjonalny zakres
w chwili, w której dług się pojawił. Powód jest jednak twardszy i wynika
z topologii repozytoriów, nie z harmonogramu.

Maska pochodzi z sekcji `capabilities` pliku `device.yaml` **każdego węzła
osobno**, a nie z warstwy wspólnej. Żeby generator mógł ją wyemitować dla C#,
CanSensorHub musiałby mieć dostęp do `MPSWP/protocol/device.yaml`
i `MPCC/protocol/device.yaml` — czyli wpiąć repozytoria obu węzłów. To
odwraca zależność: host zaczyna zależeć od urządzeń, które ma obsługiwać,
w tym od tych, które dopiero powstaną.

Dochodzi do tego jawność. CanSensorHub jest **publiczny**, a repozytoria węzłów
prywatne. Wpięcie ich sprawiłoby, że publiczna budowa wymaga dostępu do
prywatnych specyfikacji. Upublicznienie samego `CanBusCommon` tego nie
rozwiązuje — przeniosłoby do części publicznej wyliczenie `DeviceCapability`,
lecz nie maski per-węzeł, bo tych w warstwie wspólnej nie ma i być nie może.

**Wariant A pozostaje właściwy dla wyliczenia**, gdy `CanBusCommon` stanie się
publiczny: wtedy CanSensorHub może wpiąć samą warstwę wspólną i generować
`DeviceCapability` u źródła. Maska per-węzeł zostanie kopią pilnowaną przez
walidator niezależnie od tej zmiany.

### Zakres kontroli i jej granica

Kontrola działa w drzewie roboczym zawierającym wszystkie repozytoria rodziny
— czyli dokładnie tam, gdzie zmienia się `device.yaml`. W budowie CI samego
CanSensorHub nie zadziała i **nie jest to możliwe do naprawienia** bez
udostępnienia prywatnych specyfikacji publicznemu przebiegowi. Granica jest
odnotowana świadomie: pilnowany jest moment powstania rozbieżności, nie moment
jej publikacji.

## Stan przejściowy: wariant D

Do 2026-09-23 obowiązywał wariant D — kopia bez kontroli — przyjęty świadomie
na czas domykania punktu E planu migracji MPCC. Zakres wariantu A był wtedy
nieproporcjonalny do kroku, w którym dług się ujawnił, i obarczony ryzykiem dla
ścieżki wgrywania firmware, wówczas krytycznej.

Wariant C kosztuje jedną kontrolę i usuwa najgroźniejszą własność długu —
ciszę. Rozejście się maski przestaje czekać na to, aż ktoś zauważy różnicę
w zachowaniu symulatora.

## Konsekwencje

Przy każdej zmianie sekcji `capabilities` w `device.yaml` któregokolwiek węzła
należy zaktualizować odpowiadającą stałą w CanSensorHub, w tym samym zakresie
zmian. Pominięcie **zostanie wykryte** przez walidator ekosystemu przy
najbliższym uruchomieniu; nie wykryje go ani kompilator, ani tester zgodności
— ten ostatni bada węzeł rzeczywisty, nie symulowany.

Obie stałe są opatrzone komentarzem wskazującym ten dokument.

W chwili przyjęcia decyzji maski są zgodne z opisami:

| Moduł | Maska | Zgodna z |
|---|---|---|
| `MpswpCapabilities.Mask` | `0x00087FFF` | `MPSWP/protocol/device.yaml` |
| `MpccCapabilities.Mask` | `0x0001B7FF` | `MPCC/protocol/device.yaml` |
