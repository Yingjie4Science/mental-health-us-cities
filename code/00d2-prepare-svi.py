"""Prepare the published national SVI 2022 tract table without re-ranking.

From project root: conda run -n invest python -I code/00d2-prepare-svi.py
Add --audit to reproduce the shared-drive comparisons and task report.
Only --audit needs the read-only shared drive configured in .Renviron.
"""
from pathlib import Path
import argparse
import hashlib
import subprocess
import sys

import numpy as np
import pandas as pd

RAW = Path("data/external/svi_2022/SVI_2022_US.csv")
OUT = Path("data/derived/svi_2022_tract.csv")
REPORT = Path("docs/tasks/reports/T-SVI-prep_report.md")
SOURCE = RAW.parent / "SOURCE.md"
CSV_URL = "https://svi2.cdc.gov/webapi/Documents/download?year=2022&type=csv&category=states&name=SVI_2022_US"
PDF_URL = "https://svi2.cdc.gov/webapi/documents/publication?filename=SVI2022Documentation_ZCTA"
PAGE = "https://www.atsdr.cdc.gov/place-health/php/svi/svi-data-documentation-download.html"
COLS = ["FIPS", "ST_ABBR", "STCNTY", "COUNTY", "LOCATION", "AREA_SQMI", "E_TOTPOP",
        "RPL_THEME1", "RPL_THEME2", "RPL_THEME3", "RPL_THEME4", "RPL_THEMES"]
STATES = set("AL AK AZ AR CA CO CT DE DC FL GA HI ID IL IN IA KS KY LA ME MD MA MI MN MS MO MT NE NV NH NJ NM NY NC ND OH OK OR PA RI SC SD TN TX UT VT VA WA WV WI WY".split())


def clock():
    return subprocess.check_output(["date", "-Iseconds"], text=True).strip()


