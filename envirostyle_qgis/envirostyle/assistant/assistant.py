"""The EnviroStyle Assistant: our own small model, base knowledge + local learning.

* base: trained by us (scripts/train_assistant.py) on labelled examples,
  downloaded by the user's explicit choice, never modified;
* local: what the user's choices teach (palettes, goals, layers left out) and the
  lessons said in words (lessons.py). It never leaves the computer by itself and
  can be read, forgotten one by one or reset.

Predictions are advice for the Smart plan. Safety rules stay outside the
model: it can make a layer more protected, never less.
"""
from __future__ import annotations

from .features import layer_features, map_features, nature_features
from . import lessons, memory as design_memory
from .linear import SoftmaxModel
from .request_words import request_features, settle
from .role_words import subject_name

FORMAT = 'envirostyle-assistant'
ROLE_CLASSES = ('water', 'green', 'built', 'roads', 'rail', 'poi', 'boundary', 'other')
ROLE_TO_MAKEOVER = {'water': 'water', 'green': 'green', 'built': 'built',
                    'roads': 'roads', 'rail': 'roads', 'poi': 'accent'}
MAKEOVER_TO_ROLE = {'water': 'water', 'green': 'green', 'built': 'built', 'roads': 'roads', 'accent': 'poi'}
# what a layer is for the site analyses, beyond its role
PART_CLASSES = ('none', 'trees', 'cycle', 'foot', 'barrier', 'potential')
PART_CONFIDENCE = .60
SYMBOL_CONFIDENCE = .60
NATURE_CLASSES = ('qualitative', 'quantitative')
EXCLUDE_CLASSES = ('keep', 'exclude')
PALETTE_CLASSES = ('chosen', 'shown')
# what a written request can ask (conversation.py turns each into allowed operations)
INTENT_CLASSES = ('readability', 'accessible', 'emphasize', 'deemphasize', 'warmer', 'cooler', 'muted', 'vivid',
                  'lighter', 'darker', 'goal', 'palette', 'exclude', 'protect', 'include', 'unknown')
INTENT_CONFIDENCE = .45

# thresholds: below them the Assistant stays silent and the rules decide
ROLE_CONFIDENCE = .70
EXCLUDE_CONFIDENCE = .75
GOAL_CONFIDENCE = .60
QUANTITATIVE_CAUTION = .60
QUALITATIVE_HINT = .85


def _goal_classes():
    from ..map_goals import GOAL_IDS
    return GOAL_IDS


def read_layer(desc):
    """What the role and part tasks read: the name without the colour of a line, and what the user said of that name."""
    return {**layer_features({**desc, 'name': subject_name(desc.get('name'), desc.get('geometry'))}), **lessons.marks(desc)}


def palette_features(preset, goal):
    from ..matching import to_oklch
    pid = str(preset.get('vocabulary_id') or preset.get('id') or preset.get('name'))
    colors = preset.get('colors') or {}
    out = {'bias': 1.0, 'p:' + pid: 1.0, 'goal:' + goal + '|p:' + pid: 1.0}
    collection = str(preset.get('collection') or '')
    if collection:
        out['col:' + collection] = 1.0
        out['goal:' + goal + '|col:' + collection] = 1.0
    for role in ('water', 'accent', 'green'):
        if role in colors:
            _, chroma, hue = to_oklch(colors[role])
            out[f'{role}:hue{int(hue // 45)}'] = 1.0
            out[f'{role}:chroma{"low" if chroma < .05 else "mid" if chroma < .1 else "high"}'] = 1.0
    if 'background' in colors:
        out['bg:' + ('dark' if to_oklch(colors['background'])[0] < .5 else 'light')] = 1.0
    return out


