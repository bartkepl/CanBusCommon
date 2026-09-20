"""
Generowanie katalogu kontroli do manuala testow.

Manual (docs/conformance-tests.md) jest pisany recznie — opisuje procedure,
poziomy ingerencji i sposob czytania wyniku, czyli rzeczy, ktorych z kodu
wyprowadzic sie nie da. Ale SAM SPIS KONTROLI jest w nim wstawiany
automatycznie, miedzy znacznikami:

    <!-- CANCONF:KATALOG:START -->
    ...tresc generowana...
    <!-- CANCONF:KATALOG:KONIEC -->

Powod jest ten sam, dla ktorego `generate.py` ma tryb `--check`: spis kontroli
przepisany recznie rozjezdza sie z programem przy pierwszej zmianie, a manual
testow, ktory opisuje inne kontrole niz wykonywane, jest gorszy od braku
manuala — bo mu sie wierzy.

    canconf catalog --markdown              wypisz na ekran
    canconf catalog --update <plik>         wstaw miedzy znaczniki
    canconf catalog --check  <plik>         czy sekcja jest aktualna (CI)
"""
from __future__ import annotations

import pathlib

from . import catalog
from .standard import CAPABILITY_COVERAGE, PROBE_POLICY, load
from .verdict import Level

START = "<!-- CANCONF:KATALOG:START -->"
END = "<!-- CANCONF:KATALOG:KONIEC -->"

LEVEL_NOTE = {
    Level.PASSIVE: "pasywny",
    Level.READONLY: "odczyt",
    Level.WRITE: "zapis",
    Level.FULL: "pelny",
}


def render_catalog_markdown(level: Level | None = None) -> str:
    std = load()
    out: list[str] = []
    a = out.append

    a("!!! info \"Sekcja generowana\"")
    a("    Spis poniżej powstaje z `tools/conformance/canconf/catalog.py`, tego")
    a("    samego, z którego korzysta program. Odświeżenie:")
    a("    `python -m canconf catalog --update docs/conformance-tests.md`.")
    a("")

    total = 0
    for group in catalog.GROUP_ORDER:
        items = [c for c in catalog.CHECKS.values() if c.group == group
                 and (level is None or c.level <= level)]
        if not items:
            continue
        a(f"### {group} — {catalog.GROUPS[group]}")
        a("")
        for chk in items:
            total += 1
            a(f"#### `{chk.id}` {chk.title}")
            a("")
            a(f"**Poziom:** {LEVEL_NOTE[chk.level]} &nbsp;&nbsp; "
              f"**Kryterium:** {chk.criterion}")
            a("")
            if chk.rationale:
                a(chk.rationale)
                a("")
            if chk.refs and chk.refs != ("--",):
                a("Źródło wymagania: " + ", ".join(f"`{r}`" for r in chk.refs))
                a("")
        a("")

    a(f"**Razem {total} kontroli"
      + (f" osiągalnych na poziomie „{LEVEL_NOTE[level]}”." if level else ".")
      + "**")
    a("")

    # --- polityka sondowania -------------------------------------------------
    a("### Polityka sondowania komend")
    a("")
    a("Obecność komendy ustala się, wysyłając ją z **pustym ładunkiem** "
      "i patrząc na kod odpowiedzi. Poziom przypisany komendzie wynika z tego, "
      "co się stanie, gdy węzeł okaże się niezgodny i sondę mimo wszystko "
      "wykona.")
    a("")
    a("| Komenda | Poziom | Dlaczego tak |")
    a("|---|---|---|")
    for name in sorted(PROBE_POLICY, key=lambda n: std.opcode(n)
                       if n in std.opcodes else 0xFF):
        pol = PROBE_POLICY[name]
        value = std.opcode(name) if name in std.opcodes else None
        label = f"`0x{value:02X}` {name}" if value is not None else f"`{name}`"
        a(f"| {label} | {LEVEL_NOTE[pol.level]} | {pol.note} |")
    a("")

    # --- pokrycie capabilities ----------------------------------------------
    a("### Pokrycie bitów CAPABILITIES")
    a("")
    a("Kontrole `CAP-010` i `CAP-011` zestawiają każdy bit bitmapy z tym, co "
      "węzeł faktycznie robi. Poniżej — czym każdy bit jest rozstrzygany.")
    a("")
    a("| Bit | Capability | Rozstrzygane przez |")
    a("|---|---|---|")
    for cov in CAPABILITY_COVERAGE:
        bit = std.capability_bits.get(cov.capability)
        if cov.opcodes:
            how = "komendy " + ", ".join(f"`{o}`" for o in cov.opcodes)
        elif cov.param_ids:
            how = "parametry " + ", ".join(f"`0x{p:02X}`" for p in cov.param_ids)
        elif cov.passive:
            how = f"obserwację: {cov.passive}"
        else:
            how = "—"
        if cov.undetectable:
            how += (f" (nierozstrzygalne w ogólności: {cov.undetectable})"
                    if how != "—" else
                    f"nierozstrzygalne: {cov.undetectable}")
        a(f"| {bit} | `{cov.capability}` | {how} |")
    a("")

    # --- poza zasiegiem -------------------------------------------------------
    a("### Poza zasięgiem testu automatycznego")
    a("")
    a("Wymagania z [`CONFORMANCE.md`]"
      "(https://github.com/bartkepl/CanBusCommon/blob/main/CONFORMANCE.md), "
      "których metoda "
      "czarnej skrzynki nie rozstrzyga. Raport wymienia je osobno, żeby brak "
      "pozycji FAIL nie był czytany jako komplet zgodności.")
    a("")
    a("| Wymaganie | Dlaczego poza zasięgiem | Czym sprawdzić |")
    a("|---|---|---|")
    for req, why, how in catalog.NOT_TESTABLE:
        a(f"| {req} | {why} | {how} |")
    a("")
    return "\n".join(out)


def update_file(path, level: Level | None = None, check: bool = False) -> int:
    """Wstawia sekcje miedzy znaczniki. `check` tylko porownuje."""
    path = pathlib.Path(path)
    if not path.is_file():
        raise SystemExit(f"Nie ma pliku {path}")
    text = path.read_text(encoding="utf-8")
    if START not in text or END not in text:
        raise SystemExit(
            f"W pliku {path} brakuje znacznikow sekcji generowanej.\n"
            f"Wstaw w miejscu, w ktorym ma sie znalezc spis kontroli:\n"
            f"    {START}\n    {END}")

    head, rest = text.split(START, 1)
    _old, tail = rest.split(END, 1)
    body = "\n" + render_catalog_markdown(level) + "\n"
    new = head + START + body + END + tail

    if check:
        if new == text:
            print(f"{path}: sekcja katalogu aktualna.")
            return 0
        print(f"{path}: sekcja katalogu NIEAKTUALNA wobec catalog.py.\n"
              f"Odswiez: python -m canconf catalog --update {path}")
        return 1

    if new == text:
        print(f"{path}: bez zmian.")
        return 0
    path.write_text(new, encoding="utf-8")
    print(f"{path}: sekcja katalogu odswiezona "
          f"({len(catalog.CHECKS)} kontroli).")
    return 0
