"""SmartWorkflow: one controller over the existing engines (EnviroStyle 1.1).

scan -> understand -> plan -> preview -> apply -> verify -> (optional) export.
Analysis and preview only read the project and work on clones; apply goes
through MapMakeoverTransaction (backup, rollback, undo); verify is the
read-only Map Readiness Check. Nothing here contacts a remote service and no
LLM is used. When the user has downloaded and turned on the EnviroStyle
Assistant (our own small model, assistant_qgis.py), it adds advice: roles the
rules could only guess, layers the user usually excludes, goal and palette
ranking; on data nature it can only add caution. It learns locally from
each applied proposal.
"""
from qgis.core import QgsVectorLayer

from .envirostyle.smart_workflow import build_plan, confirmed_ids, layer_options, merge_ai


def doctor_findings(canvas):
    """Map Doctor findings for the visible vector layers (localised, read-only)."""
    from qgis.core import Qgis, QgsCategorizedSymbolRenderer, QgsWkbTypes
    from .envirostyle.core import suggest_style
    from .envirostyle.diagnostics import diagnose_layers
    from .i18n import localize_diagnostic
    from .studio import shown_color
    descriptors = []
    for layer in canvas.layers():
        if not isinstance(layer, QgsVectorLayer) or not layer.isValid():
            continue
        renderer = layer.renderer()
        symbol = renderer.symbol() if renderer and hasattr(renderer, 'symbol') else None
        categories = None
        if isinstance(renderer, QgsCategorizedSymbolRenderer):
            categories = renderer.categories()
            if categories:
                symbol = categories[0].symbol()
        kind = QgsWkbTypes.geometryType(layer.wkbType())
        geom = ('line' if kind == Qgis.GeometryType.Line else
                'polygon' if kind == Qgis.GeometryType.Polygon else 'point')
        guessed = suggest_style(layer.name(), [f.name() for f in layer.fields()])
        descriptors.append({
            'id': layer.id(), 'name': layer.name(), 'geometry': geom,
            'role': guessed['role'], 'color': shown_color(symbol),
            'category_count': len(categories) if categories is not None else None,
            'crs_valid': layer.crs().isValid(), 'visible': True,
        })
    findings = diagnose_layers(descriptors, background=canvas.canvasColor().name())
    return [localize_diagnostic(x) for x in findings]


def readiness_report(canvas, findings=None):
    """Map Readiness Check: Map Doctor plus data quality. Never edits a layer."""
    from .envirostyle.readiness import readiness_items
    from .layer_hints import quick_quality
    if findings is None:
        findings = doctor_findings(canvas)
    quality = []
    for layer in canvas.layers():
        if isinstance(layer, QgsVectorLayer) and layer.isValid():
            quality.append({'id': layer.id(), 'name': layer.name(), **quick_quality(layer)})
    return readiness_items(findings, quality)


