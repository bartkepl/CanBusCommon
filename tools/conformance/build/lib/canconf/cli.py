"""
Wiersz polecen.

Dwa tryby wyswietlania. Na stanowisku — widok zywy: linia na suite, liczniki
aktualizowane w miejscu, kazde FAIL i WARN wypisywane natychmiast pod spodem,
zeby nie trzeba bylo czekac do konca przebiegu ani szukac w raporcie. W CI
(`--plain`, albo brak terminala) — linia na wynik i kod wyjscia.

Kod wyjscia:
    0   ZGODNY, a takze ZGODNY Z ZASTRZEZENIAMI (chyba ze --strict)
    1   NIEZGODNY
    2   NIEROZSTRZYGNIETY albo blad uruchomienia
"""
from __future__ import annotations

import argparse
import sys

from . import catalog, report, runner, standard
from .context import Options
from .verdict import Level, Verdict
from .version import VERSION

LEVELS = {"passive": Level.PASSIVE, "readonly": Level.READONLY,
          "write": Level.WRITE, "full": Level.FULL}

COLORS = {Verdict.PASS: "\033[32m", Verdict.FAIL: "\033[31;1m",
          Verdict.WARN: "\033[33m", Verdict.SKIP: "\033[90m",
          Verdict.INFO: "\033[36m"}
RESET = "\033[0m"


def _color(enabled: bool, verdict: Verdict, text: str) -> str:
    return f"{COLORS[verdict]}{text}{RESET}" if enabled else text


