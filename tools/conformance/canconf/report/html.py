"""
Raport HTML — samodzielny plik, bez zadnych zasobow zewnetrznych.

Ma byc czytelny w trzech sytuacjach, ktore roznia sie wymaganiami:

  * na ekranie przy stanowisku, zaraz po przebiegu — liczy sie to, co trzeba
    poprawic, wiec sekcje FAIL i WARN sa na gorze, przed tabela pelna;
  * po wydrukowaniu albo zapisaniu do PDF jako zalacznik do dokumentacji
    wezla — stad arkusz @media print i unikanie lamania wierszy tabeli;
  * po roku, przy porownaniu z nowym przebiegiem — stad naglowek z wersja
    firmware, UID egzemplarza i skrotem warstwy wspolnej, wedlug ktorej
    przebieg powstal. Raport bez tych trzech danych mowi "zgodny", nie mowiac
    "co" ani "z czym".
"""
from __future__ import annotations

import html
import json

from .. import catalog
from ..verdict import RunResult, Verdict

CSS = """
:root{
  --bg:#f6f7f9; --card:#fff; --ink:#15181d; --muted:#5d6572; --line:#dfe3e8;
  --pass:#1a7f4b; --fail:#c0262c; --warn:#9a6a05; --skip:#6b7280; --info:#1f5fa8;
  --pass-bg:#e8f6ee; --fail-bg:#fdeaea; --warn-bg:#fdf5e3; --skip-bg:#f1f2f4;
  --info-bg:#e9f1fb;
}
@media (prefers-color-scheme: dark){
  :root:not([data-theme="light"]){
    --bg:#14171c; --card:#1b1f26; --ink:#e7eaef; --muted:#9aa3b2; --line:#2c323c;
    --pass:#5fd39a; --fail:#ff7b80; --warn:#e5b85c; --skip:#98a1b0; --info:#7bb0f0;
    --pass-bg:#16281f; --fail-bg:#2e1a1c; --warn-bg:#2b2416; --skip-bg:#22262d;
    --info-bg:#182636;
  }
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);
  font:15px/1.55 -apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif}
.wrap{max-width:1080px;margin:0 auto;padding:24px 16px 72px}
h1{font-size:1.5rem;margin:0 0 4px}
h2{font-size:1.1rem;margin:32px 0 10px;padding-bottom:6px;border-bottom:1px solid var(--line)}
h3{font-size:.95rem;margin:20px 0 8px;color:var(--muted);font-weight:600;
  text-transform:uppercase;letter-spacing:.04em}
.sub{color:var(--muted);font-size:.9rem;margin:0 0 20px}
.card{background:var(--card);border:1px solid var(--line);border-radius:10px;
  padding:16px 18px;margin:0 0 16px}
.verdict{display:flex;flex-wrap:wrap;align-items:center;gap:14px}
.badge{font-size:1.15rem;font-weight:700;letter-spacing:.02em;padding:8px 16px;
  border-radius:8px;white-space:nowrap}
.v-ZGODNY{background:var(--pass-bg);color:var(--pass)}
.v-NIEZGODNY{background:var(--fail-bg);color:var(--fail)}
.v-ZGODNY-Z-ZASTRZEZENIAMI{background:var(--warn-bg);color:var(--warn)}
.v-NIEROZSTRZYGNIETY{background:var(--skip-bg);color:var(--skip)}
.counts{display:flex;flex-wrap:wrap;gap:8px}
.chip{font-size:.82rem;padding:4px 10px;border-radius:999px;font-weight:600}
.c-PASS{background:var(--pass-bg);color:var(--pass)}
.c-FAIL{background:var(--fail-bg);color:var(--fail)}
.c-WARN{background:var(--warn-bg);color:var(--warn)}
.c-SKIP{background:var(--skip-bg);color:var(--skip)}
.c-INFO{background:var(--info-bg);color:var(--info)}
dl.meta{display:grid;grid-template-columns:auto 1fr;gap:4px 18px;margin:0;
  font-size:.9rem}
dl.meta dt{color:var(--muted);white-space:nowrap}
dl.meta dd{margin:0;word-break:break-word}
table{width:100%;border-collapse:collapse;font-size:.88rem}
th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);
  vertical-align:top}
th{color:var(--muted);font-weight:600;font-size:.8rem;text-transform:uppercase;
  letter-spacing:.03em}
td.id{font-family:ui-monospace,Consolas,monospace;white-space:nowrap;font-weight:600}
td.v{white-space:nowrap;font-weight:700;font-size:.82rem}
.v-PASS{color:var(--pass)} .v-FAIL{color:var(--fail)} .v-WARN{color:var(--warn)}
.v-SKIP{color:var(--skip)} .v-INFO{color:var(--info)}
tr.r-FAIL{background:var(--fail-bg)} tr.r-WARN{background:var(--warn-bg)}
.finding{border-left:4px solid var(--fail);background:var(--card);
  border-radius:0 8px 8px 0;padding:12px 16px;margin:0 0 12px}
.finding.warn{border-left-color:var(--warn)}
.finding h4{margin:0 0 6px;font-size:.95rem}
.finding code{font-family:ui-monospace,Consolas,monospace;font-size:.84rem}
.kv{font-size:.85rem;color:var(--muted);margin:6px 0 0}
.kv b{color:var(--ink);font-weight:600}
.why{font-size:.85rem;color:var(--muted);margin:8px 0 0;font-style:italic}
.refs{font-size:.8rem;color:var(--muted);margin:6px 0 0;
  font-family:ui-monospace,Consolas,monospace}
pre{background:var(--skip-bg);border-radius:6px;padding:10px 12px;overflow:auto;
  font-family:ui-monospace,Consolas,monospace;font-size:.78rem;margin:8px 0 0;
  line-height:1.45}
details{margin:8px 0 0}
summary{cursor:pointer;color:var(--muted);font-size:.85rem}
.none{color:var(--muted);font-style:italic}
footer{margin-top:40px;color:var(--muted);font-size:.8rem;
  border-top:1px solid var(--line);padding-top:12px}
@media print{
  body{background:#fff}
  .wrap{max-width:none;padding:0}
  .card,.finding{break-inside:avoid}
  tr{break-inside:avoid}
  details{display:none}
  a[href]:after{content:""}
}
@media (max-width:640px){
  .wrap{padding:16px}
  dl.meta{grid-template-columns:1fr}
  dl.meta dt{margin-top:6px}
}
"""


