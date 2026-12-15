# Generator kodu

Stałe protokołu nie są przepisywane ręcznie do firmware ani do aplikacji hosta.
Powstają z opisu YAML, co usuwa całą klasę rozbieżności między implementacjami.

```mermaid
flowchart LR
    C[common.yaml] --> S[spec.py]
    R[registry/*.yaml] --> S
    D[device.yaml] --> S
    S --> G[generate.py]
    G --> H[protocol_gen.h]
    G --> CC[protocol_gen.c]
    G --> P[protocol_gen.py]
```

## `spec.py` — scalanie

Wczytuje warstwę wspólną wraz z rejestrami, następnie nakłada na nią
specyfikację urządzenia wskazaną kluczem `extends`. Wynikiem jest pełny,
rozstrzygnięty opis jednego węzła.

Moduł obsługuje dwa układy katalogów: podmodułowy — gdy `common/` jest wpięty
w repozytorium urządzenia — oraz warsztatowy, gdy repozytoria leżą obok siebie.
Dzięki temu generator działa zarówno w projekcie zależnym, jak i przy pracy nad
samą bazą.

Udostępnia ponadto odwzorowania typów: `CTYPE_SIZE`, `C_TYPE` i `PY_STRUCT` —
jedno miejsce, w którym typ z YAML odpowiada typowi języka docelowego.

### Skrót warstwy wspólnej

`spec.py` liczy skrót kryptograficzny całej warstwy wspólnej i skraca go do
16 znaków. Wartość trafia do każdego wygenerowanego pliku jako
`COMMON_BASE_HASH`.

Od rewizji 2.3 skrót obejmuje **treść** plików `common.yaml`
i `registry/*.yaml`: dane po wczytaniu, zapisane jako kanoniczny JSON
z posortowanymi kluczami. Komentarze YAML, wcięcia i końce linii go nie
zmieniają, więc poprawka komentarza nie unieaktualnia `generate --check`
w węzłach. Każda zmiana danych go zmienia, także zmiana opisów `desc`, które
trafiają do komentarzy w kodzie generowanym. Do rewizji 2.2 skrót liczono
z surowych bajtów plików.

Skrót odpowiada na pytanie, którego wersja semantyczna nie rozstrzyga: czy dwa
węzły zbudowano z **tej samej** bazy protokołu. Numer wersji może pozostać
niezmieniony mimo edycji rejestru; skrót nie.

## `generate.py` — emisja

```bash
python protocol/generate.py <device.yaml> [<device.yaml> ...]
python protocol/generate.py --check <device.yaml>
```

Ścieżki plików wynikowych pochodzą z sekcji `outputs` pliku `device.yaml`, więc
generator nie narzuca układu katalogów projektowi zależnemu.

| Tryb | Zachowanie |
|---|---|
| domyślny | zapisuje pliki; raportuje `zapisano` albo `bez zmian` |
| `--check` | niczego nie zapisuje; kod wyjścia 1, gdy którykolwiek plik jest nieaktualny |

Tryb `--check` jest przeznaczony dla ciągłej integracji: wykrywa sytuację,
w której opis protokołu zmieniono, lecz kodu nie przegenerowano.

## Pliki wynikowe

Wszystkie symbole protokołu noszą przedrostek `MPC_` (stałe i wyliczenia) albo
`mpc_` (typy i tablice). Przedrostek jest wspólny dla całego ekosystemu —
symbole modułów firmware zachowują własne przedrostki, ponieważ nie należą do
warstwy protokołu.

### `protocol_gen.h`

Nagłówek języka C: układ identyfikatora wraz z makrami pakującymi, wyliczenia
klas komunikatów, opcode'ów, statusów, zdarzeń i wielkości, offsety wszystkich
układów pól, skale, bitmapy flag, deskryptor parametru oraz liczności tablic
(`MPC_SENSOR_COUNT`, `MPC_CHANNEL_COUNT`, `MPC_PARAM_COUNT`).

### `protocol_gen.c`

Tablice: identyfikatory czujników, identyfikatory kanałów telemetrii oraz pełna
tablica deskryptorów parametrów wraz z zakresami, wartościami domyślnymi
i flagami.

!!! tip "Tablice generowane zamiast powielanych"
    Aplikacja firmware powinna iterować po `mpc_channel_ids` i `mpc_sensor_ids`,
    zamiast utrzymywać własne kopie list. Kopia w kodzie aplikacji może się
    rozejść z opisem protokołu; odwołanie do tablicy generowanej nie może.

### `protocol_gen.py`

Odpowiednik dla hosta. Ponad proste stałe emitowane są:

| Element | Przeznaczenie |
|---|---|
| `EventCode`, `EventSrc`, `ReqOp`, `Status`, `Quantity`, `Channel`, `Sensor` | wyliczenia |
| `StatusSys`, `StatusErr`, `StatusErr2`, `InfoFlags` | `IntFlag` wraz z mapami `*_DESC` |
| `telemetry_pack` / `telemetry_unpack` | ładunek telemetrii |
| `scale_of` / `unit_of` | przeliczenie wartości surowej na fizyczną |
| `ParamDesc.struct_fmt`, `ParamDesc.size` | pakowanie wartości parametru |
| `GUARD` | bajty zabezpieczające komend |
| `LEGACY_OPCODES`, `LEGACY_EVENTS`, `RETIRED_OPCODES`, `RETIRED_EVENTS` | zgodność wsteczna |

Tablice zgodności wstecznej są emitowane, a nie utrzymywane ręcznie — dzięki
temu host, który obsługuje profil 2, otrzymuje wiedzę o profilach 0 i 1 bez
osobnego nakładu.

## Opis urządzenia — `device.yaml`

Plik zawiera **wyłącznie to, czym węzeł różni się** od warstwy wspólnej.

| Sekcja | Zawartość |
|---|---|
| `extends` | ścieżka do `common.yaml` |
| `device` | nazwa, `device_type`, domyślny adres, opcode wejścia w bootloader, lista `capabilities` |
| `universal_param_overrides` | zawężenie zakresów parametrów uniwersalnych |
| `outputs` | ścieżki plików wynikowych |
| `info` | wersje firmware i sprzętu, numer budowy |
| `sensors` | lista czujników z rejestru globalnego |
| `telemetry_channels` | lista nadawanych kanałów |
| `quantities` | wielkości raportowane przez czujniki |
| `device_opcodes` | komendy specyficzne (0x80–0xFF) |
| `device_events` | zdarzenia specyficzne (0x80–0xFF) |
| `quantity_process_limits` | limity `LPL`/`UPL` |
| `transducer_limits` | limity `LTL`/`UTL` |
| `device_params` | parametry specyficzne (0x10–0xFF) |

Zawężanie zakresu parametru uniwersalnego jest dozwolone — na przykład
podniesienie dolnej granicy `MEASURE_PERIOD`, gdy wymagają tego peryferia.
Rozszerzenie poza wartości warstwy wspólnej jest odrzucane przez walidator.
