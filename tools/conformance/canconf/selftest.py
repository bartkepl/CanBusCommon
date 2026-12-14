"""
Test wlasny testera.

Odpowiada na pytanie, ktorego raport zgodnosci sam o sobie nie zadaje:
SKAD WIADOMO, ZE TEN TESTER W OGOLE COS WYKRYWA. Narzedzie, ktorego nikt nie
widzial odrzucajacego blednego wejscia, zawsze przepuszcza — te sama zasade
realizuje w tym repozytorium `tools/test_validator.py` wobec walidatora
ekosystemu.

Przebieg:

  1. Wezel wzorcowy BEZ usterki musi zakonczyc sie werdyktem ZGODNY. Falszywy
     alarm jest tu rownie grozny jak przeoczenie: tester, ktory zglasza
     niezgodnosc na wezle poprawnym, przestaje byc czytany.
  2. Dla kazdej usterki z katalogu — przebieg musi zakonczyc sie werdyktem
     NIEZGODNY, a wsrod wynikow ujemnych musi byc TA KONTROLA, ktora za dana
     usterke odpowiada.
  3. Wykrycie przez INNA kontrole jest raportowane osobno i liczone jako
     niepowodzenie. Znaczy bowiem, ze kontrola wlasciwa jest potencjalnie
     martwa — nie ma dowodu, ze kiedykolwiek zadziala.
  4. Kontrola spojnosci katalogu: kazdy identyfikator emitowany przez suity ma
     wpis w catalog.py, a kodowanie bajtu typu parametru zgadza sie
     z generatorem.
"""
from __future__ import annotations

import re
import sys

from . import catalog, runner, standard, transports
from .context import Options
from .transports.simulated import CONDITIONS, FAULTS
from .verdict import Level, Verdict

OK, BAD = "\033[32mOK  \033[0m", "\033[31;1mBLAD\033[0m"


def run_selftest(observe: float = 4.0, only: str | None = None,
                 plain: bool = False) -> int:
    if only == "?":
        print("Usterki mozliwe do wstrzykniecia w wezel wzorcowy:\n")
        for name, (desc, check) in sorted(FAULTS.items()):
            print(f"  {name:16s} {desc}\n  {'':16s} wykrywa: {check}")
        return 0

    ok = lambda: "OK  " if plain else OK           # noqa: E731
    bad = lambda: "BLAD" if plain else BAD          # noqa: E731

    std = standard.load()
    failures = 0

    print("=" * 74)
    print("TEST WLASNY — czy tester wykrywa niezgodnosc")
    print("=" * 74)
    print(f"standard: base_hash {std.base_hash}, profil {std.profile_version}")
    print()

    # --- 1. spojnosc katalogu ------------------------------------------------
    print("Spojnosc katalogu i standardu")
    failures += _catalog_checks(ok, bad)
    print()

    opts = Options(observe_s=observe, timeout_s=0.3, stress_repeats=6,
                   allow_load_defaults=True, allow_self_test=True,
                   allow_clear_counters=True)

    # --- 2. wezel wzorcowy bez usterki --------------------------------------
    print("Wezel wzorcowy bez usterki")
    res = _run(std, None, opts)
    bad_ids = _negatives(res)
    if res.conclusion == "ZGODNY" and not bad_ids:
        print(f"  {ok()} werdykt ZGODNY, {res.count(Verdict.PASS)} kontroli "
              f"zaliczonych")
    else:
        failures += 1
        print(f"  {bad()} werdykt {res.conclusion}, wyniki ujemne: "
              f"{sorted(bad_ids)}")
        print("        Falszywy alarm na wezle poprawnym — tester przestaje "
              "byc wiarygodny.")

    # Warunki, ktore nie sa usterka wezla (np. zaleglosci sprzed sesji):
    # rowniez ZGODNY, bez falszywego alarmu.
    if not only:
        for name, desc in sorted(CONDITIONS.items()):
            res = _run(std, name, opts)
            bad_ids = _negatives(res)
            if res.conclusion == "ZGODNY" and not bad_ids:
                print(f"  {ok()} {name}: ZGODNY ({desc})")
            else:
                failures += 1
                print(f"  {bad()} {name}: werdykt {res.conclusion}, wyniki "
                      f"ujemne {sorted(bad_ids)} — falszywy alarm ({desc})")
    print()

    # --- 3. usterki wstrzykiwane --------------------------------------------
    faults = {only: FAULTS[only]} if only else FAULTS
    if only and only not in FAULTS:
        raise SystemExit(f"Nieznana usterka '{only}'. Lista: "
                         f"canconf selftest --fault ?")
    print(f"Usterki wstrzykiwane ({len(faults)})")
    hit = wrong = missed = 0
    for name, (desc, expected) in sorted(faults.items()):
        res = _run(std, name, opts)
        found = _negatives(res)
        if expected in found:
            hit += 1
            extra = sorted(found - {expected})
            note = f"  (przy okazji: {', '.join(extra)})" if extra else ""
            print(f"  {ok()} {name:16s} -> {expected}{note}")
        elif found:
            wrong += 1
            failures += 1
            print(f"  {bad()} {name:16s} -> oczekiwano {expected}, wykryly "
                  f"{sorted(found)}")
            print(f"        Kontrola {expected} nie zadzialala — jest "
                  f"potencjalnie martwa.")
        else:
            missed += 1
            failures += 1
            print(f"  {bad()} {name:16s} -> NIEWYKRYTA ({desc}), werdykt "
                  f"{res.conclusion}")
    print()

    print("=" * 74)
    print(f"Usterki: {hit} wykrytych wlasciwa kontrola, {wrong} wykrytych "
          f"inna, {missed} niewykrytych.")
    if failures:
        print(f"TEST WLASNY NIEZALICZONY — {failures} niepowodzen.")
    else:
        print("TEST WLASNY ZALICZONY.")
    print("=" * 74)
    return 1 if failures else 0


