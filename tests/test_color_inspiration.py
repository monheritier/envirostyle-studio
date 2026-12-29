"""Pure-Python regression tests for the QGIS-independent 1.0.8 changes."""

import json
import unittest
from datetime import date, timedelta
from pathlib import Path

from envirostyle_qgis.envirostyle.color_inspiration import (
    YEAR, YEAR_CODE, YEAR_SOURCE, YEAR_HEX, SEASONAL_COLORS,
    daily_color, daily_palettes, season_on, year_palettes, year_vocabulary_entries,
)
from envirostyle_qgis.envirostyle.harmony_builder import checks
from envirostyle_qgis.envirostyle.matching import distance, to_oklch, contrast_ratio
from envirostyle_qgis.envirostyle.high_contrast import report, high_contrast_roles
from envirostyle_qgis.envirostyle.vocabulary import _validate_entry
from envirostyle_qgis.i18n_langs.ui_108 import TRANSLATIONS

ROOT = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'


class ColourInspirationTests(unittest.TestCase):
    def test_pantone_reference_is_labeled_as_approximation(self):
        self.assertEqual(YEAR, 2027)
        self.assertEqual(YEAR_CODE, 'PANTONE 14-4812')
        self.assertEqual(YEAR_HEX, '#85CED1')
        self.assertEqual(YEAR_SOURCE, 'https://www.pantone.com/color-of-the-year/2027')
        self.assertIn('approx', (ROOT / 'envirostyle/color_inspiration.py').read_text(encoding='utf-8').lower())

    def test_every_day_changes_deterministically(self):
        day = date(2026, 1, 1)
        previous = None
        for _ in range(730):
            info = daily_color(day)
            self.assertEqual(info, daily_color(day))
            self.assertRegex(info['hex'], r'^#[0-9A-F]{6}$')
            if previous is not None:
                self.assertNotEqual(info['hex'], previous, day)
            previous = info['hex']
            day += timedelta(days=1)

    def test_season_boundaries_and_daily_names(self):
        for months, season in (((12, 1, 2), 'winter'), ((3, 4, 5), 'spring'),
                               ((6, 7, 8), 'summer'), ((9, 10, 11), 'autumn')):
            for month in months:
                self.assertEqual(season_on(date(2026, month, 5)), season)
        self.assertEqual(sum(len(x) for x in SEASONAL_COLORS.values()), 24)

    def test_six_variants_have_valid_roles_and_contrasts(self):
        for fn in (year_palettes, lambda: daily_palettes(date(2026, 12, 13))):
            items = fn()
            self.assertEqual(len(items), 3)
            self.assertEqual(len({p['id'] for p in items}), 3)
            for p in items:
                self.assertEqual(set(p['colors']),
                                 {'water','green','built','accent','background','roads'})
                self.assertTrue(all(ok for _name, ok, _ratio in checks(p['harmony'])))
                self.assertEqual(len(p['swatches']), 4)
                self.assertIn('harmony', p)
            accessible = items[-1]
            for check in report(accessible['colors'], accessible['outlines']):
                if check['outline'] is not None:
                    self.assertGreaterEqual(check['outline_vs_background'], 3)
                    self.assertGreaterEqual(check['outline_vs_fill'], 3)

    def test_soft_and_vibrant_are_actually_different_maps(self):
        """Check real renderer roles, not just the hidden harmony accent."""
        for month in range(1, 13):
            for day in (3, 14, 26):
                soft, vibrant, accessible = daily_palettes(date(2026, month, day))
                for role, minimum in (('water', .16), ('green', .16),
                                      ('built', .11), ('roads', .25),
                                      ('accent', .08)):
                    with self.subTest(month=month, day=day, role=role):
                        self.assertGreater(distance(soft['colors'][role],
                                                    vibrant['colors'][role]), minimum)
                for role in ('water', 'green', 'built'):
                    self.assertGreater(to_oklch(vibrant['colors'][role])[1],
                                       to_oklch(soft['colors'][role])[1] + .02)
                # Stronger linework in the vivid edition should be seen even
                # against the coloured background on a real basemap.
                self.assertGreater(contrast_ratio(vibrant['colors']['roads'],
                                                  vibrant['colors']['background']), 3)
                self.assertGreater(to_oklch(soft['colors']['roads'])[0],
                                   to_oklch(vibrant['colors']['roads'])[0] + .2)
                # The existing gallery enables global high-contrast by
                # default; that toggle must not hide our visual differences.
                hc_soft, _ = high_contrast_roles(soft['colors'])
                hc_vibrant, _ = high_contrast_roles(vibrant['colors'])
                for role in ('water', 'green', 'built'):
                    self.assertGreater(distance(hc_soft[role], hc_vibrant[role]), .11)
                # The gallery chips now show actual, transformed map fills.
                for candidate in (soft, vibrant, accessible):
                    self.assertEqual(candidate['swatches'],
                                     [candidate['colors'][role]
                                      for role in ('water', 'green', 'built', 'accent')])
                self.assertNotEqual(soft['swatches'], vibrant['swatches'])
                self.assertNotEqual(vibrant['colors'], accessible['colors'])

    def test_year_coastal_urban_and_accessible_are_truly_distinct(self):
        """The Aqua Year variants previously shared the very same water fill."""
        coastal, urban, accessible = year_palettes()
        for role, minimum in (('water', .16), ('green', .16),
                              ('built', .11), ('roads', .25), ('accent', .08)):
            with self.subTest(role=role):
                self.assertGreater(distance(coastal['colors'][role],
                                            urban['colors'][role]), minimum)
                self.assertNotEqual(coastal['colors'][role], urban['colors'][role])
                self.assertGreater(distance(coastal['colors'][role],
                                            accessible['colors'][role]), .15)
        for role in ('water', 'green', 'built'):
            self.assertGreater(to_oklch(urban['colors'][role])[1],
                               to_oklch(coastal['colors'][role])[1] + .02)
        for candidate in (coastal, urban, accessible):
            self.assertEqual(candidate['swatches'],
                             [candidate['colors'][r] for r in
                              ('water', 'green', 'built', 'accent')])
        # The global checkbox is switched on by default in the palette
        # gallery. It must not turn Coastal and Urban into twins again.
        first, _ = high_contrast_roles(coastal['colors'])
        second, _ = high_contrast_roles(urban['colors'])
        for role in ('water', 'green', 'built'):
            self.assertGreater(distance(first[role], second[role]), .11)

    def test_shared_treatments_are_non_mutating_and_contrasts_hold(self):
        from envirostyle_qgis.envirostyle.palette_treatments import treat_preset
        from envirostyle_qgis.envirostyle.harmony_builder import proposal
        for seed in ('#85CED1', '#CE4B6D', '#B4B4B4', '#EACE54'):
            source = proposal(seed)
            original = dict(source['colors'])
            soft, vibrant, accessible = [treat_preset(source, mood) for mood in
                                          ('soft', 'vibrant', 'accessible')]
            self.assertEqual(source['colors'], original)
            self.assertEqual(source['harmony']['main'], seed)
            for candidate in (soft, vibrant, accessible):
                self.assertIsNot(candidate['colors'], source['colors'])
                self.assertEqual(candidate['harmony']['main'], seed)
                self.assertEqual(candidate['swatches'],
                                 [candidate['colors'][role] for role in
                                  ('water', 'green', 'built', 'accent')])
                self.assertEqual(len(candidate['colors']), 6)
            for role in ('water', 'green', 'built', 'roads'):
                self.assertGreater(distance(soft['colors'][role],
                                            vibrant['colors'][role]), .10)
            for role in ('water', 'green', 'accent'):
                self.assertGreaterEqual(contrast_ratio(accessible['colors'][role],
                                                       accessible['colors']['background']), 3.0)
            self.assertGreaterEqual(contrast_ratio(accessible['colors']['roads'],
                                                   accessible['colors']['background']), 4.5)
            for record in report(accessible['colors'], accessible['outlines']):
                if record['outline']:
                    self.assertGreaterEqual(record['outline_vs_background'], 3)
                    self.assertGreaterEqual(record['outline_vs_fill'], 3)
        # Also validate multiple months, not just the current day's swatches.
        for month in range(1, 13):
            variants = daily_palettes(date(2026, month, 13))
            self.assertEqual({p['treatment'] for p in variants},
                             {'soft', 'vibrant', 'accessible'})

    def test_photo_soft_and_contrast_use_same_real_map_treatments(self):
        from envirostyle_qgis.envirostyle.photo_palette import photo_presets_from_swatches
        photos = [
            ['#E4E1D2', '#62A9B6', '#87B76B', '#B38067', '#4C6074'],
            ['#9E3930', '#CA6152', '#E39C84', '#B5B5B5', '#E5D4C0'],
        ]
        for photo in photos:
            natural, harmony, soft, contrast = photo_presets_from_swatches(photo)
            self.assertEqual(natural['swatches'], photo)
            self.assertEqual(len(harmony['swatches']), 4)
            for variant in (soft, contrast):
                self.assertEqual(variant['swatches'],
                                 [variant['colors'][role] for role in
                                  ('water', 'green', 'built', 'accent', 'roads')])
            for role in ('water', 'green', 'built', 'roads'):
                self.assertGreater(distance(soft['colors'][role],
                                            contrast['colors'][role]), .15)
            self.assertGreaterEqual(contrast_ratio(contrast['colors']['roads'],
                                                   contrast['colors']['background']), 4.5)
            self.assertEqual(natural['colors']['water'],
                             '#62A9B6' if '#62A9B6' in photo else '#86BAC5')

    def test_year_palette_entries_are_persistent_and_valid(self):
        entries = year_vocabulary_entries()
        base = json.loads((ROOT / 'envirostyle/vocabulary.json').read_text('utf-8'))
        items = {e['id']: e for e in base['palettes']}
        group = base['collections']['envirostyle_aqua_2027']
        self.assertEqual(set(group['ids']), {e['id'] for e in entries})
        for entry in entries:
            self.assertEqual(items[entry['id']], entry)
            self.assertEqual(_validate_entry(entry), entry)
            self.assertEqual(entry['classification'], 'basemap_design_only')

    def test_all_new_ui_keys_have_six_locales(self):
        italian = TRANSLATIONS['it']
        self.assertTrue(all(TRANSLATIONS['en'].get(key) for key in italian))
        for language in ('it','en','fr','de','es','pt'):
            self.assertEqual(set(TRANSLATIONS[language]), set(italian))
            for season in SEASONAL_COLORS.values():
                for name, _hex in season:
                    self.assertTrue(TRANSLATIONS[language].get(name), (language, name))

    def test_release_metadata(self):
        txt = (ROOT / 'metadata.txt').read_text('utf-8')
        self.assertIn('version=1.1.0\n', txt)
        self.assertIn('experimental=False', txt)
        self.assertIn('qgisMinimumVersion=3.34', txt)
        self.assertIn('qgisMaximumVersion=4.99', txt)
        self.assertIn('__version__ = \'1.1.0\'\n',
                      (ROOT / 'envirostyle/__init__.py').read_text('utf-8'))

if __name__ == '__main__':
    unittest.main()