# --------------------------------------------------------------------------- #
#  Argumenty
# --------------------------------------------------------------------------- #
def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="canconf",
        description="Tester zgodnosci wezla ze wspolna baza protokolu "
                    "CanBusCommon. Bada wezel metoda czarnej skrzynki: nie zna "
                    "jego typu, a zakres sprawdzenia wyprowadza z warstwy "
                    "uniwersalnej i rejestrow globalnych, wczytywanych z YAML-a.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Przyklady:\n"
               "  canconf run --port COM5 --node 0x01\n"
               "  canconf run --port /dev/ttyACM0 --bitrate 250000 --node 16\n"
               "  canconf run --transport sim --fault tlm_seq\n"
               "  canconf run --transport replay --file ruch.asc --node 0x01\n"
               "  canconf scan --port COM5\n"
               "  canconf catalog --markdown > manual.md\n")
    sub = p.add_subparsers(dest="command", required=True)

    run = sub.add_parser("run", help="wykonaj przebieg testu")
    _transport_args(run)
    run.add_argument("--node", type=_num, required=False, default=None,
                     help="adres badanego wezla, np. 0x01 albo 1")
    run.add_argument("--level", choices=list(LEVELS), default="readonly",
                     help="poziom ingerencji w wezel (domyslnie readonly)")
    run.add_argument("--observe", type=float, default=30.0, metavar="S",
                     help="laczna dlugosc okna obserwacji pasywnej w sekundach "
                          "(domyslnie 30). Telemetria i zdarzenia zbierane sa "
                          "przez caly przebieg; okno tylko uzupelnia material")
    run.add_argument("--timeout", type=float, default=0.5, metavar="S",
                     help="limit oczekiwania na odpowiedz (domyslnie 0,5 s)")
    run.add_argument("--stress", type=int, default=20, metavar="N",
                     help="powtorzen transferu w kontroli obciazeniowej STR-006")
    run.add_argument("--expect-profile", type=int, default=None, metavar="N",
                     help="profil, ktorego oczekujesz. Zamienia rozpoznanie "
                          "profilu w wymaganie — przydatne, gdy wezel milczy "
                          "o swoim profilu, a wiadomo, jaki miec powinien")
    run.add_argument("--full-opcode-scan", action="store_true",
                     help="przemiata caly zakres numerow nieprzydzielonych "
                          "zamiast probki (wolniejsze)")
    run.add_argument("--probe-node", type=_num, default=None, metavar="ADR",
                     help="adres uzyty w kontroli ADR-001 (domyslnie wybierany "
                          "z puli testowej)")

    out = run.add_argument_group("raport")
    out.add_argument("--out", default="reports", metavar="KATALOG",
                     help="katalog raportow (domyslnie reports/)")
    out.add_argument("--name", default=None, metavar="NAZWA",
                     help="nazwa plikow raportu bez rozszerzenia")
    out.add_argument("--no-report", action="store_true",
                     help="nie zapisuj plikow, pokaz wynik tylko na ekranie")
    out.add_argument("--frames", action="store_true",
                     help="dolacz zapis ramek takze do raportu JSON")
    out.add_argument("--plain", action="store_true",
                     help="wyjscie bez kolorow i aktualizacji w miejscu (CI)")
    out.add_argument("--quiet", "-q", action="store_true",
                     help="tylko podsumowanie i sciezki raportow")
    out.add_argument("--strict", action="store_true",
                     help="traktuj zastrzezenia (WARN) jak niezgodnosc")

    allow = run.add_argument_group(
        "zgody na operacje o skutkach nieodwracalnych",
        "Kazda kontrola z tej grupy wymaga wlasnej zgody. Poziom --level sam "
        "z siebie nie wystarcza.")
    allow.add_argument("--allow-load-defaults", action="store_true",
                       help="sonda LOAD_DEFAULTS. Na wezle NIEZGODNYM oznacza "
                            "utrate kalibracji, ktorej zasilanie nie cofnie")
    allow.add_argument("--allow-clear-counters", action="store_true",
                       help="zerowanie licznikow diagnostycznych")
    allow.add_argument("--allow-self-test", action="store_true",
                       help="uruchomienie autotestu; moze wstrzymac pomiary")
    allow.add_argument("--allow-save-config", action="store_true",
                       help="zapis konfiguracji do pamieci nieulotnej")
    allow.add_argument("--allow-set-time", action="store_true",
                       help="ustawienie zegara. SET_TIME_SYNC jest "
                            "ROZGLOSZENIEM — dotyka kazdego wezla magistrali")
    allow.add_argument("--allow-reset", action="store_true",
                       help="wykonanie resetu wezla")
    allow.add_argument("--allow-retired", action="store_true",
                       help="wyslanie opcode'ow wycofanych i opcode'ow "
                            "z zakresu bootloadera")
    allow.add_argument("--allow-all", action="store_true",
                       help="wszystkie powyzsze poza --allow-load-defaults")

    scan = sub.add_parser("scan", help="znajdz wezly odpowiadajace na magistrali")
    _transport_args(scan)
    scan.add_argument("--first", type=_num, default=0x01)
    scan.add_argument("--last", type=_num, default=0x3F)
    scan.add_argument("--timeout", type=float, default=0.15)
    scan.add_argument("--plain", action="store_true")

    ports = sub.add_parser("ports", help="wypisz porty szeregowe w systemie")

    cat = sub.add_parser("catalog", help="wypisz katalog kontroli")
    cat.add_argument("--markdown", action="store_true",
                     help="postac do wklejenia w dokumentacje")
    cat.add_argument("--level", choices=list(LEVELS), default=None,
                     help="tylko kontrole osiagalne na tym poziomie")
    cat.add_argument("--update", metavar="PLIK", default=None,
                     help="wstaw spis kontroli w PLIK miedzy znaczniki "
                          "CANCONF:KATALOG (manual testow)")
    cat.add_argument("--check", metavar="PLIK", default=None,
                     help="sprawdz, czy spis w PLIKU jest aktualny wobec "
                          "catalog.py; kod wyjscia 1 gdy nie (CI)")

    gui = sub.add_parser("gui", help="uruchom okno programu")
    _transport_args(gui)
    gui.add_argument("--node", type=_num, default=None)

    st = sub.add_parser("selftest", help="sprawdz, czy tester wykrywa "
                                         "niezgodnosc (wezel wzorcowy)")
    st.add_argument("--observe", type=float, default=4.0)
    st.add_argument("--fault", default=None,
                    help="tylko ta jedna usterka")
    st.add_argument("--plain", action="store_true")
    return p


