[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
![Visitor Badge](https://visitor-badge.laobi.icu/badge?page_id=Yingjie4Science.invest-mental-health)

# InVEST mental health model application to US cities 

## Directory structure
```
invest-cities-mental-health/
├── code/                  analysis scripts, run in numbered order (Rmd/R and Jupyter mixed)
│   ├── _dir_packages.R    shared setup: paths, current model run, run_file(), packages
│   └── nature-visibility/ third-party green-view code (own license)
├── model/                 InVEST urban mental-health model + GUI (Python; see model/README.MD)
├── pipelines/
│   ├── urban_greening_targets/   scraper/extractor for city greening targets
│   └── tree_planting_scenarios/  planting scenarios on the fitted city GAMs (land classes, strategies)
├── data/                  local working copy, git-ignored (see data/README.md)
│   ├── derived/           tables computed by the Rmds (dir.desc)
│   └── external/          collaborator material
├── results/
│   ├── tables/            final tables, tracked (2026-07_june-run/ = old relative-% run)
│   └── figures/           figures written by the Rmds (dir.figures), git-ignored
├── docs/                  internal by default; see docs/README.md for the entry point
│   ├── README.md          start here: question, design, current results, where to look
│   ├── DECISIONS.md       the single decision register
│   ├── STATUS.md          what is happening now, rewritten each time
│   ├── design/            scenario design, analysis plan, study sample (2 files tracked)
│   ├── manuscript/        framing and references, git-ignored (repo is public)
│   ├── evidence/          background investigations, git-ignored
│   ├── collab/            correspondence with the modelling collaborator, git-ignored
│   ├── tasks/             task briefs, reports, reviews and run logs, git-ignored
│   ├── archive/           superseded documents, git-ignored
│   └── images/            illustrations
├── environment.yml        Python environment
└── .Renviron.example      template for the shared-drive path
```

## Reproducing the analysis

1. **Shared drive.** Model inputs and runs live on the `invest-health` shared drive.
   Copy `.Renviron.example` to `.Renviron`, set `INVEST_SHARED_DRIVE`, restart R.
2. **Python.** `conda env create -f environment.yml && conda activate invest`.
3. **R.** Open `invest-cities-mental-health.Rproj`. Each Rmd starts with
   `source(here::here("code", "_dir_packages.R"))`, so it can be knitted from any
   folder; outputs go to `data/derived/` and `results/figures/`.
   Run `check_invariants(d, gdp)` on every result table: cases must not exceed population
   or baseline cases, and city savings and cost must not exceed city GDP.
4. **Model run.** All current results use one run, set in `code/_dir_packages.R`
   (`run_name`, `run_stamp`, `run_suffix`). Change those lines to switch runs.
5. **Order.** `00*` study area and SVI → `04` health baseline → `05` cost of depression → `06` city GDP (for sanity checks)
   → `10*` model results → `11` city/ecoregion/equity summaries → `12` prevalence maps
   → `13` scenario comparison.

Some older data-prep scripts (`00a1`, `00b3`, `00c`, `00d`) and the notebooks still
contain machine-specific paths (`D:/`, `G:/`); they are kept as a record of how the
inputs were built and are not needed to reproduce the current results.

## Nature Exposure

## Tree Planting Scenarios

`pipelines/tree_planting_scenarios/` reruns the planting -> NDVI -> depression-cases step from the fitted city GAMs and
tract-level tables on the shared drive (no raster processing). In a JSON config you set the canopy targets, which NLCD
classes can be converted and at what cost, and where the planting goes (lowest TCC first, most vulnerable (SVI) first,
cheapest land class first, or your own ordering). It has its own Python environment because the saved GAMs need pygam:

```bash
cd pipelines/tree_planting_scenarios
pip install -r requirements.txt
python -m treeplant.run --config configs/default.json --out outputs/my_run
```

See `pipelines/tree_planting_scenarios/USER_GUIDE.md` for a step-by-step guide and `pipelines/tree_planting_scenarios/README.md` for the method and all options.

## Urban Greening Targets (CLI Pipeline)

The full scraping + extraction pipeline is available at:

`pipelines/urban_greening_targets/`

This module contains all stages (A-G) and exports city targets to CSV/JSON/Markdown.

Quick start:

```bash
cd pipelines/urban_greening_targets
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
PYTHONPATH=src python -m urban_greening_targets.cli run --all
PYTHONPATH=src python -m urban_greening_targets.cli export
```

Outputs are written to:

`pipelines/urban_greening_targets/data/output/`


## Key References
- Li, Y., Mao, Y., Mandle, L., Rydström, A., Remme, R.P., Lan, X., Wu, T., Song, C., Lu, Y., Nadeau, K.C., Meyer-Lindenberg, A., Daily, G.C., Guerry, A.D., 2025. [Acute mental health benefits of urban nature](https://doi.org/10.1038/s44284-025-00286-y). ***Nature Cities*** 2, 720–731. https://doi.org/10.1038/s44284-025-00286-y
- Bratman, G.N., Anderson, C.B., Berman, M.G., Cochran, B., Vries, S. de, Flanders, J., Folke, C., Frumkin, H., Gross, J.J., Hartig, T., Kahn, P.H., Kuo, M., Lawler, J.J., Levin, P.S., Lindahl, T., Meyer-Lindenberg, A., Mitchell, R., Ouyang, Z., Roe, J., Scarlett, L., Smith, J.R., Bosch, M. van den, Wheeler, B.W., White, M.P., Zheng, H., Daily, G.C., 2019. [Nature and mental health: An ecosystem service perspective](https://advances.sciencemag.org/content/5/7/eaax0903). ***Science Advances*** 5, eaax0903. https://doi.org/10.1126/sciadv.aax0903
- Remme, R.P., Frumkin, H., Guerry, A.D., King, A.C., Mandle, L., Sarabu, C., Bratman, G.N., Giles-Corti, B., Hamel, P., Han, B., Hicks, J.L., James, P., Lawler, J.J., Lindahl, T., Liu, H., Lu, Y., Oosterbroek, B., Paudel, B., Sallis, J.F., Schipperijn, J., Sosič, R., Vries, S. de, Wheeler, B.W., Wood, S.A., Wu, T., Daily, G.C., 2021. [An ecosystem service perspective on urban nature, physical activity, and health](https://www.pnas.org/content/118/22/e2018472118). ***PNAS*** 118. https://doi.org/10.1073/pnas.2018472118


