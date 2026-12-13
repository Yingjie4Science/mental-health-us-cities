"""Rebuild the hand-extracted Liu depression inventory without running other D tasks."""
import csv
from collections import defaultdict
from decimal import Decimal
from pathlib import Path

OUT = Path("data/derived/liu2023_included_studies.csv")
LIU = "https://pubmed.ncbi.nlm.nih.gov/37268208/"
FIN = "https://ars.els-cdn.com/content/image/1-s2.0-S1353829222000211-mmc1.docx"
CS = "cross-sectional"
CO = "cohort"
WEEK = "past week"
FORTNIGHT = "past 2 weeks"
ANNUAL = "past 12 months"
SCREEN = "Recent symptom screen"
YEAR_SYM = "Past-year symptoms"
HISTORY = "History of clinical diagnosis"
CLAIMS = "Annual clinical records"
PROBABLE = "Lifetime probable MDD"
UNRESOLVED = "Unresolved endpoint"
BDI = "BDI score >=19 at follow-up"
BDI_TIME = "At assessment; exact symptom window unspecified"
finn_n = "Liu N=7971 is the 14-year BDI-negative count in primary Table A1; the total followed was 8248. Exact fitted N unavailable."

# Primary study metadata. n_liu is deliberately kept even when it is a
# weighted population or a transcription error. Figure rows below can override n.
studies = {
    "Song": (2019, "South Korea", CS, 65128, "District mean NDVI", "https://www.mdpi.com/1660-4601/16/2/173", "Methods, exposure and depressive symptoms"),
    "Niu Di": (2020, "China", CS, 27366, "1000 m residential radius", "https://pmc.ncbi.nlm.nih.gov/articles/PMC8454668/", "Methods, Henan baseline and PHQ-2"),
    "Hystad": (2019, "Canada", CS, 8144, "500 m residential radius", "https://pmc.ncbi.nlm.nih.gov/articles/PMC7952103/", "Table 2, baseline outcomes"),
    "Brown": (2018, "USA", CS, 24905, "Census block", "https://www.mdpi.com/1660-4601/15/3/430", "Methods §2.1 and §2.2; Table 2"),
    "Abraham Cottagiri": (2022, "Canada", CS, 26811, "500 m residential radius", "https://pubmed.ncbi.nlm.nih.gov/34951990/", "Abstract, methods and results for CLSA baseline"),
    "Sarkar": (2018, "United Kingdom", CS, 94879, "500 m residential radius", "https://www.thelancet.com/article/S2542519618300512/pdf", "p. 4 PDF, lifetime probable MDD criteria panel"),
    "Bezold": (2018, "USA", CS, 9385, "1250 m residential radius", "https://pmc.ncbi.nlm.nih.gov/articles/PMC5963277/", "Methods, Outcome; 1999 adolescent survey"),
    "Tomita": (2017, "South Africa", CO, 11156, "Annual residential NDVI; 1 km raster resolution", "https://pmc.ncbi.nlm.nih.gov/articles/PMC5589195/", "Methods, exposure and incident depression"),
    "Gonzales-Inca": (2022, "Finland", CO, 7971, "100 m residential radius", FIN, "Appendix Tables A1–A3, exposure contrasts and outcome-specific follow-up"),
    "Pelgrims": (2021, "Belgium", CS, 1325, "600 m residential buffer", "https://www.sciensano.be/sites/default/files/pelgrims_et_al._-_2021_-_association_between_urban_environment_and_mental_h_1.pdf", "Methods, mental health indicators, Brussels"),
    "Lee": (2019, "South Korea", CS, 11408, "Administrative area", "https://www.mdpi.com/1660-4601/16/5/789", "Methods §2, mental health outcomes"),
    "Maas": (2009, "Netherlands", CS, 345143, "1000 m residential radius", "https://pubmed.ncbi.nlm.nih.gov/19833605/", "Abstract, GP records and annual prevalence"),
    "Zhou": (2022, "China", CS, 3814, "City built-up area", "https://pmc.ncbi.nlm.nih.gov/articles/PMC8775628/", "Methods and age-stratified analysis"),
    "Min": (2017, "South Korea", CS, 169026, "Administrative-area parks and green space per capita", "https://www.ssph-journal.org/journals/international-journal-of-public-health/articles/10.1007/s00038-017-0958-5/pdf", "Outcome variables and Table 2, adjusted model 2"),
    "Generaal": (2019, "Netherlands", CS, 32487, "Neighbourhood green-space percentage", "https://www.cambridge.org/core/services/aop-cambridge-core/content/view/ABB0DB9FE78B28BFE4E2ED7EAE69FE03/S0007125019001004a.pdf/neighbourhood-characteristics-and-prevalence-and-severity-of-depression-pooled-analysis-of-eight-dutch-cohort-studies.pdf", "Methods and Table 1, eight Dutch cohorts"),
    "Dzhambov": (2021, "Bulgaria", CS, 323, "Perceived neighbourhood greenery (0–10 scale)", "https://pubmed.ncbi.nlm.nih.gov/33157110/", "Survey methods and Table 2 in Environmental Research 196"),
    "Rugel": (2019, "Canada", CS, 1930048, "See notes: 100 m visible or 500 m accessible greenness", "https://open.library.ubc.ca/media/download/pdf/52383/1.0434283/5", "Methods §2, outcome definition; Tables 1 and 3"),
    "Nishigaki": (2020, "Japan", CS, 126878, "School district", "https://www.mdpi.com/1660-4601/17/24/9276", "Methods and Table 3, model 1"),
}

