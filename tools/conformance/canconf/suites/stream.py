"""
STR — transport segmentowany.

Kontrole dziela sie na dwie grupy o roznym charakterze.

POSTAC POJEDYNCZEGO TRANSFERU (STR-001..004, 007, 008) — sprawdzalna na jednym
przebiegu dowolnej komendy wieloramkowej.

ZACHOWANIE POD OBCIAZENIEM (STR-005, STR-006) — niesprawdzalne na jednym
przebiegu z zasady. Usterka, ktora te kontrole scigaja, ujawnia sie dopiero
wtedy, gdy segmenty sa kolejkowane szybciej, niz magistrala zdazy je wyslac:
nadawca, ktory przy pelnej kolejce porzuca ramke zamiast czekac na miejsce,
przy lekkim ruchu zachowuje sie bez zarzutu. Dlatego STR-006 powtarza najdluzszy
dostepny transfer kilkanascie razy pod rzad. Przypadek historyczny: LIST_PARAMS
nadawal 39 segmentow, docieralo 35.

Wybor komendy do obciazenia jest automatyczny — bierze sie ta, ktora u danego
wezla daje najwiecej segmentow. Tester nie zaklada, ktora to bedzie, bo to
zalezy od liczby parametrow i czujnikow konkretnego urzadzenia.
"""
from __future__ import annotations

from ..context import Context
from ..verdict import Level

TITLE = "Transport segmentowany"

ALL = ("STR-001", "STR-002", "STR-003", "STR-004", "STR-005", "STR-006",
       "STR-007", "STR-008")

# Komendy wieloramkowe warstwy uniwersalnej, w kolejnosci preferencji jako
# material do kontroli. Pierwsza obslugiwana i dajaca >1 segment wygrywa.
STREAM_COMMANDS = ["LIST_PARAMS", "GET_INFO", "LIST_CHANNELS", "LIST_SENSORS",
                   "GET_COUNTERS", "GET_STATUS_EXT"]


