"""
Raport Markdown — do wklejenia w zgloszenie, opis zmiany albo dziennik prac.

Krotszy od HTML-a celowo: tam, gdzie sie go wkleja, liczy sie werdykt i lista
rzeczy do poprawy, a nie pelna tabela stu kilkunastu kontroli. Tabela pelna jest
w HTML-u i w JSON-ie.
"""
from __future__ import annotations

from .. import catalog
from ..verdict import RunResult, Verdict

MARK = {Verdict.PASS: "PASS", Verdict.FAIL: "FAIL", Verdict.WARN: "WARN",
        Verdict.SKIP: "SKIP", Verdict.INFO: "INFO"}


def render(result: RunResult) -> str:
    dev = result.device
    out: list[str] = []
    a = out.append

    a(f"# Zgodnosc z protokolem CanBusCommon — wezel 0x{result.node:02X}")
    a("")
    a(f"**{result.conclusion}** — {result.conclusion_note}")
    a("")
    a("| " + " | ".join(v.value for v in Verdict) + " |")
    a("|" + "---|" * len(Verdict))
    a("| " + " | ".join(str(result.count(v)) for v in Verdict) + " |")
    a("")

    a("## Przedmiot badania")
    a("")
    a("| | |")
    a("|---|---|")
    rows = [("Adres wezla", f"`0x{result.node:02X}`")]
    if dev is not None:
        if dev.device_type is not None:
            rows.append(("Typ urzadzenia",
                         f"`0x{dev.device_type:04X}`"
                         + (f" ({dev.device_name})" if dev.device_name
                            else " — spoza rejestru")))
        if dev.profile is not None:
            rows.append(("Profil", str(dev.profile)))
        if dev.fw and dev.fw[0] is not None:
            rows.append(("Firmware", f"{dev.fw[0]}.{dev.fw[1]}"
                                     + (f" build {dev.build_revision}"
                                        if dev.build_revision else "")))
        if dev.uid:
            rows.append(("UID", f"`{dev.uid.hex().upper()}`"))
        if dev.capabilities is not None:
            rows.append(("CAPABILITIES",
                         f"`0x{dev.capabilities:08X}` "
                         + (", ".join(dev.capability_names) or "brak")))
    rows += [
        ("Tor", result.transport),
        ("Poziom ingerencji", result.options.get("poziom", result.level.name)),
        ("Standard", f"`{result.standard_hash}` (profil "
                     f"{result.standard_profile})"),
        ("Narzedzie", f"canconf {result.tool_version}"),
        ("Przebieg", f"{result.started} — {result.finished}"),
    ]
    for label, value in rows:
        a(f"| {label} | {value} |")
    a("")
    if result.aborted_reason:
        a(f"> **Przebieg przerwany:** {result.aborted_reason}")
        a("")

    a("## Do poprawy")
    a("")
    if not result.failures:
        a("_Zadne wymaganie standardu nie zostalo naruszone w wykonanych "
          "kontrolach._")
    for r in result.failures:
        a(f"### `{r.id}` {r.title}")
        a("")
        a(r.detail)
        a("")
        if r.expected is not None or r.observed is not None:
            a(f"- oczekiwano: {r.expected}")
            a(f"- zaobserwowano: {r.observed}")
            a("")
        if r.refs:
            a(f"_{' | '.join(r.refs)}_")
            a("")
    a("")

    a("## Do rozwazenia")
    a("")
    if not result.warnings:
        a("_Brak zastrzezen._")
    for r in result.warnings:
        a(f"- **`{r.id}` {r.title}** — {r.detail}")
    a("")

    if result.measurements:
        a("## Czasy")
        a("")
        a("Standard nie okresla dopuszczalnych czasow odpowiedzi — ponizsze "
          "wartosci sa dana porownawcza, nie kryterium zgodnosci.")
        a("")
        a("| Pomiar | Probek | min | mediana | p95 | max |")
        a("|---|---|---|---|---|---|")
        for m in result.measurements:
            a(f"| {m.name} | {m.n} | {m.min:.2f} | {m.median:.2f} | "
              f"{m.p95:.2f} | {m.max:.2f} |")
        a("")

    a("## Kontrole")
    a("")
    a("| Grupa | PASS | FAIL | WARN | INFO | SKIP |")
    a("|---|---|---|---|---|---|")
    for group in catalog.GROUP_ORDER:
        items = [r for r in result.results if r.group == group]
        if not items:
            continue
        c = {v: sum(1 for r in items if r.verdict is v) for v in Verdict}
        a(f"| {group} — {catalog.GROUPS[group]} | {c[Verdict.PASS]} | "
          f"{c[Verdict.FAIL]} | {c[Verdict.WARN]} | {c[Verdict.INFO]} | "
          f"{c[Verdict.SKIP]} |")
    a("")

    a("## Poza zasiegiem testu automatycznego")
    a("")
    a("Brak pozycji FAIL **nie jest** swiadectwem spelnienia ponizszych "
      "wymagan — metoda czarnej skrzynki ich nie rozstrzyga.")
    a("")
    for req, _why, how in catalog.NOT_TESTABLE:
        a(f"- {req} — _{how}_")
    a("")
    return "\n".join(out)