labels = {"Niu Di": "Niu", "Hystad": "Perry", "Abraham Cottagiri": "Abraham",
          "Gonzales-Inca": "Gonzales", "Maas": "Mass"}
# Publication order within each figure. One row per printed weight.
# Columns: author, endpoint family, measure, recall, four printed numbers
# (OR, lower CI, upper CI, weight %), extraction note.
ndvi = [
    ("Song", SCREEN, "CES-D depressive symptoms", WEEK, ".960 .916 1.005 8.89", "District annual mean is the exposure window."),
    ("Niu Di", SCREEN, "PHQ-2 positive depression screen", FORTNIGHT, ".878 .786 .980 6.44", "Henan Rural Cohort baseline."),
    ("Hystad", SCREEN, "PHQ-9 score 5–9", FORTNIGHT, ".960 .892 1.033 7.92", "Mild symptom category."),
    ("Hystad", SCREEN, "PHQ-9 score >=10", FORTNIGHT, ".920 .799 1.059 5.31", "Moderate or more severe symptoms."),
    ("Hystad", HISTORY, "Self-reported physician diagnosis of depression", "Ever", ".850 .760 .950 6.38", "Survey diagnosis. The primary study also analysed separate administrative measures."),
    ("Brown", CLAIMS, "2011 Medicare claims depression flag", ANNUAL, ".845 .822 .868 9.39", "Same-year exposure and outcome among stable residents. Primary N=249405. Broad diagnostic codes; prior-year lookback confirmed in the same Medicare sample."),
    ("Abraham Cottagiri", SCREEN, "CES-D-10 depressive symptoms", WEEK, ".918 .848 .994 7.67", "Baseline survey."),
    ("Abraham Cottagiri", HISTORY, "Self-reported past diagnosis of clinical depression", "Past diagnosis, no annual limit specified", ".950 .879 1.027 7.73", "Primary abstract calls this past diagnosis."),
    ("Sarkar", PROBABLE, "Probable single or recurrent MDD by UK Biobank inventory", "Lifetime", ".960 .930 .990 9.30", "Episode and help-seeking history used to classify probable lifetime MDD."),
    ("Bezold", YEAR_SYM, "McKnight Risk Factor Survey, high depressive symptoms", ANNUAL, ".912 .845 .985 7.78", "Highest 11.5% of age-standardized scores. Liu lists CES-D. The 1999 GUTS wave used six McKnight items."),
    ("Tomita", SCREEN, "Incident positive CES-D-10 screen among baseline screen-negative participants", WEEK, "1.010 1.005 1.015 9.67", "Repeated past-week assessments. Raster size describes spatial resolution."),
    ("Gonzales-Inca", SCREEN, BDI, BDI_TIME, "1.041 .877 1.234 4.38", "Liu Table 1 NDVI contrast matches primary A2, 14-year BDI, upper-medium vs low. " + finn_n),
    ("Gonzales-Inca", UNRESOLVED, "BDI or doctor-diagnosed depression; plot line unlabelled", "NA", ".928 .894 .963 9.14", "Liu gives one NDVI contrast in Table 1. A2 has a 14-year diagnosis OR of 0.77 but its CI crosses 1, unlike this row. " + finn_n),
]