class SmartWorkflow:
    """Separate steps, so the UI shows each result and the user keeps the last word."""

    def __init__(self, canvas, transaction=None):
        from .makeover_adapter import MapMakeoverTransaction
        self.canvas = canvas
        self.transaction = transaction or MapMakeoverTransaction(canvas)
        self.layers = []
        self.descriptors = []
        self.plan = None
        self.bundle = None
        self.excluded = set()
        self.included = set()      # optional layers the user ticked
        self.flat_roles = set()    # roles the user asked not to categorise (written request)
        self.shade_roles = set()   # roles that keep their colour family, one shade per layer
        self.natural_colors = True # green spaces stay green and water stays blue, whatever the palette
        self.verdicts = {}         # layer id -> data_nature.classify() verdict
        self.nature_descriptors = {}
        self.ai_verdicts = {}      # layer id -> the Assistant's data-nature advice
        self.sectors = []
        self.roles = {}            # layer id -> role chosen by the user
        self.user_kept = set()     # layers the user re-ticked after the Assistant left them out
        self.extra_presets = []    # theme palettes the Assistant may also rank
        self.shown = []            # palettes offered in the window (for learning)
        self.assistant = None
        self._report_state = None
        self.last_report = None
        self.ignored_memory = set()  # Design Memory statements the user ignores for this map (nothing is deleted)
        self.last_result = None
        self.accessible = False    # the window's "accessible version" box, for the Design Memory
        self.fixes = {}            # Map Critic finding id -> undo record of its correction
        self._undo_learning = None # (local model before Apply, what Apply taught)
        self._signature = None     # the map's layers at the last analysis

    # -- scan + understand ---------------------------------------------------
    def signature(self):
        """Cheap fingerprint of what the analysis depends on: layers, order, renderer kind, feature count.

        Colours are left out on purpose: they do not change the reading of the map."""
        out = []
        for lyr in self.canvas.layers():
            if lyr is None:
                continue
            renderer = lyr.renderer() if hasattr(lyr, 'renderer') else None
            out.append((lyr.id(), lyr.name(), type(renderer).__name__,
                        lyr.featureCount() if isinstance(lyr, QgsVectorLayer) else 0))
        return tuple(out)

    def layers_changed(self):
        return self.signature() != self._signature

    def analyse_if_changed(self, goal_id=None):
        if self.plan is not None and not self.layers_changed():
            return self.plan
        return self.analyse(goal_id)

    def scan(self):
        """The layers drawn in the main map, in drawing order."""
        self.layers = [lyr for lyr in self.canvas.layers() if lyr is not None]
        return self.layers

    def understand(self):
        """Descriptors, data nature and context sectors: offline rules, no LLM."""
        from .adjacency_qgis import layer_descriptor
        from .envirostyle.data_nature import classify
        from .envirostyle.intelligence import analyze_context
        from .makeover_adapter import describe_layer
        self.descriptors = [describe_layer(lyr) for lyr in self.layers]
        self.verdicts, self.nature_descriptors = {}, {}
        for layer, desc in zip(self.layers, self.descriptors):
            if desc['renderer'] in ('categorized', 'graduated', 'rule_based') or desc['kind'] == 'raster':
                try:
                    facts = layer_descriptor(layer)
                    self.nature_descriptors[desc['id']] = facts
                    self.verdicts[desc['id']] = classify(facts)
                except Exception:   # unreadable: stays uncertain, so it is never recoloured by itself
                    self.verdicts[desc['id']] = {'nature': 'uncertain', 'reasons': []}
        try:
            context = analyze_context(self.descriptors)
            self.sectors = [row['sector'] for row in context['layers']]
        except (KeyError, TypeError, ValueError):
            self.sectors = []
        natures, _notes = merge_ai(self.verdicts, {})
        return natures, self.sectors

    # -- plan ----------------------------------------------------------------
    def analyse(self, goal_id=None):
        """scan + understand + plan; the project is only read."""
        from . import assistant_qgis
        from .timing import timed
        self._signature = self.signature()
        self.ignored_memory = set()    # a new reading of the map: the preferences apply again
        self.scan()
        with timed('analyse: load assistant'):
            self.assistant = assistant_qgis.load()
        with timed('analyse: understand layers'):
            self.understand()
        self.ai_verdicts = {}
        if self.assistant is not None:
            for lid, facts in self.nature_descriptors.items():
                if self.verdicts.get(lid, {}).get('nature') != 'quantitative':
                    verdict = self.assistant.predict_nature(facts)
                    if verdict:
                        self.ai_verdicts[lid] = verdict
        return self._replan(goal_id)

    def _replan(self, goal_id=None, preset=None):
        natures, notes = merge_ai(self.verdicts, self.ai_verdicts)
        self.plan = build_plan(self.descriptors, natures, self.sectors, goal_id=goal_id, ai_notes=notes,
                               assistant=self.assistant, extra_presets=self.extra_presets,
                               ignore_memory=self.ignored_memory)
        if preset is not None:
            self.plan['preset'] = preset
        ids = {r['id'] for r in self.plan['layers']}
        self.excluded &= ids
        self.included &= {r['id'] for r in self.plan['layers'] if r.get('optional')}
        for row in self.plan['layers']:
            role = self.roles.get(row['id'])
            if role and row['include'] and row['mode'] not in ('thematic_colors',) \
                    and not str(row['mode']).startswith('raster_'):
                row.update(role=role, override_role=role, role_set=True, status='proposed')
            if row.get('assistant_exclude') and row['id'] not in self.user_kept:
                self.excluded.add(row['id'])
        return self.plan

    def change_goal(self, goal_id):
        """New goal, same reading of the map (no new scan)."""
        return self._replan(goal_id)

    def set_role(self, layer_id, role):
        """The user corrects a role: the preview follows, and the Assistant learns it at Apply."""
        if role:
            self.roles[layer_id] = role
        else:
            self.roles.pop(layer_id, None)
        goal = None if self.plan['goal_suggested'] else self.plan['goal']
        return self._replan(goal, self.plan['preset'])

    def memory_notes(self, preset=None):
        """What the Design Memory did to the proposal on screen: [(statement, ignored)]. Empty when the
        user picked another palette, because then the memory did not choose it."""
        from .envirostyle.assistant import memory as design_memory
        if self.assistant is None or self.plan is None:
            return []
        shown = preset or self.plan['preset']
        out = design_memory.influences(self.assistant.memory, shown, self.plan['goal'], accessible=self.accessible)
        notes = [(s, s['id'] in self.ignored_memory) for s in out]
        listed = {s['id'] for s, _ in notes}
        for s in design_memory.statements(self.assistant.memory):     # an ignored one stays listed, to be switched back
            if s['id'] in self.ignored_memory and s['id'] not in listed and s['goal'] == self.plan['goal']:
                notes.append((s, True))
        return notes

    def ignore_memory(self, statement_id, ignored):
        """Ignore one remembered preference for the current map only: re-rank without it, keep it stored."""
        (self.ignored_memory.add if ignored else self.ignored_memory.discard)(statement_id)
        goal = None if self.plan['goal_suggested'] else self.plan['goal']
        return self._replan(goal)

    def set_preset(self, preset):
        self.plan['preset'] = preset

    def set_excluded(self, layer_id, excluded):
        (self.excluded.add if excluded else self.excluded.discard)(layer_id)
        (self.user_kept.discard if excluded else self.user_kept.add)(layer_id)

    def set_included(self, layer_id, included):
        """A tick on an optional layer: the user confirms its colours carry no values."""
        (self.included.add if included else self.included.discard)(layer_id)

    # -- preview -------------------------------------------------------------
    def preview(self):
        """Clones only: the project's layers keep their style until apply()."""
        from .makeover_adapter import build_map_preview
        if self.plan is None:
            self.analyse()
        from .timing import timed
        with timed('preview: build clones'):
            self.bundle = self._build_preview(build_map_preview)
        self.fixes = {}            # corrections belong to one preview
        return self.bundle

    def _build_preview(self, build_map_preview):
        return build_map_preview(
            self.layers, self.plan['preset'],
            layer_options=layer_options(self.plan, self.excluded, self.included, self.flat_roles),
            shade_roles=self.shade_roles, protect_quantitative=True, confirmed=confirmed_ids(self.plan, self.included),
            natural_colors=self.natural_colors, flatten_roles=self.flat_roles)

    # -- Map Critic corrections (preview only until Apply) ------------------------
    def toggle_fix(self, finding, on):
        """Show or take back one Map Critic correction on the preview clones."""
        from .critic_qgis import apply_fix, revert_fix
        if self.bundle is None:
            return False
        sources = {lyr.id(): lyr for lyr in self.layers}
        if on and finding['id'] not in self.fixes:
            record = apply_fix(self.bundle, finding['fix'], sources)
            if record is None:
                return False
            self.fixes[finding['id']] = record
        elif not on and finding['id'] in self.fixes:
            revert_fix(self.bundle, self.fixes.pop(finding['id']), sources)
        return True

    # -- apply / undo ----------------------------------------------------------
    def apply(self):
        """Only the previewed, approved layers; all or nothing (rollback on error)."""
        if self.bundle is None or not self.bundle.count:
            raise ValueError('Nessuna modifica approvata da applicare.')
        bundle = self.bundle
        try:      # the checks that will be repeated after Apply, taken now on the same project
            readiness_before = readiness_report(self.canvas)
        except Exception:   # noqa: BLE001 - the report must never stop an Apply
            readiness_before = None
        self._report_state = {'readiness_before': readiness_before, 'applied': set(bundle.styled),
                              'plan': self.plan, 'notes': self.memory_notes()}
        self.last_result = self.transaction.commit(bundle)
        self.bundle = None   # a preview is used once: the next one starts from the new styles
        self.fixes = {}
        self._learn(bundle)
        return self.last_result

    def learning_event(self, bundle):
        """What the user approved, for the Assistant's local learning (stays on this computer)."""
        from .envirostyle.makeover import is_rail
        options = layer_options(self.plan, self.excluded, self.included)
        by_id = {d['id']: d for d in self.descriptors}
        rows = []
        for row in self.plan['layers']:
            desc = by_id.get(row['id'])
            if desc is None:
                continue
            rows.append({'desc': {k: desc.get(k) for k in ('name', 'geometry', 'kind', 'renderer', 'fields')},
                         'role': row['role'], 'role_set': bool(row.get('role_set')),
                         'applied': row['id'] in bundle.styled, 'rail': is_rail(row['name']),
                         'toggleable': bool(row['include'] or row.get('optional')),
                         'excluded': not options[row['id']]['enabled']})
        return {'layers': rows, 'goal': self.plan['goal'], 'goal_changed': not self.plan['goal_suggested'],
                'descs': list(self.descriptors), 'roles': [r['role'] for r in self.plan['layers']],
                'chosen': self.plan['preset'], 'shown': list(self.shown), 'accessible': self.accessible}

    def _learn(self, bundle):
        self._undo_learning = None
        if self.assistant is None:
            return
        import json
        from . import assistant_qgis
        try:
            snapshot = json.loads(json.dumps(self.assistant.local_dict()))
            event = self.learning_event(bundle)
            self.assistant.learn(event)
            assistant_qgis.save_local(self.assistant)
            self._undo_learning = (snapshot, event)
        except (OSError, ValueError, KeyError, TypeError):
            pass   # learning is a bonus: the applied style never depends on it

    def _unlearn(self):
        """Undo after Apply: forget what Apply taught and remember the palette as refused."""
        if self._undo_learning is None or self.assistant is None:
            self._undo_learning = None
            return
        from . import assistant_qgis
        snapshot, event = self._undo_learning
        self._undo_learning = None
        try:
            self.assistant.restore_local(snapshot)
            self.assistant.reject(event)
            assistant_qgis.save_local(self.assistant)
        except (OSError, ValueError, KeyError, TypeError):
            pass

    @property
    def can_undo(self):
        return self.transaction.can_undo

    def undo(self):
        done = self.transaction.undo()
        if done:
            self.last_report = None      # the account of an Apply that no longer holds
            self._unlearn()
        return done

    # -- before/after report ------------------------------------------------------
    def finish_report(self, readiness_after, critic_before, critic_after, translate, goal_label=None, scheme=None):
        """One account of the Apply that just happened: decisions and verified outcomes."""
        from .envirostyle.assistant.memory import describe_influence
        from .envirostyle.change_report import build_report, readiness_entries
        state = self._report_state
        if state is None:
            return None
        before = state['readiness_before']
        memory = [{'text': describe_influence(s, translate, goal_label), 'ignored': ignored}
                  for s, ignored in state['notes']]
        self.last_report = build_report(
            state['plan'], state['applied'],
            readiness_before=None if before is None else readiness_entries(before, translate),
            readiness_after=None if readiness_after is None else readiness_entries(readiness_after, translate),
            critic_before=critic_before, critic_after=critic_after, memory=memory, scheme=scheme,
            translate=translate)
        return self.last_report

    # -- verify ---------------------------------------------------------------
    def verify(self):
        """Read-only Map Readiness Check after apply."""
        return readiness_report(self.canvas)
