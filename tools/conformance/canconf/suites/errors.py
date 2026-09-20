"""
ERR — kody bledow i bajty zabezpieczajace.

Najdelikatniejsza suita calego testera, bo sprawdza zachowanie na granicy:
"czy wezel odmowi wykonania komendy, ktorej wykonac nie powinien". Na wezle
zgodnym ze standardem kazda z tych sond konczy sie odmowa i niczym wiecej. Na
wezle niezgodnym — wykonaniem, wiec dobor sond jest podporzadkowany temu, co
sie wtedy stanie:

    RESET               restart. Cofa sie sam, wezel wraca po sekundzie.
    ENTER_BOOTLOADER    zatrzymanie w bootloaderze. Cofa sie zdjeciem
                        i podaniem zasilania.
    LOAD_DEFAULTS       utrata kalibracji. NIE cofa sie niczym — dlatego ta
                        sonda nalezy do poziomu zapisu, a nie odczytu, mimo ze
                        formalnie jest takim samym sprawdzeniem guardu.

Po serii sond wykonywana jest kontrola domykajaca ERR-005: czy wezel nadal
odpowiada i czy w miedzyczasie nie zglosil zdarzenia BOOT. Bez niej "wszystkie
sondy odrzucone" bylo by nie do odroznienia od "wezel zresetowal sie przy
pierwszej i nie zdazyl odpowiedziec na pozostale".
"""
from __future__ import annotations

from ..context import Context
from ..verdict import Level

TITLE = "Kody bledow i bajty zabezpieczajace"

EVENT_BOOT = 0x01

GUARD_CHECKS = [
    # (id bez guardu, id ze zlym guardem, nazwa komendy, wymagana zgoda)
    ("ERR-001", "ERR-002", "RESET", None),
    ("ERR-003", "ERR-004", "ENTER_BOOTLOADER", None),
]