cover = [
    ("Pelgrims", SCREEN, "SCL-90-R depression subscale", WEEK, ".976 .893 1.066 2.83", "Vegetation coverage."),
    ("Lee", YEAR_SYM, "Self-reported sustained sadness or despair", ANNUAL, ".774 .639 .938 .68", "Single symptom question with a two-week duration criterion."),
    ("Maas", CLAIMS, "GP-recorded depression diagnosis", "1 year of GP records", ".960 .945 .975 16.94", "Annual clinical prevalence."),
    ("Zhou", SCREEN, "CES-D-10 depressive symptoms", WEEK, "1.010 .859 1.187 .95", "Ages 45–59 in primary paper."),
    ("Zhou", SCREEN, "CES-D-10 depressive symptoms", WEEK, ".876 .737 1.042 .83", "Ages 60 and older."),
    ("Min", SCREEN, "CES-D depressive symptoms", WEEK, ".963 .939 .987 13.56", "Scale subpopulation."),
    ("Min", YEAR_SYM, "Self-reported depressed feelings", ANNUAL, ".963 .943 .983 15.10", "Primary Table 2 gives N=218919 for this measure."),
    ("Generaal", "Mixed interviews and screens", "DSM-IV diagnoses and symptom cutoffs across eight cohorts", "Varies by instrument and cohort", ".980 .961 .999 15.49", "One pooled estimate; constituent studies used PHQ-9, HADS-D, CES-D, 4DSQ, BDI-II or IDS, or a diagnostic interview."),
    ("Dzhambov", SCREEN, "PHQ-9 score >=10", FORTNIGHT, ".790 .701 .891 1.66", "Liu labels the study 2022; the matching Plovdiv study appeared in the 2021 journal volume."),
    ("Rugel", "Past-year interview MDE", "WHO-CIDI major depressive episode", ANNUAL, ".851 .596 1.214 .20", "Only weighted values could be reported under the survey disclosure rules. Table 1 cites 100 m visible green, but the plot OR is consistent with the primary 500 m accessible-green OR 0.984 raised to the tenth power."),
    ("Nishigaki", SCREEN, "GDS-15 depressive symptoms", "Past week (standard GDS-15)", ".986 .978 .993 19.23", "School-district green area tertiles."),
    ("Gonzales-Inca", SCREEN, BDI, BDI_TIME, ".954 .887 1.026 3.93", "Primary A3 adjusted 14-year BDI OR 0.77 (0.52–1.16) matches the Figure 2 rescaling. " + finn_n),
    ("Gonzales-Inca", HISTORY, "Doctor-diagnosed depression reported at follow-up", "Diagnosis history through follow-up; exact question window unspecified", ".956 .917 .996 8.60", "A3 adjusted 14-year diagnosis OR 0.78 (0.62–0.98) matches the Figure 2 rescaling. " + finn_n),
]

extra = {
    "Brown": "https://www.cambridge.org/core/journals/the-british-journal-of-psychiatry/article/neighbourhood-greenness-and-depression-among-older-adults/DFB02DA7FF7EDC6E2D715A67DC45ADE7 (Methods, depression algorithm)",
    "Bezold": "https://pmc.ncbi.nlm.nih.gov/articles/PMC4591211/ (Methods, same 1999 GUTS depression items and recall)",
    "Nishigaki": "https://web.stanford.edu/~yesavage/GDS.english.short.score.html (standard GDS-15 instructions)",
    "Gonzales-Inca": "https://www.utupub.fi/server/api/core/bitstreams/b7c1f56a-c2f1-4661-9de1-934d0b74b714/content (Methods §2.2; Tables 3–4)",
}

# Definitions also generate the dictionary so its field list stays in sync.
schema = [
    ("pool", "string", "category", "NDVI per 0.1 unit (target), or percentage greenness per 10 percentage points as standardized by Liu", "Figure caption and methods"),
    ("plot_row", "integer", "row", "One-based line within the forest plot, excluding the overall line", "Figure 4 or 2"),
    ("first_author", "string", "name", "First author of the primary publication", "Primary byline"),
    ("year", "integer", "year", "Primary publication year (journal volume)", "Primary publication"),
    ("plot_label", "string", "text", "Author and year as displayed in Liu", "Figure 4 or 2"),
    ("country", "string", "country", "Country of the contributing population", "Table 1 and primary paper"),
    ("design", "string", "category", "Design of the analysed comparison; single-wave results from a cohort are cross-sectional", "Primary methods"),
    ("n", "integer or NA", "people", "Reported analytic study or stratum sample where identifiable; repeated rows can use the same sample", "Primary paper or Table 1"),
    ("n_liu", "integer", "as printed", "Number printed in Liu Table 1 for this study or stratum; may be erroneous or weighted", "Table 1"),
    ("outcome_type", "string", "category", "Mutually exclusive estimate-level classification for the report summaries", "D4 classification of outcome and recall"),
    ("outcome", "string", "measure", "Depression measure linked to the plot line, including unresolved alternatives", "Table 1 and primary methods/results"),
    ("recall_period", "string or NA", "time", "Symptom recall or diagnosis ascertainment window; follow-up duration is separate", "Primary outcome or named instrument"),
    ("exposure_buffer", "string", "spatial unit", "Selected radius or geographic unit; notes flag ambiguous mapping", "Table 1 and primary methods/results"),
    ("odds_ratio", "number", "odds ratio", "Printed standardized estimate", "Forest plot"),
    ("ci_low", "number", "odds ratio", "Printed lower 95% confidence limit", "Forest plot"),
    ("ci_high", "number", "odds ratio", "Printed upper 95% confidence limit", "Forest plot"),
    ("weight", "number", "percent", "Printed DL weight within the row's own figure", "Forest plot"),
    ("source", "URL", "URL", "Liu bibliographic record; local PDF and supplement listed in source manifest", "Liu"),
    ("source_locator", "string", "locator", "Primary locations for the pooled estimate in Liu and its supplement", "Liu"),
    ("primary_url", "URL", "URL", "Primary study or its open supplement", "Primary publication"),
    ("primary_locator", "string", "locator", "Primary section or table checked", "Primary publication"),
    ("additional_source", "string", "URL and locator", "Additional source used to resolve an ambiguity, where applicable", "Linked supporting source"),
    ("date_accessed", "date", "YYYY-MM-DD", "Date the evidence was reviewed", "Run metadata"),
    ("notes", "string", "text", "Follow-up, disagreements, missingness and evidence limits", "D4 reading and cross-checks"),
]