class Assistant:
    def __init__(self, base=None, local=None):
        base = base or {}
        if base and base.get('format') != FORMAT:
            raise ValueError('Il file non è un modello EnviroStyle.')
        self.meta = {k: base.get(k) for k in ('version', 'created', 'metrics', 'examples')}
        # thresholds tuned on held-out data travel with the model; the constants above are the fallback
        self.thresholds = {k: float(v) for k, v in (base.get('thresholds') or {}).items() if isinstance(v, (int, float))}
        tasks = base.get('tasks') or {}
        self.base = {name: SoftmaxModel.from_dict(tasks[name]) for name in ('role', 'nature', 'goal', 'intent', 'part', 'symbol')
                     if name in tasks}
        self.signs = base.get('signs') or {}       # concept -> {geometry: sign of Symbol Studio}
        local = local or {}
        ltasks = local.get('tasks') or {}
        # no 'role' here: up to 1.0.9 it grew from the Assistant's own guesses, applied without anyone checking them
        classes = {'nature': NATURE_CLASSES, 'goal': _goal_classes(), 'exclude': EXCLUDE_CLASSES, 'palette': PALETTE_CLASSES}
        self.local = {name: SoftmaxModel.from_dict(ltasks[name]) if name in ltasks else SoftmaxModel(cls)
                      for name, cls in classes.items()}
        if 'exclude' not in ltasks:      # until the user teaches it, nothing is excluded
            self.local['exclude'].bias = {'keep': 2.5, 'exclude': -2.5}
        self.events = int(local.get('events', 0))
        old = [lessons.layer_lesson(e, role=e.get('role')) for e in local.get('examples', ()) if isinstance(e, dict) and e.get('explicit')]
        self.lessons = lessons.clean(old + list(local.get('lessons') or ()))
        self._rebuild()
        self.memory = design_memory.clean(local.get('memory'))

    def threshold(self, task):
        defaults = {'role': ROLE_CONFIDENCE, 'goal': GOAL_CONFIDENCE, 'intent': INTENT_CONFIDENCE, 'part': PART_CONFIDENCE, 'symbol': SYMBOL_CONFIDENCE}
        return self.thresholds.get(task, defaults[task])

    @property
    def has_base(self):
        return bool(self.base)

    def _proba(self, task, features):
        parts = [m for m in (self.base.get(task), self.local.get(task), self.taught.get(task)) if m is not None]
        z = {}
        for model in parts:
            for cls, value in model.scores(features).items():
                z[cls] = z.get(cls, 0.0) + value
        return SoftmaxModel.softmax(z) if z else SoftmaxModel(ROLE_CLASSES).proba({})

    # ------------------------------------------------------------ predictions
    def predict_role(self, desc):
        """(makeover role or None, confidence, assistant class)."""
        p = self._proba('role', read_layer(desc))
        cls = max(p, key=p.get)
        return ROLE_TO_MAKEOVER.get(cls), p[cls], cls

    def predict_part(self, desc):
        """trees, cycle, foot, barrier, potential or 'none'; None with a model older than version 5."""
        if 'part' not in self.base:
            return None
        p = self._proba('part', read_layer(desc))
        part = max(p, key=p.get)
        return part if p[part] >= self.threshold('part') else 'none'

    def predict_symbol(self, desc):
        """(sign of Symbol Studio, probability) for this layer, or (None, p): unsure, no sign for it, or a model before version 7.

        Only the signs drawn for the geometry of the layer compete."""
        model, geometry = self.base.get('symbol'), desc.get('geometry')
        if model is None:
            return None, 0.0
        z = model.scores(read_layer(desc))
        p = model.softmax({c: v for c, v in z.items() if c == 'none' or geometry in self.signs.get(c, ())})
        best = max(p, key=p.get)
        if best == 'none' or p[best] < self.threshold('symbol'):
            return None, p[best]
        return self.signs[best][geometry], p[best]

    def predict_nature(self, facts):
        """A verdict in data_nature.merge_with_llm form, or None when unsure.

        The caller merges it so it can only add caution."""
        p = self._proba('nature', nature_features(facts))
        if p.get('quantitative', 0) >= QUANTITATIVE_CAUTION:
            return {'nature': 'quantitative', 'reason': f'{p["quantitative"]:.0%}'}
        if p.get('qualitative', 0) >= QUALITATIVE_HINT:
            return {'nature': 'qualitative', 'reason': f'{p["qualitative"]:.0%}'}
        return None

    @property
    def understands_requests(self):
        return 'intent' in self.base

    def predict_intent(self, text):
        """(intent, probability) for one clause of a written request; ('unknown', p) when unsure."""
        model = self.base.get('intent')
        if model is None:
            return 'unknown', 0.0
        p = model.proba(request_features(text))
        intent = max(p, key=p.get)
        return settle(text, intent, p[intent]) if p[intent] >= self.threshold('intent') else ('unknown', p[intent])

    def predict_exclude(self, desc, role):
        features = layer_features(desc)
        features['role:' + str(role)] = 1.0
        return self._proba('exclude', features).get('exclude', 0.0)

    def predict_goal(self, descs, roles):
        p = self._proba('goal', map_features(descs, roles))
        goal = max(p, key=p.get)
        return goal, p[goal]

    def palette_preference(self, preset, goal):
        """0..1, 0.5 = no learned taste yet."""
        if not self.events:
            return 0.5
        return self._proba('palette', palette_features(preset, goal)).get('chosen', 0.5)

    # ------------------------------------------------------------ local learning
    def learn(self, event):
        """Learn from one applied proposal (see SmartWorkflow.learning_event): what the user chose or changed.

        What the Assistant guessed and nobody touched teaches nothing: it would only confirm itself."""
        for row in event.get('layers', ()):
            features = layer_features(row['desc'])
            if row.get('role_set') and row.get('role') in MAKEOVER_TO_ROLE:
                self.teach([lessons.layer_lesson(row['desc'], role='rail' if row.get('rail') else MAKEOVER_TO_ROLE[row['role']])])
            if row.get('toggleable'):
                ex = dict(features)
                ex['role:' + str(row.get('role'))] = 1.0
                self.local['exclude'].update(ex, 'exclude' if row.get('excluded') else 'keep', lr=.25)
        if event.get('goal') and event.get('goal_changed'):
            self.local['goal'].update(map_features(event.get('descs', ()), event.get('roles', ())),
                                      event['goal'], lr=.6,
                                      base=self.base.get('goal'))
        chosen = event.get('chosen')
        if chosen is not None:
            goal = event.get('goal') or 'generic'
            rows = event.get('layers', ())
            design_memory.record(self.memory, goal, chosen, accessible=bool(event.get('accessible')),
                                 excluded_roles=sorted({r['role'] for r in rows if r.get('toggleable') and r.get('excluded')}),
                                 kept_roles=sorted({r['role'] for r in rows if r.get('toggleable') and not r.get('excluded')}))
            self.local['palette'].update(palette_features(chosen, goal), 'chosen', lr=.2)
            for other in event.get('shown', ())[:6]:
                if other is not chosen and other.get('name') != chosen.get('name'):
                    self.local['palette'].update(palette_features(other, goal), 'shown', lr=.05)
        self.events += 1

    def reject(self, event):
        """The user undid an applied proposal: its palette counts as refused for that goal.

        Call it after restore_local(), so the acceptance learned at Apply is gone first."""
        chosen = event.get('chosen')
        if chosen is None:
            return
        goal = event.get('goal') or 'generic'
        self.local['palette'].update(palette_features(chosen, goal), 'shown', lr=.3)
        design_memory.record(self.memory, goal, chosen, rejected=True)
        self.events += 1     # a refusal is also something the user taught

    def restore_local(self, snapshot):
        """Back to a local_dict() taken earlier (Undo takes back what Apply taught)."""
        fresh = Assistant(None, snapshot)
        self.local, self.events, self.lessons, self.memory = fresh.local, fresh.events, fresh.lessons, fresh.memory
        self._rebuild()

    def memory_score(self, preset, goal, ignore=()):
        return design_memory.score(design_memory.masked(self.memory, ignore), preset, goal)

    # ------------------------------------------------------------ lessons: what the user said in so many words
    def _rebuild(self):
        bases = {task: self.base[task] for task in ('role', 'part') if task in self.base}
        if any(row['what'] == 'request' for row in self.lessons):
            from .ask import load
            bases['intent'] = load().intent         # requests are read by the model that ships with the plugin
        self.taught = lessons.build(self.lessons, bases)

    def teach(self, rows):
        """Keep these lessons; the last word on a name wins."""
        self.lessons = lessons.clean(self.lessons + list(rows))
        self._rebuild()

    def forget_lesson(self, key):
        self.lessons = [row for row in self.lessons if lessons.key_of(row) != key]
        self._rebuild()

    def contribution(self, keys=None):
        """What the user may choose to send: the lessons (all, or those of ``keys``), nothing else."""
        rows = [row for row in self.lessons if keys is None or lessons.key_of(row) in keys]
        return {'format': FORMAT + '-contribution', 'base_version': self.meta.get('version'),
                'examples': [{k: v for k, v in row.items() if k != 'what'} for row in rows if row['what'] == 'layer'],
                'requests': [{'text': row['text'], 'intent': row['intent']} for row in rows if row['what'] == 'request']}

    def local_dict(self):
        for model in self.local.values():
            model.prune(threshold=1e-4, digits=5)
        return {'format': FORMAT + '-local', 'events': self.events, 'lessons': self.lessons, 'memory': self.memory,
                'tasks': {name: model.to_dict() for name, model in self.local.items()}}
