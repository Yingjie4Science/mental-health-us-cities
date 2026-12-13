## City GDP for the sanity check "a city's health-cost savings and implementation
## cost cannot exceed its GDP" (see check_invariants() in _dir_packages.R).
##
## BEA publishes GDP for counties, not cities. Each tract gets its county's GDP per
## capita times its population, and tracts are summed to the city:
##   city GDP = sum over the city's tracts of (county GDP / county population) x tract population
## County population = sum of tract E_TOTPOP in CDC/ATSDR SVI 2022 (ACS 2018-22).
## Counties missing from SVI (DC) use the model's WorldPop tract population instead.
## Counties without a BEA match (e.g. Virginia county + independent-city combinations,
## Connecticut planning regions vs old counties) fall back to state GDP per capita.
##
## Input:  data/external/bea_county_gdp/CAGDP1__ALL_AREAS_2001_2025.csv
##         (BEA CAGDP1, https://apps.bea.gov/regional/zip/CAGDP1.zip, downloaded 2026-12-12)
## Output: data/derived/city_gdp_<year>.csv

source(here::here("code", "_dir_packages.R"))

gdp_year <- "2024"   # current-dollar GDP year used for the check

## ---- County and state GDP (current dollars) -----------------------------------
bea <- read_csv(here("data", "external", "bea_county_gdp", "CAGDP1__ALL_AREAS_2001_2025.csv"),
                col_types = cols(.default = "c"), show_col_types = FALSE) %>%
  filter(LineCode == "3") %>%
  transmute(fips = str_trim(str_remove_all(GeoFIPS, '"')),
            gdp_usd = suppressWarnings(as.numeric(.data[[gdp_year]])) * 1000) %>%  # thousands -> dollars
  filter(!is.na(gdp_usd))

## ---- Population by county and state from SVI tracts ----------------------------
svi <- read_csv(file.path(dir.g, "invest-health/data/SVI_2022_US_processed/SVI_2022_US_tract.csv"),
                col_types = cols(FIPS = "c", STCNTY = "c", ST = "c", E_TOTPOP = "d"),
                show_col_types = FALSE)
pop_cty <- svi %>% group_by(fips = STCNTY) %>% summarise(pop = sum(E_TOTPOP, na.rm = TRUE))
pop_st  <- svi %>% group_by(st = ST) %>% summarise(pop = sum(E_TOTPOP, na.rm = TRUE))

## The processed SVI file has no DC tracts. For counties missing from SVI, use the
## model's own tract population (right for DC, where city = county).
tr_pop <- read_csv(run_file(10), show_col_types = FALSE,
                   col_types = cols(GEOID = "c", city = "c")) %>%
  distinct(GEOID = str_pad(GEOID, 11, pad = "0"), .keep_all = TRUE) %>%
  group_by(fips = substr(GEOID, 1, 5)) %>% summarise(pop = sum(tract_pop_worldpop, na.rm = TRUE))
pop_cty <- bind_rows(pop_cty, anti_join(tr_pop, pop_cty, by = "fips"))

pc_cty <- inner_join(bea, pop_cty, by = "fips") %>% filter(pop > 0) %>%
  transmute(cty = fips, pc_cty = gdp_usd / pop)
pc_st <- bea %>% filter(str_ends(fips, "000"), fips != "00000") %>%
  mutate(st = substr(fips, 1, 2)) %>% inner_join(pop_st, by = "st") %>%
  transmute(st, pc_st = gdp_usd / pop)

## ---- Apportion to the study cities' tracts --------------------------------------
## Tract set and populations are the same in every scenario file; use V1 +10 pp.
tr <- read_csv(run_file(10), show_col_types = FALSE,
               col_types = cols(GEOID = "c", city = "c")) %>%
  transmute(city, GEOID = str_pad(GEOID, 11, pad = "0"), pop = tract_pop_worldpop) %>%
  mutate(cty = substr(GEOID, 1, 5), st = substr(GEOID, 1, 2)) %>%
  left_join(pc_cty, by = "cty") %>% left_join(pc_st, by = "st") %>%
  mutate(fallback = is.na(pc_cty), pc = coalesce(pc_cty, pc_st))

city_gdp <- tr %>% group_by(city) %>%
  summarise(gdp_usd = sum(pc * pop, na.rm = TRUE), pop = sum(pop, na.rm = TRUE),
            tracts = n(), tracts_state_fallback = sum(fallback), .groups = "drop") %>%
  mutate(gdp_per_capita = gdp_usd / pop, gdp_year = gdp_year)

f <- file.path(dir.desc, paste0("city_gdp_", gdp_year, ".csv"))
write_csv(city_gdp, f)
message("Wrote ", f, ": ", nrow(city_gdp), " cities; ",
        sum(tr$fallback), " of ", nrow(tr), " tracts used state GDP per capita.")
