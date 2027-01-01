# User guide: running your own tree planting scenarios

This guide walks through setting up the tool, running the default scenarios, and changing the two things
most people want to change: **which land cover is converted** and **where the planting goes**. For the
method and the full list of options, see [README.md](README.md).

## 1. One-time setup

### 1.1 Get the code

```bash
git clone https://github.com/Yingjie4Science/mental-health-us-cities.git
cd mental-health-us-cities/pipelines/tree_planting_scenarios
```

### 1.2 Point the tool at the shared drive

The input data lives on the project's shared drive, not in the repo. The tool finds it through
`INVEST_SHARED_DRIVE`, the folder that contains `invest-health`.

Either copy `.Renviron.example` (repo root) to `.Renviron` and fill in your path:

```
INVEST_SHARED_DRIVE="G:/Shared drives"
```

or set an environment variable for the session:

```bash
# Windows PowerShell
$env:INVEST_SHARED_DRIVE = "G:/Shared drives"
# macOS / Linux
export INVEST_SHARED_DRIVE="/Users/<you>/Library/CloudStorage/GoogleDrive-<account>/Shared drives"
```

Check that this folder exists on your machine:

```
<INVEST_SHARED_DRIVE>/invest-health/City500/TreePlanting_ScenarioTool_Data_20261227/study77
```

`.Renviron` is git-ignored. Never commit your personal path.

### 1.3 Python environment

The repo's conda environment (`environment.yml`) has no `pygam`, so use a separate environment:

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS / Linux: source .venv/bin/activate
pip install -r requirements.txt
```

Keep the pinned versions. The GAMs were saved with pygam 0.10.1, numpy 2.2 and scipy 1.15, and other
versions may fail to load them or predict slightly differently.

## 2. First run

A quick test on two cities, which takes a few seconds:

```bash
python -m treeplant.run --config configs/default.json --out outputs/test --cities 0644000 0667000
```

The full default run (77 study cities + 92 units, 120 scenarios each) takes about 1–2 minutes:

```bash
python -m treeplant.run --config configs/default.json --out outputs/default
```

At the end, the tool prints a table of PD cases and cost per scenario. Each run needs a new or empty output
folder, so old results are never overwritten.

## 3. Making your own scenario

Copy a config and edit the copy:

```bash
cp configs/default.json configs/my_scenario.json
python -m treeplant.run --config configs/my_scenario.json --out outputs/my_scenario
```

To keep runs fast while you experiment, cut the config down to what you need, for example
`"runs": ["study77"]`, `"targets_pp": [10]` and `"gam_versions": ["a"]`.

### 3.1 Change the land cover conversion

A conversion setting says which NLCD classes may become canopy, what each costs (USD per m²), and in what
order classes are used.

**Example: only grassland and shrub may be planted**

```json
"conversions": {
  "grass_shrub_only": {"cost_per_m2": {"71": 13.7, "52": 15.9}, "priority": "cost"}
}
```

**Example: let wetlands be converted again, in a fixed order**

```json
"conversions": {
  "with_wetlands": {
    "cost_per_m2": {"71": 13.7, "21": 13.7, "52": 15.9, "81": 16.1, "82": 21.8, "31": 27.9, "90": 13.7, "95": 16.1},
    "priority": [71, 21, 52, 81, 82, 31, 90, 95]
  }
}
```

**Example: test a different cost for developed open space (21)**

```json
"conversions": {
  "dev_open_25": {"cost_per_m2": {"71": 13.7, "21": 25.0, "52": 15.9, "81": 16.1, "82": 21.8, "31": 27.9}}
}
```

Rules:

- Classes left out of `cost_per_m2` are never converted.
- `"priority": "cost"` (the default) uses classes from cheapest to most expensive. A list fixes the order
  yourself.
- Several conversion settings can sit side by side. Every one is run with every strategy and target.
- Don't list water (11), ice (12) or forest (41–43). The tool warns if you do.

### 3.2 Change the planting strategy

A strategy decides which tracts (or which land classes) get planted first.

**Built-in:** `lowtcc` (lowest canopy first), `svi_high` (most vulnerable first by CDC SVI) and `lowcost`
(cheapest land class first, city-wide).

**Your own ordering:** sort tracts by any numeric column of `tracts.csv` (see the README for the list).

```json
"strategies": [
  "lowtcc",
  {"name": "most_populous_first", "type": "ordered", "sort_by": [["tract_pop_worldpop", "desc"]]},
  {"name": "least_dev_high_first", "type": "ordered", "sort_by": [["dev_high_net_pct", "asc"], ["current_tcc", "asc"]]},
  {"name": "class_by_class", "type": "class_first"}
]
```

- `ordered`: tracts are taken in the order of `sort_by` (the first column decides, later columns break ties)
  and each is filled to its ceiling until the city target is reached. Missing values go last.
- `class_first`: city-wide class by class, following the conversion's `priority`.

You can add a new column to a **copy** of the data bundle (for example an income or heat index per tract)
and sort by it. Point `--data-dir` at the copy, and don't edit the shared original.

### 3.3 Other settings

| setting | typical change |
|---|---|
| `targets_pp` | e.g. `[5, 10, 25]`: the city-wide TCC increase in percentage points |
| `gam_versions` | `["a"]` for half the run time |
| `tcc_cap` | `false` lets the GAM extrapolate beyond the highest TCC seen in the city (not recommended) |
| `min_tracts` | cities with fewer tracts are skipped (default 5) |
| `write_tract_files` | `false` skips per-tract files when you only need totals |

## 4. Reading the results

| file | use it for |
|---|---|
| `summary.csv` | headline numbers: total PD cases, cost, health savings, cost per case, and how many cities reach the target |
| `city_summary.csv` | comparing cities, and checking `target_reached` (false = the city ran out of convertible land) |
| `tracts/<run>/<strategy>_<conversion>_<target>pp_<version>.csv.gz` | maps and equity analysis per tract; join on `GEOID` (read it as text so leading zeros are kept) |
| `config_used.json` | the exact settings behind the run |

Example in pandas:

```python
import pandas as pd
s = pd.read_csv("outputs/default/summary.csv")
print(s.pivot_table(index=["run", "conversion", "target_pp"], columns="strategy", values="pd_cases").round(0))

