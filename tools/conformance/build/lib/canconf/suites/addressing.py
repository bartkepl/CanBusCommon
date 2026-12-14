"""
ADR — adresacja.

Dwa wezly o tym samym adresie to cicha korupcja danych: odpowiedzi mieszaja sie
nierozroznialnie, a telemetria obu trafia w te same kanaly. Protokol przewiduje
wykrywanie tego stanu po stronie wezla (PING na wlasny adres przy starcie,
zdarzenie ADDR_CONFLICT), ale host takze ma czym to zauwazyc — i wlasnie to
sprawdzaja kontrole tej suity:

    ADR-001  czy wezel reaguje na CUDZY adres (objaw: bledna filtracja)
    ADR-002  czy na jedno zadanie przychodzi jedna odpowiedz (objaw: dwa wezly)
    ADR-003  czy UID jest staly miedzy odczytami (wykonywane w suicie ID)
    ADR-004  czy wezel sam zglasza konflikt (wykonywane w suicie pasywnej)
"""
from __future__ import annotations

from ..context import Context
from ..verdict import Level

TITLE = "Adresacja"


def run(ctx: Context):
    std = ctx.std

    gate = ctx.gate("ADR-001", Level.READONLY)
    if gate:
        for cid in ("ADR-001", "ADR-002"):
            yield ctx.skip(cid, gate.detail)
        return

    # --- ADR-001: reakcja na cudzy adres ------------------------------------
    foreign = _pick_foreign(ctx)
    if foreign is None:
        yield ctx.skip("ADR-001", "nie udalo sie wskazac adresu, o ktorym "
                                  "wiadomo, ze jest wolny")
    else:
        ping = std.opcode("PING")
        mark = len(ctx.s.frames)
        ctx.s.send_raw(ctx.s.codec.request(foreign, ping),
                       note=f"PING na cudzy adres 0x{foreign:02X}")
        ctx.s.sniff(0.35)

        offenders = []
        for rec in ctx.s.frames[mark:]:
            if rec.direction != "RX":
                continue
            func, node, obj, _arg = std.proto.id_unpack(rec.can_id)
            if func == int(std.proto.Func.RESPONSE) and node == ctx.s.node:
                offenders.append(rec)

        yield ctx.verdict(
            "ADR-001", not offenders,
            ok_detail=f"zadanie pod 0x{foreign:02X} nie wywolalo odpowiedzi "
                      f"z adresu 0x{ctx.s.node:02X}",
            fail_detail=f"wezel 0x{ctx.s.node:02X} odpowiedzial na zadanie "
                        f"adresowane do 0x{foreign:02X} — filtracja adresu nie "
                        f"dziala, wiec przy wiekszej liczbie wezlow odpowiedzi "
                        f"nie da sie przypisac nadawcy",
            expected=f"brak odpowiedzi z 0x{ctx.s.node:02X}",
            observed=f"{len(offenders)} odpowiedzi",
            evidence=offenders[:6])

    # --- ADR-002: liczba odpowiedzi na jedno zadanie ------------------------
    ex = ctx.req("PING", note="PING (zliczanie odpowiedzi)", settle=0.25)
    yield ctx.verdict(
        "ADR-002", ex.answered and ex.extra_responses == 0,
        ok_detail="jedna odpowiedz na jedno zadanie",
        fail_detail=(f"na jedno PING przyszlo {1 + ex.extra_responses} "
                     f"odpowiedzi — pod adresem 0x{ctx.s.node:02X} odpowiada "
                     f"wiecej niz jeden wezel. Odpowiedzi mieszaja sie "
                     f"nierozroznialnie, a telemetria obu trafia w te same "
                     f"kanaly" if ex.answered else
                     "brak odpowiedzi na PING"),
        expected="dokladnie jedna odpowiedz",
        observed=f"{1 + ex.extra_responses if ex.answered else 0} odpowiedzi",
        evidence=ctx.ev(ex))

    if ctx.s.foreign_nodes:
        others = ", ".join(f"0x{n:02X}" for n in sorted(ctx.s.foreign_nodes))
        yield ctx.info("ADR-002", f"na magistrali widoczne takze inne adresy: "
                                  f"{others}. Nie jest to niezgodnosc — "
                                  f"informacja o otoczeniu, w ktorym wykonano "
                                  f"test")


def _pick_foreign(ctx: Context) -> int | None:
    """Adres, pod ktorym w tym przebiegu nikt sie nie odezwal.

    Brany z puli stanowiska testowego, bo adresy z zakresow przydzielonych
    typom urzadzen moga nalezec do wezla chwilowo milczacego.
    """
    if ctx.opt.probe_node is not None:
        return int(ctx.opt.probe_node)
    seen = set(ctx.s.foreign_nodes) | {ctx.s.node}
    for candidate in range(0xFD, 0xBF, -1):
        if candidate not in seen:
            return candidate
    return None
