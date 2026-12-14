"""
Wezel wzorcowy — implementacja odniesienia wraz z wstrzykiwaniem usterek.

Istnieje z tego samego powodu, dla ktorego w tym repozytorium istnieje
`tools/test_validator.py`: NARZEDZIE, KTOREGO NIKT NIE WIDZIAL ODRZUCAJACEGO
BLEDNE WEJSCIE, ZAWSZE PRZEPUSZCZA. Tester zgodnosci bez wezla, o ktorym z gory
wiadomo, ze jest niezgodny, nie daje podstaw do wiary w jego zielony raport.

Dwie role:

  * wzorzec — wezel zgodny ze standardem, na ktorym caly przebieg musi
    zakonczyc sie werdyktem ZGODNY. Pozwala takze uruchomic i poznac tester bez
    podlaczania sprzetu;
  * makieta usterki — ten sam wezel z jedna wstrzyknieta niezgodnoscia.
    Selftest sprawdza, ze przebieg konczy sie werdyktem NIEZGODNY i ZE WSKAZANA
    ZOSTALA WLASCIWA KONTROLA. Wykrycie "przy okazji" innej reguly jest
    raportowane osobno, bo oznacza regule potencjalnie martwa.

Wezel jest budowany z tych samych rejestrow co tester — czujniki, wielkosci
i typ urzadzenia pochodza z YAML-a, nie sa tu wpisane.
"""
from __future__ import annotations

import struct
import threading
import time

from ..standard import Codec, Frame, Standard, VirtualBus

# --------------------------------------------------------------------------- #
#  Katalog usterek do wstrzykniecia
# --------------------------------------------------------------------------- #
#  Klucz -> (opis, identyfikator kontroli, ktora MA to wykryc)
# --------------------------------------------------------------------------- #
# Warunki, ktore NIE sa usterka testowanego wezla — test wlasny wymaga dla
# nich werdyktu ZGODNY (brak falszywego alarmu).
CONDITIONS = {
    "tlm_backlog":    "zaleglosci telemetrii sprzed sesji (wezel byl sam na "
                      "magistrali, ADR 0013)",
    "tlm_drift":      "wielkosc zmienna w czasie: kazdy pomiar inny, READ_AVG "
                      "zwraca ostatni wynik (zgloszenie CanGeigerProbe, CHN-005)",
}

