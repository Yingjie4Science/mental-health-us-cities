"""Run the whole E2 ('least residential land') chain on one pilot folder.

Every pilot input comes from E2_PILOT_DIR, so a new scenario run needs only:
    E2_PILOT_DIR=<new pilot folder> E2_GDP=... INVEST_STUDY_CITIES=... \
        conda run -n invest python -I code/29b-e2-run-all.py
Optional: E2_EXPECT_SHORT="31,12" and E2_EXPECT_ADULTS=40340918 pin the
pilot5_final counts; leave them unset for a new run (the scripts then
cross-check the counts against the pilot's own LowFirst result instead).

Steps (each a separate process; stops at the first failure):
 1. 29b, area-weighted SVI quartiles (main, decision M3)      -> e2_lp_city.csv ...
 2. 29b, tract-count quartiles (sensitivity)                  -> *_qcount
 3. 29b, adult-weighted quartiles (sensitivity)               -> *_qadult
 4. adult weights, fixed S2 bar k x Q (area quartiles)        -> *_adultw
 5. adult weights, moving S2 bar (labelled variant)           -> *_adultw_s2moving
 6. independent bound check, area quartiles                   -> e2_bounds_check.csv
 7. independent bound check, count quartiles                  -> e2_bounds_check_qcount.csv
 8. Fig 2 data                                                -> e2_fig2_data.csv
Writes nothing itself; prints each step's time (system clock) and exit code.
"""
from datetime import datetime
from pathlib import Path
import os
import subprocess
import sys

HERE = Path(__file__).resolve().parent
STEPS = [
    ("29b-e2-lp-blockpop.py", {"E2_QUARTILES": "area"}),
    ("29b-e2-lp-blockpop.py", {"E2_QUARTILES": "count"}),
    ("29b-e2-lp-blockpop.py", {"E2_QUARTILES": "adult"}),
    ("29b-e2-adult-weighted.py", {"E2_QUARTILES": "area", "E2_S2_REF": "fixed"}),
    ("29b-e2-adult-weighted.py", {"E2_QUARTILES": "area", "E2_S2_REF": "moving"}),
    ("29b-e2-check-bounds.py", {"E2_QUARTILES": "area"}),
    ("29b-e2-check-bounds.py", {"E2_QUARTILES": "count"}),
    ("29b-e2-fig2-data.py", {}),
]


def now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def main():
    pilot = os.getenv("E2_PILOT_DIR")
    if not pilot or not Path(pilot).is_dir():
        sys.exit(f"E2_PILOT_DIR must name an existing pilot folder (got {pilot!r})")
    print(f"{now()} E2 run on {pilot}")
    for script, extra in STEPS:
        env = {**os.environ, **extra}
        tag = " ".join(f"{k}={v}" for k, v in extra.items())
        start = now()
        rc = subprocess.run([sys.executable, "-I", str(HERE / script)], env=env).returncode
        print(f"== {script} {tag}: {start} - {now()}, exit {rc}", flush=True)
        if rc != 0:
            sys.exit(rc)
    print(f"{now()} all E2 steps passed")


if __name__ == "__main__":
    main()