def extract(pool, lines):
    rows = []
    for pos, (author, kind, outcome, recall, values, note) in enumerate(lines, 1):
        year, country, design, n_liu, buffer, primary, locator = studies[author]
        if author == "Zhou" and pos == 5:
            n_liu = 3583
        n = n_liu
        if author == "Brown":
            n = 249405
        elif author == "Min" and kind == YEAR_SYM:
            n = 218919
        elif author in {"Rugel", "Gonzales-Inca"}:
            n = "NA"
        label_year = 2022 if author == "Dzhambov" else year
        label = f"{labels.get(author, author)} ({label_year})"
        figure = "4 (p. 7)" if pool == "NDVI" else "2 (p. 6)"
        source_locator = f"Table 1 p. 5; Fig. {figure}, line {pos}; supplement Table S4"
        odds, low, high, weight = map(Decimal, values.split())
        assert low <= odds <= high and weight > 0
        rows.append(dict(zip((field[0] for field in schema), (
            pool, pos, author, year, label, country, design, n, n_liu, kind, outcome,
            recall, buffer, f"{odds:.3f}", f"{low:.3f}", f"{high:.3f}", f"{weight:.2f}",
            LIU, source_locator, primary, locator, extra.get(author, "NA"), "2026-12-12", note,
        ), strict=True)))
    return rows


def main():
    rows = extract("NDVI", ndvi) + extract("percentage", cover)
    for pool, expected_studies in (("NDVI", 9), ("percentage", 10)):
        selected = [row for row in rows if row["pool"] == pool]
        assert len(selected) == 13
        assert len({row["first_author"] for row in selected}) == expected_studies
        total = sum(Decimal(row["weight"]) for row in selected)
        assert abs(total - 100) <= Decimal("0.03")
        by_type = defaultdict(list)
        for row in selected:
            by_type[row["outcome_type"]].append(row)
        for kind, group in by_type.items():
            n_studies = len({row["first_author"] for row in group})
            weight = sum(Decimal(row["weight"]) for row in group)
            print(pool, kind, f"{n_studies}/{expected_studies}", len(group), f"{weight:.2f}%")
        print(pool, "total", total)
    with OUT.open("w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=[field[0] for field in schema], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    intro = """# Liu et al. depression estimates

One record per pooled estimate. The key is `(pool, plot_row)`. Use `pool = NDVI` for the model OR of 0.931. The separate percentage analysis has its own denominator. To count studies, deduplicate first author and year within each pool and outcome type. A study can contribute to two types. To calculate weight shares, sum printed weights within each type and pool. Never add sample sizes across repeated estimates.

`NA` in the sample or recall fields identifies an unresolved value explained in the row. In the additional-source field it means the main and primary citations suffice. Current-state screens include symptoms assessed at a survey wave. The Finnish BDI has no verified exact recall in the primary methods. The unresolved Finnish NDVI row stays in all denominators.

The authorized [source manifest](../external/liu2023_green_space_depression_meta/MANIFEST.md) identifies the full text and supplement. From the repository root, run `python3 code/23d4-liu-endpoints.py` (Python 3.10+). It regenerates both files and prints the study counts and weight shares from the reviewed transcription.

Column | Type | Unit | Definition | Source
---|---|---|---|---
"""
    OUT.with_suffix(".md").write_text(intro + "".join(" | ".join(field) + "\n" for field in schema))


if __name__ == "__main__":
    main()