def _e(text) -> str:
    return html.escape(str(text if text is not None else ""))


def render(result: RunResult) -> str:
    dev = result.device
    slug = result.conclusion.replace(" ", "-")
    parts: list[str] = []
    a = parts.append

    a("<!DOCTYPE html><html lang=\"pl\"><head><meta charset=\"utf-8\">")
    a("<meta name=\"viewport\" content=\"width=device-width,initial-scale=1\">")
    a(f"<title>Raport zgodnosci {_dev_title(dev, result)}</title>")
    a(f"<style>{CSS}</style></head><body><div class=\"wrap\">")

    # --- naglowek ------------------------------------------------------------
    a("<h1>Raport zgodnosci z protokolem CanBusCommon</h1>")
    a(f"<p class=\"sub\">Wezel 0x{result.node:02X} &middot; "
      f"{_e(_dev_title(dev, result))} &middot; przebieg "
      f"{_e(result.started)}</p>")

    a("<div class=\"card\"><div class=\"verdict\">")
    a(f"<span class=\"badge v-{slug}\">{_e(result.conclusion)}</span>")
    a("<div class=\"counts\">")
    for v in (Verdict.PASS, Verdict.FAIL, Verdict.WARN, Verdict.INFO, Verdict.SKIP):
        a(f"<span class=\"chip c-{v.value}\">{v.value} {result.count(v)}</span>")
    a("</div></div>")
    a(f"<p class=\"kv\" style=\"margin-top:10px\">{_e(result.conclusion_note)}</p>")
    if result.aborted_reason:
        a(f"<p class=\"kv\"><b>Przebieg przerwany:</b> "
          f"{_e(result.aborted_reason)}</p>")
    a("</div>")

    # --- metryka przebiegu ---------------------------------------------------
    a("<div class=\"card\"><h3>Przedmiot i warunki badania</h3><dl class=\"meta\">")
    for label, value in _meta_rows(result, dev):
        a(f"<dt>{_e(label)}</dt><dd>{_e(value)}</dd>")
    a("</dl></div>")

    # --- do poprawy ----------------------------------------------------------
    a("<h2>Do poprawy</h2>")
    fails = result.failures
    if not fails:
        a("<p class=\"none\">Zadne wymaganie standardu nie zostalo naruszone "
          "w wykonanych kontrolach.</p>")
    for r in fails:
        a(_finding(r, "finding"))

    # --- do rozwazenia -------------------------------------------------------
    a("<h2>Do rozwazenia</h2>")
    warns = result.warnings
    if not warns:
        a("<p class=\"none\">Brak zastrzezen.</p>")
    for r in warns:
        a(_finding(r, "finding warn"))

    # --- czasy ---------------------------------------------------------------
    a("<h2>Czasy</h2>")
    a("<p class=\"kv\">Standard nie okresla dopuszczalnych czasow odpowiedzi, "
      "wiec ponizsze wartosci sa <b>dana porownawcza, nie kryterium "
      "zgodnosci</b>. Sluza do zestawienia wezlow miedzy soba i kolejnych "
      "wersji firmware tego samego wezla.</p>")
    a(_measurements(result))

    # --- wszystkie kontrole --------------------------------------------------
    a("<h2>Kontrole</h2>")
    a(_checks_table(result))

    # --- poza zasiegiem ------------------------------------------------------
    a("<h2>Poza zasiegiem testu automatycznego</h2>")
    a("<p class=\"kv\">Wymagania, ktorych metoda czarnej skrzynki nie "
      "rozstrzyga. Brak pozycji FAIL w raporcie <b>nie jest</b> swiadectwem "
      "ich spelnienia — wymagaja osobnego przegladu.</p>")
    a("<table><thead><tr><th>Wymaganie</th><th>Dlaczego poza zasiegiem</th>"
      "<th>Czym sprawdzic</th></tr></thead><tbody>")
    for req, why, how in catalog.NOT_TESTABLE:
        a(f"<tr><td>{_e(req)}</td><td>{_e(why)}</td><td>{_e(how)}</td></tr>")
    a("</tbody></table>")

    # --- obraz wezla ---------------------------------------------------------
    a("<h2>Obraz wezla ustalony przez tester</h2>")
    a(_device_dump(result))

    # --- ruch ----------------------------------------------------------------
    a("<h2>Zapis ruchu</h2>")
    a(_frames(result))

    a(f"<footer>canconf {_e(result.tool_version)} &middot; warstwa wspolna "
      f"base_hash <code>{_e(result.standard_hash)}</code> &middot; profil "
      f"standardu {result.standard_profile} &middot; raport wygenerowany "
      f"{_e(result.finished)}</footer>")
    a("</div></body></html>")
    return "\n".join(parts)


