"""
Raporty. Trzy postacie tego samego przebiegu, o roznym przeznaczeniu:

    .html  do przegladu przy stanowisku, wydruku i archiwum przy dokumentacji
           wezla — samodzielny plik, bez zasobow zewnetrznych
    .json  do bramki w CI i do porownania przebiegow miedzy soba
    .md    do wklejenia w zgloszenie albo opis zmiany

Nazwa pliku niesie date, typ urzadzenia i adres wezla, bo raporty z roznych
egzemplarzy i wersji firmware trafiaja do jednego katalogu i musza dac sie
rozroznic bez otwierania.
"""
from __future__ import annotations

import pathlib
import re

from ..verdict import RunResult
from . import html, json_report, markdown


def default_basename(result: RunResult) -> str:
    dev = result.device
    date = (result.started or "")[:10] or "bez-daty"
    who = "nieznany"
    if dev is not None and dev.device_name:
        who = dev.device_name
    elif dev is not None and dev.device_type is not None:
        who = f"typ{dev.device_type:04X}"
    name = f"{date}_{who}_0x{result.node:02X}"
    return re.sub(r"[^A-Za-z0-9_.\-]", "-", name)


def write_all(result: RunResult, out_dir, basename: str | None = None,
              include_frames: bool = False) -> dict:
    """Zapisuje komplet raportow. Zwraca mape rozszerzenie -> sciezka."""
    out_dir = pathlib.Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    base = basename or default_basename(result)

    written: dict = {}
    for suffix, text in (
        ("html", html.render(result)),
        ("json", json_report.render(result, include_frames=include_frames)),
        ("md", markdown.render(result)),
    ):
        path = out_dir / f"{base}.{suffix}"
        path.write_text(text, encoding="utf-8")
        written[suffix] = path

    if result.frames:
        path = out_dir / f"{base}.frames.txt"
        path.write_text(
            "\n".join(f.format() for f in result.frames) + "\n", encoding="utf-8")
        written["frames"] = path
    return written


__all__ = ["write_all", "default_basename", "html", "json_report", "markdown"]
