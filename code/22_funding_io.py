"""Shared bounded downloads, local snapshots, manifests and column dictionaries for task C."""
from datetime import date
import hashlib
import re
from pathlib import Path

import pandas as pd
import requests

DAY = date.today().isoformat()
RAW = Path("data/external")
OUT = Path("data/derived")
CITIES = Path("docs/tasks/study_cities_73.csv")
TRACTS = Path("docs/tasks/study_tracts.csv")
OUT.mkdir(parents=True, exist_ok=True)


def bounded(url, cap):
    # Per-source caps below sum to less than the task limit even without size headers.
    if cap > 5_000_000_000:
        raise ValueError("Dataset exceeds size limit")
    with requests.get(url, stream=True, timeout=(25, 120)) as response:
        response.raise_for_status()
        if int(response.headers.get("Content-Length", 0)) > cap:
            raise ValueError("Source exceeds planned size")
        result = bytearray()
        for chunk in response.iter_content(1024 * 1024):
            result.extend(chunk)
            if len(result) > cap:
                raise ValueError("Stream exceeds planned size")
    return bytes(result)


def snapshot(folder, name, url, cap):
    dest = RAW / folder / name
    if not dest.exists():
        dest.parent.mkdir(parents=True, exist_ok=True)
        data = bounded(url, cap)
        if name.endswith(".pdf") and not data.startswith(b"%PDF"):
            raise ValueError("Expected PDF")
        if name.endswith(".zip") and not data.startswith(b"PK"):
            raise ValueError("Expected ZIP")
        tmp = dest.with_suffix(".partial")
        tmp.write_bytes(data)
        tmp.replace(dest)
    return dest


def manifest(folder, publisher, title, version, terms, items, notes):
    root = RAW / folder
    path = root / "MANIFEST.md"
    # Preserve the original accession date when rebuilding from cached files.
    accessed = DAY
    if path.exists():
        found = re.search(r"Accessed (\d{4}-\d{2}-\d{2})", path.read_text())
        if found:
            accessed = found[1]
    lines = [f"# {title}", "", f"Publisher {publisher}. Version {version}. Accessed {accessed}.", "",
             f"Terms: {terms}.", "", "| File | Bytes | SHA-256 | Source |", "|---|---:|---|---|"]
    for name, url in items:
        data = (root / name).read_bytes()
        lines.append(f"| {name} | {len(data)} | {hashlib.sha256(data).hexdigest()} | {url} |")
    path.write_text("\n".join(lines) + "\n\n" + notes + "\n")
    return accessed


def table(name, frame, specs):
    assert set(frame) == set(specs), (set(frame) ^ set(specs))
    frame.to_csv(OUT / (name + ".csv"), columns=list(specs), index=False, na_rep="NA")
    lines = [f"# {name}", "", "| Column | Type | Unit | Definition | Source field or method |",
             "|---|---|---|---|---|"]
    for col, spec in specs.items():
        lines.append("| " + col + " | " + " | ".join(spec) + " |")
    (OUT / (name + ".md")).write_text("\n".join(lines) + "\n")