def _transport_args(p: argparse.ArgumentParser) -> None:
    g = p.add_argument_group("tor komunikacji")
    g.add_argument("--transport", choices=["slcan", "replay", "sim"],
                   default="slcan", help="rodzaj toru (domyslnie slcan)")
    g.add_argument("--port", "--channel", dest="port", default=None,
                   help="port adaptera slcan: COM5, /dev/ttyACM0")
    g.add_argument("--bitrate", type=int, default=500_000,
                   help="predkosc magistrali (domyslnie 500000)")
    g.add_argument("--btr", default=None,
                   help="rejestry BTR adaptera dla predkosci spoza listy "
                        "Lawicel, np. 031C")
    g.add_argument("--tty-baudrate", type=int, default=115_200,
                   help="predkosc portu szeregowego do adaptera")
    g.add_argument("--file", default=None,
                   help="plik zapisu ruchu dla --transport replay")
    g.add_argument("--speed", type=float, default=1.0,
                   help="mnoznik odtwarzania zapisu. Wartosc rozna od 1 "
                        "uniewaznia pomiary czasowe i je wylacza")
    g.add_argument("--fault", dest="sim_fault", default=None,
                   help="usterka wstrzykiwana w wezel wzorcowy "
                        "(--transport sim); lista: canconf selftest --fault ?")


def _num(text: str) -> int:
    return int(text, 0)


# --------------------------------------------------------------------------- #
#  Transport
# --------------------------------------------------------------------------- #
def _open(args, std):
    from . import transports
    kind = args.transport
    if kind == "slcan":
        if not args.port:
            raise SystemExit(
                "Podaj port adaptera: --port COM5 (Windows) albo "
                "--port /dev/ttyACM0 (Linux).\n"
                "Liste portow pokaze: canconf ports")
        return transports.open_transport(
            "slcan", std, channel=args.port, bitrate=args.bitrate,
            btr=args.btr, tty_baudrate=args.tty_baudrate)
    if kind == "replay":
        if not args.file:
            raise SystemExit("Podaj plik zapisu: --file ruch.asc")
        return transports.open_transport("replay", std, path=args.file,
                                         speed=args.speed)
    # `scan` i `ports` nie maja opcji --node, wiec siegamy po nia ostroznie.
    return transports.open_transport("sim", std,
                                     node=getattr(args, "node", None) or 0x01,
                                     fault=getattr(args, "sim_fault", None))


# --------------------------------------------------------------------------- #
#  Widok przebiegu
# --------------------------------------------------------------------------- #
class Live:
    def __init__(self, plain: bool, quiet: bool, stream=None):
        self.out = stream or sys.stdout
        self.tty = bool(getattr(self.out, "isatty", lambda: False)()) and not plain
        self.plain = plain or not self.tty
        self.quiet = quiet
        self.counts: dict = {}
        self.label = ""
        self.prefix = ""

    def suite(self, title: str, index: int, total: int) -> None:
        self._flush_line(final=True)
        self.counts = {}
        self.prefix = f"[{index}/{total}]"
        self.label = title
        if self.quiet:
            return
        if self.plain:
            print(f"{self.prefix} {title}", file=self.out, flush=True)
        else:
            self._flush_line()

    def phase(self, text: str) -> None:
        self._flush_line(final=True)
        if not self.quiet:
            print(f"        {text}", file=self.out, flush=True)

    def result(self, r) -> None:
        self.counts[r.verdict] = self.counts.get(r.verdict, 0) + 1
        if self.quiet:
            return
        if self.plain:
            if r.verdict is not Verdict.SKIP:
                line = f"{r.verdict.value:4s} {r.id}  {r.title}"
                print(line, file=self.out, flush=True)
                if r.verdict in (Verdict.FAIL, Verdict.WARN):
                    print(f"       {r.detail}", file=self.out, flush=True)
            return
        self._flush_line()
        if r.verdict in (Verdict.FAIL, Verdict.WARN):
            print(f"\r\033[K  {_color(True, r.verdict, r.verdict.value)} "
                  f"{r.id}  {r.title}", file=self.out)
            print(f"        {_wrap(r.detail, 8)}", file=self.out, flush=True)
            self._flush_line()

    def _flush_line(self, final: bool = False) -> None:
        if self.plain or self.quiet or not self.label:
            return
        bits = " ".join(
            _color(True, v, f"{v.value} {self.counts[v]}")
            for v in (Verdict.PASS, Verdict.FAIL, Verdict.WARN, Verdict.INFO,
                      Verdict.SKIP) if self.counts.get(v))
        dots = "." * max(3, 34 - len(self.label))
        print(f"\r\033[K{self.prefix} {self.label} {dots} {bits}",
              end="\n" if final else "", file=self.out, flush=True)


def _wrap(text: str, indent: int, width: int = 96) -> str:
    import textwrap
    return ("\n" + " " * indent).join(
        textwrap.wrap(text, width=width - indent) or [""])