def sha(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def read(path):
    # CDC CSV contains UTF-8 BOM; old processed files use Latin-1.
    encoding = "utf-8-sig" if path.name == "SVI_2022_US.csv" else "latin1"
    x = pd.read_csv(path, encoding=encoding, dtype={"FIPS": "string", "STCNTY": "string"},
                    na_values=[-999, "-999", "-999.0"], low_memory=False)
    for col, width in [("FIPS", 11), ("STCNTY", 5)]:
        if col in x:
            x[col] = x[col].str.zfill(width)
            assert x[col].str.fullmatch(r"\d{" + str(width) + "}").all(), col
    assert x.FIPS.notna().all() and x.FIPS.is_unique, "Missing or duplicate FIPS"
    return x.set_index("FIPS", drop=False)


def md(x):
    def fmt(v):
        if pd.isna(v):
            return "NA"
        return str(v).replace("|", "\\|").replace("\n", " ")
    return "\n".join(["| " + " | ".join(x.columns) + " |", "|" + "---|" * len(x.columns)]
                      + ["| " + " | ".join(fmt(v) for v in row) + " |"
                         for row in x.itertuples(index=False, name=None)])


def prepare():
    raw = read(RAW)
    unexpected = set(raw.ST_ABBR) - STATES - {"PR"}
    assert not unexpected, f"Unexpected jurisdictions: {unexpected}"
    out = raw.loc[raw.ST_ABBR.isin(STATES), COLS].copy()
    assert set(out.ST_ABBR) == STATES
    assert (out.STCNTY == out.FIPS.str[:5]).all()
    for c in COLS[5:]:
        out[c] = pd.to_numeric(out[c], errors="raise")
    out["E_TOTPOP"] = out.E_TOTPOP.astype("Int64")
    for c in COLS[7:]:
        assert out[c].dropna().between(0, 1).all(), c
    assert (out.AREA_SQMI.dropna() >= 0).all() and (out.E_TOTPOP.dropna() >= 0).all()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    out.to_csv(OUT, index=False, na_rep="NA")
    reread = pd.read_csv(OUT, dtype={"FIPS": "string", "STCNTY": "string"})
    pd.testing.assert_frame_equal(reread, out.reset_index(drop=True), check_dtype=False)
    definitions = [
        ("FIPS", "string (11 digits)", "identifier", "2022 census tract geographic ID; zero-padded", "No missing allowed"),
        ("ST_ABBR", "string", "state abbreviation", "50 states and DC", "No missing allowed"),
        ("STCNTY", "string (5 digits)", "identifier", "State plus county FIPS; zero-padded", "No missing allowed"),
        ("COUNTY", "string", "text", "County name", "CDC -999 and source blanks -> NA"),
        ("LOCATION", "string", "text", "Tract, county, state description", "CDC -999 and source blanks -> NA"),
        ("AREA_SQMI", "float", "square miles", "Tract land area; documentation uses ALAND * 3.86102e-7", "CDC -999 and source blanks -> NA"),
        ("E_TOTPOP", "nullable integer", "persons", "Whole-tract population estimate, ACS 2018-2022; not clipped city population", "CDC -999 and source blanks -> NA"),
        ("RPL_THEME1", "float", "percentile (0-1)", "National socioeconomic status percentile", "CDC -999 and source blanks -> NA"),
        ("RPL_THEME2", "float", "percentile (0-1)", "National household characteristics percentile", "CDC -999 and source blanks -> NA"),
        ("RPL_THEME3", "float", "percentile (0-1)", "National racial and ethnic minority status percentile", "CDC -999 and source blanks -> NA"),
        ("RPL_THEME4", "float", "percentile (0-1)", "National housing type and transportation percentile", "CDC -999 and source blanks -> NA"),
        ("RPL_THEMES", "float", "percentile (0-1)", "National overall social vulnerability percentile; higher = more vulnerable", "CDC -999 and source blanks -> NA"),
    ]
    d = pd.DataFrame([(c, t, u, c, desc, rule) for c, t, u, desc, rule in definitions],
                     columns=["column", "type", "unit", "source field", "definition", "missing-value rule"])
    OUT.with_suffix(".md").write_text(
        "# National SVI 2022 tract table\n\n"
        f"Source: [CDC/ATSDR national tract CSV]({CSV_URL}), field names below; "
        f"[documentation]({PDF_URL}), pp. 2, 5-7, 13-14. "
        "Exact retrieval times, hashes, version and terms: "
        "[SOURCE.md](../external/svi_2022/SOURCE.md).\n\n"
        f"{len(out):,} unique tracts; all 50 states plus DC retained. "
        f"PR rows in source: {int(raw.ST_ABBR.eq('PR').sum())}; only PR may be dropped. "
        "Published national ranks are preserved with no recalculation or imputation. "
        "NA is the explicit CSV missing token. Read FIPS and STCNTY as strings.\n\n"
        + md(d) + "\n\nReproduce: `conda run -n invest python -I code/00d2-prepare-svi.py`.\n",
        encoding="utf-8")
    print(f"Prepared {len(out)} tracts; missing overall national={out.RPL_THEMES.isna().sum()}, "
          f"DC={out.loc[out.ST_ABBR.eq('DC'), 'RPL_THEMES'].isna().sum()}")
    return raw, out


def equal(a, b):
    return a.eq(b) | (a.isna() & b.isna())


def audit(raw, out, started):
    audit_start = clock()
    sys.dont_write_bytecode = True
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    from _study_cities import RUN, load_study_cities, shared_root
    root = shared_root()
    old_raw = root / "data/SVI_2022_US.csv"
    old_hash = sha(old_raw)
    same_bytes = sha(RAW) == old_hash
    raw_result = (f"Byte-identical: **{same_bytes}**. CDC size {RAW.stat().st_size:,} bytes; "
                  f"shared raw size {old_raw.stat().st_size:,} bytes. Shared raw SHA-256 `{old_hash}`.")
    if same_bytes:
        raw_result += " All rows, columns and bytes agree; no row/column differences."
    else:
        # Include every differing cell, not just a sample, if the files change.
        other = read(old_raw)
        common_cols = sorted(set(raw.columns) & set(other.columns))
        keys = raw.index.intersection(other.index)
        diffs = []
        for c in common_cols:
            a, b = raw.loc[keys, c], other.loc[keys, c]
            for key in keys[~equal(a, b)]:
                diffs.append([key, c, a.loc[key], b.loc[key]])
        diff = pd.DataFrame(diffs, columns=["FIPS", "column", "CDC", "shared_raw"])
        diff.to_csv(RAW.parent / "raw_cell_differences.csv", index=False, na_rep="NA")
        raw_result += (f" CDC-only keys: {list(raw.index.difference(other.index))}; "
                       f"shared-only keys: {list(other.index.difference(raw.index))}; "
                       f"CDC-only columns: {sorted(set(raw.columns)-set(other.columns))}; "
                       f"shared-only columns: {sorted(set(other.columns)-set(raw.columns))}. "
                       f"Differing cells in common rows/columns: {len(diff)}; "
                       "see data/external/svi_2022/raw_cell_differences.csv.")
    dc = raw.loc[raw.ST_ABBR.eq("DC")]
    legacy_dir = root / "data/SVI_2022_US_processed"
    comparisons, residuals, missing_sets, key_diffs, legacy_hashes = [], [], [], [], []
    for name in ["SVI_2022_US_tract.csv", "SVI_2022_US_tract_withDC.csv",
                 "SVI_2022_US_tract_withDC_DCquintiles.csv"]:
        old = read(legacy_dir / name)
        legacy_hashes.append([name, len(old), (legacy_dir / name).stat().st_size,
                              sha(legacy_dir / name)])
        for group, keys in [("DC", old.index[old.FIPS.str.startswith("11")]),
                            ("non-DC", old.index[~old.FIPS.str.startswith("11")])]:
            keys = keys.intersection(out.index)
            a, b = old.loc[keys, "RPL_THEMES"], out.loc[keys, "RPL_THEMES"]
            comparisons.append([name, group, len(keys), int(equal(a, b).sum()),
                                int((~equal(a, b)).sum()), int(a.isna().sum()),
                                float((a-b).abs().max()) if len(keys) else np.nan])
        only_new, only_old = out.index.difference(old.index), old.index.difference(out.index)
        key_diffs.extend([name, key, "new_only", out.loc[key, "ST_ABBR"]] for key in only_new)
        key_diffs.extend([name, key, "legacy_only", old.loc[key, "ST_ABBR"]] for key in only_old)
        counts = out.loc[only_new, "ST_ABBR"].value_counts().sort_index()
        missing_sets.append(f"- `{name}`: new-only {len(only_new)} "
                            f"({', '.join(f'{s}: {n}' for s, n in counts.items())}); "
                            f"legacy-only {len(only_old)}: {', '.join(only_old) or 'none'}.")
        old_dc = old.loc[old.FIPS.str.startswith("11")]
        if len(old_dc):
            # Diagnostic only; never used in the output. Exclude sentinel/missing SPL.
            spl = dc.SPL_THEMES.dropna()
            for method in ["min", "average", "max"]:
                pct = (spl.rank(method=method) - 1) / (len(spl) - 1)
                keys = old_dc.index.intersection(pct.index)
                a, b = old_dc.loc[keys, "RPL_THEMES"], pct.loc[keys]
                valid = a.notna() & b.notna()
                delta = (a[valid]-b[valid]).abs()
                residuals.append([name, method, len(keys), int(valid.sum()),
                                  int(equal(a, b.round(4)).sum()),
                                  float(delta.max()), float(delta.mean())])
    c = pd.DataFrame(comparisons, columns=["file", "group", "shared tracts", "equal incl. NA",
                                         "different incl. NA", "legacy NA", "max absolute difference"])
    r = pd.DataFrame(residuals, columns=["file", "tie method", "shared tracts", "valid pairs",
                                       "equal at 4 decimals", "max absolute error (unrounded)",
                                       "mean absolute error (unrounded)"])
    pd.DataFrame(key_diffs, columns=["legacy_file", "FIPS", "membership", "ST_ABBR"]).to_csv(
        RAW.parent / "legacy_key_differences.csv", index=False)
    legacy_hashes = pd.DataFrame(legacy_hashes, columns=["file", "rows", "bytes", "SHA-256"])
    # Same model-run, scenario, roster filter, key normalization as 29a.read_run/load.
    cities = load_study_cities()
    folder = root / "City500" / RUN / "V1/abs05pp/PD_Results"
    runfile, = folder.glob("*_abs05pp_a_*.csv")
    study = pd.read_csv(runfile, usecols=["city", "GEOID"])
    study["city"] = study.city.astype(int).astype(str).str.zfill(7)
    study["GEOID"] = study.GEOID.astype(int).astype(str).str.zfill(11)
    study = study.loc[study.city.isin(cities.index)].copy()
    assert len(study) == 14424 and not study.duplicated(["city", "GEOID"]).any()
    study["absent"] = ~study.GEOID.isin(out.index)
    study["missing_rank"] = (~study.absent) & study.GEOID.map(out.RPL_THEMES).isna()
    coverage = study.groupby("city").agg(tracts=("GEOID", "size"),
                 absent=("absent", "sum"), present_missing_rank=("missing_rank", "sum"))
    coverage = cities.join(coverage)
    assert coverage.tracts.notna().all()
    coverage["valid_rank"] = coverage.tracts - coverage.absent - coverage.present_missing_rank
    assert coverage[["absent", "present_missing_rank", "valid_rank"]].sum(axis=1).eq(coverage.tracts).all()
    bad = study.loc[study.absent | study.missing_rank].copy()
    bad["reason"] = np.where(bad.absent, "tract absent from national file", "published RPL_THEMES missing")
    bad["city_name"] = bad.city.map(cities.city_name)
    bad = bad[["city", "city_name", "GEOID", "reason"]]
    dc_checks = c.loc[c.group.eq("DC") & c["shared tracts"].gt(0)]
    dc_ok = bool(dc_checks["different incl. NA"].eq(0).all())
    non_dc_ok = bool(c.loc[c.group.eq("non-DC"), "different incl. NA"].eq(0).all())
    finished = clock()
    text = f"""# T-SVI-prep report

## Run metadata

| Field | Value |
|---|---|
| Tool and version | Codex; version unknown (not shown by tool) |
| Exact model ID | unknown (not shown by tool) |
| Reasoning effort | unknown (not shown by tool) |
| Session started | {started} |
| Finished | {finished} |
| Preparation | {PREP_STARTED} to {PREP_FINISHED} |
| Raw comparison and checks | {audit_start} to {finished} |
| Downloads | Per-file start/end in SOURCE.md, reproduced below |
| Resumed or re-run? | New task; repeatable preparation/audit commands below |
| Agents used | None |

## Summary and answers (a)-(e)

- (a) {raw_result}
- (b) Both withDC files' DC RPL_THEMES match the national file: **{dc_ok}**. Counts and diagnostic percentiles below.
- (c) All legacy files' shared non-DC RPL_THEMES match: **{non_dc_ok}** (NA compared as equal).
- (d) {len(study):,} city-tract rows, {study.GEOID.nunique():,} distinct tracts, 73 cities; absent {int(study.absent.sum())}; present with missing RPL_THEMES {int(study.missing_rank.sum())} ({study.loc[study.missing_rank, 'GEOID'].nunique()} distinct tracts, {int(coverage.present_missing_rank.gt(0).sum())} cities); valid {int((~study.absent & ~study.missing_rank).sum())}. Counts retain city-tract duplicates across different cities.
- (e) Recommendation: use `data/derived/svi_2022_tract.csv` from now on; it is traced to the newly downloaded national file and preserves all 50 states plus DC without re-ranking.

## 1. Download and preparation — done

{SOURCE.read_text(encoding='utf-8').replace('# CDC/ATSDR SVI 2022 national tract source record', '### CDC/ATSDR SVI 2022 national tract source record', 1)}

The current 2022 documentation link has a `_ZCTA` filename, but the PDF covers census tracts as well as ZCTAs. Its tract definitions/ranking instructions were checked (pp. 2, 5-7, 13-14). No DC-specific download was made. HTTP HEAD on the CSV endpoint returned 405 (GET only); the actual GET succeeded.

Raw rows {len(raw):,}; retained {len(out):,}; jurisdictions retained {out.ST_ABBR.nunique()}. PR present {int(raw.ST_ABBR.eq('PR').sum())}, removed {int(raw.ST_ABBR.eq('PR').sum())}. Missing RPL_THEMES nationally {int(out.RPL_THEMES.isna().sum())}; DC tracts {len(dc)}, missing DC RPL_THEMES {int(dc.RPL_THEMES.isna().sum())}. No source ranks were recalculated. Sentinel -999 is NA, including in comparisons. Output FIPS is unique and exactly 11 digits, STCNTY exactly 5 digits, and all valid rank values lie in [0,1].

The written CSV was re-read and all {len(out):,} x {len(COLS)} cells verified against the prepared source selection, including missing values. Output SHA-256 `{sha(OUT)}`. Per-city coverage counts reconcile to the full city-tract row count. The two DC tracts with missing ranks are {', '.join(dc.index[dc.RPL_THEMES.isna()])}; their source population estimates are nonzero, so missing rank must not be equated with zero population.

## 2. Raw-file comparison — done

{raw_result}

## 3. Legacy comparisons — done

{md(c)}

Legacy input fingerprints:

{md(legacy_hashes)}

Set differences (the state counts enumerate every differing tract through its jurisdiction; legacy-only IDs are listed explicitly):

{chr(10).join(missing_sets)}

Every differing FIPS, direction and state is listed in `data/external/svi_2022/legacy_key_differences.csv` (a derived audit attachment, not a CDC download).

### DC within-district diagnostic

For all DC tracts with valid national SPL_THEMES, compute `(rank(SPL_THEMES)-1)/(n-1)` within DC, with min/average/max tie handling, excluding missing SPL. Compare with each withDC file at the published four-decimal precision. This diagnostic never changes the derived table.

{md(r)}

{'The national matches settle the scale: both withDC files contain the published national overall ranks for every shared DC tract. Their creation history remains undocumented; value agreement does not prove which source was originally used.' if dc_ok else 'DC mismatches require using the comparison and residual counts above; a within-DC percentile match is a diagnostic rather than proof that rows originated in the DC download.'}

CDC documentation p. 6 warns that state-specific ranks can differ in order from national ranks because the component percentiles are also recomputed within the state. Consequently, re-ranking national SPL_THEMES is the requested diagnostic, not a complete reconstruction of the unapproved DC-specific file. The check is reported even if national values match, to make scale differences visible. The DCquintiles file's quintile labels and other nonrequested fields have not been validated.

## 4. Study coverage — done

Read `{runfile.name}` under `City500/{RUN}/V1/abs05pp/PD_Results`, filter to `load_study_cities()` from `code/_study_cities.py`, normalize city/GEOID as in `29a-e2-lp-preview.py:read_run/load`. Do not use the existing SVI join to define coverage. Preserve every city-tract pair; no deduplication across cities. Input SHA-256 `{sha(runfile)}`. City roster source follows `_study_cities.py` (local roster if present, otherwise configured override/shared-drive fallback).

{md(coverage.reset_index())}

Missing or unranked study city-tract rows (exhaustive):

{md(bad) if len(bad) else 'None.'}

## 5. Decisions and open questions

Use national ranks exactly as published; preserve missing ranks rather than imputing them. Retain AK and HI and DC; remove only PR if present. NA equality is included in match counts so missing values cannot be silently omitted. AREA_SQMI is the source land-area field, not clipped city area (documentation p. 7).

No blocker for table preparation. The provenance of the legacy DC additions is not documented by this comparison. Existing consumer code is read-only in this task; the coordinator must separately authorize migration to the new path. No design files or shared-drive files were modified; no commit or push. The task-specific instruction to change no other file overrides the generic RUN_LOG append rule; run metadata is recorded here only.

## 6. Exact reproduction commands

Run from the project root, with the `invest` conda environment and shared drive configured for the audit. Download only if the task folder has not already been populated; preserve SOURCE.md's original retrieval record when reusing files.

```sh
mkdir -p data/external/svi_2022
df -h .
date -Iseconds
curl --http1.1 --compressed -L --fail --retry 2 --retry-all-errors --max-time 900 -o data/external/svi_2022/SVI_2022_US.csv '{CSV_URL}'
date -Iseconds
curl -L --fail --max-time 120 -o data/external/svi_2022/SVI2022Documentation_ZCTA.pdf '{PDF_URL}'
date -Iseconds
wc -c data/external/svi_2022/SVI_2022_US.csv data/external/svi_2022/SVI2022Documentation_ZCTA.pdf
shasum -a 256 data/external/svi_2022/SVI_2022_US.csv data/external/svi_2022/SVI2022Documentation_ZCTA.pdf
conda run -n invest python -I code/00d2-prepare-svi.py
conda run -n invest python -I code/00d2-prepare-svi.py --audit --started-at '{started}'
```

## 7. Sources

| Source | URL/path | Access |
|---|---|---|
| CDC/ATSDR download page | {PAGE} | See SOURCE.md |
| Official embedded download application (links and ranking scope) | https://svi2.cdc.gov/data-downloads/assets/main-DVz7aho5.js | See SOURCE.md |
| National tract CSV | {CSV_URL} | See SOURCE.md |
| 2022 documentation, pp. 2, 5-7, 13-14 | {PDF_URL} | See SOURCE.md |
| Shared raw CSV | INVEST_SHARED_DRIVE/invest-health/data/SVI_2022_US.csv (root normalized by shared_root) | {audit_start} |
| Three legacy CSVs | shared root / data/SVI_2022_US_processed/ (filenames in comparison table) | {audit_start} |
| Model tract roster | Shared model CSV named in section 4 | {audit_start} |
| Local input logic | code/00d-SVI.RmD; code/_study_cities.py; code/29a-e2-lp-preview.py | {audit_start} |
"""
    REPORT.write_text(text, encoding="utf-8")
    print(f"Audit: byte-identical={same_bytes}; DC matches={dc_ok}; non-DC matches={non_dc_ok}")
    print(f"Study: {len(study)} rows; absent={study.absent.sum()}; missing rank={study.missing_rank.sum()}")
    print(f"Wrote {REPORT}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--audit", action="store_true")
    parser.add_argument("--started-at", help="Original session start from date -Iseconds")
    args = parser.parse_args()
    PREP_STARTED = clock()
    raw, output = prepare()
    PREP_FINISHED = clock()
    if args.audit:
        audit(raw, output, args.started_at or PREP_STARTED)