t = pd.read_csv("outputs/default/tracts/study77/svi_high_V1_10pp_a.csv.gz", dtype={"GEOID": str, "city": str})
```

Things to keep in mind:

- `units92` groups small cities, so a tract can appear in a unit and also as part of a study city. Don't add
  `study77` and `units92` totals together without checking for overlap.
- When a city can't reach the target, all its convertible land is planted and every strategy gives the same
  result for that city.
- PD is 0 where the prevalence layer has no data for a tract.

## 5. Reference results

The default config should reproduce these totals (V1 costs, +10 pp, GAM version a):

| run | lowtcc | svi_high | lowcost |
|---|---|---|---|
| study77 PD cases | 78,631 | 112,004 | 129,467 |
| units92 PD cases | 52,195 | 65,044 | 72,865 |

If your numbers differ, check your package versions first. `tools/check_reproduction.py <output folder>`
compares every tract with the original pipeline's results on the shared drive.

## 6. Troubleshooting

| message | fix |
|---|---|
| `INVEST_SHARED_DRIVE is not set` | do step 1.2, or pass `--data-dir <full path of the bundle>` |
| `run folder not found` | the shared drive isn't synced or the path is wrong; check the folder in 1.2 exists |
| `output folder exists and is not empty` | choose a new `--out` folder |
| `unknown strategy` | built-in names are `lowtcc`, `svi_high`, `lowcost`; custom ones need `name` and `type` |
| errors while loading `.pkl` models | install the exact versions from `requirements.txt` in a fresh environment |
| a sort column gives a `KeyError` | the column isn't in `tracts.csv`; check the name (e.g. `tract_pop_worldpop`, not `population`) |

## 7. Rebuilding the data bundle (rarely needed)

`tools/build_inputs.py` recreates the bundle from the rasters and GAM outputs of the full pipeline. You
only need it when the upstream data changes (new NLCD year, refitted GAMs, new prevalence layer). It needs
the full pipeline code and rasters, so most users can skip it.

## Opt-in land access and siting rules

The `rules` object activates the new path; absence keeps the original path. Paths
are interpreted relative to the working directory (use the project root).
`rules.addon` names a local CSV with unique string `city` and `GEOID` keys. Build
it with `tools/build_tract_addon.py`; consult its command-line help for arguments.
First build the block shares with `conda run -n invest python -I code/00e-block-pop-share.py` from the main checkout. The add-on builder reads shared inputs normally, including cloud-only files. It uses the frozen baseline in `docs/tasks/coordination/TPpop/before/` for comparison columns.

| Option | Default and meaning |
|---|---|
| `targets_pp` | One canopy target per pilot run, in percentage points |
| `expected_cities`, `expected_rows` | Required input dimensions (73 and 14,424 for this pilot) |
| `land_levels` (top level) | Pilot: A0, A-fill, A-0.25, A-0.5, A-0.75, A1 |
| `siting_rules` (top level) | uniform, LowFirst, floor, SVI-first |
| `rules.percentile` | 99, unweighted linear percentile across all city rows; null disables this ceiling |
| `rules.gain_cap_pp` | 15 pp; null disables the gain cap |
| `rules.open_classes` | 21 Developed Open Space, 31 Barren Land, 52 Shrub/Scrub, 71 Grassland/Herbaceous |
| `rules.use_desert_classes` | true: desert cities use only 21 and 31 |
| `rules.desert_open_classes` | [21,31] |
| `rules.city_open_classes` | Optional mapping of city GEOID to allowed open class codes |
| `rules.apply_exclusions` | true |
| `rules.exclusion_basis` | `in_city` (provisional); alternative `whole_tract` |
| `rules.min_population`, `rules.min_special_population` | 50 and 500, strict population thresholds; special tract code 9800–9899 |
| `rules.within_tract_rule` | `open_first`; `proportional` and `cheapest` for sensitivity/bridge |
| `rules.exclude_zero_response_cost` | true (provisional): charge only where raw delta NDVI > 0; always report all planting cost |
| `rules.health_population` | `adults`; `legacy` is available for the bridge |
| `rules.prevalence_source` | `places2024`; `legacy` is available for the bridge |
| `rules.legacy_gam_cap` | false; original downstream GAM cap for the bridge only |
| `rules.independent_code` | Optional path to the existing E2 allocation script for pilot checks |
| `rules.gdp`, `rules.city_output` | Optional local GDP check and city-output CSV paths |

All tracts remain in the city area denominator, including excluded rows. Q is the
lesser of the configured target converted to area and available headroom. A-fill first uses open-land
headroom, then only the residual target over the added class-22 headroom; floor
raising resumes from updated canopy. Rank ties use GEOID ascending, missing SVI
last. Open planting splits proportionally over the city's allowed net class areas;
class 22 Developed Low Intensity is used only after open room. V2 unit costs remain
unchanged. Missing PLACES prevalence gives NA cases and a reason, including rows
with no planting. City case totals sum available cases; `cases_missing` reports
the unavailable rows. These totals therefore do not impute missing outcomes.

### Score an external allocation

```bash
PYTHONPATH=.claude/worktrees/treeplant-rules/pipelines/tree_planting_scenarios \
  python -m treeplant.pilot --config .claude/worktrees/treeplant-rules/pipelines/tree_planting_scenarios/configs/pilot_5pp.json \
  --allocation path/to/allocation.csv --land-level A1 --out path/to/new-output