# --------------------------------------------------------------------------- #
#  Polecenia
# --------------------------------------------------------------------------- #
def cmd_run(args) -> int:
    std = standard.load()
    if args.allow_all:
        for name in ("allow_clear_counters", "allow_self_test",
                     "allow_save_config", "allow_set_time", "allow_reset",
                     "allow_retired"):
            setattr(args, name, True)

    transport = _open(args, std)
    node = args.node
    if node is None:
        if args.transport == "sim":
            node = 0x01
        else:
            transport.close()
            raise SystemExit("Podaj adres badanego wezla: --node 0x01.\n"
                             "Wezly obecne na magistrali pokaze: canconf scan")

    skip_timing = args.transport == "replay" and args.speed != 1.0
    options = Options(
        observe_s=args.observe, timeout_s=args.timeout,
        stress_repeats=args.stress, expect_profile=args.expect_profile,
        full_opcode_scan=args.full_opcode_scan, probe_node=args.probe_node,
        skip_timing=skip_timing,
        allow_load_defaults=args.allow_load_defaults,
        allow_clear_counters=args.allow_clear_counters,
        allow_self_test=args.allow_self_test,
        allow_save_config=args.allow_save_config,
        allow_set_time=args.allow_set_time,
        allow_reset=args.allow_reset,
        allow_retired=args.allow_retired,
    )

    live = Live(args.plain, args.quiet)
    if not args.quiet:
        print(f"canconf {VERSION} — tester zgodnosci CanBusCommon")
        print(f"standard : common.yaml base_hash {std.base_hash}, profil "
              f"{std.profile_version}")
        print(f"tor      : {transport.description}")
        print(f"wezel    : 0x{node:02X}")
        print(f"zakres   : {LEVELS[args.level].name.lower()} — "
              f"{LEVELS[args.level].label}")
        print()

    result = runner.run(transport, node, std, LEVELS[args.level], options,
                        on_suite=live.suite, on_result=live.result,
                        on_phase=live.phase)
    live._flush_line(final=True)

    print()
    _summary(result, plain=live.plain)

    if not args.no_report:
        written = report.write_all(result, args.out, args.name,
                                   include_frames=args.frames)
        print()
        print("raport   : " + str(written["html"]))
        for key in ("json", "md", "frames"):
            if key in written:
                print("           " + str(written[key]))

    if result.conclusion == "NIEZGODNY":
        return 1
    if result.conclusion == "NIEROZSTRZYGNIETY":
        return 2
    if args.strict and result.count(Verdict.WARN):
        return 1
    return 0


def _summary(result, plain: bool) -> None:
    counts = " ".join(
        _color(not plain, v, f"{v.value} {result.count(v)}")
        for v in (Verdict.PASS, Verdict.FAIL, Verdict.WARN, Verdict.INFO,
                  Verdict.SKIP))
    verdict_color = {"ZGODNY": Verdict.PASS, "NIEZGODNY": Verdict.FAIL,
                     "ZGODNY Z ZASTRZEZENIAMI": Verdict.WARN,
                     "NIEROZSTRZYGNIETY": Verdict.SKIP}[result.conclusion]
    print("WYNIK: " + _color(not plain, verdict_color, result.conclusion)
          + "   " + counts)
    print("       " + _wrap(result.conclusion_note, 7))
    if result.failures:
        print()
        print("do poprawy:")
        for r in result.failures:
            print(f"  {_color(not plain, Verdict.FAIL, 'FAIL')} {r.id}  {r.title}")
    if result.warnings:
        print()
        print("do rozwazenia:")
        for r in result.warnings:
            print(f"  {_color(not plain, Verdict.WARN, 'WARN')} {r.id}  {r.title}")
    if result.measurements:
        print()
        print("czasy (mierzone, nie oceniane — standard ich nie okresla):")
        for m in result.measurements:
            print(f"  {m.name:42s} mediana {m.median:7.2f} {m.unit}  "
                  f"p95 {m.p95:7.2f}  max {m.max:7.2f}  n={m.n}")


