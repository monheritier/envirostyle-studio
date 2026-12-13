"""1.0.8 QA for legacy original, HEX-generated and high-contrast palettes.

This tests actual renderer roles (not merely the swatches). The Oklab
weighted distances are *relative* perceptual signals, not a usability or
colour-vision-accessibility certification. No QGIS runtime is required.
"""

import itertools
import json
import unittest
from pathlib import Path

from envirostyle_qgis.envirostyle.high_contrast import report
from envirostyle_qgis.envirostyle.matching import distance, match_palettes
from envirostyle_qgis.envirostyle.makeover import PRESETS
from envirostyle_qgis.envirostyle.vocabulary import _validate_entry, _with_high_contrast

ROOT = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
WEIGHTS = {'water': 2, 'green': 2, 'built': 2,
           'roads': 2, 'background': 1, 'accent': 1}
ROLE_ORDER = ('water', 'green', 'built', 'accent', 'roads')


def similarity_distance(a, b):
    """Role-weighted Oklab distance; normalise to 0..1-ish scale."""
    return sum(weight * distance(a[key], b[key])
               for key, weight in WEIGHTS.items()) / sum(WEIGHTS.values())


class ExistingPaletteRegression(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.bundled = json.loads((ROOT / 'envirostyle/vocabulary.json')
                                 .read_text(encoding='utf-8'))
        cls.originals = [x for x in cls.bundled['palettes']
                         if x['group'] == 'envirostyle_originali']

    def test_original_library_preserved_and_styles_well_separated(self):
        self.assertEqual(len(self.originals), 10)
        self.assertEqual(set(self.bundled['collections']['envirostyle_originali']['ids']),
                         {p['id'] for p in self.originals})
        for left, right in itertools.combinations(self.originals, 2):
            with self.subTest(a=left['id'], b=right['id']):
                self.assertGreater(similarity_distance(left['map_roles'],
                                                       right['map_roles']), .059)
        # Dark maps must stay dark and the quiet risk basemap must stay quiet.
        roles = {p['id']: p['map_roles'] for p in self.originals}
        from envirostyle_qgis.envirostyle.matching import to_oklch
        self.assertLess(to_oklch(roles['es_notte']['background'])[0], .35)
        self.assertGreater(to_oklch(roles['es_base_rischio']['background'])[0], .92)

    def test_bundled_entries_and_visible_swatch_colors_are_consistent(self):
        self.assertEqual(self.bundled['total_palettes'], len(self.bundled['palettes']))
        for p in self.bundled['palettes']:
            with self.subTest(palette=p['id']):
                self.assertIs(_validate_entry(p), p)
                self.assertEqual([s['hex'] for s in p['swatches']],
                                 [p['map_roles'][r] for r in ROLE_ORDER])
                self.assertEqual(p['classification'], 'basemap_design_only')

    def test_legacy_high_contrast_variants_report_real_swatches(self):
        d = _with_high_contrast(json.loads(json.dumps(self.bundled)))
        self.assertEqual(len(d['palettes']), 2 * len(self.bundled['palettes']))
        entries = {p['id']: p for p in d['palettes']}
        for original in self.bundled['palettes']:
            variant = entries[original['id'] + '_hc']
            with self.subTest(palette=original['id']):
                self.assertEqual(variant['variant_of'], original['id'])
                self.assertEqual(original['map_roles'],
                                 next(p for p in self.bundled['palettes']
                                      if p['id'] == original['id'])['map_roles'])
                self.assertEqual([s['hex'] for s in variant['swatches']],
                                 [variant['map_roles'][r] for r in ROLE_ORDER])
                self.assertEqual(variant['classification'], 'basemap_design_only')
                for check in report(variant['map_roles'], variant['outlines']):
                    if check['outline']:
                        self.assertGreaterEqual(check['outline_vs_background'], 3)
                        self.assertGreaterEqual(check['outline_vs_fill'], 3)

    def test_three_curated_makeovers_are_not_duplicates(self):
        self.assertEqual(len(PRESETS), 3)
        for a,b in itertools.combinations(PRESETS,2):
            with self.subTest(a=a['id'], b=b['id']):
                self.assertGreater(similarity_distance(a['colors'], b['colors']), .08)

    def test_all_hex_seed_profiles_are_distinct_and_keep_exact_hex(self):
        for seed in ('#3A8BBC', '#77AF6A', '#CDA277', '#E44A69', '#888888'):
            for locked in ('water', 'green', 'built'):
                proposals = match_palettes(seed, locked)
                self.assertEqual(len(proposals), 6)
                for p in proposals:
                    with self.subTest(seed=seed, locked=locked, palette=p['id']):
                        self.assertEqual(p['colors'][locked], seed)
                        self.assertEqual(set(p['colors']), set(WEIGHTS))
                        self.assertTrue(p['design_only'])
                for a,b in itertools.combinations(proposals,2):
                    with self.subTest(seed=seed, locked=locked,
                                      a=a['id'], b=b['id']):
                        self.assertGreater(similarity_distance(a['colors'],
                                                               b['colors']), .055)


if __name__ == '__main__':
    unittest.main()