def _run(std, fault, opts):
    transport = transports.open_transport("sim", std, node=0x01, fault=fault)
    return runner.run(transport, 0x01, std, Level.WRITE, opts)


def _negatives(result) -> set:
    return {r.id for r in result.results
            if r.verdict in (Verdict.FAIL, Verdict.WARN)}


def _catalog_checks(ok, bad) -> int:
    failures = 0

    # Kazdy identyfikator emitowany przez suity musi miec wpis w katalogu.
    # Wylapane przez catalog.get() juz w czasie przebiegu, ale sprawdzamy takze
    # statycznie, zeby zglosic to bez uruchamiania calosci.
    emitted = _scan_emitted_ids()
    unknown = sorted(emitted - set(catalog.CHECKS))
    if unknown:
        failures += 1
        print(f"  {bad()} identyfikatory emitowane bez wpisu w katalogu: "
              f"{unknown}")
    else:
        print(f"  {ok()} wszystkie {len(emitted)} identyfikatorow z suit maja "
              f"wpis w katalogu")

    unused = sorted(set(catalog.CHECKS) - emitted)
    if unused:
        print(f"  {ok()} kontrole obecne w katalogu, a nieemitowane wprost "
              f"przez zadna suite: {unused}")
        print("        (dopisuje je runner jako nieosiagniete — sprawdz, czy "
              "to zamierzone)")

    # Kodowanie bajtu typu parametru bylo do 2026-09-20 powtorzone w testerze
    # jako kopia kolejnosci literalow z generate.py. Po zgloszeniu Z2 pochodzi
    # z common.yaml i generator czyta je z tego samego miejsca — sprawdzamy,
    # czy ktos nie przywrocil literalow do generatora.
    std_codes = standard.load().param_type_codes
    if std_codes:
        print(f"  {ok()} kodowanie bajtu typu parametru pochodzi z common.yaml: "
              + ", ".join(f"{v}={n}" for v, n in sorted(std_codes.items())))
    else:
        failures += 1
        print(f"  {bad()} common.yaml nie definiuje param_type_codes")

    gen = (standard.ROOT / "protocol" / "generate.py").read_text(encoding="utf-8")
    if re.search(r'enumerate\(\["U8"', gen):
        failures += 1
        print(f"  {bad()} generate.py znow wylicza typy parametru z wlasnej "
              f"listy literalow zamiast czytac common.yaml")

    # Uklady ladunkow zdarzen musza byc danymi, nie proza — to jest sedno
    # zgloszenia Z2.
    std_obj = standard.load()
    known_events = {e["name"] for e in list(std_obj.common.common["universal_events"])
                    + list(std_obj.common.common.get("common_practice_events") or [])}
    described = set(std_obj.event_payloads) | set(std_obj.events_without_payload)
    missing = sorted(known_events - described)
    if missing:
        failures += 1
        print(f"  {bad()} zdarzenia bez rozstrzygnietego ukladu ladunku: "
              f"{missing}")
    else:
        print(f"  {ok()} wszystkie {len(known_events)} zdarzen warstwy wspolnej ma "
              f"rozstrzygniety uklad ladunku "
              f"({len(std_obj.event_payloads)} z ladunkiem, "
              f"{len(std_obj.events_without_payload)} bez)")

    # Znaczenie zawartosci pola tez ma byc dana, nie proza (zgloszenie Z6).
    # Wykrywamy nawroty: opis, ktory wylicza bity albo wartosci slownie,
    # podczas gdy pole nie ma ich jako danych. Firmware musialby wtedy nazwac
    # je u siebie — czyli to samo powielenie, o poziom nizej.
    import re as _re
    prose = []
    for ev, fields in (std_obj.common.common.get("event_payloads") or {}).items():
        for f in fields:
            if isinstance(f.get("bits"), list) or f.get("values"):
                continue
            d = str(f.get("desc", ""))
            if _re.search(r"bit\s*\d|\d\s*=\s*\w", d):
                prose.append(f"{ev}.{f['name']}")
    if prose:
        failures += 1
        print(f"  {bad()} pola z wartosciami opisanymi proza zamiast danymi: "
              f"{prose}")
    else:
        enum_fields = sum(
            1 for fields in (std_obj.common.common.get("event_payloads") or {}).values()
            for f in fields if isinstance(f.get("bits"), list) or f.get("values"))
        print(f"  {ok()} {enum_fields} pol wyliczeniowych/bitmapowych ma "
              f"wartosci jako dane, zaden nie opisuje ich proza")

    # Kazda komenda o odpowiedzi rekordowej musi wskazywac istniejacy uklad.
    for opname, recname in std_obj.record_of_opcode.items():
        if recname not in std_obj.record_layouts:
            failures += 1
            print(f"  {bad()} komenda {opname} wskazuje nieistniejacy rekord "
                  f"'{recname}'")

    # Uklad odpowiedzi READ_AVG musi miescic sie w ramce RESPONSE.
    if std_obj.read_avg:
        if std_obj.read_avg["len"] <= std_obj.response_max_data:
            print(f"  {ok()} uklad READ_AVG {std_obj.read_avg['len']} B miesci "
                  f"sie w {std_obj.response_max_data} B ramki RESPONSE")
        else:
            failures += 1
            print(f"  {bad()} uklad READ_AVG {std_obj.read_avg['len']} B "
                  f"przekracza {std_obj.response_max_data} B — odpowiedz "
                  f"zostalaby cicho obcieta")

    # Kazda usterka wskazuje istniejaca kontrole.
    for name, (_desc, check) in FAULTS.items():
        if check not in catalog.CHECKS:
            failures += 1
            print(f"  {bad()} usterka '{name}' wskazuje nieistniejaca "
                  f"kontrole {check}")
    return failures


def _scan_emitted_ids() -> set:
    """Identyfikatory wystepujace w kodzie suit — bez uruchamiania ich."""
    out: set = set()
    pattern = re.compile(r'"([A-Z]{2,3}-\d{3})"')
    for path in (standard.ROOT / "tools" / "conformance" / "canconf"
                 / "suites").glob("*.py"):
        out |= set(pattern.findall(path.read_text(encoding="utf-8")))
    return out


if __name__ == "__main__":
    sys.exit(run_selftest())
