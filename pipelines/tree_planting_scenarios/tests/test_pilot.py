"""Integration checks for opt-in dispatch and external allocation CSV scoring.

Uses synthetic tracts and a transparent fitted-model replacement; no shared
drive, network, environment modification or real study input is required.
"""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import numpy as np
import pandas as pd

from treeplant import pilot, run
from test_rules import FakeData, tracts


def config(folder):
    return {'data_dir': 'synthetic-input', 'output_dir': str(folder / 'output'),
            'runs': ['study77'], 'expected_rows': 14424, 'expected_cities': 73, 'targets_pp': [5], 'gam_versions': ['a'],
            'strategies': ['lowtcc'],
            'conversions': {'V2': {'cost_per_m2': {'21': 13.7, '31': 27.9, '52': 15.9, '71': 13.7, '22': 41.1}}},
            'land_levels': ['A0', 'A1'], 'siting_rules': ['uniform'],
            'rules': {'addon': 'synthetic-addon', 'city_output': str(folder / 'canonical.csv')}}


def study_frame():
    """Match the required 73-city/14,424-row shape with synthetic keys."""
    pieces = []
    for city in range(73):
        n = 198 if city < 43 else 197
        f = tracts(n)
        f['city'] = f'{city + 1:07d}'
        f['GEOID'] = [f'{city + 1:05d}{i + 1:06d}' for i in range(n)]
        pieces.append(f)
    return pd.concat(pieces, ignore_index=True)