def cmd_scan(args) -> int:
    from .session import Session
    std = standard.load()
    transport = _open(args, std)
    print(f"tor: {transport.description}")
    print(f"przemiatanie adresow 0x{args.first:02X}-0x{args.last:02X} "
          f"komenda PING...")
    found = []
    session = Session(transport, args.first, std, timeout=args.timeout)
    try:
        for node in range(args.first, args.last + 1):
            session.node = node
            ex = session.request(std.opcode("PING"), node=node,
                                 timeout=args.timeout)
            if ex.status is None:
                continue
            info = session.request(std.opcode("GET_INFO"), node=node,
                                   timeout=max(args.timeout, 0.4))
            desc = _describe(std, info.payload)
            found.append((node, desc))
            print(f"  0x{node:02X}  {desc}")
    finally:
        session.close()
    print()
    if not found:
        print("Nie znaleziono zadnego wezla. Sprawdz predkosc magistrali, "
              "terminacje i zasilanie wezlow.")
        return 2
    print(f"Znaleziono {len(found)} wezlow. Test: "
          f"canconf run --node 0x{found[0][0]:02X} ...")
    return 0


def _describe(std, payload) -> str:
    if not payload:
        return "odpowiada na PING, brak ramki identyfikacyjnej"
    import struct
    n = len(payload)
    prof = {4: 0, 21: 1, 28: 2}.get(n, "?")
    out = [f"{n} B, profil {prof}"]
    if n >= 3:
        out.append(f"fw {payload[1]}.{payload[2]}")
    if n >= 23:
        dt = struct.unpack_from("<H", payload, 21)[0]
        entry = std.device_type(dt)
        out.append(f"typ 0x{dt:04X}"
                   + (f" {entry['name']}" if entry else " (spoza rejestru)"))
    if n >= 21:
        out.append("UID " + payload[9:21].hex().upper())
    return ", ".join(out)


def cmd_ports(_args) -> int:
    from .transports.slcan import NAMED_BITRATES, list_ports
    ports = list_ports()
    if not ports:
        print("Nie wykryto portow szeregowych. Na Windowsie adapter WeAct "
              "pojawia sie jako COMx po podlaczeniu.")
        print("(Wykrywanie wymaga pakietu pyserial, instalowanego razem "
              "z python-can.)")
        return 2
    print("Porty szeregowe:")
    for dev, desc in ports:
        print(f"  {dev:12s} {desc}")
    print()
    print("Predkosci nazwane protokolu Lawicel: "
          + ", ".join(str(b) for b in NAMED_BITRATES))
    print("Inna predkosc wymaga podania rejestrow BTR opcja --btr.")
    return 0


def cmd_catalog(args) -> int:
    level = LEVELS[args.level] if args.level else None
    if args.update or args.check:
        from .manual import update_file
        return update_file(args.update or args.check, level,
                           check=bool(args.check))
    if args.markdown:
        from .manual import render_catalog_markdown
        print(render_catalog_markdown(level))
        return 0
    total = 0
    for group in catalog.GROUP_ORDER:
        items = [c for c in catalog.CHECKS.values() if c.group == group
                 and (level is None or c.level <= level)]
        if not items:
            continue
        print(f"\n{group} — {catalog.GROUPS[group]}")
        for chk in items:
            print(f"  {chk.id}  [{chk.level.name.lower():8s}] {chk.title}")
            total += 1
    print(f"\nRazem {total} kontroli"
          + (f" osiagalnych na poziomie {args.level}" if level else "")
          + ".")
    return 0


def cmd_gui(args) -> int:
    from .gui import main as gui_main
    return gui_main(args)


def cmd_selftest(args) -> int:
    from .selftest import run_selftest
    return run_selftest(observe=args.observe, only=args.fault,
                        plain=args.plain)


def _utf8_console() -> None:
    """Wymusza UTF-8 na wyjsciu.

    Konsola Windows domyslnie pracuje w stronie kodowej cp1250 albo cp852,
    ktore nie niosa mysnika ani czesci polskich znakow. Bez tego tytuly kontroli
    — te same, ktore trafiaja do manuala testow — wyswietlaja sie z krzaczkami,
    a przy niektorych stronach kodowych wypisanie ich konczy sie wyjatkiem.
    """
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass


def main(argv=None) -> int:
    _utf8_console()
    args = build_parser().parse_args(argv)
    handler = {"run": cmd_run, "scan": cmd_scan, "ports": cmd_ports,
               "catalog": cmd_catalog, "gui": cmd_gui,
               "selftest": cmd_selftest}[args.command]
    try:
        return handler(args)
    except KeyboardInterrupt:
        print("\nPrzerwane.", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