# --------------------------------------------------------------------------- #
def _dev_title(dev, result) -> str:
    if dev is None or dev.device_type is None:
        return "typ nieustalony"
    name = dev.device_name or f"typ 0x{dev.device_type:04X}"
    fw = f" fw {dev.fw[0]}.{dev.fw[1]}" if dev.fw and dev.fw[0] is not None else ""
    return f"{name}{fw}"


def _meta_rows(result: RunResult, dev) -> list:
    rows = [("Adres wezla", f"0x{result.node:02X}")]
    if dev is not None:
        if dev.device_type is not None:
            rows.append(("Typ urzadzenia",
                         f"0x{dev.device_type:04X}"
                         + (f" ({dev.device_name})" if dev.device_name else
                            " — spoza rejestru")))
        if dev.profile is not None:
            rows.append(("Profil protokolu", dev.profile))
        if dev.fw and dev.fw[0] is not None:
            rows.append(("Firmware", f"{dev.fw[0]}.{dev.fw[1]}"
                                     + (f" build {dev.build_revision}"
                                        if dev.build_revision else "")))
        if dev.hw and dev.hw[0] is not None:
            rows.append(("Sprzet", f"{dev.hw[0]}.{dev.hw[1]}"))
        if dev.uid:
            rows.append(("UID egzemplarza", dev.uid.hex().upper()))
        if dev.capabilities is not None:
            rows.append(("CAPABILITIES",
                         f"0x{dev.capabilities:08X} — "
                         + (", ".join(dev.capability_names) or "brak")))
    rows += [
        ("Tor komunikacji", result.transport),
        ("Poziom ingerencji", result.options.get("poziom", result.level.name)),
        ("Standard", f"base_hash {result.standard_hash}, profil "
                     f"{result.standard_profile}"),
        ("Narzedzie", f"canconf {result.tool_version}"),
        ("Poczatek / koniec", f"{result.started} — {result.finished}"),
    ]
    for key, label in (("czas_przebiegu_s", "Czas przebiegu"),
                       ("okno_obserwacji_s", "Okno obserwacji"),
                       ("limit_oczekiwania_ms", "Limit oczekiwania"),
                       ("powtorzen_obciazenia", "Powtorzen w kontroli obciazeniowej"),
                       ("ramek_zarejestrowanych", "Ramek zarejestrowanych"),
                       ("zgody_dodatkowe", "Zgody dodatkowe"),
                       ("obnizenie_poziomu", "Uwaga")):
        if key in result.options:
            unit = {"czas_przebiegu_s": " s", "okno_obserwacji_s": " s",
                    "limit_oczekiwania_ms": " ms"}.get(key, "")
            rows.append((label, f"{result.options[key]}{unit}"))
    return rows