class PilotIntegrationTests(unittest.TestCase):
    def test_configured_target_and_coverage(self):
        frame = study_frame().iloc[:10].copy()
        city = frame.city.iloc[0]
        data = FakeData()
        data.cities = pd.DataFrame({'tcc_cap': [60.]}, index=[city])
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config(Path(tmp))
            cfg.update(targets_pp=[3], expected_cities=1, expected_rows=10)
            with patch('treeplant.pilot.RunData', return_value=data), patch('treeplant.pilot.joined', return_value=frame):
                result = pilot.run(cfg)
            self.assertTrue(result.target_pp.eq(3).all())
            np.testing.assert_allclose(result.target_area_m2, frame.total_area_m2.sum() * .03)
            np.testing.assert_allclose(result.shortfall_pp, np.maximum(0, 3 - result.achieved_pp))
            self.assertTrue(Path(cfg['rules']['city_output']).exists())

    def test_invalid_age_counts_withhold_canonical_output(self):
        frame = study_frame().iloc[:10].copy()
        frame.loc[frame.index[0], 'adult_pop'] = frame.census_pop.iloc[0] + 1
        data = FakeData()
        data.cities = pd.DataFrame({'tcc_cap': [60.]}, index=[frame.city.iloc[0]])
        with tempfile.TemporaryDirectory() as tmp:
            cfg = config(Path(tmp))
            cfg.update(expected_cities=1, expected_rows=10)
            with patch('treeplant.pilot.RunData', return_value=data), patch('treeplant.pilot.joined', return_value=frame):
                with self.assertRaisesRegex(ValueError, 'strict validation failed'):
                    pilot.run(cfg)
            self.assertFalse(Path(cfg['rules']['city_output']).exists())
            self.assertTrue((Path(cfg['output_dir']) / 'invalid_population.csv').exists())

    def test_strict_runner_rejects_missing_population_and_emits_coverage(self):
        frame = study_frame()
        frame.loc[0, 'census_pop'] = np.nan
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            canonical = folder / 'canonical.csv'
            canonical.write_text('accepted result retained\n')
            with patch('treeplant.pilot.RunData', return_value=FakeData()), patch('treeplant.pilot.joined', return_value=frame), patch('treeplant.pilot.score') as scorer:
                with self.assertRaisesRegex(ValueError, 'population shares unavailable: 1 rows in 1 cities; full pilot blocked'):
                    pilot.run(cfg)
            scorer.assert_not_called()
            coverage = pd.read_csv(folder / 'output' / 'input_coverage.csv', dtype={'city': str}).set_index('city')
            self.assertEqual(int(coverage.tracts.sum()), 14424)
            self.assertEqual(len(coverage), 73)
            self.assertEqual(int(coverage.missing_population.sum()), 1)
            self.assertEqual(int(coverage.loc[frame.city.iloc[0], 'tracts']), 198)
            self.assertEqual(canonical.read_text(), 'accepted result retained\n')
            self.assertFalse((folder / 'output' / 'city_summary.csv').exists())

    def test_partial_preview_excludes_entire_incomplete_cities_and_preserves_canonical(self):
        frame = study_frame()
        first_per_city = frame.groupby('city').head(1)
        frame.loc[first_per_city.index[1:], 'census_pop'] = np.nan
        kept_city = first_per_city.city.iloc[0]
        # Only one row is missing in each incomplete city. A row-wise drop would
        # leave 14,352 rows and alter every city target, so require a whole-city gate.
        data = FakeData()
        data.cities = pd.DataFrame({'tcc_cap': [60.]}, index=[kept_city])
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            cfg['rules']['allow_partial'] = True
            canonical = folder / 'canonical.csv'
            canonical.write_text('accepted full pilot retained\n')
            captured = io.StringIO()
            with patch('treeplant.pilot.RunData', return_value=data), patch('treeplant.pilot.joined', return_value=frame), contextlib.redirect_stdout(captured):
                result = pilot.run(cfg)
            self.assertIn('PARTIAL PREVIEW: 1/73 cities, 198/14424 tract rows', captured.getvalue())
            self.assertEqual(result.city.unique().tolist(), [kept_city])
            self.assertEqual(len(result), 2)  # A0 and A1, one arm, one GAM.
            self.assertTrue((result.tracts == 198).all())
            coverage = pd.read_csv(folder / 'output' / 'input_coverage.csv', dtype={'city': str})
            self.assertEqual(len(coverage), 73)
            self.assertEqual(int(coverage.missing_population.sum()), 72)
            for level in ('A0', 'A1'):
                scored = pd.read_csv(folder / 'output' / f'{level}_uniform_a.csv.gz', dtype={'city': str})
                self.assertEqual(len(scored), 198)
                self.assertEqual(scored.city.unique().tolist(), [kept_city])
            self.assertEqual(canonical.read_text(), 'accepted full pilot retained\n')

    def test_partial_cli_option_requires_explicit_request(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            path = folder / 'config.json'
            path.write_text(json.dumps(cfg))
            with patch('sys.argv', ['treeplant.pilot', '--config', str(path), '--allow-partial']), patch('treeplant.pilot.run') as runner:
                pilot.main()
            self.assertTrue(runner.call_args.args[0]['rules']['allow_partial'])
            with patch('sys.argv', ['treeplant.pilot', '--config', str(path)]), patch('treeplant.pilot.run') as runner:
                pilot.main()
            self.assertNotIn('allow_partial', runner.call_args.args[0]['rules'])

    def test_absent_rules_uses_legacy_entrypoint(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            del cfg['rules']
            path = folder / 'config.json'
            path.write_text(json.dumps(cfg))
            with patch('sys.argv', ['treeplant.run', '--config', str(path)]), patch('treeplant.pilot.run') as opt_in, patch('treeplant.run.RunData', side_effect=RuntimeError('legacy input boundary')) as legacy:
                with self.assertRaisesRegex(RuntimeError, 'legacy input boundary'):
                    run.main()
            legacy.assert_called_once_with('synthetic-input', 'study77')
            opt_in.assert_not_called()

    def test_run_cli_dispatches_only_opted_in_config_and_preserves_overrides(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            path = folder / 'config.json'
            path.write_text(json.dumps(cfg))
            with patch('sys.argv', ['treeplant.run', '--config', str(path), '--data-dir', 'override-input', '--out', str(folder / 'override-output')]), patch('treeplant.pilot.run') as opt_in, patch('treeplant.run.RunData') as legacy:
                run.main()
            opt_in.assert_called_once()
            legacy.assert_not_called()
            passed = opt_in.call_args.args[0]
            self.assertEqual(passed['data_dir'], 'override-input')
            self.assertEqual(passed['output_dir'], str(folder / 'override-output'))
            self.assertIn('_conversions', passed)

    def test_public_config_is_serializable_despite_runtime_conversion_objects(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            cfg['_conversions'] = [object()]
            cfg['_strategies'] = {'not_json': object()}
            # Stop at the first data access, after config writing. This isolates
            # a previously vulnerable API boundary without mocking json.dumps.
            with patch('treeplant.pilot.RunData', side_effect=RuntimeError('synthetic data boundary')):
                with self.assertRaisesRegex(RuntimeError, 'synthetic data boundary'):
                    pilot.run(cfg)
            saved = json.loads((folder / 'output' / 'config_used.json').read_text())
            self.assertEqual(saved, {k: v for k, v in cfg.items() if not k.startswith('_')})

    def test_sparse_external_csv_scores_all_rows_and_preserves_canonical_output(self):
        frame = study_frame()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            canonical = folder / 'canonical.csv'
            canonical.write_text('previous pilot results\n')
            allocation = frame[['city', 'GEOID']].iloc[[0]].copy()
            allocation['add_open_pp'], allocation['add_22_pp'] = 1., 0.
            input_csv = folder / 'allocation.csv'
            allocation.to_csv(input_csv, index=False)
            with patch('treeplant.pilot.RunData', return_value=FakeData()), patch('treeplant.pilot.joined', return_value=frame), contextlib.redirect_stdout(io.StringIO()):
                result = pilot.run(cfg, str(input_csv), 'A0')
            self.assertEqual(len(result), 73)
            self.assertEqual(int(result.tracts.sum()), 14424)
            self.assertEqual(canonical.read_text(), 'previous pilot results\n')
            scored = pd.read_csv(folder / 'output' / 'A0_external_a.csv.gz', dtype={'city': str, 'GEOID': str})
            self.assertEqual(len(scored), 14424)
            self.assertEqual(int((scored.delta_tcc > 0).sum()), 1)
            self.assertEqual(float(scored.delta_tcc.sum()), 1.)
            first = scored[(scored.city == allocation.city.iloc[0]) & (scored.GEOID == allocation.GEOID.iloc[0])].iloc[0]
            self.assertAlmostEqual(first.delta_ndvi, .00875, places=12)
            self.assertAlmostEqual(first.delta_ndvi_tcc_only, .01, places=12)
            self.assertGreater(first.pd_cases, 0.)
            self.assertGreater(first.cost_usd, 0.)
            self.assertTrue((scored.add_22_pp == 0).all())
            self.assertTrue((scored.loc[scored.delta_tcc == 0, 'cost_usd_all'] == 0).all())

    def test_bridge_final_stage_matches_main_and_adult_step_changes_only_denominator(self):
        frame = study_frame()
        lowest = frame.groupby('city').head(1).index
        frame.loc[lowest, ['census_pop', 'adult_pop']] = 0.
        data = FakeData()
        data.cities = pd.DataFrame({'tcc_cap': [60.] * 73}, index=frame.city.unique())
        data.pop = {(city, geoid): (np.array([.15]), np.array([900.]))
                    for city, geoid in frame[['city', 'GEOID']].itertuples(index=False, name=None)}
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            cfg = config(folder)
            cfg['siting_rules'] = ['LowFirst']
            with patch('treeplant.pilot.RunData', return_value=data), patch('treeplant.pilot.joined', return_value=frame), contextlib.redirect_stdout(io.StringIO()):
                result = pilot.run(cfg)
            bridge = pd.read_csv(folder / 'output' / 'bridge.csv', dtype={'city': str})
            self.assertEqual(len(bridge), 73 * 7)
            self.assertEqual(set(bridge.stage), {'classes', 'exclusions', 'caps', 'within_tract_open_first', 'zero_response_cost', 'adults', 'places2024'})
            final = bridge[bridge.stage == 'places2024'].set_index('city').sort_index()
            main = result[result.land_level == 'A0'].set_index('city').sort_index()
            for col in ('pd_cases', 'cost_usd', 'cost_usd_all'):
                np.testing.assert_allclose(final[col], main[col], atol=1e-8, rtol=1e-13)
            np.testing.assert_allclose(final.added_canopy_m2, main.achieved_area_m2, atol=1e-7, rtol=1e-13)
            adults = bridge[bridge.stage == 'adults'].set_index('city').sort_index()
            legacy_pop = bridge[bridge.stage == 'zero_response_cost'].set_index('city').sort_index()
            self.assertTrue((legacy_pop.pd_cases > 0).all())
            np.testing.assert_allclose(adults.pd_cases, legacy_pop.pd_cases * 750. / 900., atol=1e-8, rtol=1e-12)
            np.testing.assert_allclose(adults.cost_usd, legacy_pop.cost_usd, atol=1e-8, rtol=1e-13)


if __name__ == '__main__':
    unittest.main()
