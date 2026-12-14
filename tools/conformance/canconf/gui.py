"""
Okno programu — nakladka na to samo jadro, ktorego uzywa wiersz polecen.

GUI nie zawiera ANI JEDNEJ reguly zgodnosci. Wola `runner.run()` w watku
roboczym i pokazuje to, co przyjdzie przez wywolania zwrotne. Dzieki temu nie
ma sposobu, zeby okno i konsola rozstrzygaly cokolwiek inaczej, a raport
zapisany z okna byl inny od zapisanego z wiersza polecen.

Tkinter, bo jest w bibliotece standardowej: narzedzie serwisowe ma sie
uruchamiac na stanowisku i na Raspberry Pi bez instalowania czegokolwiek poza
python-can. Wyglad jest za to skromny i tak ma byc — cala tresc jest
w drzewie wynikow i w raporcie.
"""
from __future__ import annotations

import pathlib
import queue
import threading
import webbrowser

from . import report, runner, standard
from .context import Options
from .verdict import Level, Verdict
from .version import VERSION

COLORS = {
    Verdict.PASS: ("#1a7f4b", "#eaf6ef"),
    Verdict.FAIL: ("#b3262c", "#fbeaea"),
    Verdict.WARN: ("#8a5d04", "#fbf3e2"),
    Verdict.SKIP: ("#6b7280", "#f4f5f6"),
    Verdict.INFO: ("#1f5fa8", "#eaf1fa"),
}

# Ile wierszy tekstu miesci wiersz drzewa wynikow. Treeview ma jedna wysokosc
# wiersza dla wszystkich pozycji; dluzszy tekst konczy sie wielokropkiem,
# a pelna tresc jest w panelu szczegolow pod drzewem.
WRAP_LINES = 2


def wrap_px(text: str, font, width: int, max_lines: int) -> str:
    """Zawija tekst do szerokosci w pikselach; nadmiar konczy wielokropkiem."""
    if width < 40:
        return text
    lines: list = []
    cur = ""
    for word in text.split():
        cand = f"{cur} {word}" if cur else word
        if font.measure(cand) <= width:
            cur = cand
            continue
        if cur:
            lines.append(cur)
        cur = word
        while font.measure(cur) > width and len(cur) > 1:   # slowo za dlugie
            cut = len(cur)
            while cut > 1 and font.measure(cur[:cut]) > width:
                cut -= 1
            lines.append(cur[:cut])
            cur = cur[cut:]
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and font.measure(last + " …") > width:
            last = last[:-1]
        lines = lines[:max_lines - 1] + [last.rstrip() + " …"]
    return "\n".join(lines)


ALLOW_FLAGS = [
    ("allow_clear_counters", "CLEAR_COUNTERS — zerowanie licznikow", Level.WRITE),
    ("allow_self_test", "SELF_TEST — autotest, moze wstrzymac pomiary", Level.WRITE),
    ("allow_load_defaults",
     "LOAD_DEFAULTS — sonda; na wezle niezgodnym UTRATA KALIBRACJI", Level.WRITE),
    ("allow_save_config", "SAVE_CONFIG — zapis do pamieci nieulotnej", Level.FULL),
    ("allow_set_time", "SET_TIME / SET_TIME_SYNC — zegar; sync to ROZGLOSZENIE",
     Level.FULL),
    ("allow_reset", "RESET — wykonanie resetu wezla", Level.FULL),
    ("allow_retired", "opcode'y wycofane i z zakresu bootloadera", Level.FULL),
]

LEVELS = [("passive", Level.PASSIVE), ("readonly", Level.READONLY),
          ("write", Level.WRITE), ("full", Level.FULL)]


