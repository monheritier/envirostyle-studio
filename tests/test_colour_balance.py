"""Map Colour Balance (pure): proportions, visual weight, and corrections that respect protected colours."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'envirostyle_qgis'))

from envirostyle.colour_balance import findings, measure  # noqa: E402
from envirostyle.matching import to_oklch  # noqa: E402


def test_balance_measures_tiers_and_calms_only_what_it_may():
    # a loud green park covers most of the view, pale buildings, a small vivid red accent
    colours = [('#22B14C', .62), ('#EEEEEE', .29), ('#F00000', .09), ('#21B04B', .004)]
    result = measure(colours)
    assert result['scheme'] == '60/30/10' and result['score'] >= 95
    assert result['colors'][0][0] == '#22B14C'
    assert result['weights'][2] > result['shares'][2]          # the saturated accent weighs more than its area

    park = {'id': 'park', 'name': 'Parchi', 'geometry': 'polygon', 'renderer': 'single', 'fill': '#22B14C'}
    fixes = findings(result, [park])
    assert [f[0] for f in fixes] == ['balance_loud_dominant']
    calmer = fixes[0][3]
    assert to_oklch(calmer)[1] < to_oklch('#22B14C')[1] and abs(to_oklch(calmer)[0] - to_oklch('#22B14C')[0]) < .02

    # protected or categorised (normative classes, risk, values): never recoloured
    assert findings(result, [park], protected={'park'}) == []
    assert findings(result, [dict(park, renderer='categorized')]) == []
