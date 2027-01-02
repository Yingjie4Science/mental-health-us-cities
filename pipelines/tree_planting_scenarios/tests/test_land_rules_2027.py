"""Checks for the three land rules decided 2027-01-02 (decisions M10c, AB1, L2a).

Synthetic inputs only. Defaults must reproduce the earlier behaviour exactly.
"""
import unittest

import numpy as np
import pandas as pd

from treeplant import rules
from test_rules import tracts, FakeData

MED = 'MEDITERRANEAN CALIFORNIA'
MAIN_OPTS = dict(ecoregion_open_classes={MED: [21, 31], 'NORTH AMERICAN DESERTS': [21, 31]},
                 area_basis='in_city', percentile_basis='non_excluded')


def scored(frame, level='A0', rule='LowFirst', opts=None):
    al = rules.allocate(frame, level, rule, 5., opts)
    return al, rules.score(FakeData(), frame.city.iloc[0], frame, al, 'a', opts)


class MediterraneanClasses(unittest.TestCase):
    """M10c: 52 Shrub/Scrub and 71 Grassland/Herbaceous are not plantable in ecoregion 11."""

    def test_mediterranean_city_uses_only_21_and_31(self):
        d = tracts().assign(main_L1=MED)
        f = rules.prepare(d, MAIN_OPTS)
        self.assertEqual(f.attrs['open_classes'], [21, 31])
        self.assertTrue(np.allclose(f.room_open_pp, 10.))  # 500 + 500 m2 of 10,000 m2
        al = rules.allocate(f, 'A1', 'uniform', 5., MAIN_OPTS)
        self.assertEqual(al[['add_52_pp', 'add_71_pp']].abs().to_numpy().max(), 0.)

    def test_sensitivity_and_other_ecoregions_keep_52_71(self):
        d = tracts().assign(main_L1=MED)
        self.assertEqual(rules.prepare(d, dict(MAIN_OPTS, ecoregion_open_classes={})).attrs['open_classes'],
                         [21, 31, 52, 71])
        other = tracts().assign(main_L1='EASTERN TEMPERATE FORESTS')
        self.assertEqual(rules.prepare(other, MAIN_OPTS).attrs['open_classes'], [21, 31, 52, 71])
        missing = tracts().assign(main_L1=np.nan)  # e.g. Washington, DC has no main_L1
        self.assertEqual(rules.prepare(missing, MAIN_OPTS).attrs['open_classes'], [21, 31, 52, 71])

    def test_desert_flag_still_applies_without_ecoregion_column(self):
        d = tracts().assign(arid_city=True)
        self.assertEqual(rules.prepare(d, MAIN_OPTS).attrs['open_classes'], [21, 31])