```

Input columns: `city,GEOID,add_open_pp,add_22_pp`, or individual
`add_21_pp,add_31_pp,add_52_pp,add_71_pp,add_22_pp`. Sparse tables are allowed:
missing known rows mean zero planting. Unknown/duplicate keys, negative or
nonfinite increments, class room or total headroom violations and planting in
excluded tracts raise errors. Per-class input supports within-tract sensitivities.
A full pilot input covers exactly 14,424 known city–tract rows through the add-on;
tract rows belonging to two cities retain both city keys.

### Missing local population inputs

The add-on applies the 2020 block share of all residents to the ACS total
and the block share of adults to ACS adults, then caps the resulting adult count at the in-city total and flags affected rows in `adult_pop_capped`. A zero Census denominator with a
positive ACS control uses the stored area fraction for that age group. A zero
in-city numerator with a positive denominator retains zero. The table preserves
the former method and share for comparison. The strict pilot writes
`input_coverage.csv` and requires complete population data in every city.

To finish checks on available cities, explicitly pass `--allow-partial` to
`treeplant.pilot`, with a separate empty output directory. This drops entire cities
with missing shares, retains all rows of the remaining cities and labels the
preview in its log. Its files have fewer than 14,424 rows per allocation and its
totals describe only the reported cities. It never writes the canonical
`rules.city_output`. This preview cannot satisfy the full-pilot completion gate.

`tools/check_allocations.py --config CONFIG --basis whole_tract --out OUTPUT.csv`
can compare all cities' allocation algorithms without population shares, using
the explicitly supported whole-tract exclusion basis. It performs no health
scoring and is a numerical check; it does not resolve missing in-city exclusions
or substitute for the main pilot. `tools/summarize_pilot.py --pilot-dir OUTPUT`
creates case/cost tables, a sequential bridge and the Denver check from completed
full or explicitly partial outputs. Partial dictionaries stay beside partial data.

If age-specific ACS scaling yields more adults than residents, strict validation
records the affected keys in `invalid_population.csv`. The other checks and
scenario comparisons finish in `diagnostic_only/`; the run exits with an error
and preserves the last accepted city table.
