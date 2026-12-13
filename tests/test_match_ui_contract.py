"""Pure-Python regression for the EnviroMatch QGIS startup KeyError (1.0.8).

No QGIS or Qt installation is required: inspect the widget's real role list and
execute its real swatch display function with lightweight widget stand-ins.
"""

import ast
import unittest
from pathlib import Path

from envirostyle_qgis.envirostyle.matching import match_palettes

ROOT = Path(__file__).resolve().parents[1] / 'envirostyle_qgis'
STUDIO = ast.parse((ROOT / 'studio.py').read_text(encoding='utf-8'))
DIALOG = next(node for node in STUDIO.body
              if isinstance(node, ast.ClassDef) and node.name == 'EnviroStyleStudio')


def studio_method(name):
    return next(node for node in DIALOG.body
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                and node.name == name)


def visible_swatch_roles():
    """Find the literal role list actually used to build the EnviroMatch chips."""
    method = studio_method('_build_match_tab')
    for node in ast.walk(method):
        if isinstance(node, ast.For) and isinstance(node.target, ast.Tuple):
            target_names = [x.id for x in node.target.elts if isinstance(x, ast.Name)]
            if target_names == ['role', 'title']:
                entries = ast.literal_eval(node.iter)
                return tuple(role for role, _title in entries)
    raise AssertionError('Cannot find EnviroMatch role list')


class FakeWidget:
    def __init__(self):
        self.text = self.style = self.tooltip = None
        self.enabled = None

    def setText(self, text):
        self.text = text

    def setStyleSheet(self, style):
        self.style = style

    def setToolTip(self, tooltip):
        self.tooltip = tooltip

    def setEnabled(self, enabled):
        self.enabled = enabled


class FakeDialog:
    def __init__(self, card):
        self.card = card
        self._candidate_index = 0
        self._favorites = []
        self.hex_input = FakeWidget()
        self.like_btn = FakeWidget()
        self.card_title = FakeWidget()
        self.card_subtitle = FakeWidget()
        self.match_warnings = FakeWidget()
        self.favorites_label = FakeWidget()
        self.swatches = {role: (FakeWidget(), FakeWidget())
                         for role in visible_swatch_roles()}

    def _current_candidate(self):
        return self.card

    def _clear_swatches(self):
        for chip, code in self.swatches.values():
            chip.setStyleSheet('background-color: #F0F0F0;')
            code.setText('------')


def load_real_population_method():
    """Compile exactly the implementation in studio.py, not a copied stub."""
    node = studio_method('_populate_match_card')
    isolated = ast.fix_missing_locations(ast.Module(body=[node], type_ignores=[]))
    namespace = {'tr': lambda text: text}
    # nosec B102 - compiles our own studio.py method, read from the repository, in a test
    exec(compile(isolated, str(ROOT / 'studio.py'), 'exec'), namespace)  # nosec B102
    return namespace['_populate_match_card']


class MatchUIDisplayRegression(unittest.TestCase):
    def test_six_roles_generated_are_all_visible(self):
        roles = visible_swatch_roles()
        self.assertEqual(len(roles), len(set(roles)))
        self.assertIn('roads', roles)
        for target in ('water', 'green', 'built'):
            for card in match_palettes('#4C9DB5', target):
                with self.subTest(target=target, profile=card['id']):
                    self.assertEqual(set(roles), set(card['colors']))

    def test_real_population_method_fills_all_chips(self):
        render = load_real_population_method()
        for target in ('water', 'green', 'built'):
            for card in match_palettes('#4C9DB5', target):
                dialog = FakeDialog(card)
                with self.subTest(target=target, profile=card['id']):
                    render(dialog)
                    for role in visible_swatch_roles():
                        chip, code = dialog.swatches[role]
                        self.assertEqual(code.text, card['colors'][role])
                        self.assertIn(card['colors'][role], chip.style)
                    self.assertTrue(dialog.like_btn.enabled)

    def test_new_unknown_and_missing_roles_do_not_crash(self):
        render = load_real_population_method()
        card = match_palettes('#4C9DB5')[0]
        dialog = FakeDialog(card)
        render(dialog)
        dialog.card = {**card, 'colors': {
            **{k: v for k, v in card['colors'].items() if k != 'roads'},
            'future_role': '#AABBCC',
        }}
        render(dialog)
        road_chip, road_hex = dialog.swatches['roads']
        self.assertEqual(road_hex.text, '------')
        self.assertEqual(road_chip.tooltip, '')
        self.assertIn('#F0F0F0', road_chip.style)


if __name__ == '__main__':
    unittest.main()
