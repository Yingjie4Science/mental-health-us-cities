"""Load the tract-level input bundle (see tools/build_inputs.py for how it is made)."""
import json
import os

import joblib
import numpy as np
import pandas as pd

FEATURES_DEFAULT = ['tcc_pct', 'dev_open_net_pct', 'dev_low_net_pct',
                    'dev_med_net_pct', 'dev_high_net_pct', 'elevation']


class RunData:
    """All inputs of one run (a set of cities / merged units).

    tracts   DataFrame, one row per tract, in the original tract order of each city
    pop      dict (city, GEOID) -> (prevalence array, population array)
    cities   DataFrame indexed by city id (TCC cap, GAM feature means, tier, R2)
    health   dict with odds_ratio_per_0.1_ndvi and cost_per_case_usd
    """

    def __init__(self, data_dir, run):
        self.run = run
        self.dir = os.path.join(data_dir, run)
        if not os.path.isdir(self.dir):
            raise FileNotFoundError(f"run folder not found: {self.dir}")
        self.tracts = pd.read_csv(os.path.join(self.dir, 'tracts.csv'), dtype={'city': str, 'GEOID': str})
        self.tracts = self.tracts.sort_values(['city', 'tract_order'], kind='stable').reset_index(drop=True)
        self.cities = pd.read_csv(os.path.join(self.dir, 'cities.csv'), dtype={'city': str}).set_index('city')
        pop = pd.read_csv(os.path.join(self.dir, 'pop_prevalence.csv'), dtype={'city': str, 'GEOID': str})
        self.pop = {k: (g['prevalence'].to_numpy(float), g['population'].to_numpy(float))
                    for k, g in pop.groupby(['city', 'GEOID'], sort=False)}
        with open(os.path.join(self.dir, 'health.json')) as f:
            self.health = json.load(f)
        self._models = {}

    def city_ids(self):
        return sorted(self.tracts['city'].unique())

    def model(self, city, version):
        """(fitted pygam model, feature list) or None if this city has no model of this version."""
        key = (city, version)
        if key not in self._models:
            pkl = os.path.join(self.dir, 'models', version, f'{city}.pkl')
            js = os.path.join(self.dir, 'models', version, f'{city}.json')
            if os.path.exists(pkl) and os.path.exists(js):
                with open(js) as f:
                    meta = json.load(f)
                self._models[key] = (joblib.load(pkl), meta.get('features', FEATURES_DEFAULT))
            else:
                self._models[key] = None
        return self._models[key]

    def feature_means(self, city):
        """GAM feature means of the city's training data, used to fill missing feature values."""
        row = self.cities.loc[city]
        return {f: float(row[f'mean_{f}']) for f in FEATURES_DEFAULT
                if f'mean_{f}' in row and np.isfinite(row[f'mean_{f}'])}