def _finding(r, cls: str) -> str:
    out = [f"<div class=\"{cls}\">",
           f"<h4><code>{_e(r.id)}</code> &mdash; {_e(r.title)}</h4>",
           f"<p>{_e(r.detail)}</p>"]
    if r.expected is not None or r.observed is not None:
        out.append(f"<p class=\"kv\"><b>Oczekiwano:</b> {_e(r.expected)}<br>"
                   f"<b>Zaobserwowano:</b> {_e(r.observed)}</p>")
    if r.rationale:
        out.append(f"<p class=\"why\">{_e(r.rationale)}</p>")
    if r.refs:
        out.append(f"<p class=\"refs\">{_e(' | '.join(r.refs))}</p>")
    if r.evidence:
        out.append("<details><summary>Ramki ("
                   f"{len(r.evidence)})</summary><pre>"
                   + _e("\n".join(f.format() for f in r.evidence))
                   + "</pre></details>")
    out.append("</div>")
    return "".join(out)


def _measurements(result: RunResult) -> str:
    if not result.measurements:
        return "<p class=\"none\">Brak probek czasowych w tym przebiegu.</p>"
    rows = ["<table><thead><tr><th>Pomiar</th><th>Probek</th><th>min</th>"
            "<th>mediana</th><th>p95</th><th>max</th></tr></thead><tbody>"]
    for m in result.measurements:
        rows.append(
            f"<tr><td>{_e(m.name)}</td><td>{m.n}</td>"
            f"<td>{m.min:.2f} {m.unit}</td><td>{m.median:.2f} {m.unit}</td>"
            f"<td>{m.p95:.2f} {m.unit}</td><td>{m.max:.2f} {m.unit}</td></tr>")
    rows.append("</tbody></table>")
    extra = [r for r in result.results
             if r.verdict is Verdict.INFO and r.group == "TIM"]
    for r in extra:
        rows.append(f"<p class=\"kv\"><b>{_e(r.id)}</b> {_e(r.title)}: "
                    f"{_e(r.detail)}</p>")
    return "".join(rows)


def _checks_table(result: RunResult) -> str:
    out = []
    by_group: dict = {}
    for r in result.results:
        by_group.setdefault(r.group, []).append(r)
    for group in catalog.GROUP_ORDER:
        items = by_group.get(group)
        if not items:
            continue
        counts = {v: sum(1 for r in items if r.verdict is v) for v in Verdict}
        chips = " ".join(f"<span class=\"chip c-{v.value}\">{v.value} "
                         f"{counts[v]}</span>"
                         for v in (Verdict.PASS, Verdict.FAIL, Verdict.WARN,
                                   Verdict.INFO, Verdict.SKIP) if counts[v])
        out.append(f"<h3>{_e(group)} &mdash; {_e(catalog.GROUPS[group])}</h3>")
        out.append(f"<p class=\"counts\">{chips}</p>")
        out.append("<table><thead><tr><th>Kontrola</th><th>Wynik</th>"
                   "<th>Wymaganie</th><th>Ustalenie</th></tr></thead><tbody>")
        for r in items:
            out.append(
                f"<tr class=\"r-{r.verdict.value}\">"
                f"<td class=\"id\">{_e(r.id)}</td>"
                f"<td class=\"v v-{r.verdict.value}\">{r.verdict.value}</td>"
                f"<td>{_e(r.title)}</td>"
                f"<td>{_e(r.detail)}"
                + (f"<br><span class=\"kv\">czas {r.elapsed_ms:.2f} ms</span>"
                   if r.elapsed_ms else "")
                + "</td></tr>")
        out.append("</tbody></table>")
    return "".join(out)


