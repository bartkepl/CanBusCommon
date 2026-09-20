"""
Runner — wykonanie przebiegu i zlozenie wyniku.

Jedyne miejsce, ktore zna kolejnosc suit i cykl zycia sesji. CLI i GUI wolaja
`run()` i dostaja ten sam `RunResult`; roznia sie wylacznie sposobem pokazania
postepu, ktory idzie przez wywolania zwrotne.

Dwie decyzje warte odnotowania:

1. Poziom ingerencji jest OBNIZANY automatycznie, gdy transport nie potrafi
   nadawac. Runner nie probuje wtedy wykonac kontroli czynnych i przewrocic sie
   na wyjatku — kazda z nich konczy sie pominieciem z podanym powodem, a raport
   jawnie mowi, ze przebieg byl pasywny.

2. Kontrola, ktora rzuci wyjatkiem, nie przerywa przebiegu. Zamienia sie
   w wynik FAIL z trescia wyjatku i przebieg idzie dalej. Uzasadnienie jest
   praktyczne: raport z pietnastu kontroli i jednym bledem narzedzia jest wart
   wiecej niz komunikat o wyjatku i zadnego raportu — zwlaszcza gdy wezel stoi
   na stanowisku podlaczony na chwile.
"""
from __future__ import annotations

import datetime
import time
import traceback

from . import catalog
from .context import Context, Options
from .session import Session
from .standard import Standard
from .suites import PASSIVE_SUITE, SUITES
from .verdict import CheckResult, Level, RunResult, Verdict
from .version import VERSION


def run(transport, node: int, std: Standard, level: Level,
        options: Options | None = None,
        on_suite=None, on_result=None, on_phase=None,
        should_stop=None) -> RunResult:
    """Wykonuje przebieg i zwraca kompletny wynik.

    on_suite(nazwa, indeks, liczba)  — rozpoczecie suity
    on_result(CheckResult)           — pojedynczy wynik
    on_phase(tekst)                  — faza bez podzialu na kontrole
    should_stop() -> bool            — przerwanie na zadanie (GUI)
    """
    options = options or Options()
    result = RunResult(
        started=datetime.datetime.now().isoformat(timespec="seconds"),
        tool_version=VERSION,
        standard_hash=std.base_hash,
        standard_profile=std.profile_version,
        transport=getattr(transport, "description", str(transport)),
        node=node,
    )

    session = Session(transport, node, std, timeout=options.timeout_s)
    effective = level
    if not session.can_transmit and level > Level.PASSIVE:
        effective = Level.PASSIVE
        result.options["obnizenie_poziomu"] = (
            f"transport nie potrafi nadawac — poziom obnizony z "
            f"'{level.name.lower()}' do 'passive'")
    result.level = effective
    result.options.update(_options_summary(options, effective))

    ctx = Context(session, std, effective, options)
    t_start = time.perf_counter()

    try:
        for i, suite in enumerate(SUITES, start=1):
            if should_stop and should_stop():
                result.aborted_reason = "przebieg przerwany na zadanie operatora"
                break
            if on_suite:
                on_suite(getattr(suite, "TITLE", suite.__name__), i, len(SUITES) + 1)
            for res in _safe_iter(ctx, suite):
                result.results.append(res)
                if on_result:
                    on_result(res)
            if (suite.__name__.endswith("identity")
                    and not ctx.device.responded and session.can_transmit):
                result.aborted_reason = (
                    f"wezel 0x{node:02X} nie odpowiada — dalsze kontrole nie "
                    f"maja podstawy")
                break

        # --- okno obserwacji ------------------------------------------------
        if not result.aborted_reason:
            elapsed = session.now_ms() / 1000.0
            remaining = max(0.0, options.observe_s - elapsed)
            if remaining > 0:
                if on_phase:
                    on_phase(f"okno obserwacji: {remaining:.0f} s "
                             f"(z {options.observe_s:.0f} s lacznie)")
                deadline = time.perf_counter() + remaining
                while time.perf_counter() < deadline:
                    if should_stop and should_stop():
                        break
                    session.sniff(0.25)

            if on_suite:
                on_suite(PASSIVE_SUITE.TITLE, len(SUITES) + 1, len(SUITES) + 1)
            for res in _safe_iter(ctx, PASSIVE_SUITE):
                result.results.append(res)
                if on_result:
                    on_result(res)
    finally:
        result.measurements = [m for m in session.measurements() if m.n]
        result.frames = list(session.frames)
        result.device = ctx.device
        result.finished = datetime.datetime.now().isoformat(timespec="seconds")
        result.options["czas_przebiegu_s"] = round(time.perf_counter() - t_start, 1)
        result.options["ramek_zarejestrowanych"] = len(session.frames)
        session.close()

    _add_unreached(ctx, result, effective)
    _sort_results(result)
    return result


def _safe_iter(ctx: Context, suite):
    """Wykonuje suite, zamieniajac wyjatek w wynik zamiast przerywac przebieg."""
    try:
        yield from suite.run(ctx)
    except Exception as exc:                                  # noqa: BLE001
        tb = traceback.format_exc(limit=3)
        chk_id = next(iter(getattr(suite, "ALL", ("CMD-003",))), "CMD-003")
        try:
            res = ctx.fail(chk_id, f"blad narzedzia w suicie "
                                   f"{suite.__name__}: {exc}")
            res.observed = tb.strip().splitlines()[-1]
            yield res
        except Exception:                                     # pragma: no cover
            pass


def _add_unreached(ctx: Context, result: RunResult, level: Level) -> None:
    """Dopisuje kontrole, ktorych przebieg w ogole nie dotknal.

    Bez tego raport z przerwanego przebiegu wygladalby na komplet: brak wpisu
    jest nie do odroznienia od kontroli, ktora nie zadzialala.
    """
    emitted = {r.id for r in result.results}
    for cid, chk in catalog.CHECKS.items():
        if cid in emitted:
            continue
        reason = ("przebieg zakonczony przed wykonaniem tej kontroli"
                  if result.aborted_reason else
                  f"kontrola wymaga poziomu '{chk.level.name.lower()}', "
                  f"przebieg wykonano na poziomie '{level.name.lower()}'"
                  if chk.level > level else
                  "kontrola nie zostala osiagnieta w tym przebiegu")
        result.results.append(CheckResult(
            id=cid, verdict=Verdict.SKIP, detail=reason,
            title=chk.title, group=chk.group, level=chk.level,
            refs=list(chk.refs), rationale=chk.rationale))


def _sort_results(result: RunResult) -> None:
    order = {g: i for i, g in enumerate(catalog.GROUP_ORDER)}
    result.results.sort(key=lambda r: (order.get(r.group, 99), r.id))


def _options_summary(options: Options, level: Level) -> dict:
    out = {
        "poziom": f"{level.name.lower()} — {level.label}",
        "okno_obserwacji_s": options.observe_s,
        "limit_oczekiwania_ms": int(options.timeout_s * 1000),
        "powtorzen_obciazenia": options.stress_repeats,
    }
    granted = [name for name, flag in (
        ("--allow-load-defaults", options.allow_load_defaults),
        ("--allow-reset", options.allow_reset),
        ("--allow-save-config", options.allow_save_config),
        ("--allow-set-time", options.allow_set_time),
        ("--allow-self-test", options.allow_self_test),
        ("--allow-clear-counters", options.allow_clear_counters),
        ("--allow-retired", options.allow_retired),
    ) if flag]
    out["zgody_dodatkowe"] = ", ".join(granted) if granted else "brak"
    return out
