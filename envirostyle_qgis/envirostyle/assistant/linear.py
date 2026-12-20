"""Sparse multinomial logistic regression in pure Python (no numpy, no install).

Small enough to run inside any QGIS 3.34+/4.x Python. Weights are plain
dicts, saved as JSON. ``update`` is one stochastic gradient step: the same
code trains the base model offline and learns from the user's actions locally.
"""
from __future__ import annotations

import math


class SoftmaxModel:
    def __init__(self, classes, weights=None, bias=None):
        self.classes = list(classes)
        self.weights = weights or {}          # feature -> {class: weight}
        self.bias = bias or {c: 0.0 for c in self.classes}

    # ------------------------------------------------------------ inference
    def scores(self, features):
        z = dict(self.bias)
        for name, value in features.items():
            row = self.weights.get(name)
            if row:
                for cls, w in row.items():
                    z[cls] = z.get(cls, 0.0) + w * value
        return z

    @staticmethod
    def softmax(z):
        top = max(z.values())
        exp = {c: math.exp(v - top) for c, v in z.items()}
        total = sum(exp.values())
        return {c: v / total for c, v in exp.items()}

    def proba(self, features, extra=None):
        """Probabilities; ``extra`` adds another model's scores (the local delta)."""
        z = self.scores(features)
        if extra is not None:
            for cls, v in extra.scores(features).items():
                if cls in z:
                    z[cls] += v
        return self.softmax(z)

    # ------------------------------------------------------------ learning
    def update(self, features, label, lr=0.1, l2=1e-5, base=None):
        """One SGD step towards ``label``. With ``base``, this model is a delta
        on top of it: the gradient uses base + delta, only the delta changes."""
        if label not in self.classes:
            return
        z = self.scores(features)
        if base is not None:
            for cls, v in base.scores(features).items():
                z[cls] = z.get(cls, 0.0) + v
        p = self.softmax({c: z.get(c, 0.0) for c in self.classes})
        for cls in self.classes:
            grad = p[cls] - (1.0 if cls == label else 0.0)
            if abs(grad) < 1e-6:
                continue
            self.bias[cls] = self.bias.get(cls, 0.0) - lr * grad
            for name, value in features.items():
                row = self.weights.setdefault(name, {})
                w = row.get(cls, 0.0)
                w -= lr * (grad * value + l2 * w)
                if abs(w) < 1e-7:
                    row.pop(cls, None)
                else:
                    row[cls] = w
                if not row:
                    self.weights.pop(name, None)

    def prune(self, threshold=1e-3, digits=4):
        """Drop tiny weights and round the rest: smaller file, same predictions."""
        for name in list(self.weights):
            row = {c: round(w, digits) for c, w in self.weights[name].items() if abs(w) >= threshold}
            if row:
                self.weights[name] = row
            else:
                del self.weights[name]
        self.bias = {c: round(b, digits) for c, b in self.bias.items()}

    # ------------------------------------------------------------ storage
    def to_dict(self):
        return {'classes': self.classes, 'bias': self.bias, 'weights': self.weights}

    @classmethod
    def from_dict(cls, data):
        if not isinstance(data, dict) or not isinstance(data.get('classes'), list):
            raise ValueError('Modello non valido.')
        model = cls(data['classes'], dict(data.get('weights') or {}), dict(data.get('bias') or {}))
        for name, row in model.weights.items():
            if not isinstance(row, dict) or any(not isinstance(v, (int, float)) for v in row.values()):
                raise ValueError(f'Peso non valido: {name}')
        return model
