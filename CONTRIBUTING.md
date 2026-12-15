# Zgłoszenia i zmiany

CanBusCommon jest standardem, na którym pracują węzły już zainstalowane,
w tym jeden w zalanej obudowie bez dostępu do programatora. Dlatego każda
zmiana przechodzi tę samą drogę: zgłoszenie, rozstrzygnięcie (dla zmian
standardu — ADR w [`docs/adr/`](docs/adr/)), realizacja z testami.

## Zgłoszenie

Błąd, problem albo propozycję zgłoś jako **issue** w tym repozytorium.
Opisz:

- czego dotyczy (plik, komenda, pole, kontrola testera);
- co się dzieje i czego się spodziewasz — z ramkami, raportem `canconf`
  albo wynikiem walidatora, jeśli są;
- czy zmiana dotyka bajtów na magistrali (opcode, układ ładunku, rejestr).

Zgłoszenie nie zmienia standardu samo z siebie. Rozstrzyga opiekun
repozytorium.

### Obieg w rodzinie projektów

Sesje robocze w repozytoriach węzłów i hostów rodziny (MPSWP, MPCC,
CanGnssNode, CanGeigerProbe, CanSensorHub, CanSensorLoggerPi) zgłaszają do
lokalnej skrzynki `.local/zgloszenia/` w głównym checkoucie CanBusCommon,
nie w podmodule `common/`. Katalog `.local/` jest poza git; format
i szablon opisuje `.local/README.md`. Sesja CanBusCommon przegląda skrzynkę
na początku pracy, a rozstrzygnięte zgłoszenia przenosi do
`.local/zgloszenia/zamkniete/` z decyzją i numerami commitów.

## Zmiana

Przed zmianą przeczytaj [zasady nienaruszalne](README.md#zasady-nienaruszalne)
i [opis rejestru decyzji](docs/adr/README.md). W skrócie:

- numer raz użyty nie wraca w innym znaczeniu, pola dokłada się na końcu;
- nowe pole albo numer dostaje `since: "<rewizja>"`;
- zmiana treści `common.yaml` lub `registry/` zmienia `base_hash`,
  więc węzły muszą zregenerować kod (`generate.py`) — opisz to
  w [`CHANGELOG.md`](CHANGELOG.md);
- kod platformowy trafia do `platforms/<producent>/<rodzina>/`, nigdy do
  korzenia standardu ([ADR 0012](docs/adr/0012-standard-i-realizacje-platformowe.md)).

Przed commitem:

```bash
python tools/validate_ecosystem.py
python tools/test_validator.py
python tools/test_host_codec.py
python platforms/st/stm32l4/tools/test_firmware.py
cd tools/conformance && python -m canconf selftest \
    && python -m canconf catalog --check ../../docs/conformance-tests.md
python -m mkdocs build --strict
```

Nowa reguła walidatora potrzebuje mutacji w `tools/test_validator.py`,
a nowa kontrola testera — usterki w symulatorze, którą tylko ona wykrywa
(`canconf selftest`).