class InCityArea(unittest.TestCase):
    """AB1: target, allocation, shortfall and cost use tract area x in-city share."""

    def test_wholly_inside_city_is_identical_to_whole_tract(self):
        d = tracts(6)
        for level in ('A0', 'A-fill', 'A1'):
            for rule in ('uniform', 'LowFirst', 'floor', 'SVI-first'):
                a_whole, s_whole = scored(rules.prepare(d, {}), level, rule, {})
                a_city, s_city = scored(rules.prepare(d, {'area_basis': 'in_city'}), level, rule,
                                        {'area_basis': 'in_city'})
                cols = ['delta_tcc', 'pd_cases', 'cost_usd', 'cost_usd_all']
                pd.testing.assert_frame_equal(s_whole[cols], s_city[cols])
                self.assertEqual(a_whole.attrs['Q_m2'], a_city.attrs['Q_m2'])

    def test_partial_share_weights_target_allocation_and_cost(self):
        d = tracts(4)
        d['area_share_in_city'] = [1., .5, .25, 1.]
        f = rules.prepare(d, {'area_basis': 'in_city'})
        w = 10000. * np.array([1., .5, .25, 1.])
        np.testing.assert_array_equal(f.total_area_m2.to_numpy(), w)
        np.testing.assert_array_equal(f.total_area_m2_whole.to_numpy(), 10000.)
        # Rooms, and so headroom, stay in pp of the whole tract.
        whole = rules.prepare(d, {})
        np.testing.assert_array_equal(f.room_open_pp.to_numpy(), whole.room_open_pp.to_numpy())
        al, out = scored(f, 'A0', 'uniform', {'area_basis': 'in_city'})
        self.assertAlmostEqual(al.attrs['target_area_m2'], .05 * w.sum())
        self.assertAlmostEqual(float(w @ al.delta_tcc) / 100, al.attrs['achieved_area_m2'])
        self.assertAlmostEqual(al.attrs['achieved_pp'], 5.)
        planted = sum(out[f'area_nlcd{k}_m2'] for k in rules.CLASSES)
        np.testing.assert_allclose(planted, out.delta_tcc * w / 100)
        cost = sum(out[f'area_nlcd{k}_m2'] * rules.DEFAULT_COST[k] for k in rules.CLASSES)
        np.testing.assert_allclose(out.cost_usd_all, cost)

    def test_shortfall_measured_against_in_city_target(self):
        d = tracts(2)
        d['current_tcc'] = [0., 0.]
        for c in (21, 22, 31, 52, 71):
            d[f'net_m2_{c}'] = 0.
        d['net_m2_21'] = [400., 0.]  # tract 1: 4 pp room; tract 2: none
        d['area_share_in_city'] = [1., .25]
        opts = {'area_basis': 'in_city', 'percentile': None}
        al = rules.allocate(rules.prepare(d, opts), 'A0', 'LowFirst', 5., opts)
        # In-city area 12,500 m2: target 625 m2, capacity 400 m2 -> 3.2 pp achieved.
        self.assertAlmostEqual(al.attrs['target_area_m2'], 625.)
        self.assertAlmostEqual(al.attrs['achieved_area_m2'], 400.)
        self.assertAlmostEqual(al.attrs['achieved_pp'], 3.2)
        self.assertAlmostEqual(al.attrs['shortfall_pp'], 1.8)

    def test_invalid_share_is_rejected(self):
        for bad in (0., -.1, 1.5, np.nan):
            d = tracts()
            d.loc[1, 'area_share_in_city'] = bad
            with self.assertRaises(ValueError):
                rules.prepare(d, {'area_basis': 'in_city'})
        with self.assertRaises(ValueError):
            rules.prepare(tracts(), {'area_basis': 'city'})


class CeilingOverPlantableTracts(unittest.TestCase):
    """L2a: C99 over non-excluded tracts, unweighted."""

    def test_excluded_green_tract_no_longer_sets_the_ceiling(self):
        d = tracts(5)
        d['current_tcc'] = [10., 20., 30., 40., 90.]
        d.loc[4, 'census_pop'] = 10.  # excluded: fewer than 50 in-city residents
        old = rules.prepare(d, {})
        new = rules.prepare(d, {'percentile_basis': 'non_excluded'})
        self.assertAlmostEqual(old.cap_value_used.iloc[0], np.percentile(d.current_tcc, 99))
        self.assertAlmostEqual(new.cap_value_used.iloc[0], np.percentile([10., 20., 30., 40.], 99))
        self.assertTrue(new.excluded_from_planting.iloc[4])

    def test_unweighted_and_default_unchanged(self):
        d = tracts(5)
        d['current_tcc'] = [10., 20., 30., 40., 90.]
        d['total_area_m2'] = [1e6, 1., 1., 1., 1.]
        f = rules.prepare(d, {'percentile_basis': 'non_excluded'})
        self.assertAlmostEqual(f.cap_value_used.iloc[0], np.percentile(d.current_tcc, 99))
        base = rules.prepare(d, {})
        explicit = rules.prepare(d, {'percentile_basis': 'all', 'area_basis': 'whole_tract'})
        pd.testing.assert_frame_equal(base.drop(columns=['percentile_basis', 'area_basis']),
                                      explicit.drop(columns=['percentile_basis', 'area_basis']))

    def test_all_excluded_city_plants_nothing(self):
        d = tracts(3).assign(census_pop=0.)
        f = rules.prepare(d, {'percentile_basis': 'non_excluded'})
        self.assertEqual(rules.headroom(f, 'A1').max(), 0.)
        with self.assertRaises(ValueError):
            rules.prepare(d, {'percentile_basis': 'weighted'})


if __name__ == '__main__':
    unittest.main()
