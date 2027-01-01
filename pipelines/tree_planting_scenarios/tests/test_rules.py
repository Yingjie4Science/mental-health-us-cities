"""Independent planting-rule checks, including METHODS section 3.4.

All inputs here are synthetic, apart from the explicitly labelled worked example.
Run with ``python -m unittest discover -s tests -v`` from the tool directory.
"""
import unittest

import numpy as np
import pandas as pd

from treeplant import rules


def tracts(n=4):
    """Synthetic net areas use 10,000 m2 tracts: 100 m2 equals one pp."""
    d = pd.DataFrame({
        'city': ['0100001'] * n,
        'GEOID': [f'0100100{i + 1:04d}' for i in range(n)],
        'total_area_m2': [10000.] * n,
        'current_tcc': np.linspace(0, 60, n),
        'elevation': [100.] * n,
        'census_pop': [1000.] * n,
        'adult_pop': [750.] * n,
        'census_pop_whole': [1000.] * n,
        'adult_pop_whole': [750.] * n,
        'prevalence_2024': [.2] * n,
        'arid_city': [False] * n,
        'svi_rpl_themes': np.linspace(.1, .9, n),
        'tract_pop_worldpop': [900.] * n,
        'area_share_in_city': [1.] * n,
        'pop_share_method': ['geometry_whole'] * n,
    })
    for c in (21, 22, 31, 52, 71, 81, 82, 90, 95):
        d[f'net_m2_{c}'] = 500.
    for name in ('open', 'low', 'med', 'high'):
        d[f'dev_{name}_net_pct'] = 20.
    return d


class LinearGAM:
    """Transparent response makes actual class substitution independently testable."""
    def __init__(self, coefficients):
        self.coefficients = np.asarray(coefficients)

    def predict(self, x):
        return np.asarray(x) @ self.coefficients


class FakeData:
    run = 'synthetic'
    health = {'odds_ratio_per_0.1_ndvi': .931, 'cost_per_case_usd': 11000.}

    def __init__(self, coefficients=(.01, .005, .002)):
        self.gam = LinearGAM(coefficients)
        self.pop = {}

    def model(self, city, version):
        return self.gam, ['tcc_pct', 'dev_open_net_pct', 'dev_low_net_pct']

    def feature_means(self, city):
        return {}