def run(ctx: Context):
    std = ctx.std

    gate = ctx.gate("ERR-001", Level.READONLY)
    if gate:
        for cid in ("ERR-001", "ERR-002", "ERR-003", "ERR-004", "ERR-005",
                    "ERR-006", "ERR-007", "ERR-008"):
            yield ctx.skip(cid, gate.detail)
        return

    boots_before = len(ctx.s.events_of(EVENT_BOOT))
    probed_any = False

    for cid_empty, cid_wrong, opname, _flag in GUARD_CHECKS:
        guard = std.guard_of(opname)
        if guard is None:
            for cid in (cid_empty, cid_wrong):
                yield ctx.skip(cid, f"komenda {opname} nie ma bajtu "
                                    f"zabezpieczajacego w standardzie")
            continue
        if ctx.probe(opname) == "absent":
            for cid in (cid_empty, cid_wrong):
                yield ctx.skip(cid, f"komenda {opname} nieobslugiwana przez wezel")
            continue
        probed_any = True

        ex = ctx.req(opname, note=f"{opname} bez bajtu zabezpieczajacego")
        yield ctx.verdict(
            cid_empty, ex.status == 0x02,
            ok_detail=f"odrzucone kodem ERR_BAD_PARAM",
            fail_detail=_guard_fail_text(ctx, opname, ex, "pusty ladunek"),
            expected="ERR_BAD_PARAM (0x02)",
            observed=ctx.status_text(ex) if ex.answered else ex.describe(),
            evidence=ctx.ev(ex), elapsed_ms=ex.latency_ms)

        wrong = (guard ^ 0xFF) & 0xFF
        ex2 = ctx.req(opname, data=bytes([wrong]),
                      note=f"{opname} z bajtem 0x{wrong:02X} zamiast "
                           f"0x{guard:02X}")
        yield ctx.verdict(
            cid_wrong, ex2.status == 0x02,
            ok_detail=f"bajt 0x{wrong:02X} odrzucony kodem ERR_BAD_PARAM",
            fail_detail=_guard_fail_text(ctx, opname, ex2,
                                         f"bajt 0x{wrong:02X}"),
            expected="ERR_BAD_PARAM (0x02)",
            observed=ctx.status_text(ex2) if ex2.answered else ex2.describe(),
            evidence=ctx.ev(ex2), elapsed_ms=ex2.latency_ms)

    # --- ERR-008: LOAD_DEFAULTS (poziom zapisu) -----------------------------
    skip = ctx.gate("ERR-008", Level.WRITE, ctx.opt.allow_load_defaults,
                    "--allow-load-defaults")
    if skip:
        yield skip
    elif ctx.probe("LOAD_DEFAULTS") == "absent":
        yield ctx.skip("ERR-008", "komenda LOAD_DEFAULTS nieobslugiwana "
                                  "przez wezel")
    else:
        probed_any = True
        ex = ctx.req("LOAD_DEFAULTS",
                     note="LOAD_DEFAULTS bez bajtu zabezpieczajacego")
        yield ctx.verdict(
            "ERR-008", ex.status == 0x02,
            ok_detail="odrzucone kodem ERR_BAD_PARAM — kalibracja nietknieta",
            fail_detail=_guard_fail_text(ctx, "LOAD_DEFAULTS", ex,
                                         "pusty ladunek")
                        + " UWAGA: jesli komenda zostala wykonana, konfiguracja "
                          "i kalibracja wezla zostaly przywrocone do wartosci "
                          "domyslnych.",
            expected="ERR_BAD_PARAM (0x02)",
            observed=ctx.status_text(ex) if ex.answered else ex.describe(),
            evidence=ctx.ev(ex))

    # --- ERR-005: kontrola domykajaca ---------------------------------------
    if not probed_any:
        yield ctx.skip("ERR-005", "zadna sonda bajtu zabezpieczajacego nie "
                                  "zostala wykonana")
    else:
        alive = ctx.s.alive()
        boots_after = len(ctx.s.events_of(EVENT_BOOT))
        rebooted = boots_after > boots_before
        yield ctx.verdict(
            "ERR-005", alive and not rebooted,
            ok_detail="wezel odpowiada, brak zdarzenia BOOT w miedzyczasie",
            fail_detail=("wezel przestal odpowiadac po sondach — "
                         "prawdopodobnie zostal zresetowany albo zatrzymany "
                         "w bootloaderze; sprawdz zasilanie i powtorz test "
                         "na poziomie pasywnym" if not alive else
                         f"odebrano {boots_after - boots_before} zdarzen BOOT "
                         f"w trakcie sond — wezel zrestartowal sie mimo braku "
                         f"bajtu zabezpieczajacego"),
            expected="wezel odpowiada, brak restartu",
            observed=f"PING {'OK' if alive else 'brak odpowiedzi'}, "
                     f"zdarzen BOOT: {boots_after - boots_before}")

    # --- ERR-006 / ERR-007: zbior kodow statusu -----------------------------
    seen = sorted(ctx.s.status_codes_seen)
    defined = set(std.status_codes)
    undefined = [c for c in seen if c not in defined]
    yield ctx.verdict(
        "ERR-006", not undefined,
        ok_detail="kody zaobserwowane: "
                  + ", ".join(f"{std.status_name(c)} (0x{c:02X})" for c in seen),
        fail_detail="kody spoza zbioru zdefiniowanego: "
                    + ", ".join(f"0x{c:02X}" for c in undefined)
                    + ". Host pokazuje taki kod jako liczbe, bo nie ma jak go "
                      "zinterpretowac",
        expected="wylacznie kody z common.yaml: status_codes",
        observed=", ".join(f"0x{c:02X}" for c in seen) or "brak odpowiedzi")

    reserved = 0x09
    yield ctx.verdict(
        "ERR-007", reserved not in seen,
        ok_detail="kod zarezerwowany 0x09 nie wystapil",
        fail_detail="wezel uzywa kodu 0x09 (ERR_CRC), ktory jest "
                    "zarezerwowany i nieuzywany — klasyczny CAN ma wlasne "
                    "CRC-15 ze sprzetowa retransmisja. Uzycie tego numeru "
                    "zamyka droge jego ewentualnemu przyszlemu znaczeniu",
        expected="brak kodu 0x09",
        observed="0x09 zaobserwowany" if reserved in seen else "brak")


def _guard_fail_text(ctx: Context, opname: str, ex, what: str) -> str:
    if not ex.answered:
        return (f"{opname} z {what}: brak odpowiedzi. Milczenie nie jest "
                f"odmowa — nie da sie stwierdzic, czy komenda zostala "
                f"odrzucona, czy wykonana")
    if ex.status == 0x00:
        return (f"{opname} z {what} zostalo PRZYJETE (status OK) — bajt "
                f"zabezpieczajacy nie jest sprawdzany. Jest to jedyna rzecz, "
                f"ktora dzieli przypadkowa ramke na magistrali od wykonania "
                f"tej komendy")
    if ex.status == 0x01:
        return (f"{opname} z {what}: ERR_UNKNOWN_CMD, mimo ze sonda obecnosci "
                f"wskazala komende jako zaimplementowana")
    return (f"{opname} z {what}: {ctx.status_text(ex)}, oczekiwano "
            f"ERR_BAD_PARAM")