def run(ctx: Context):
    gate = ctx.gate("STR-001", Level.READONLY)
    if gate:
        for cid in ALL:
            yield ctx.skip(cid, gate.detail)
        return

    # --- wybor komendy o najwiekszej liczbie segmentow ----------------------
    best = None
    for name in STREAM_COMMANDS:
        if ctx.probe(name) != "present":
            continue
        ex = ctx.req(name, note=f"{name} (material kontroli transportu)",
                     settle=0.15)
        if not ex.segments:
            continue
        if best is None or len(ex.segments) > len(best[1].segments):
            best = (name, ex)
        if len(ex.segments) >= 6:
            break

    if best is None:
        for cid in ALL:
            yield ctx.skip(cid, "wezel nie obsluguje zadnej komendy "
                                "wieloramkowej — nie ma czego badac")
        return

    name, ex = best
    idx = [s.index for s in ex.segments]
    lasts = [s.index for s in ex.segments if s.last]
    n = len(ex.segments)

    # --- STR-001: ciag indeksow ---------------------------------------------
    missing = ex.missing or [i for i in range(max(idx) + 1) if i not in idx]
    dups = sorted({i for i in idx if idx.count(i) > 1})
    yield ctx.verdict(
        "STR-001", not missing and not dups,
        ok_detail=f"{name}: segmenty {sorted(idx)}",
        fail_detail=f"{name}: "
                    + ("brakujace indeksy " + str(missing) if missing else "")
                    + ("; powtorzone " + str(dups) if dups else ""),
        expected=f"indeksy 0..{max(idx)}, kazdy raz",
        observed=f"odebrano {sorted(idx)}", evidence=ctx.ev(ex),
        elapsed_ms=ex.complete_ms)

    # --- STR-002: jeden znacznik konca --------------------------------------
    yield ctx.verdict(
        "STR-002", len(lasts) == 1,
        ok_detail=f"znacznik konca na segmencie {lasts[0]}" if lasts else "",
        fail_detail=f"{name}: znaczniki konca na segmentach {lasts} — liczba "
                    f"segmentow transferu jest nieokreslona",
        expected="dokladnie jeden segment z bitem 7 naglowka",
        observed=f"{len(lasts)} znacznikow: {lasts}", evidence=ctx.ev(ex))

    # --- STR-003: znacznik na najwyzszym indeksie ---------------------------
    if not lasts:
        yield ctx.skip("STR-003", "transfer nie zawiera segmentu ze "
                                  "znacznikiem konca")
    else:
        yield ctx.verdict(
            "STR-003", max(lasts) == max(idx),
            ok_detail=f"znacznik konca na indeksie {max(lasts)}, najwyzszy "
                      f"indeks {max(idx)}",
            fail_detail=f"{name}: znacznik konca na indeksie {max(lasts)}, "
                        f"a najwyzszy odebrany indeks to {max(idx)} — transfer "
                        f"zostalby uciety",
            expected="znacznik konca na segmencie o najwyzszym indeksie",
            observed=f"koniec na {max(lasts)}, maksimum {max(idx)}",
            evidence=ctx.ev(ex))

    # --- STR-004: dlugosc ladunku -------------------------------------------
    too_long = [f"segment {s.index}: {len(s.payload)} B ladunku"
                for s in ex.segments if len(s.payload) > 7]
    yield ctx.verdict(
        "STR-004", not too_long,
        ok_detail="kazdy segment miesci sie w ramce CAN",
        fail_detail="; ".join(too_long),
        expected="najwyzej 7 bajtow ladunku (bajt 0 zajmuje naglowek)",
        observed="; ".join(too_long) or "zgodne")

    # --- STR-005: kolejnosc odbioru -----------------------------------------
    yield ctx.verdict(
        "STR-005", ex.ordered, soft=True,
        ok_detail=f"{name}: segmenty doszly w kolejnosci {idx}",
        fail_detail=f"{name}: segmenty doszly w kolejnosci {idx} zamiast "
                    f"{sorted(idx)}. Przy jednakowych identyfikatorach bxCAN "
                    f"nadaje wedlug numeru skrzynki, nie momentu zgloszenia — "
                    f"objaw wskazuje na wylaczone TransmitFifoPriority. "
                    f"Host to znosi, ale nadawca ma nadawac po kolei",
        expected=f"kolejnosc {sorted(idx)}", observed=f"kolejnosc {idx}",
        evidence=ctx.ev(ex))

    # --- STR-007: ramki po domknieciu transferu -----------------------------
    yield ctx.verdict(
        "STR-007", ex.extra_responses == 0 and len(ex.segments) == n,
        ok_detail="po domknieciu transferu nie przyszly dodatkowe ramki",
        fail_detail=f"{name}: po domknieciu transferu odebrano "
                    f"{ex.extra_responses} dodatkowych ramek o tym samym "
                    f"identyfikatorze — trafia one do nastepnego transferu "
                    f"tej komendy i psuja go",
        expected="brak ramek w oknie domykajacym",
        observed=f"{ex.extra_responses} dodatkowych ramek", evidence=ctx.ev(ex))

    # --- STR-008: wypelnienie segmentow posrednich --------------------------
    if n < 2:
        yield ctx.skip("STR-008", "transfer jednosegmentowy — brak segmentow "
                                  "posrednich")
    else:
        short = [f"segment {s.index}: {len(s.payload)} B"
                 for s in ex.segments if not s.last and len(s.payload) != 7]
        yield ctx.verdict(
            "STR-008", not short, soft=True,
            ok_detail="segmenty posrednie wypelnione do 7 B",
            fail_detail="; ".join(short) + ". Standard tego nie wymaga, ale "
                        "krotszy segment posredni wydluza transfer bez powodu "
                        "i zwykle jest objawem bledu w dzieleniu ladunku",
            expected="7 bajtow ladunku w kazdym segmencie poza ostatnim",
            observed="; ".join(short) or "wypelnione")

    # --- STR-006: powtarzalnosc pod obciazeniem -----------------------------
    yield from _stress(ctx, name, n)


def _stress(ctx: Context, name: str, seg_count: int):
    repeats = max(1, int(ctx.opt.stress_repeats))
    incomplete, details = 0, []
    seg_counts = set()
    for i in range(repeats):
        ex = ctx.req(name, note=f"{name} (obciazenie {i + 1}/{repeats})")
        if ex.payload is None:
            incomplete += 1
            details.append(f"przebieg {i + 1}: odebrano "
                           f"{len(ex.segments)}/{max([s.index for s in ex.segments], default=-1) + 1} "
                           f"segmentow, brakuje {ex.missing}")
        else:
            seg_counts.add(len(ex.segments))

    yield ctx.verdict(
        "STR-006", incomplete == 0,
        ok_detail=f"{repeats} powtorzen komendy {name} "
                  f"({seg_count} segmentow) bez ani jednego transferu "
                  f"niekompletnego",
        fail_detail=f"{incomplete} z {repeats} powtorzen komendy {name} "
                    f"zakonczylo sie transferem niekompletnym. "
                    + " | ".join(details[:5])
                    + ". Nadawca porzuca segmenty przy pelnej kolejce "
                      "nadawczej zamiast czekac na miejsce — transfer "
                      "z brakujacym segmentem dociera do hosta jako dane, "
                      "a nie jako blad transmisji",
        expected=f"{repeats} transferow kompletnych",
        observed=f"{repeats - incomplete} kompletnych, {incomplete} "
                 f"niekompletnych")