class RuleTests(unittest.TestCase):
    def test_methods_four_tract_worked_example_arms_one_to_four(self):
        area = np.ones(4)
        baseline = np.array([2., 5., 25., 40.])
        h = np.array([15., 8., 15., 5.])
        svi = np.array([.60, .90, .95, .10])
        expected = {'uniform': [5., 5., 5., 5.], 'LowFirst': [15., 5., 0., 0.],
                    'floor': [12., 8., 0., 0.], 'SVI-first': [0., 5., 15., 0.]}
        for arm, increments in expected.items():
            with self.subTest(arm=arm):
                got = rules.allocate_vector(arm, area, baseline, svi, h, 20., ['A', 'B', 'C', 'D'])
                np.testing.assert_allclose(got, increments, atol=1e-12, rtol=0.)

    def test_land_classes_and_desert_mask(self):
        d = tracts()
        p = rules.prepare(d)
        np.testing.assert_allclose(p.room_open_pp, 20.)
        self.assertNotIn('room_81_pp', p)
        d['arid_city'] = True
        p = rules.prepare(d)
        np.testing.assert_allclose(p.room_open_pp, 10.)
        a = rules.allocate(p, 'A1', 'uniform', 5.)
        np.testing.assert_allclose(a[['add_52_pp', 'add_71_pp']], 0.)

    def test_a0_rank_roundoff_never_creates_class22_planting(self):
        d = tracts(2)
        d['total_area_m2'] = [2700., 20000.]
        d['current_tcc'] = [0., 60.]
        d['svi_rpl_themes'] = [.9, .1]
        for c in (21, 31, 52, 71):
            d[f'net_m2_{c}'] = 0.
        d.loc[0, 'net_m2_31'] = 817.32
        p = rules.prepare(d, {'percentile': None, 'gain_cap_pp': None})
        h = rules.headroom(p, 'A0')
        area = p.total_area_m2.to_numpy(float)
        # This fixture deliberately has (area*h)/area > h by one ulp. Before
        # clipping the tract vector, that residual became forbidden class 22.
        q = float(np.sum(area * h))
        raw = rules.allocate_vector('LowFirst', area, p.current_tcc, p.svi_rpl_themes, h, q, p.GEOID)
        self.assertGreater(float(raw[0]), float(h[0]))
        for arm in ('LowFirst', 'SVI-first'):
            a = rules.allocate(p, 'A0', arm, 5.)
            self.assertEqual(a.add_22_pp.tolist(), [0., 0.])
            self.assertEqual(float(a.delta_tcc.iloc[0]), float(h[0]))

    def test_cap_is_unweighted_linear_quantile_over_all_rows(self):
        d = tracts()
        d['total_area_m2'] = [1e3, 1e4, 1e5, 1e6]
        d['census_pop'] = [1000., 1000., 1000., 0.]
        p = rules.prepare(d)
        np.testing.assert_allclose(p.cap_value_used, np.quantile(d.current_tcc, .99, method='linear'))
        a = rules.allocate(p, 'A1', 'uniform', 5.)
        self.assertEqual(float(a.delta_tcc.iloc[-1]), 0.)
        self.assertTrue((a.delta_tcc <= 15. + 1e-10).all())

    def test_all_land_levels_bound_and_conserve_city_target(self):
        p = rules.prepare(tracts())
        previous_q = 0.
        for level in ('A0', 'A-0.25', 'A-0.5', 'A-0.75', 'A1'):
            totals = []
            for arm in ('uniform', 'LowFirst', 'floor', 'SVI-first'):
                a = rules.allocate(p, level, arm, 5.)
                self.assertTrue((a.delta_tcc >= -1e-10).all())
                self.assertTrue((a.delta_tcc <= a.headroom_pp + 1e-9).all())
                total = np.sum(p.total_area_m2.to_numpy() * a.delta_tcc.to_numpy())
                expected = min(5. * p.total_area_m2.sum(), np.sum(p.total_area_m2 * a.headroom_pp))
                self.assertAlmostEqual(total, expected, places=6)
                totals.append(total)
                if level == 'A0':
                    np.testing.assert_allclose(a.add_22_pp, 0.)
            np.testing.assert_allclose(totals, totals[0], atol=1e-6, rtol=0.)
            self.assertGreaterEqual(totals[0] + 1e-7, previous_q)
            previous_q = totals[0]

    def test_open_first_and_proportional_open_split(self):
        d = tracts()
        d.loc[:, [f'net_m2_{c}' for c in (21, 31, 52, 71)]] = [100., 200., 300., 400.]
        p = rules.prepare(d)
        a = rules.allocate(p, 'A1', 'LowFirst', 5.)
        first = a.iloc[0]
        self.assertGreater(first.add_22_pp, 0.)
        np.testing.assert_allclose(first[['add_21_pp', 'add_31_pp', 'add_52_pp', 'add_71_pp']].to_numpy(float), [1., 2., 3., 4.])

    def test_exclusion_boundary_conditions_and_rows_retained(self):
        d = tracts(6)
        d['GEOID'] = ['01001000100', '01001000200', '01001980000', '01001989900', '01001990000', '01001000600']
        d['census_pop'] = [49., 50., 499., 500., 100., 1000.]
        p = rules.prepare(d)
        self.assertEqual(p.excluded_from_planting.tolist(), [True, False, True, False, False, False])
        a = rules.allocate(p, 'A1', 'LowFirst', 5.)
        self.assertEqual(len(a), 6)
        np.testing.assert_allclose(a.loc[p.excluded_from_planting, 'delta_tcc'], 0.)
        # Excluded rows still contribute their area to the target denominator.
        self.assertAlmostEqual(float(np.sum(d.total_area_m2 * a.delta_tcc)), 5. * d.total_area_m2.sum(), places=6)

    def test_geoid_ties_and_missing_svi_last(self):
        d = tracts()
        d['current_tcc'] = [10., 10., 10., 60.]
        d['GEOID'] = ['01001000300', '01001000100', '01001000200', '01001000400']
        d['svi_rpl_themes'] = [np.nan, .5, .5, .9]
        p = rules.prepare(d)
        for rule in ('LowFirst', 'SVI-first'):
            a = rules.allocate(p, 'A1', rule, 2.5)
            got = a.set_index('GEOID').delta_tcc
            self.assertAlmostEqual(got['01001000100'], 10.)
            self.assertAlmostEqual(got['01001000300'], 0.)

    def test_arbitrary_table_rejects_invalid_keys_duplicates_and_amounts(self):
        p = rules.prepare(tracts())
        good = p[['city', 'GEOID']].iloc[[0]].copy()
        good['add_open_pp'] = 1.
        good['add_22_pp'] = 0.
        a = rules.validate_allocation(p, good, 'A1')
        self.assertAlmostEqual(float(a.delta_tcc.sum()), 1.)
        bad_tables = [pd.concat([good, good], ignore_index=True)]
        bad = good.copy(); bad['GEOID'] = '99999999999'; bad_tables.append(bad)
        bad = good.copy(); bad['city'] = '9999999'; bad_tables.append(bad)
        bad = good.copy(); bad['add_open_pp'] = 16.; bad_tables.append(bad)
        bad = good.copy(); bad['add_open_pp'] = -1.; bad_tables.append(bad)
        bad = good.copy(); bad['add_open_pp'] = np.nan; bad_tables.append(bad)
        for bad in bad_tables:
            with self.subTest(bad=bad.to_dict('list')):
                with self.assertRaises(ValueError):
                    rules.validate_allocation(p, bad, 'A1')
        d = tracts(); d.loc[0, 'census_pop'] = 0.
        with self.assertRaises(ValueError):
            rules.validate_allocation(rules.prepare(d), good, 'A1')

    def test_prevalence_rr_uses_adults_and_keeps_missing_cases_na(self):
        d = tracts()
        d.loc[1, 'prevalence_2024'] = np.nan
        p = rules.prepare(d)
        a = rules.allocate(p, 'A1', 'uniform', 5.)
        s = rules.score(FakeData(), '0100001', p, a, 'a')
        ndvi = float(s.delta_ndvi.iloc[0])
        odds = .931 ** (ndvi / .1)
        rr = odds / (.8 + .2 * odds)
        self.assertAlmostEqual(float(s.pd_cases.iloc[0]), max(0., 1. - rr) * .2 * 750., places=8)
        self.assertTrue(np.isnan(s.pd_cases.iloc[1]))
        self.assertTrue((s.pd_cases.dropna() <= .2 * 750.).all())
        self.assertTrue(np.isnan(s.pd_cases_tcc_only.iloc[1]))
        # A missing prevalence remains missing even when the row receives no planting.
        d.loc[1, 'census_pop'] = 0.
        p = rules.prepare(d)
        a = rules.allocate(p, 'A1', 'uniform', 5.)
        s = rules.score(FakeData(), '0100001', p, a, 'a')
        self.assertTrue(np.isnan(s.pd_cases.iloc[1]))

    def test_class_substitution_and_tcc_only_diagnostic(self):
        p = rules.prepare(tracts())
        a = rules.allocate(p, 'A1', 'uniform', 5.)
        s = rules.score(FakeData(), '0100001', p, a, 'a')
        tcc_change = np.round(p.current_tcc + a.delta_tcc, 4) - np.round(p.current_tcc, 4)
        dev21_change = np.round(p.dev_open_net_pct - a.add_21_pp, 4) - p.dev_open_net_pct
        dev22_change = np.round(p.dev_low_net_pct - a.add_22_pp, 4) - p.dev_low_net_pct
        expected_raw = .01 * tcc_change + .005 * dev21_change + .002 * dev22_change
        np.testing.assert_allclose(s.delta_ndvi_raw, expected_raw, atol=1e-14, rtol=0.)
        np.testing.assert_allclose(s.delta_ndvi_tcc_only, .01 * tcc_change, atol=1e-14, rtol=0.)
        self.assertTrue((s.pd_cases_tcc_only >= s.pd_cases - 1e-12).all())
        costs = {21: 13.7, 31: 27.9, 52: 15.9, 71: 13.7, 22: 41.1}
        explicit = sum(a[f'add_{c}_pp'].to_numpy() / 100. * p.total_area_m2.to_numpy() * cost for c, cost in costs.items())
        np.testing.assert_allclose(s.cost_usd_all, explicit)

    def test_zero_response_cost_parameter_and_no_reallocation(self):
        p = rules.prepare(tracts())
        a = rules.allocate(p, 'A1', 'uniform', 5.)
        data = FakeData(coefficients=(-.01, 0., 0.))
        s = rules.score(data, '0100001', p, a, 'a')
        np.testing.assert_allclose(s.delta_ndvi, 0.)
        np.testing.assert_allclose(s.pd_cases, 0.)
        np.testing.assert_allclose(s.cost_usd, 0.)
        self.assertGreater(float(s.cost_usd_all.sum()), 0.)
        np.testing.assert_allclose(s.delta_tcc, a.delta_tcc)
        charged = rules.score(data, '0100001', p, a, 'a', {'exclude_zero_response_cost': False})
        np.testing.assert_allclose(charged.cost_usd, charged.cost_usd_all)

    def test_fill_uses_open_stage_and_resumes_floor_at_updated_canopy(self):
        d = tracts(3)
        d['current_tcc'] = [0., 8., 50.]
        for c in (21, 31, 52, 71):
            d[f'net_m2_{c}'] = 0.
        d['net_m2_21'] = [200., 100., 0.]
        d['net_m2_22'] = [1000., 1000., 0.]
        p = rules.prepare(d)
        a = rules.allocate(p, 'A-fill', 'floor', 3.)
        np.testing.assert_allclose(a.delta_tcc, [8., 1., 0.], atol=1e-12)
        np.testing.assert_allclose(a.add_open_pp, [2., 1., 0.], atol=1e-12)
        np.testing.assert_allclose(a.add_22_pp, [6., 0., 0.], atol=1e-12)
        for arm in ('uniform', 'LowFirst', 'floor', 'SVI-first'):
            fill = rules.allocate(p, 'A-fill', arm, .5)
            open_only = rules.allocate(p, 'A0', arm, .5)
            np.testing.assert_allclose(fill.delta_tcc, open_only.delta_tcc)
            np.testing.assert_allclose(fill.add_22_pp, 0.)

    def test_partial_access_limits_class22_in_every_tract(self):
        d = tracts()
        for c in (21, 31, 52, 71):
            d[f'net_m2_{c}'] = 0.
        d['net_m2_22'] = 2000.
        p = rules.prepare(d)
        for alpha in (0., .25, .5, .75, 1.):
            a = rules.allocate(p, alpha, 'LowFirst', 50.)
            expected = np.minimum(alpha * 20., np.maximum(0., np.minimum(p.cap_value_used - p.current_tcc, 15.)))
            np.testing.assert_allclose(a.add_22_pp, expected)
            self.assertAlmostEqual(a.attrs['shortfall_pp'], 50. - np.mean(expected))

    def test_exclusion_basis_and_cap_parameters(self):
        d = tracts()
        d.loc[0, 'GEOID'] = '01001980000'
        d.loc[0, 'census_pop'] = 250.
        d.loc[0, 'census_pop_whole'] = 1000.
        in_city = rules.prepare(d)
        whole = rules.prepare(d, {'exclusion_basis': 'whole_tract'})
        self.assertTrue(in_city.excluded_from_planting.iloc[0])
        self.assertFalse(whole.excluded_from_planting.iloc[0])
        off = rules.prepare(d, {'apply_exclusions': False, 'percentile': None, 'gain_cap_pp': 3.})
        a = rules.allocate(off, 'A1', 'uniform', 5.)
        np.testing.assert_allclose(a.delta_tcc, 3.)
        self.assertEqual(float(off.cap_value_used.iloc[0]), 100.)
        lower = rules.prepare(d, {'percentile': 50., 'gain_cap_pp': None, 'apply_exclusions': False})
        self.assertEqual(float(lower.cap_value_used.iloc[0]), 30.)

    def test_per_class_external_table_obeys_land_level_and_allowed_classes(self):
        d = tracts()
        d['arid_city'] = True
        p = rules.prepare(d)
        t = p[['city', 'GEOID']].iloc[[0]].copy()
        t['add_21_pp'], t['add_31_pp'] = 1., 1.
        t['add_22_pp'] = 1.
        a = rules.validate_allocation(p, t, 'A1')
        self.assertEqual(float(a.delta_tcc.sum()), 3.)
        with self.assertRaises(ValueError):
            rules.validate_allocation(p, t, 'A0')
        t['add_52_pp'] = .1
        with self.assertRaises(ValueError):
            rules.validate_allocation(p, t, 'A1')

    def test_above_ceiling_baseline_is_preserved_in_gam(self):
        p = rules.prepare(tracts())
        a = rules.allocate(p, 'A1', 'LowFirst', 5.)
        s = rules.score(FakeData(), '0100001', p, a, 'a')
        self.assertLess(float(p.cap_value_used.iloc[-1]), float(p.current_tcc.iloc[-1]))
        self.assertEqual(float(s.tcc_used_in_gam.iloc[-1]), float(p.current_tcc.iloc[-1]))
        self.assertEqual(float(s.cost_usd_all.iloc[-1]), 0.)

    def test_external_table_rejects_unknown_classes_and_inconsistent_aggregates(self):
        p = rules.prepare(tracts())
        t = p[['city', 'GEOID']].iloc[[0]].copy()
        t['add_21_pp'], t['add_22_pp'] = 1., 0.
        unknown = t.copy(); unknown['add_81_pp'] = 1.
        unknown_zero = t.copy(); unknown_zero['add_999_pp'] = 0.
        bad_tables = [unknown, unknown_zero]
        for value in (2., -1., np.nan, np.inf):
            bad = t.copy(); bad['add_open_pp'] = value; bad_tables.append(bad)
        for bad in bad_tables:
            with self.subTest(bad=bad.to_dict('list')):
                with self.assertRaises(ValueError):
                    rules.validate_allocation(p, bad, 'A1')
        good = t.copy(); good['add_open_pp'] = 1.
        self.assertEqual(float(rules.validate_allocation(p, good, 'A1').delta_tcc.sum()), 1.)


if __name__ == '__main__':
    unittest.main()