FAULTS = {
    "info_short":     ("GET_INFO zwraca 21 B zamiast 28 B", "ID-003"),
    "info_unstable":  ("bufor ramki identyfikacyjnej niewyzerowany", "ID-010"),
    "info_node":      ("pole NODE nie zgadza sie z adresem", "ID-006"),
    "info_uid_zero":  ("UID wypelniony zerami", "ID-009"),
    "device_type":    ("DEVICE_TYPE spoza rejestru", "ID-007"),
    "caps_mismatch":  ("GET_CAPABILITIES inne niz w GET_INFO", "CAP-002"),
    "caps_lie":       ("zgloszone SELF_TEST, komenda nieobslugiwana", "CAP-010"),
    "caps_silent":    ("GET_COUNTERS dziala, capability niezgloszone", "CAP-011"),
    "status_len":     ("GET_STATUS zwraca 6 B zamiast 7 B", "CMD-005"),
    "status_incoh":   ("NHEALTHY niezgodne z bitmapa PRESENT", "CMD-006"),
    "unknown_ok":     ("nieznany opcode zwraca OK zamiast ERR_UNKNOWN_CMD", "CMD-008"),
    "tx_dropped":     ("licznik ramek porzuconych przy nadawaniu niezerowy", "CMD-013"),
    "param_range":    ("TELEMETRY_PERIOD poza zakresem standardu", "PAR-008"),
    "param_type":     ("TELEMETRY_PERIOD zgloszony jako u8", "PAR-004"),
    "param_synth":    ("TELEMETRY_SYNTH ustawiony na 1", "PAR-011"),
    "cal_date_missing": ("zgloszone CAL_POINT bez parametru CAL_DATE", "CAL-001"),
    "cal_lock_ignored": ("CAL_POINT przyjety mimo CAL_LOCK = 1", "CAL-002"),
    "cal_order":      ("CAL_POINT sprawdza CAL_LOCK przed ARG — nieznana "
                       "wielkosc dostaje ERR_READONLY", "CAL-003"),
    "u32_signed":     ("granice u32 > INT32_MAX porownywane ze znakiem — "
                       "kazdy zapis odrzucony", "WR-010"),
    "sensor_id":      ("LIST_SENSORS podaje czujnik spoza rejestru", "SEN-002"),
    "sensor_bitmap":  ("bitmapa PRESENT niezgodna z LIST_SENSORS", "SEN-004"),
    "sensor_qty":     ("READ_SENSOR zwraca wielkosc spoza rejestru", "SEN-006"),
    "channel_id":     ("LIST_CHANNELS podaje kanal spoza rejestru", "CHN-002"),
    "no_guard":       ("RESET wykonywany bez bajtu zabezpieczajacego", "ERR-001"),
    "guard_weak":     ("RESET przyjmuje dowolny bajt zabezpieczajacy", "ERR-002"),
    "drop_segment":   ("transfer gubi segment pod obciazeniem", "STR-006"),
    "unordered":      ("segmenty nadawane w kolejnosci innej niz zgloszenia", "STR-005"),
    "two_last":       ("dwa segmenty oznaczone jako ostatni", "STR-002"),
    "answer_foreign": ("wezel odpowiada na cudzy adres", "ADR-001"),
    "tlm_channel":    ("telemetria na kanale spoza rejestru", "TLM-002"),
    "tlm_seq":        ("licznik sekwencji indeksowany id wielkosci", "TLM-005"),
    "tlm_dlc":        ("ladunek telemetrii krotszy niz 8 B", "TLM-004"),
    "tlm_silent":     ("brak telemetrii mimo zgloszonego capability", "TLM-001"),
    "event_retired":  ("nadawane zdarzenie o kodzie wycofanym", "EVT-001"),
    "event_len":      ("ladunek HEARTBEAT krotszy niz opisany", "EVT-004"),
    "no_heartbeat":   ("brak HEARTBEAT mimo zadeklarowanego okresu", "EVT-005"),
    # --- usterki odpowiadajace zgloszeniom z badania MPSWP ------------------
    "read_avg_tlm":   ("READ_AVG odsyla caly ladunek telemetrii zamiast "
                       "ukladu read_avg_layout", "CHN-003"),
    "read_avg_shift": ("READ_AVG zwraca wartosc pod zlym offsetem", "CHN-005"),
    "not_ready_code": ("czujnik bez odczytu zwraca ERR_SENSOR_FAULT zamiast "
                       "ERR_NOT_READY", "SEN-005"),
    "record_split":   ("segmenty rozcinaja rekord na granicy ramki", "STR-008"),
    # --- wspolna os czasu (rewizja 2.1, ADR 0007) --------------------------
    "status_ext_short": ("GET_STATUS_EXT w ukladzie sprzed rewizji 2.1 (10 B)",
                         "CMD-010"),
    "time_source_incoh": ("nowe pola statusu wyzerowane mimo braku "
                          "synchronizacji", "CMD-016"),
    "sync_arg":       ("wzorzec czasu nadaje SET_TIME_SYNC z ARG 0 zamiast "
                       "wlasnego adresu", "SYN-001"),
    "sync_len":       ("wzorzec czasu nadaje SET_TIME_SYNC w ukladzie 6 B",
                       "SYN-002"),
    "sync_undeclared": ("wezel nadaje czas, nie deklarujac TIME_SOURCE",
                        "SYN-003"),
    "followup_seq":   ("TIME_FOLLOW_UP z SEQ innym niz poprzedzajace TIME_SYNC",
                       "SYN-004"),
}