class App:
    def __init__(self, root, args=None):
        import tkinter as tk
        from tkinter import ttk

        self.tk, self.ttk = tk, ttk
        self.root = root
        self.std = standard.load()
        self.q: queue.Queue = queue.Queue()
        self.worker: threading.Thread | None = None
        self.stop_flag = threading.Event()
        self.result = None
        self.results_by_iid: dict = {}
        self.group_nodes: dict = {}
        self.written: dict = {}

        root.title(f"Tester zgodnosci CanBusCommon {VERSION}")
        root.geometry("1180x760")
        root.minsize(900, 600)

        self._build_top(args)
        # Pasek stanu przed panelem i przypiety do dolu: przy oknie nizszym niz
        # zadane Tk przycina ostatnio pakowany element, a ma nim byc panel.
        self._build_status()
        self._build_body()
        self._poll()

    # ------------------------------------------------------------ interfejs --
    def _build_top(self, args):
        tk, ttk = self.tk, self.ttk
        bar = ttk.Frame(self.root, padding=(10, 8))
        bar.pack(fill="x")

        ttk.Label(bar, text="Tor:").grid(row=0, column=0, sticky="w")
        self.v_transport = tk.StringVar(value=getattr(args, "transport", "slcan")
                                        or "slcan")
        tr = ttk.Combobox(bar, textvariable=self.v_transport, width=8,
                          state="readonly", values=["slcan", "sim", "replay"])
        tr.grid(row=0, column=1, padx=(4, 12))
        tr.bind("<<ComboboxSelected>>", lambda _e: self._sync_transport())

        ttk.Label(bar, text="Port:").grid(row=0, column=2, sticky="w")
        self.v_port = tk.StringVar(value=getattr(args, "port", "") or "")
        self.cb_port = ttk.Combobox(bar, textvariable=self.v_port, width=22)
        self.cb_port.grid(row=0, column=3, padx=(4, 4))
        ttk.Button(bar, text="Odswiez", width=9,
                   command=self._refresh_ports).grid(row=0, column=4, padx=(0, 12))

        ttk.Label(bar, text="Predkosc:").grid(row=0, column=5, sticky="w")
        self.v_bitrate = tk.StringVar(value=str(getattr(args, "bitrate", 500000)
                                                or 500000))
        from .transports.slcan import NAMED_BITRATES
        ttk.Combobox(bar, textvariable=self.v_bitrate, width=9, state="readonly",
                     values=[str(b) for b in NAMED_BITRATES]).grid(
            row=0, column=6, padx=(4, 12))

        ttk.Label(bar, text="Wezel:").grid(row=0, column=7, sticky="w")
        node = getattr(args, "node", None)
        self.v_node = tk.StringVar(value=f"0x{node:02X}" if node else "0x01")
        ttk.Entry(bar, textvariable=self.v_node, width=7).grid(row=0, column=8,
                                                               padx=(4, 4))
        ttk.Button(bar, text="Szukaj wezlow", command=self._scan).grid(
            row=0, column=9, padx=(0, 12))

        # --- wiersz drugi: poziom i ustawienia ------------------------------
        row2 = ttk.Frame(self.root, padding=(10, 0, 10, 8))
        row2.pack(fill="x")
        ttk.Label(row2, text="Zakres:").pack(side="left")
        self.v_level = tk.StringVar(value="readonly")
        for name, _lv in LEVELS:
            ttk.Radiobutton(row2, text=name, value=name,
                            variable=self.v_level,
                            command=self._sync_allow).pack(side="left", padx=2)

        ttk.Label(row2, text="   Obserwacja [s]:").pack(side="left")
        self.v_observe = tk.StringVar(value="30")
        ttk.Entry(row2, textvariable=self.v_observe, width=5).pack(side="left")
        ttk.Label(row2, text="   Limit [ms]:").pack(side="left")
        self.v_timeout = tk.StringVar(value="500")
        ttk.Entry(row2, textvariable=self.v_timeout, width=6).pack(side="left")
        ttk.Label(row2, text="   Obciazenie:").pack(side="left")
        self.v_stress = tk.StringVar(value="20")
        ttk.Entry(row2, textvariable=self.v_stress, width=5).pack(side="left")

        self.btn_start = ttk.Button(row2, text="Start", command=self._start)
        self.btn_start.pack(side="right")
        self.btn_stop = ttk.Button(row2, text="Zatrzymaj", command=self._stop,
                                   state="disabled")
        self.btn_stop.pack(side="right", padx=(0, 6))

        # --- zgody -----------------------------------------------------------
        self.allow_box = ttk.LabelFrame(
            self.root, padding=(10, 6),
            text="Zgody na operacje o skutkach nieodwracalnych "
                 "(kazda osobno, poziom sam nie wystarcza)")
        self.allow_box.pack(fill="x", padx=10, pady=(0, 8))
        self.v_allow = {}
        for i, (key, label, need) in enumerate(ALLOW_FLAGS):
            var = tk.BooleanVar(value=False)
            cb = ttk.Checkbutton(self.allow_box, text=label, variable=var)
            cb.grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 18))
            self.v_allow[key] = (var, cb, need)
        self._sync_allow()
        self._sync_transport()
        self._refresh_ports()

    def _build_body(self):
        ttk = self.ttk
        pane = ttk.PanedWindow(self.root, orient="vertical")
        pane.pack(fill="both", expand=True, padx=10)

        top = ttk.Frame(pane)
        from tkinter import font as tkfont
        self.tree_font = tkfont.nametofont("TkDefaultFont")
        style = ttk.Style()
        style.configure("Wyniki.Treeview",
                        rowheight=self.tree_font.metrics("linespace")
                        * WRAP_LINES + 6)
        self.tree = ttk.Treeview(top, columns=("verdict", "detail"),
                                 show="tree headings", height=10,
                                 style="Wyniki.Treeview")
        self.tree.heading("#0", text="Kontrola")
        self.tree.heading("verdict", text="Wynik")
        self.tree.heading("detail", text="Ustalenie")
        self.tree.column("#0", width=420, stretch=False)
        self.tree.column("verdict", width=70, anchor="center", stretch=False)
        self.tree.column("detail", width=620)
        sb = ttk.Scrollbar(top, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        for v, (fg, bg) in COLORS.items():
            self.tree.tag_configure(v.value, foreground=fg, background=bg)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        # Zmiana szerokosci okna albo kolumny: ponowne zawiniecie tekstu.
        self._rewrap_job = None
        self.tree.bind("<Configure>", lambda _e: self._schedule_rewrap())
        self.tree.bind("<ButtonRelease-1>", lambda _e: self._schedule_rewrap())
        pane.add(top, weight=3)

        bottom = ttk.Frame(pane)
        self.detail = self.tk.Text(bottom, height=10, wrap="word",
                                   font=("Consolas", 9))
        db = ttk.Scrollbar(bottom, orient="vertical", command=self.detail.yview)
        self.detail.configure(yscrollcommand=db.set, state="disabled")
        self.detail.pack(side="left", fill="both", expand=True)
        db.pack(side="right", fill="y")
        pane.add(bottom, weight=1)

    def _build_status(self):
        ttk = self.ttk
        bar = ttk.Frame(self.root, padding=(10, 6))
        bar.pack(side="bottom", fill="x")
        self.v_status = self.tk.StringVar(
            value=f"standard base_hash {self.std.base_hash}, profil "
                  f"{self.std.profile_version} — gotowy")
        ttk.Label(bar, textvariable=self.v_status).pack(side="left")
        self.btn_open = ttk.Button(bar, text="Otworz raport", state="disabled",
                                   command=self._open_report)
        self.btn_open.pack(side="right")
        self.btn_save = ttk.Button(bar, text="Zapisz raport", state="disabled",
                                   command=self._save_report)
        self.btn_save.pack(side="right", padx=(0, 6))

    # ------------------------------------------------------------- pomocne --
    def _sync_transport(self):
        kind = self.v_transport.get()
        state = "normal" if kind == "slcan" else "disabled"
        self.cb_port.configure(state=state)

    def _sync_allow(self):
        level = dict(LEVELS)[self.v_level.get()]
        for _key, (var, cb, need) in self.v_allow.items():
            if level >= need:
                cb.state(["!disabled"])
            else:
                var.set(False)
                cb.state(["disabled"])

    def _refresh_ports(self):
        if self.v_transport.get() != "slcan":
            return
        try:
            from .transports.slcan import list_ports
            ports = list_ports()
        except Exception:
            ports = []
        self.cb_port["values"] = [p for p, _d in ports]
        if ports and not self.v_port.get():
            self.v_port.set(ports[0][0])

    def _options(self) -> Options:
        def num(var, default, scale=1.0):
            try:
                return type(default)(float(var.get()) * scale)
            except (ValueError, TypeError):
                return default

        opts = Options(
            observe_s=num(self.v_observe, 30.0),
            timeout_s=num(self.v_timeout, 500.0) / 1000.0,
            stress_repeats=int(num(self.v_stress, 20.0)),
        )
        for key, (var, _cb, _need) in self.v_allow.items():
            setattr(opts, key, bool(var.get()))
        return opts

    def _open(self):
        from . import transports
        kind = self.v_transport.get()
        if kind == "slcan":
            if not self.v_port.get():
                raise SystemExit("Wybierz port adaptera.")
            return transports.open_transport(
                "slcan", self.std, channel=self.v_port.get(),
                bitrate=int(self.v_bitrate.get()))
        if kind == "replay":
            from tkinter import filedialog
            path = filedialog.askopenfilename(
                title="Wybierz zapis ruchu",
                filetypes=[("Zapisy CAN", "*.asc *.blf *.log *.csv *.trc *.txt"),
                           ("Wszystkie", "*.*")])
            if not path:
                raise SystemExit("Nie wybrano pliku zapisu.")
            return transports.open_transport("replay", self.std, path=path)
        return transports.open_transport("sim", self.std,
                                         node=self._node())

    def _node(self) -> int:
        try:
            return int(self.v_node.get(), 0)
        except ValueError:
            return 0x01

    # -------------------------------------------------------------- dzialanie --
    def _start(self):
        if self.worker and self.worker.is_alive():
            return
        self.tree.delete(*self.tree.get_children())
        self.results_by_iid.clear()
        self.group_nodes.clear()
        self.written = {}
        self.result = None
        self.stop_flag.clear()
        self.btn_start.state(["disabled"])
        self.btn_stop.state(["!disabled"])
        self.btn_save.state(["disabled"])
        self.btn_open.state(["disabled"])

        level = dict(LEVELS)[self.v_level.get()]
        options = self._options()
        node = self._node()

        def work():
            try:
                transport = self._open()
            except SystemExit as exc:
                self.q.put(("error", str(exc)))
                return
            except Exception as exc:                          # noqa: BLE001
                self.q.put(("error", str(exc)))
                return
            self.q.put(("status", f"tor: {transport.description}"))
            try:
                res = runner.run(
                    transport, node, self.std, level, options,
                    on_suite=lambda t, i, n: self.q.put(("suite", (t, i, n))),
                    on_result=lambda r: self.q.put(("result", r)),
                    on_phase=lambda t: self.q.put(("status", t)),
                    should_stop=self.stop_flag.is_set)
                self.q.put(("done", res))
            except Exception as exc:                          # noqa: BLE001
                self.q.put(("error", f"{type(exc).__name__}: {exc}"))

        self.worker = threading.Thread(target=work, daemon=True,
                                       name="canconf-run")
        self.worker.start()

    def _stop(self):
        self.stop_flag.set()
        self.v_status.set("przerywanie...")

    def _poll(self):
        try:
            while True:
                kind, payload = self.q.get_nowait()
                if kind == "suite":
                    title, i, n = payload
                    self.v_status.set(f"[{i}/{n}] {title}")
                elif kind == "status":
                    self.v_status.set(payload)
                elif kind == "result":
                    self._add(payload)
                elif kind == "done":
                    self._finish(payload)
                elif kind == "error":
                    self._error(payload)
        except queue.Empty:
            pass
        self.root.after(80, self._poll)

    def _add(self, r):
        from . import catalog
        if r.group not in self.group_nodes:
            self.group_nodes[r.group] = self.tree.insert(
                "", "end",
                text=f"{r.group} — {catalog.GROUPS.get(r.group, r.group)}",
                open=True)
        iid = self.tree.insert(self.group_nodes[r.group], "end",
                               tags=(r.verdict.value,))
        self.results_by_iid[iid] = r
        self._wrap_item(iid, r)
        if r.verdict in (Verdict.FAIL, Verdict.WARN):
            self.tree.see(iid)

    def _wrap_item(self, iid, r):
        # Kolumna drzewa ma wciecie poziomu i ikone rozwijania (~40 px).
        w_name = int(self.tree.column("#0", "width")) - 44
        w_detail = int(self.tree.column("detail", "width")) - 12
        self.tree.item(iid,
                       text=wrap_px(f"{r.id}  {r.title}", self.tree_font,
                                    w_name, WRAP_LINES),
                       values=(r.verdict.value,
                               wrap_px(r.detail or "", self.tree_font,
                                       w_detail, WRAP_LINES)))

    def _schedule_rewrap(self):
        if self._rewrap_job is not None:
            self.root.after_cancel(self._rewrap_job)
        self._rewrap_job = self.root.after(120, self._rewrap_all)

    def _rewrap_all(self):
        self._rewrap_job = None
        for iid, r in self.results_by_iid.items():
            self._wrap_item(iid, r)

    def _on_select(self, _event):
        sel = self.tree.selection()
        r = self.results_by_iid.get(sel[0]) if sel else None
        self.detail.configure(state="normal")
        self.detail.delete("1.0", "end")
        if r is not None:
            lines = [f"{r.id}  [{r.verdict.value}]  {r.title}",
                     f"poziom: {r.level.name.lower()}", ""]
            if r.detail:
                lines += [r.detail, ""]
            if r.expected is not None:
                lines.append(f"oczekiwano   : {r.expected}")
            if r.observed is not None:
                lines.append(f"zaobserwowano: {r.observed}")
            if r.elapsed_ms:
                lines.append(f"czas         : {r.elapsed_ms:.2f} ms")
            if r.rationale:
                lines += ["", "Dlaczego ta kontrola istnieje:", r.rationale]
            if r.refs:
                lines += ["", "Zrodlo wymagania: " + " | ".join(r.refs)]
            if r.evidence:
                lines += ["", f"Ramki ({len(r.evidence)}):"]
                lines += [f.format() for f in r.evidence]
            self.detail.insert("1.0", "\n".join(lines))
        self.detail.configure(state="disabled")

    def _finish(self, res):
        self.result = res
        self.btn_start.state(["!disabled"])
        self.btn_stop.state(["disabled"])
        self.btn_save.state(["!disabled"])
        counts = "  ".join(f"{v.value} {res.count(v)}" for v in Verdict
                           if res.count(v))
        self.v_status.set(f"{res.conclusion}   {counts}")

    def _error(self, message):
        from tkinter import messagebox
        self.btn_start.state(["!disabled"])
        self.btn_stop.state(["disabled"])
        self.v_status.set("blad")
        messagebox.showerror("Nie udalo sie wykonac przebiegu", message)

    def _save_report(self):
        if self.result is None:
            return
        from tkinter import filedialog, messagebox
        folder = filedialog.askdirectory(title="Katalog raportow")
        if not folder:
            return
        self.written = report.write_all(self.result, folder)
        self.btn_open.state(["!disabled"])
        messagebox.showinfo(
            "Raport zapisany",
            "\n".join(str(p) for p in self.written.values()))

    def _open_report(self):
        if self.written.get("html"):
            webbrowser.open(pathlib.Path(self.written["html"]).as_uri())

    def _scan(self):
        from tkinter import messagebox
        from .session import Session
        try:
            transport = self._open()
        except Exception as exc:                              # noqa: BLE001
            messagebox.showerror("Nie udalo sie otworzyc toru", str(exc))
            return
        found = []
        session = Session(transport, 1, self.std, timeout=0.15)
        try:
            for node in range(0x01, 0x40):
                ex = session.request(self.std.opcode("PING"), node=node,
                                     timeout=0.15)
                if ex.status is not None:
                    found.append(node)
        finally:
            session.close()
        if not found:
            messagebox.showwarning(
                "Przemiatanie", "Nie znaleziono zadnego wezla w zakresie "
                                "0x01-0x3F. Sprawdz predkosc magistrali, "
                                "terminacje i zasilanie.")
            return
        self.v_node.set(f"0x{found[0]:02X}")
        messagebox.showinfo(
            "Przemiatanie",
            "Odpowiedzialy adresy: "
            + ", ".join(f"0x{n:02X}" for n in found)
            + f"\n\nUstawiono 0x{found[0]:02X}.")


def main(args=None) -> int:
    try:
        import tkinter as tk
    except ImportError:
        print("Okno programu wymaga biblioteki tkinter.\n"
              "Na Debianie i Raspberry Pi OS: sudo apt install python3-tk\n"
              "Wiersz polecen dziala bez niej: canconf run --help")
        return 2
    root = tk.Tk()
    try:
        from tkinter import ttk
        ttk.Style().theme_use("vista" if "vista" in ttk.Style().theme_names()
                              else "clam")
    except Exception:
        pass
    App(root, args)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
