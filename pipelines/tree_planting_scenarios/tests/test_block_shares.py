"""Population share boundaries and age-specific fallback."""
import importlib.util
from pathlib import Path
import unittest

import pandas as pd

# Repository root: tests/ -> tree_planting_scenarios/ -> pipelines/ -> root
ROOT = Path(__file__).resolve().parents[3]
spec = importlib.util.spec_from_file_location('block_shares', ROOT / 'code' / '00e-block-pop-share.py')
blocks = importlib.util.module_from_spec(spec)
spec.loader.exec_module(blocks)


class ShareTests(unittest.TestCase):
    def test_adult_population_cap(self):
        from tools.build_tract_addon import cap_adults
        adults, capped = cap_adults(pd.Series([5.5, 4., 2.]), pd.Series([5., 4., 3.]))
        self.assertEqual(adults.tolist(), [5., 4., 2.])
        self.assertEqual(capped.tolist(), [True, False, False])

    def test_positive_denominators_include_true_zero(self):
        ratio, fallback = blocks.share(*map(pd.Series, ([3, 0], [4, 4], [8, 8], [.8, .9])))
        self.assertEqual(ratio.tolist(), [.75, 0.])
        self.assertFalse(fallback.any())

    def test_only_zero_count_with_positive_control_uses_area(self):
        ratio, fallback = blocks.share(*map(pd.Series, ([0, 0], [0, 0], [9, 0], [.7, .8])))
        self.assertEqual(ratio.tolist(), [.7, 0.])
        self.assertEqual(fallback.tolist(), [True, False])