class ReferenceNode:
    """Wezel odpowiadajacy na warstwe uniwersalna, z opcjonalna usterka."""

    def __init__(self, std: Standard, node: int = 0x01, fault: str | None = None,
                 telemetry_period_ms: int = 300, heartbeat_period_ms: int = 1000):
        if fault is not None and fault not in FAULTS and fault not in CONDITIONS:
            raise SystemExit(f"Nieznana usterka '{fault}'. Dostepne: "
                             f"{', '.join(sorted(FAULTS))}")
        self.std = std
        self.p = std.proto
        self.codec = Codec(std.proto)
        self.node = node
        self.fault = fault

        q = std.common.quantities
        s = std.common.sensors
        # Czujniki i kanaly wziete z rejestru globalnego — tak jak zrobilby to
        # prawdziwy wezel przez generator.
        # PCF8574 jest OBECNY, ale rejestr opisuje go jako "nie mierzy, zrodlo
        # przerwan" (puste 'provides'). READ_SENSOR musi na nim odpowiedziec
        # ERR_NOT_READY, a nie strumieniem — droga dopisana do standardu po
        # zgloszeniu Z3.
        self.sensors = [(int(s["STS31_CPU"]["id"]), 0),      # PRESENT
                        (int(s["MCU"]["id"]), 0),
                        (int(s["PCF8574"]["id"]), 0),        # PRESENT, bez odczytow
                        (int(s["SHT45"]["id"]), 1)]          # ABSENT
        self.channels = [int(q["TEMP"]["id"]), int(q["MCU_TEMP"]["id"]),
                         int(q["VDDA"]["id"]), int(q["VBAT"]["id"])]
        self.sensor_qty = {
            int(s["STS31_CPU"]["id"]): [int(q["TEMP"]["id"])],
            int(s["MCU"]["id"]): [int(q["MCU_TEMP"]["id"]), int(q["VDDA"]["id"]),
                                  int(q["VBAT"]["id"])],
        }

        self.device_type = 0x0001
        self.params = {
            0x01: [node, "u8", 0b011],                 # NODE_ID      rw nv
            0x02: [telemetry_period_ms, "u16", 0b011],  # TELEMETRY_PERIOD
            0x03: [1000, "u16", 0b011],                # MEASURE_PERIOD
            0x06: [0, "u8", 0b011],                    # TELEMETRY_SYNTH
            0x09: [1, "u8", 0b011],                    # CAL_LOCK
            0x0A: [heartbeat_period_ms, "u16", 0b011],  # HEARTBEAT_PERIOD
            # Wezel wzorcowy jest takze wzorcem czasu (rewizja 2.1). Okres 1 s,
            # zeby okno obserwacji selftestu objelo kilka rozgloszen.
            0x0B: [1, "u16", 0b011],                   # TIME_SYNC_PERIOD [s]
            0x0C: [600, "u16", 0b011],                 # TIME_HOLDOVER [s]
            0x10: [2500, "u16", 0b111],                # device-specific, kalibracyjny
            # device-specific u32 z granica > INT32_MAX (jak ALARM_DOSE
            # CanGeigerProbe) — pole int32_t tablicy C ma tu wzorzec ujemny.
            0x11: [100_000, "u32", 0b011],
            # Kalibracja w wezle (rewizja 2.2): CAL_DATE uniwersalny i para
            # wspolczynnikow toru VDDA (f32, kalibracyjne).
            0x0D: [0, "u32", 0b111],                   # CAL_DATE
            0x12: [0.0, "f32", 0b111],                 # CAL_VDDA_C0
            0x13: [1.0, "f32", 0b111],                 # CAL_VDDA_C1
        }
        if fault == "cal_date_missing":
            del self.params[0x0D]
        # Tory kalibrowane: id wielkosci -> (id C0, id C1).
        self.cal_channels = {int(q["VDDA"]["id"]): (0x12, 0x13)}
        self._cal_a: dict = {}
        # Granice parametrow urzadzenia (uniwersalne bierze ze standardu).
        self.device_ranges = {0x10: (0, 10_000), 0x11: (0, 4_000_000_000)}
        caps = ["TELEMETRY", "SENSORS", "PARAMS_NV", "RTC", "BOOTLOADER",
                "TIME_SYNC", "LIST_PARAMS", "LIST_CHANNELS", "COUNTERS",
                "SELF_TEST", "CAL_LOCK", "STATUS_EXT", "TIME_SOURCE", "CAL_POINT"]
        if fault == "caps_silent":
            caps.remove("COUNTERS")
        if fault == "sync_undeclared":
            caps.remove("TIME_SOURCE")
        self.capabilities = 0
        for name in caps:
            self.capabilities |= 1 << std.capability_bits[name]

        self.tel_period = telemetry_period_ms / 1000.0
        self.hb_period = heartbeat_period_ms / 1000.0
        self._seq = {ch: 0 for ch in self.channels}
        # Ostatnia nadana wartosc kanalu. READ_AVG zwraca WLASNIE JA, nie
        # wartosc wymyslona osobno: wezel zgodny ze standardem siega przy
        # obu drogach do tego samego zrodla (kontrola CHN-005).
        self._last_value = {ch: 2000 + i * 17 for i, ch in enumerate(self.channels)}
        self._seq_by_qty = [0] * 16          # tablica z usterki tlm_seq
        self._rx = 0
        self._tx = 0
        self._boot = time.time()
        self._transfers = 0
        self._info_reads = 0
        # Stan wspolnej osi czasu: ARG i chwila ostatniej przyjetej synchronizacji.
        self._sync_source: int | None = None
        self._sync_at = 0.0
        self._sync_seq = 0
        self._ep = None
        self._stop = threading.Event()
        self._threads: list = []

    # ------------------------------------------------------------- start --
    def start(self, endpoint) -> None:
        self._ep = endpoint
        for target in (self._serve_loop, self._telemetry_loop, self._heartbeat_loop,
                       self._time_source_loop):
            th = threading.Thread(target=target, daemon=True,
                                  name=f"refnode-{target.__name__}")
            th.start()
            self._threads.append(th)
        if self.fault != "tlm_backlog":
            # Przy zaleglosciach wezel pracuje od dawna — BOOT bylby w buforze
            # dawno porzucony, a luka nie moze byc wyjasniona restartem.
            self._emit_event(0x01, bytes([0x10, 0x31, 0, 0, 1, 0]))   # BOOT

    def stop(self) -> None:
        self._stop.set()
        for th in self._threads:
            th.join(timeout=1.0)

    # ------------------------------------------------------------- nadanie --
    def _send(self, frame: Frame) -> None:
        self._tx += 1
        if self._ep is not None:
            self._ep.send(frame)

    def _respond(self, opcode: int, arg: int, status: int, data: bytes = b"") -> None:
        self._send(self.codec.build_response(self.node, opcode, arg, status, data))

    def _stream(self, opcode: int, arg: int, payload: bytes,
                record: str | None = None) -> None:
        """Nadaje transfer segmentowany.

        Transfer zlozony z rekordow konczy segment na granicy rekordu, zgodnie
        z opisem przy stream_header w common.yaml — zaden rekord nie jest
        dzielony miedzy ramki.
        """
        self._transfers += 1
        seg_len = self.std.stream_max_payload
        if record and self.fault != "record_split":
            layout = self.std.record_layouts.get(record)
            if layout:
                seg_len = self.std.segment_fill(layout)
        segs = self.codec.stream_segments(self.node, opcode, arg, payload,
                                          seg_len=seg_len)
        if self.fault == "drop_segment" and len(segs) > 2 and self._transfers % 3 == 0:
            segs = segs[:1] + segs[2:]
        if self.fault == "unordered" and len(segs) > 2:
            segs[-2], segs[-1] = segs[-1], segs[-2]
        if self.fault == "two_last" and len(segs) > 1:
            d = bytearray(segs[0].data)
            d[0] |= self.p.STREAM_LAST
            segs[0] = Frame(segs[0].can_id, bytes(d))
        for seg in segs:
            self._send(seg)

    def _emit_event(self, code: int, data: bytes = b"", source: int = 0) -> None:
        self._send(self.codec.build_event(self.node, source, code, data))

    # -------------------------------------------------------------- petle --
    def _telemetry_loop(self) -> None:
        if self.fault == "tlm_silent":
            return
        if self.fault == "tlm_backlog":
            # Paczka starych ramek zaraz po otwarciu adaptera, potem luka
            # (ramki porzucone przy braku ACK) — jak w zgloszeniu sondy.
            for k in range(2):
                for i, ch in enumerate(self.channels):
                    payload = self.p.telemetry_pack(0x4D + k, 2000 + i * 17,
                                                    n_sensors=1, valid=True,
                                                    qual=0)
                    self._send(self.codec._frame(self.p.Func.TELEMETRY,
                                                 self.node, ch, 0, payload))
            self._seq = {ch: 0x5C for ch in self.channels}
        while not self._stop.wait(self.tel_period):
            for i, ch in enumerate(self.channels):
                if self.fault == "tlm_seq":
                    # Usterka historyczna MPCC: tablica licznikow adresowana
                    # identyfikatorem wielkosci, nie pozycja kanalu.
                    seq = self._seq_by_qty[ch % 16]
                    self._seq_by_qty[ch % 16] = (seq + 1 + (ch % 3)) & 0xFF
                else:
                    seq = self._seq[ch]
                    self._seq[ch] = (seq + 1) & 0xFF
                value = 2000 + i * 17
                if self.fault == "tlm_drift":
                    value += seq * 3          # pomiar nadawany = biezacy
                self._last_value[ch] = value
                payload = self.p.telemetry_pack(seq, value, n_sensors=1,
                                                valid=True, qual=0)
                if self.fault == "tlm_dlc":
                    payload = payload[:6]
                out = ch
                if self.fault == "tlm_channel" and i == 0:
                    out = 0xF7            # numer spoza rejestru wielkosci
                self._send(self.codec._frame(self.p.Func.TELEMETRY, self.node,
                                             out, 0, payload))

    def _heartbeat_loop(self) -> None:
        if self.fault == "no_heartbeat":
            return
        while not self._stop.wait(self.hb_period):
            up = int(time.time() - self._boot)
            # Uklad wedlug common.yaml/event_payloads.HEARTBEAT: 7 B. Wczesniejsza
            # wersja tego wezla obcinala ladunek do 6 B, a tester tego nie widzial,
            # bo sam liczyl pola zamiast bajtow — sedno zgloszenia Z2.
            flags = 0x01                                 # LSE
            if self._sync_source is not None:
                flags |= 1 << 5                          # TIME_SYNCED (2.1)
            data = struct.pack("<HBBBBB", up & 0xFFFF, 0, 0, 0, 2, flags)
            if self.fault == "event_len":
                data = data[:3]
            self._emit_event(0x07, data)
            if self.fault == "event_retired":
                self._emit_event(0x0A, b"\x01")     # kod wycofany

    def _time_source_loop(self) -> None:
        """Wzorzec czasu: SET_TIME_SYNC (ARG = wlasny adres) i para zdarzen
        synchronizacji precyzyjnej co TIME_SYNC_PERIOD sekund."""
        last = time.time()
        while not self._stop.wait(0.05):
            period = int(self.params[0x0B][0])
            if period <= 0 or time.time() - last < period:
                continue
            last = time.time()
            now = time.time()
            unix_s, ms = int(now), int((now % 1) * 1000)
            quality = 0x03                                   # FIX | PPS
            arg = 0x00 if self.fault == "sync_arg" else self.node
            payload = (unix_s.to_bytes(4, "little") + ms.to_bytes(2, "little")
                       + bytes([quality]))
            if self.fault == "sync_len":
                payload = payload[:6]
            self._send(self.codec.request(0xFF, self.std.opcode("SET_TIME_SYNC"),
                                          arg, payload))
            seq = self._sync_seq = (self._sync_seq + 1) & 0xFF
            self._emit_event(0x20, bytes([seq, quality]))     # TIME_SYNC
            fu_seq = (seq + 1) & 0xFF if self.fault == "followup_seq" else seq
            self._emit_event(0x21, bytes([fu_seq]) + unix_s.to_bytes(4, "little")
                             + (ms * 1000).to_bytes(3, "little"))   # TIME_FOLLOW_UP

    # ------------------------------------------------------------- obsluga --
    def _serve_loop(self) -> None:
        while not self._stop.is_set():
            fr = self._ep.recv(timeout=0.1) if self._ep else None
            if fr is None:
                continue
            func, node, obj, arg = self.p.id_unpack(fr.can_id)
            if func != int(self.p.Func.REQUEST):
                continue
            self._rx += 1
            mine = node in (self.node, 0xFF)
            if self.fault == "answer_foreign":
                mine = True
            if not mine:
                continue
            try:
                self._handle(obj, arg, bytes(fr.data), broadcast=(node == 0xFF))
            except Exception:                                  # pragma: no cover
                self._respond(obj, arg, 0x08)

    def _handle(self, op: int, arg: int, data: bytes, broadcast: bool) -> None:
        P, std = self.p, self.std
        name = std.opcode_name(op)

        if name == "SET_TIME_SYNC":
            # Rozgloszenie bez odpowiedzi. Od rewizji 2.1 wezel odnotowuje
            # zrodlo (ARG) i chwile synchronizacji — widac je w GET_STATUS_EXT.
            if len(data) >= int(self.std.time_sync.get("legacy_min_len", 4)):
                self._sync_source = arg
                self._sync_at = time.time()
            return
        if broadcast:
            return

        if name == "PING":
            return self._respond(op, arg, 0x00)

        if name == "GET_INFO":
            return self._stream(op, arg, self._info())

        if name == "GET_CAPABILITIES":
            caps = self.capabilities
            if self.fault == "caps_mismatch":
                caps ^= 1 << std.capability_bits["RTC"]
            return self._respond(op, arg, 0x00, struct.pack("<I", caps))

        if name == "GET_STATUS":
            return self._respond(op, arg, 0x00, self._status())

        if name == "GET_STATUS_EXT":
            up = int(time.time() - self._boot)
            err2 = (1 << 1) if self.params[0x09][0] else 0        # CAL_LOCKED
            if self._sync_source is None:
                err2 |= 1 << 2                                    # TIME_UNSYNCED
                src, age = 0xFF, 0xFFFF
            else:
                src = self._sync_source
                age = min(int(time.time() - self._sync_at), 0xFFFF)
            if self.fault == "time_source_incoh":
                src, age = 0x00, 0           # pola po regeneracji, niewypelnione
            out = struct.pack("<BBIHBB", 0, err2, up, 1, 0, 0)
            if self.fault != "status_ext_short":
                out += struct.pack("<BH", src, age)              # od rewizji 2.1
            return self._stream(op, arg, out)

        if name == "GET_COUNTERS":
            dropped = 3 if self.fault == "tx_dropped" else 0
            return self._stream(op, arg, struct.pack("<IIHHHH", self._rx, self._tx,
                                                     dropped, 0, 0, 0))

        if name == "LIST_SENSORS":
            pairs = list(self.sensors)
            if self.fault == "sensor_id":
                pairs = pairs + [(0xEE, 0)]
            return self._stream(op, arg,
                                b"".join(bytes([i, s]) for i, s in pairs),
                                record="sensor_entry")

        if name == "LIST_CHANNELS":
            chans = list(self.channels)
            if self.fault == "channel_id":
                chans = chans + [0xF9]
            return self._stream(op, arg, b"".join(bytes([c, 1]) for c in chans),
                                record="channel_entry")

        if name == "LIST_PARAMS":
            out = bytearray()
            for pid, (_v, ctype, flags) in sorted(self.params.items()):
                t = ctype
                if self.fault == "param_type" and pid == 0x02:
                    t = "u8"
                out += bytes([pid, {"u8": 0, "u16": 1, "u32": 2,
                                    "i16": 3, "i32": 4, "f32": 5}[t], flags])
            return self._stream(op, arg, bytes(out), record="param_entry")

        if name == "READ_PARAM":
            entry = self.params.get(arg)
            if entry is None:
                return self._respond(op, arg, 0x02)
            value, ctype, _f = entry
            if self.fault == "param_range" and arg == 0x02:
                value = 65_000
            if self.fault == "param_synth" and arg == 0x06:
                value = 1
            return self._respond(op, arg, 0x00, self._pack(ctype, value))

        if name == "WRITE_PARAM":
            return self._write_param(op, arg, data)

        if name == "CAL_POINT":
            return self._cal_point(op, arg, data)

        if name == "READ_AVG":
            if arg not in self.channels:
                return self._respond(op, arg, 0x02)
            value = self._last_value[arg]
            flags = 0x01 | (1 << 1)          # VALID, jedno zrodlo
            if self.fault == "read_avg_tlm":
                # Usterka historyczna obu wezlow: odsylany caly osmiobajtowy
                # ladunek telemetrii, obcinany po drodze do 7 B.
                return self._respond(op, arg, 0x00,
                                     self.p.telemetry_pack(0, value, n_sensors=1)[:7])
            if self.fault == "read_avg_shift":
                return self._respond(op, arg, 0x00,
                                     struct.pack("<iB", value, flags))
            return self._respond(op, arg, 0x00,
                                 struct.pack("<Bi", flags, value))

        if name == "READ_SENSOR":
            return self._read_sensor(op, arg)

        if name == "GET_TIME":
            t = time.localtime()
            return self._respond(op, arg, 0x00, bytes([
                t.tm_sec, t.tm_min, t.tm_hour, t.tm_mday, t.tm_mon,
                t.tm_year % 100, t.tm_wday + 1]))

        if name == "SET_TIME":
            return self._respond(op, arg, 0x00 if len(data) >= 7 else 0x02)

        if name == "SAVE_CONFIG":
            return self._respond(op, arg, 0x00)

        if name in ("RESET", "LOAD_DEFAULTS", "ENTER_BOOTLOADER"):
            return self._guarded(name, op, arg, data)

        if name == "SELF_TEST":
            if self.fault == "caps_lie":
                return self._respond(op, arg, 0x01)
            return self._respond(op, arg, 0x00, b"\x00")

        if name == "CLEAR_COUNTERS":
            self._rx = self._tx = 0
            return self._respond(op, arg, 0x00)

        # Komenda nieznana.
        return self._respond(op, arg, 0x00 if self.fault == "unknown_ok" else 0x01)

    def _guarded(self, name: str, op: int, arg: int, data: bytes) -> None:
        guard = self.std.guard_of(name)
        ok = bool(data) and data[0] == guard
        if self.fault == "no_guard" and name == "RESET":
            ok = True
        if self.fault == "guard_weak" and name == "RESET":
            ok = bool(data)
        if not ok:
            return self._respond(op, arg, 0x02)
        self._respond(op, arg, 0x00)
        if name == "RESET":
            time.sleep(0.05)
            self._boot = time.time()
            # Restart zeruje licznik sekwencji na KAZDYM kanale — tak robi
            # prawdziwy firmware i tak ma byc. Kontrola TLM-005 znosi te
            # nieciaglosc, bo poprzedza ja zdarzenie BOOT (zgloszenie Z5).
            self._seq = {ch: 0 for ch in self.channels}
            self._emit_event(0x01, bytes([0x08, 0x31, 0, 0, 2, 0]))

    def _write_param(self, op: int, arg: int, data: bytes) -> None:
        entry = self.params.get(arg)
        if entry is None or not data:
            return self._respond(op, arg, 0x02)
        value, ctype, flags = entry
        if not flags & 0b001:
            return self._respond(op, arg, 0x07)
        if flags & 0b100 and self.params[0x09][0]:          # kalibracyjny + CAL_LOCK
            return self._respond(op, arg, 0x07)
        try:
            new = self._unpack(ctype, data)
        except struct.error:
            return self._respond(op, arg, 0x02)
        std_param = self.std.universal_params.get(arg)
        if std_param and not (int(std_param["min"]) <= new <= int(std_param["max"])):
            return self._respond(op, arg, 0x03)
        if arg in self.device_ranges:
            lo, hi = self.device_ranges[arg]
            if self.fault == "u32_signed" and ctype == "u32":
                # Blad z wsc_config_set(): granice z pola int32_t porownywane
                # ze znakiem — 4000000000 staje sie -294967296.
                to_i32 = lambda v: v - (1 << 32) if v > 0x7FFFFFFF else v
                lo, hi, new_cmp = to_i32(lo), to_i32(hi), to_i32(new)
            else:
                new_cmp = new
            if not lo <= new_cmp <= hi:
                return self._respond(op, arg, 0x03)
        entry[0] = new
        self._respond(op, arg, 0x00)
        self._emit_event(0x0E, bytes([arg, 0]))             # CONFIG_CHANGED

    def _cal_point(self, op: int, arg: int, data: bytes) -> None:
        """CAL_POINT w kolejnosci kontroli normatywnej (rewizja 2.2, ADR 0010)."""
        lock = bool(self.params[0x09][0])
        if self.fault == "cal_order" and lock:
            return self._respond(op, arg, 0x07)            # lock przed ARG
        if arg not in self.cal_channels or len(data) != 5 or data[0] > 1:
            return self._respond(op, arg, 0x02)
        if lock and self.fault != "cal_lock_ignored":
            return self._respond(op, arg, 0x07)
        point = data[0]
        ref = struct.unpack_from("<i", data, 1)[0]
        x = 3300                                            # srednia nominalna, mV
        if point == 0:
            self._cal_a[arg] = (ref, x)
            return self._respond(op, arg, 0x00, struct.pack("<iH", x, 4))
        if arg not in self._cal_a:
            return self._respond(op, arg, 0x08)
        ref_a, x_a = self._cal_a.pop(arg)
        if x == x_a:
            return self._respond(op, arg, 0x03)
        c1 = (ref - ref_a) / (x - x_a)
        c0 = (ref_a - c1 * x_a) / 1000.0
        c0_id, c1_id = self.cal_channels[arg]
        self.params[c0_id][0], self.params[c1_id][0] = c0, c1
        self.params[0x0D][0] = int(time.time())
        self._respond(op, arg, 0x00, struct.pack("<iH", x, 4))
        for pid in (c1_id, c0_id, 0x0D):
            self._emit_event(0x0E, bytes([pid, 0]))

    def _read_sensor(self, op: int, arg: int) -> None:
        status = dict(self.sensors).get(arg)
        if status is None:
            return self._respond(op, arg, 0x04)
        if status == 1:
            return self._respond(op, arg, 0x04)
        qtys = list(self.sensor_qty.get(arg, []))
        if not qtys:
            # Obecny, lecz bez odczytow — ERR_NOT_READY zgodnie ze standardem.
            return self._respond(op, arg,
                                 0x05 if self.fault == "not_ready_code" else 0x08)
        if self.fault == "sensor_qty":
            qtys = qtys + [0xF5]
        out = b"".join(bytes([q]) + struct.pack("<i", 2000 + q) + b"\x00"
                       for q in qtys)
        return self._stream(op, arg, out, record="sensor_reading")

    # ------------------------------------------------------------ ladunki --
    def _info(self) -> bytes:
        dt = 0x7777 if self.fault == "device_type" else self.device_type
        node = (self.node + 1) if self.fault == "info_node" else self.node
        uid = (b"\x00" * 12 if self.fault == "info_uid_zero"
               else bytes(range(0x40, 0x4C)))
        buf = bytearray(28)
        buf[0] = self.std.proto_version
        buf[1], buf[2] = 3, 1                       # FW
        buf[3] = node
        buf[4], buf[5] = 1, 2                       # HW
        struct.pack_into("<H", buf, 6, 9)           # BUILD_REVISION
        buf[8] = 0                                  # BUILD_FLAGS
        buf[9:21] = uid
        struct.pack_into("<H", buf, 21, dt)
        buf[23] = self.std.profile_version
        struct.pack_into("<I", buf, 24, self.capabilities)
        if self.fault == "info_short":
            return bytes(buf[:21])
        if self.fault == "info_unstable":
            # Bity [7:1] pola BUILD_FLAGS nie sa zdefiniowane. Bufor
            # niewyzerowany przed wypelnieniem przenosi tam zawartosc
            # przypadkowa, rozna przy kazdym odczycie.
            self._info_reads += 1
            buf[8] = (self._info_reads << 1) & 0xFE
        return bytes(buf)

    def _status(self) -> bytes:
        present = fault_bits = 0
        for i, (_sid, st) in enumerate(self.sensors):
            if st == 0:
                present |= 1 << i
            elif st == 2:
                fault_bits |= 1 << i
        nhealthy = bin(present).count("1")
        if self.fault == "status_incoh":
            nhealthy += 3
        if self.fault == "sensor_bitmap":
            present ^= 0b111
        sys_flags = 0b0100_0110 | 0x80 if nhealthy else 0b0100_0110
        err = 0
        out = struct.pack("<BBHHB", sys_flags, err, present, fault_bits, nhealthy)
        return out[:6] if self.fault == "status_len" else out

    @staticmethod
    def _pack(ctype: str, value: int) -> bytes:
        return struct.pack("<" + {"u8": "B", "u16": "H", "u32": "I",
                                  "i16": "h", "i32": "i", "f32": "f"}[ctype],
                           value)

    @staticmethod
    def _unpack(ctype: str, data: bytes):
        fmt = "<" + {"u8": "B", "u16": "H", "u32": "I",
                     "i16": "h", "i32": "i", "f32": "f"}[ctype]
        return struct.unpack(fmt, data[:struct.calcsize(fmt)])[0]


class SimulatedTransport:
    """Magistrala wewnatrzprocesowa z jednym wezlem wzorcowym."""

    can_transmit = True

    def __init__(self, std: Standard, node: int = 0x01, fault: str | None = None,
                 **kwargs):
        self.bus = VirtualBus()
        self.node_addr = node
        self.reference = ReferenceNode(std, node=node, fault=fault, **kwargs)
        self._tester_ep = self.bus.endpoint()
        self.reference.start(self.bus.endpoint())
        self.description = ("symulator: wezel wzorcowy 0x%02X" % node
                            + (f", usterka '{fault}' ({FAULTS[fault][0]})" if fault in FAULTS
                               else f", warunek '{fault}' ({CONDITIONS[fault]})"
                               if fault else ", bez usterek"))

    def send(self, frame: Frame) -> None:
        self._tester_ep.send(frame)

    def recv(self, timeout: float | None = None) -> Frame | None:
        return self._tester_ep.recv(timeout=timeout)

    def close(self) -> None:
        self.reference.stop()
        self._tester_ep.close()