def _device_dump(result: RunResult) -> str:
    dev = result.device
    if dev is None:
        return "<p class=\"none\">Brak danych.</p>"
    blocks = []

    if dev.supported_opcodes:
        rows = [(k, v) for k, v in sorted(dev.supported_opcodes.items())
                if not k.startswith("_")]
        blocks.append("<h3>Komendy</h3><table><thead><tr><th>Komenda</th>"
                      "<th>Stan</th></tr></thead><tbody>"
                      + "".join(f"<tr><td class=\"id\">{_e(k)}</td>"
                                f"<td>{_e(_state(v))}</td></tr>"
                                for k, v in rows)
                      + "</tbody></table>")

    if dev.params:
        rows = "".join(
            f"<tr><td class=\"id\">0x{p['id']:02X}</td><td>{_e(p['type'])}</td>"
            f"<td>{_e(p.get('value', '-'))}</td>"
            f"<td>{'zapis ' if p['writable'] else ''}"
            f"{'nieulotny ' if p['nonvolatile'] else ''}"
            f"{'kalibracyjny' if p['calibration'] else ''}</td></tr>"
            for p in dev.params)
        blocks.append("<h3>Parametry (LIST_PARAMS)</h3><table><thead><tr>"
                      "<th>Id</th><th>Typ</th><th>Wartosc</th><th>Flagi</th>"
                      f"</tr></thead><tbody>{rows}</tbody></table>")

    if dev.sensors:
        names = {0: "PRESENT", 1: "ABSENT", 2: "FAULT", 3: "DISABLED"}
        rows = "".join(
            f"<tr><td class=\"id\">0x{s['id']:02X}</td>"
            f"<td>{_e(s.get('name') or 'spoza rejestru')}</td>"
            f"<td>{_e(names.get(s['status'], s['status']))}</td></tr>"
            for s in dev.sensors)
        blocks.append("<h3>Czujniki (LIST_SENSORS)</h3><table><thead><tr>"
                      "<th>Id</th><th>Typ</th><th>Stan</th></tr></thead>"
                      f"<tbody>{rows}</tbody></table>")

    if dev.channels:
        rows = "".join(
            f"<tr><td class=\"id\">0x{c['id']:02X}</td>"
            f"<td>{_e(c.get('name') or 'spoza rejestru')}</td>"
            f"<td>{_e(c.get('unit') or '-')}</td>"
            f"<td>{'aktywny' if c['active'] else 'nieaktywny'}</td>"
            f"<td>{dev.telemetry_seen.get(c['id'], 0)}</td></tr>"
            for c in dev.channels)
        blocks.append("<h3>Kanaly telemetrii (LIST_CHANNELS)</h3><table><thead>"
                      "<tr><th>Id</th><th>Wielkosc</th><th>Jednostka</th>"
                      "<th>Stan</th><th>Ramek w oknie</th></tr></thead>"
                      f"<tbody>{rows}</tbody></table>")

    if dev.status:
        blocks.append("<h3>Status</h3><pre>"
                      + _e(json.dumps(dev.status, indent=2))
                      + ("\n" + _e(json.dumps(dev.status_ext, indent=2))
                         if dev.status_ext else "")
                      + ("\n" + _e(json.dumps(dev.counters, indent=2))
                         if dev.counters else "")
                      + "</pre>")
    return "".join(blocks) or "<p class=\"none\">Brak danych.</p>"


def _state(value) -> str:
    return {"present": "obslugiwana", "absent": "nieobslugiwana",
            "silent": "bez odpowiedzi",
            "unknown": "niesprawdzona na tym poziomie"}.get(value, str(value))


def _frames(result: RunResult) -> str:
    if not result.frames:
        return "<p class=\"none\">Brak zarejestrowanych ramek.</p>"
    shown = result.frames[:4000]
    body = "\n".join(f.format() for f in shown)
    note = (f"<p class=\"kv\">Pokazano {len(shown)} z "
            f"{len(result.frames)} ramek.</p>" if len(shown) < len(result.frames)
            else "")
    return (f"<details><summary>Rozwin zapis ({len(result.frames)} ramek)"
            f"</summary>{note}<pre>{_e(body)}</pre></details>")
