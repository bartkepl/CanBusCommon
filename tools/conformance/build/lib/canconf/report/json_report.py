"""
Raport JSON — postac maszynowa.

Przeznaczenie jest inne niz raportu HTML i stad rozne decyzje o zawartosci.
JSON sluzy do:

  * bramki w CI (`conclusion` i liczniki),
  * porownania dwoch przebiegow — tego samego wezla po zmianie firmware albo
    dwoch egzemplarzy tego samego typu. Dlatego kazdy wynik ma staly
    identyfikator kontroli, a przebieg niesie `standard_hash`, `uid` i wersje
    firmware: porownanie raportow powstalych wedlug roznych wersji standardu
    bylo by mylace, a bez UID nie wiadomo, czy to ten sam egzemplarz.

Zapis ramek jest pomijany domyslnie: bywa duzy, a jego miejscem jest raport
HTML i osobny plik zapisu. Wlacza go `include_frames`.
"""
from __future__ import annotations

import json

from .. import catalog
from ..verdict import RunResult, Verdict


def build(result: RunResult, include_frames: bool = False) -> dict:
    dev = result.device
    out = {
        "schema": "canconf/run/1",
        "tool": {"name": "canconf", "version": result.tool_version},
        "standard": {
            "base_hash": result.standard_hash,
            "profile_version": result.standard_profile,
        },
        "run": {
            "started": result.started,
            "finished": result.finished,
            "transport": result.transport,
            "level": result.level.name.lower(),
            "options": _clean(result.options),
            "aborted_reason": result.aborted_reason,
        },
        "device": _device(dev, result.node),
        "conclusion": result.conclusion,
        "conclusion_note": result.conclusion_note,
        "summary": {v.value.lower(): result.count(v) for v in Verdict},
        "checks": [_check(r) for r in result.results],
        "measurements": [
            {"name": m.name, "unit": m.unit, "n": m.n,
             "min": _r(m.min), "median": _r(m.median), "mean": _r(m.mean),
             "p95": _r(m.p95), "max": _r(m.max)}
            for m in result.measurements
        ],
        "not_testable": [
            {"requirement": req, "why": why, "verify_with": how}
            for req, why, how in catalog.NOT_TESTABLE
        ],
    }
    if include_frames:
        out["frames"] = [
            {"t_ms": round(f.t_ms, 3), "dir": f.direction,
             "id": f"0x{f.can_id:08X}", "data": f.data.hex().upper(),
             "note": f.note}
            for f in result.frames
        ]
    return out


def render(result: RunResult, include_frames: bool = False) -> str:
    return json.dumps(build(result, include_frames), indent=2, ensure_ascii=False)


def _clean(value):
    """Zamienia bajty na zapis szesnastkowy — JSON ich nie niesie.

    Pola surowe (odczyt parametru, ladunek zdarzenia) trafiaja do raportu jako
    ciag szesnastkowy, zeby dalo sie je porownac miedzy przebiegami bez
    siegania do zapisu ramek.
    """
    if isinstance(value, (bytes, bytearray)):
        return bytes(value).hex().upper()
    if isinstance(value, dict):
        return {k: _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, set):
        return sorted(_clean(v) for v in value)
    return value


def _r(value):
    try:
        return round(float(value), 3)
    except (TypeError, ValueError):
        return None


def _check(r) -> dict:
    return {
        "id": r.id,
        "group": r.group,
        "title": r.title,
        "verdict": r.verdict.value,
        "level": r.level.name.lower(),
        "detail": r.detail,
        "expected": r.expected,
        "observed": r.observed,
        "elapsed_ms": _r(r.elapsed_ms) if r.elapsed_ms is not None else None,
        "refs": list(r.refs),
        "evidence_frames": len(r.evidence),
    }


def _device(dev, node: int) -> dict:
    if dev is None:
        return {"node": node, "responded": False}
    return {
        "node": node,
        "responded": dev.responded,
        "profile": dev.profile,
        "device_type": (f"0x{dev.device_type:04X}"
                        if dev.device_type is not None else None),
        "device_name": dev.device_name,
        "firmware": (f"{dev.fw[0]}.{dev.fw[1]}"
                     if dev.fw and dev.fw[0] is not None else None),
        "build_revision": dev.build_revision,
        "hardware": (f"{dev.hw[0]}.{dev.hw[1]}"
                     if dev.hw and dev.hw[0] is not None else None),
        "uid": dev.uid.hex().upper() if dev.uid else None,
        "capabilities": (f"0x{dev.capabilities:08X}"
                         if dev.capabilities is not None else None),
        "capability_names": list(dev.capability_names),
        "supported_opcodes": {k: v for k, v in dev.supported_opcodes.items()
                              if not k.startswith("_")},
        "params": _clean(dev.params),
        "sensors": _clean(dev.sensors),
        "channels": _clean(dev.channels),
        "status": dev.status,
        "status_ext": dev.status_ext,
        "counters": dev.counters,
        "telemetry_frames": {str(k): v for k, v in dev.telemetry_seen.items()},
        "events": _clean(dev.events_seen),
        "time_syncs": _clean(dev.time_syncs_seen),
        "foreign_nodes": sorted(f"0x{n:02X}" for n in dev.foreign_nodes),
    }
