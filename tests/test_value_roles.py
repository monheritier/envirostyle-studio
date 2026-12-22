import unittest

from envirostyle_qgis.envirostyle.assistant.conversation import keep_hue_variant
from envirostyle_qgis.envirostyle.makeover import makeover_layer_plan
from envirostyle_qgis.envirostyle.matching import to_oklch
from envirostyle_qgis.envirostyle.value_roles import infer_role


class ValueRoles(unittest.TestCase):
    def test_table_values_decide_when_the_name_does_not(self):
        self.assertEqual(infer_role('tavola_12', ['grass', 'forest', 'park', 'meadow'], 'polygon')[0], 'green')
        self.assertEqual(infer_role('x', ['Parco Nord', 'Giardini Pubblici', 'Parco Sud'], 'polygon')[0], 'green')
        self.assertIsNone(infer_role('x', ['residential', 'industrial', 'grass', 'commercial'], 'polygon')[0])
        self.assertIsNone(infer_role('x', ['Parcheggio A', 'Parcheggio B', 'Parcheggio C'], 'polygon')[0])
        plan = makeover_layer_plan({'id': '1', 'name': 'tavola_12', 'kind': 'vector', 'renderer': 'single',
                                    'geometry': 'polygon', 'fields': ['landuse'], 'values': ['grass', 'forest', 'park']})
        self.assertEqual(plan['role'], 'green')

    def test_a_purple_green_goes_back_to_green_and_a_green_one_is_left_alone(self):
        purple = {'name': 'Glicine', 'colors': {'water': '#8FB8D8', 'green': '#9B7FC9', 'built': '#E4DCEA',
                                                'accent': '#C46B8A', 'roads': '#5A4A6A', 'background': '#F4F0F8'}}
        fixed = keep_hue_variant(purple, 'green', label=False)
        self.assertLess(abs(to_oklch(fixed['colors']['green'])[2] - 140), 36)
        self.assertEqual(fixed['name'], 'Glicine')
        green = {**purple, 'colors': {**purple['colors'], 'green': '#6AA05E'}}
        self.assertIsNone(keep_hue_variant(green, 'green', label=False))


if __name__ == '__main__':
    unittest.main()
