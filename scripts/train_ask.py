"""Train the small model behind "Ask EnviroStyle" and put it in the plugin (offline, reproducible).

    python scripts/train_ask.py            development questions, writes nothing
    python scripts/train_ask.py --final    test questions, writes the model

Two tasks: 'topic' (which page of the guide answers) and 'intent' (what a request asks to change on
the map, the same phrases as the downloadable Assistant). Nothing is written when the held-out
questions are not understood well enough.
"""
import json
import random
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'scripts'), str(ROOT / 'envirostyle_qgis')]

from ask_phrases import DEV_QUESTIONS, HELD_OUT_QUESTIONS, QUESTION_OPENERS, QUESTIONS, RECIPES      # noqa: E402
from envirostyle.assistant.assistant import INTENT_CLASSES                    # noqa: E402
from envirostyle.assistant.ask import concept_features, question_features                      # noqa: E402
from train_assistant import _typo, accuracy, blind_requests, intent_examples, intent_heldout, train   # noqa: E402

OUT = ROOT / 'envirostyle_qgis' / 'envirostyle' / 'assistant' / 'ask_model.json'
MIN_TOPIC = .8
FINAL = '--final' in sys.argv      # without it: development questions, nothing written


def question_examples(rnd, per_phrase=6):
    out = []
    for topic, by_lang in QUESTIONS.items():
        for lang, phrases in by_lang.items():
            for phrase in phrases.split('|'):
                for _ in range(per_phrase):
                    text = _typo(rnd, rnd.choice(QUESTION_OPENERS[lang]) + phrase)
                    out.append((question_features(text), topic))
                out.append((question_features(phrase, only_concepts=True), topic))    # words it will never see
    # the concepts alone, with one or two unrelated ones as noise
    noise = ('thing', 'whole', 'create', 'export', 'colour', 'start', 'change')
    for topic, recipes in RECIPES.items():
        for recipe in recipes.split():
            for n in range(10):
                found = set(recipe.split('+')) | set(rnd.sample(noise, rnd.choice((0, 0, 1)) if n else 0))
                out.append((concept_features(found), topic))
    return out


def train_topic():
    rnd = random.Random(7)          # nosec B311: reproducible training, not security
    return train(tuple(QUESTIONS), question_examples(rnd), rnd, epochs=10, lr=.3, prune=.08)


def train_intent():
    rnd = random.Random(11)         # nosec B311
    return train(INTENT_CLASSES, intent_examples(rnd), rnd, epochs=5, lr=.3, prune=.05)


def main():
    with ProcessPoolExecutor(2) as pool:            # the two tasks do not depend on each other
        jobs = pool.submit(train_topic), pool.submit(train_intent)
        topic, intent = (job.result() for job in jobs)
    held = [(question_features(q), t) for q, t in (HELD_OUT_QUESTIONS if FINAL else DEV_QUESTIONS)]
    top3 = sum(label in sorted(p, key=p.get)[-3:] for p, label in ((topic.proba(f), t) for f, t in held)) / len(held)
    metrics = {'topic_heldout_accuracy': round(accuracy(topic, held), 3), 'topic_heldout_top3': round(top3, 3),
               'topic_heldout_examples': len(held),
               'intent_heldout_accuracy': round(accuracy(intent, intent_heldout()[0]), 3),
               'intent_blind_test': blind_requests(intent)}
    for (f, label), (q, _t) in zip(held, HELD_OUT_QUESTIONS if FINAL else DEV_QUESTIONS):
        p = topic.proba(f)
        best = max(p, key=p.get)
        if best != label:
            print(f'  {q!r}: {best} {p[best]:.2f} instead of {label} {p[label]:.2f}')
    print(metrics)
    if not FINAL:
        return
    if metrics['topic_heldout_accuracy'] < MIN_TOPIC and '--force' not in sys.argv:
        sys.exit('Not written: the held-out questions are not understood well enough.')
    OUT.write_text(json.dumps({'format': 'envirostyle-ask', 'version': 1, 'metrics': metrics,
                               'tasks': {'topic': topic.to_dict(), 'intent': intent.to_dict()}},
                              ensure_ascii=False, separators=(',', ':')), encoding='utf-8', newline='\n')
    print(OUT.name, OUT.stat().st_size // 1024, 'KB')


if __name__ == '__main__':
    main()
