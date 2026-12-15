# canconf — tester zgodności węzła z protokołem

Bada węzeł CAN metodą **czarnej skrzynki**: nie zna jego typu, nie ma jego
`device.yaml` i nie potrzebuje ich. Cały zakres sprawdzenia wyprowadza
z warstwy uniwersalnej i rejestrów globalnych, wczytywanych z YAML-a w czasie
działania — dzięki czemu obsługuje każdy obecny węzeł magistrali i każdy, który
dopiero powstanie.

Pełna dokumentacja: [Tester zgodności](../../docs/conformance-tester.md)
i [Manual testów](../../docs/conformance-tests.md).

## Szybki start

**Windows, jednym kliknięciem:** dwuklik na `canconf-gui.cmd` w tym
katalogu. Przy pierwszym uruchomieniu skrypt doinstalowuje brakujące pakiety
z `requirements.txt`, potem otwiera okno testera bez konsoli (`pythonw`).
Wymaga Pythona 3.10+ w `PATH`. Na pulpit wystarczy skrót do tego pliku.
Argumenty skryptu trafiają do `canconf gui`, np. `canconf-gui.cmd --port <port>`.

Adapter slcan jest przed każdym otwarciem resetowany: tester kończy urwane
polecenie, zamyka kanał (`C`) i czyści bufory, a otwarcie powtarza do trzech
razy. Linii DTR/RTS nie rusza, bo w adapterach na ESP32 lub CH340 restartują
one układ. Pomaga to, gdy port został zajęty po przerwanej sesji (Windows:
„Przekroczono limit czasu semafora”, `OSError 121`). Jeśli nie pomoże, trzeba
odłączyć adapter od USB i podłączyć go ponownie.

Wyniki w oknie zawijają się do dwóch wierszy. Pełna treść jest w panelu pod
drzewem, po zaznaczeniu kontroli.

Z wiersza poleceń:

```bash
pip install -r tools/conformance/requirements.txt

cd tools/conformance
python -m canconf ports                      # jakie porty widzi system
python -m canconf scan --port <port>           # kto jest na magistrali
python -m canconf run --port <port> --node 0x01
python -m canconf gui                        # to samo w oknie
```

Bez sprzętu — na węźle wzorcowym wbudowanym w program:

```bash
python -m canconf run --transport sim                  # węzeł zgodny
python -m canconf run --transport sim --fault tlm_seq  # z usterką
python -m canconf selftest                             # czy tester wykrywa
```

## Co powstaje

Po przebiegu w katalogu `reports/`:

| Plik | Do czego |
|---|---|
| `*.html` | przegląd przy stanowisku, wydruk, archiwum przy dokumentacji węzła |
| `*.json` | bramka w CI i porównanie przebiegów między sobą |
| `*.md` | wklejenie w zgłoszenie albo opis zmiany |
| `*.frames.txt` | pełny zapis ruchu z przebiegu |

Kod wyjścia: `0` zgodny, `1` niezgodny, `2` nierozstrzygnięty.

## Poziomy ingerencji

`--level` wybiera, jak daleko wolno posunąć się wobec badanego węzła.

| Poziom | Co robi | Kiedy |
|---|---|---|
| `passive` | wyłącznie nasłuch, **ani jednej nadanej ramki** | węzeł pracujący w instalacji |
| `readonly` | odczyty i sondy, które na węźle zgodnym nic nie zmieniają | domyślny, stanowisko |
| `write` | zapisy z przywróceniem wartości pierwotnej | przegląd firmware |
| `full` | operacje, po których węzeł sam nie wraca do stanu wyjściowego | odbiór na stanowisku |

Operacje o skutkach nieodwracalnych wymagają **dodatkowo własnej zgody**
(`--allow-reset`, `--allow-save-config`, …) — poziom sam z siebie nie
wystarcza. Pełna lista: `python -m canconf run --help`.

## Struktura

```
canconf/
  standard.py    model standardu wczytany z common.yaml i rejestrów
  catalog.py     katalog kontroli — źródło dla programu I dla manuala
  session.py     jedyne miejsce dotykające magistrali
  context.py     narzędzia suit: sondowanie, werdykty, poziomy
  runner.py      kolejność suit i złożenie wyniku
  suites/        kontrole, jedna grupa na plik
  transports/    slcan, odtwarzanie zapisu, węzeł wzorcowy
  report/        HTML, JSON, Markdown
  cli.py         wiersz poleceń
  gui.py         okno (Tkinter) — nakładka na to samo jądro
  selftest.py    dowód, że tester wykrywa niezgodność
```

## Zależności

`PyYAML` jest wymagany — standard jest wczytywany z YAML-a, tester nie ma
własnej kopii protokołu. `python-can` jest potrzebny do adaptera slcan i do
zapisów w formatach binarnych; węzeł wzorcowy i odczyt zapisów tekstowych
(`candump -L`) działają bez niego.
