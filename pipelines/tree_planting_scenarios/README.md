# treeplant: tree planting scenarios and depression cases prevented

This tool runs "what if" tree planting scenarios for US cities. Each city's response of NDVI to tree canopy
cover (TCC) has already been fitted as a GAM. For a scenario you choose:

- a city-wide canopy target (for example +10 percentage points of TCC),
- which land cover classes may be converted to canopy, and at what cost,
- a strategy for where the planting goes.

The tool then:

1. plans how much of each land cover class is converted in every census tract,
2. predicts the NDVI change of each tract with the city's fitted GAM, and
3. turns the NDVI change into depression cases prevented (PD) and reports the planting cost.

The tool starts from fitted curves and tract-level tables, so a full run of all scenarios takes about a
minute. Rasters are not processed and the GAMs are not refitted (see [Data](#data)).

## Quick start

New here? Start with the step-by-step [USER_GUIDE.md](USER_GUIDE.md).

```bash
pip install -r requirements.txt
python -m treeplant.run --config configs/default.json --out outputs/my_first_run
```

`configs/default.json` reproduces the 2026-12-18 strategy comparison:

- 3 strategies, 2 cost tables, 5 targets and 2 GAM versions;
- 77 study cities and 92 merged units;
- wetlands (NLCD 90/95) are not converted.

To try your own settings, copy the file, edit it, and run it with `--config`. Add `--cities 0644000 0667000`
for a quick test on a few cities.

## Data

The input bundle is on the project's shared drive:

```
<INVEST_SHARED_DRIVE>/invest-health/City500/TreePlanting_ScenarioTool_Data_20261227/
  study77/   77 study cities
  units92/   92 merged units (small cities grouped within a metro area)
    tracts.csv           one row per tract (see below)
    pop_prevalence.csv   population by depression prevalence value inside each tract
    cities.csv           per city: TCC cap, GAM feature means, GAM tier and R2
    models/a, models/b   fitted GAMs (pygam, saved with joblib) + json metadata
    health.json          odds ratio per 0.1 NDVI (depression) and cost per case
```

The shared-drive root comes from `INVEST_SHARED_DRIVE`, taken from the environment or from the project's
`.Renviron` (copy `.Renviron.example` and set your path, e.g. `G:/Shared drives`). You can also pass
`--data-dir` with the full path of the bundle.

Main columns of `tracts.csv`:

| column | meaning |
|---|---|
| `city`, `GEOID`, `tract_order` | city / unit id, census tract id, original tract order in the city |
| `current_tcc` | current tree canopy cover, % (forest classes 41/42/43 count as 100%) |
| `total_area_m2` | tract area with valid NLCD pixels (30 m pixels × 900 m²), including NLCD 11 (open water) |
| `dev_*_net_pct`, `elevation` | other GAM features (developed open/low/medium/high %, elevation) |
| `net_m2_<code>` | plantable area of NLCD class `<code>`: Σ over its pixels of (1 − TCC/100) × 900 m² |
| `pct_nlcd<code>` | share of the tract in NLCD class `<code>`, % |
| `svi_rpl_themes` | CDC SVI 2022 overall percentile (0–1, higher = more vulnerable), empty if not available |
| `tract_pop_worldpop` | WorldPop population of the tract (inside the city boundary) |

`tools/build_inputs.py` documents how the bundle was made from the rasters of the full pipeline. You don't
need it to run scenarios.

## Configuration

```json
{
  "data_dir": "${INVEST_SHARED_DRIVE}/invest-health/City500/TreePlanting_ScenarioTool_Data_20261227",
  "output_dir": "outputs/default",
  "runs": ["study77", "units92"],
  "targets_pp": [5, 10, 15, 20, 50],
  "gam_versions": ["a", "b"],
  "tcc_cap": true,
  "min_tracts": 5,
  "write_tract_files": true,
  "strategies": ["lowtcc", "svi_high", "lowcost"],
  "conversions": {
    "V1": {"cost_per_m2": {"71": 13.7, "21": 13.7, "52": 15.9, "81": 16.1, "82": 21.8, "31": 27.9},
           "priority": "cost"}
  }
}
```

| key | meaning |
|---|---|
| `runs` | `study77` and/or `units92` |
| `targets_pp` | city-wide TCC increase in percentage points (area-weighted over the city's tracts) |
| `gam_versions` | `a` and/or `b`: the two fitted GAM versions of the original study |
| `tcc_cap` | if true, the TCC fed to the GAM is capped at the highest tract TCC observed in that city (no extrapolation beyond the fitted range); planting area and cost are not capped |
| `min_tracts` | skip cities with fewer tracts |
| `write_tract_files` | write per-tract results (one `.csv.gz` per scenario) |

### Land cover conversion (`conversions`)

Each entry is one conversion setting. Its name is your choice and is used in the output.

- `cost_per_m2`: the convertible NLCD classes and their cost in USD per m² of new canopy. Classes that are
  not listed are never converted.
- `priority`: the order in which classes are converted inside a tract, and city-wide for `class_first`
  strategies. Use `"cost"` (cheapest first; ties keep the order of `cost_per_m2`), or an explicit list such as
  `[71, 21, 52, 81, 82, 31]`.

NLCD classes:

| code | class |
|---|---|
| 11 | water |
| 21 / 22 / 23 / 24 | developed open / low / medium / high |
| 31 | barren |
| 41 / 42 / 43 | forest |
| 52 | shrub |
| 71 | grassland |
| 81 | pasture |
| 82 | crops |
| 90 / 95 | woody / herbaceous wetlands |

Converting developed classes 21–24 also lowers the tract's matching `dev_*` GAM feature. Don't make forest
(41–43) convertible: forest pixels already count as 100% canopy.

### Strategies (`strategies`)

Built-in strategies:

| name | rule |
|---|---|
| `lowtcc` | lowest current TCC tract first; each tract is filled to its ceiling before the next one |
| `svi_high` | most vulnerable tract first (SVI high → low, ties by lowest TCC, tracts without SVI last), each filled to its ceiling |
| `lowcost` | city-wide by land class in `priority` order (cheapest first with `"cost"`). A class is converted in all tracts before the next class starts; when the target is reached partway through a class, every tract converts the same share of that class. |

A tract's ceiling is its current TCC plus all of its plantable area in the convertible classes. In the
ordered strategies, the last tract is filled only as much as needed to reach the target. If a city can't
reach the target, all its convertible land is planted and all strategies give the same result for that
city.

You can define your own strategy in the config:

```json
"strategies": [
  "lowtcc",
  {"name": "most_populous_first", "type": "ordered", "sort_by": [["tract_pop_worldpop", "desc"]]},
  {"name": "class_by_class", "type": "class_first"}
]
```

- `ordered`: tracts are sorted by any numeric column of `tracts.csv`. Give one or more `[column, "asc"|"desc"]`
  pairs; tracts with missing values go last, and ties keep the original tract order. Each tract is filled to
  its ceiling in turn.
- `class_first`: city-wide class by class, in the conversion's `priority` order.

For anything else, write a function in `treeplant/planting.py` that returns the converted area per tract and
class, then add it to `plan()`.

## Method

For each city, conversion setting, target and strategy:

1. **Planting plan.** The city target is `baseline + target_pp`, where the baseline is the area-weighted
   mean TCC of the city's tracts (at most 100). The strategy then distributes the needed canopy area over the
   tracts and classes. Cost is the converted area of each class times its unit cost.
2. **NDVI change.**
   - ΔNDVI = GAM(new features) − GAM(current features).
   - New features are the new TCC (capped as described under `tcc_cap`) and the reduced `dev_*` shares;
     elevation is unchanged.
   - Missing feature values are filled with the city mean. A non-positive ΔNDVI is set to 0.
3. **Depression cases prevented.**
   - Over the population grid cells *i* of a tract:
     - OR_Δ = OR^(ΔNDVI / 0.1)
     - RR_i = OR_Δ / (1 − p_i + p_i·OR_Δ)
     - PD = Σ_i max(0, (1 − RR_i)·p_i·P_i)
   - *p_i* is the depression prevalence and *P_i* the population (WorldPop, all ages).
   - OR = 0.931 per 0.1 NDVI. Health savings are PD × 11,000 USD per case.

The tool reproduces the full raster pipeline exactly. For all 60 scenario files of the 77 study cities
(3 strategies × 2 cost tables × 5 targets × 2 GAM versions), every tract has the same planted area, cost and
PD, and ΔNDVI differs by less than 1e-15 (`tools/check_reproduction.py`).

## Output

In `output_dir`:

| file | contents |
|---|---|
| `summary.csv` | one row per run × conversion × target × GAM version × strategy: PD cases, cost, health savings, cost per case, cities reaching the target |
| `city_summary.csv` | the same per city, with baseline / target / achieved city TCC |
| `tracts/<run>/<strategy>_<conversion>_<target>pp_<version>.csv.gz` | per tract: ΔTCC, new TCC, TCC used in the GAM, ceiling, land-constrained flag, cost, ΔNDVI, PD, savings, population, SVI, converted area per class |
| `config_used.json` | the configuration of this run |

The tool will not write into an output folder that already has files in it.

## Requirements

Python 3.10+ with the packages in `requirements.txt`. The GAMs were saved with pygam 0.10.1, numpy 2.2 and
scipy 1.15. Use the same versions (or close ones) so the models load and predict identically.

## Decided planting rules (opt in)

`configs/pilot_5pp.json` enables the rules through its `rules` object. Without that
object the legacy path, default config and numerical behavior are unchanged.
Run from the repository root, in a Python environment with the packages in `requirements.txt`
(pygam 0.10.1). The project's `invest` conda environment has no pygam and cannot run this tool.

```bash
PYTHONPATH=pipelines/tree_planting_scenarios \
  python -m treeplant.run --config pipelines/tree_planting_scenarios/configs/pilot_5pp.json
```

The pilot reads a local, keyed tract add-on, uses the single magnitude in `targets_pp` and checks `expected_cities` and `expected_rows`, and
writes separate compressed tract results for each land level in `land_levels`, four siting rules
and GAM a/b. The default levels are A0, A-fill, A-0.25 and A1: A-0.5 and A-0.75 were dropped on
2027-01-01 and A-0.25 is on hold as a possible SI item (project decision L1a). The code still accepts
A-0.5 and A-0.75 if listed; the formal +5 pp run of 2026-12-30 included them. That formal run's city table
is `data/derived/treeplant_pilot5_city.csv` (6 levels, 48 combinations); the default config now writes
`data/derived/treeplant_pilot5_city_L1a.csv` instead, so a rerun with `--out` cannot overwrite it. The supplied pilot requests +5 pp across 73 cities. ACS total and adult populations use separate 2020 Census block shares, with in-city adults capped at the in-city total. The shared input bundle is read-only. It also writes city totals,
allocation checks against the independent E2 functions and a sequential bridge.
The main response updates the net developed-land features, as in the original
tool. `delta_ndvi_tcc_only` and `pd_cases_tcc_only` hold those features at baseline
and are diagnostic outputs. See USER_GUIDE for options and external scoring.

Two rule details that the scenario design text leaves open:

- **City ceiling (`rules.percentile`, 99).** The 99th percentile of baseline tract canopy is unweighted
  (each tract counts once, whatever its area) and is taken over all of the city's tract rows, including
  tracts excluded from planting by the population thresholds (`np.percentile`, linear method).
- **City target area.** The target is `targets_pp` / 100 times the whole city tract area
  (`total_area_m2` summed over all of the city's tract rows, including excluded tracts and NLCD 11 (open water)).
  Planting goes only into tracts with headroom, so excluded tracts count toward the area but get no canopy.

These two details are the defaults. Three options added on 2027-01-02 change them, and the
`configs/pilot_5pp_land3_*.json` configs switch them on (defaults keep the 2026-12-30 behaviour):

| option | values | effect |
|---|---|---|
| `rules.ecoregion_csv` + `rules.ecoregion_open_classes` | CSV with `city_geoid`, `main_L1`; map of EPA Level I name → open classes | open-land classes by ecoregion, e.g. `{"MEDITERRANEAN CALIFORNIA": [21, 31]}` (decision M10c) |
| `rules.area_basis` | `whole_tract` (default) or `in_city` | `in_city` weights each tract by `total_area_m2` × `area_share_in_city` for the target, allocation, shortfall and cost; rooms and increments stay in pp (decision AB1). The whole-tract area is kept in `total_area_m2_whole` |
| `rules.percentile_basis` | `all` (default) or `non_excluded` | the city ceiling percentile over tracts not excluded from planting, still unweighted (decision L2a) |

`tools/compare_land3.py` checks the outputs of such a run and compares them with the 2026-12-30 run.

Tests (synthetic inputs and the METHODS four-tract worked example):

```bash
PYTHONPATH=pipelines/tree_planting_scenarios \
  python -m unittest discover -s pipelines/tree_planting_scenarios/tests -v
```
