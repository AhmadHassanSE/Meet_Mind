"""Action-item detection benchmark on AMI, using AMI's own summary links as gold.

Gold: a gold dialogue act (DA) is positive when an AMI annotator linked it
(``extractive/*.summlink.xml``) to a sentence in the ``<actions>`` section of the
meeting's abstractive summary. These links were made by the corpus annotators,
not by the MeetMind team, and were never used to build MeetMind.

Systems (all scored on gold DA boundaries of the held-out test meetings):
  keyword-rules   nlp/rules.py label in ACTION_LABELS (no fitting)
  gold-DA oracle  gold AMI DA label in ACTION_LABELS (upper bound of the DA proxy)
  bert-da         fine-tuned BERT-base label in ACTION_LABELS
  bert-prob       calibrated BERT action probability >= tau (tau tuned on validation)
  tfidf-lr        TF-IDF + balanced logistic regression trained on train action links,
                  threshold tuned on validation
  llm-only        raw Llama proposals (any kind / commitments), no grounding,
                  prompt WITHOUT BERT/spaCy hints
  llm-hints       raw Llama proposals with the MeetMind hints, before grounding
  meetmind        full pipeline: hints + exact-quote check + spaCy grounding + BERT offers

Run from meetmind/backend with BERT_MODEL_PATH set and Ollama serving:
  python -m scripts.action_item_benchmark --ami <ami_public_manual_1.6.2 dir> \
      --data <data/ami-da-v1> --output reports/action-items-ami-v1
Phases cache to --output/cache, so an interrupted run resumes.
"""
import argparse
import asyncio
import json
import os
import random
import re
import time
import xml.etree.ElementTree as ET
from collections import defaultdict
from pathlib import Path

import numpy as np

from app import bert, commitments
from nlp import rules
from nlp.data import ACTION_LABELS, load_split, session_group, sha256

NITE = '{http://nite.sourceforge.net/}'
OLLAMA_URL = os.getenv('OLLAMA_URL', 'http://127.0.0.1:11434')
OLLAMA_MODEL = os.getenv('OLLAMA_MODEL', 'llama3.2:latest')


# ---------------------------------------------------------------- gold labels
def action_gold(ami, meeting):
    """Return (set of positive DA ids, {action sentence id: set of DA ids}, action sentence texts)."""
    abstract = Path(ami) / 'abstractive' / f'{meeting}.abssumm.xml'
    links = Path(ami) / 'extractive' / f'{meeting}.summlink.xml'
    if not abstract.exists() or not links.exists():
        return None
    root = ET.parse(abstract).getroot()
    sentences = {}
    for section in root.iter('actions'):
        for sentence in section.iter('sentence'):
            sentences[sentence.get(NITE + 'id')] = (sentence.text or '').strip()
    by_sentence = {sid: set() for sid in sentences}
    for link in ET.parse(links).getroot().iter('summlink'):
        pointers = {p.get('role'): p.get('href') for p in link.iter(NITE + 'pointer')}
        da = re.search(r'#id\(([^)]+)\)', pointers['extractive']).group(1)
        target = re.search(r'#id\(([^)]+)\)', pointers['abstractive']).group(1)
        if target in by_sentence:
            by_sentence[target].add(da)
    positive = set().union(*by_sentence.values()) if by_sentence else set()
    return positive, by_sentence, sentences


def meetings_with_gold(rows, ami):
    by_meeting = defaultdict(list)
    for row in rows:
        by_meeting[row['meeting_id']].append(row)
    out = {}
    for meeting, items in sorted(by_meeting.items()):
        gold = action_gold(ami, meeting)
        if gold is not None:
            out[meeting] = {'rows': items, 'positive': gold[0], 'by_sentence': gold[1], 'sentences': gold[2]}
    return out


# ---------------------------------------------------------------- metrics
def prf(tp, fp, fn):
    p = tp / (tp + fp) if tp + fp else 0.0
    r = tp / (tp + fn) if tp + fn else 0.0
    return p, r, (2 * p * r / (p + r) if p + r else 0.0)


def counts(meeting, predicted, window=0):
    """DA-level counts; with window>0 a prediction within +-window DAs of a gold DA is a hit
    and a gold DA is found if a prediction lies within its window."""
    ids = [r['id'] for r in meeting['rows']]
    index = {i: n for n, i in enumerate(ids)}
    gold_pos = sorted(index[i] for i in meeting['positive'] if i in index)
    pred_pos = sorted(index[i] for i in predicted if i in index)
    near = lambda x, ys: any(abs(x - y) <= window for y in ys)
    tp_pred = sum(near(x, gold_pos) for x in pred_pos)
    found = sum(near(g, pred_pos) for g in gold_pos)
    # Action-item (summary sentence) recall: any linked DA predicted (within window).
    items = [s for s in meeting['by_sentence'].values() if s & set(ids)]
    item_hits = sum(any(near(index[d], pred_pos) for d in s if d in index) for s in items)
    return {'tp': tp_pred, 'fp': len(pred_pos) - tp_pred, 'fn': len(gold_pos) - found, 'found': found,
            'gold': len(gold_pos), 'pred': len(pred_pos), 'items': len(items), 'item_hits': item_hits,
            'utterances': len(ids)}


def summarize(meetings, predictions, window=0, boot=2000, seed=13):
    per = {m: counts(meetings[m], predictions.get(m, set()), window) for m in meetings}

    def agg(names):
        c = {k: sum(per[n][k] for n in names) for k in per[next(iter(per))]}
        p = c['tp'] / c['pred'] if c['pred'] else 0.0
        r = c['found'] / c['gold'] if c['gold'] else 0.0
        f = 2 * p * r / (p + r) if p + r else 0.0
        return c, p, r, f

    names = sorted(per)
    c, p, r, f = agg(names)
    rng = random.Random(seed)
    fs, ir = [], []
    for _ in range(boot):
        sample = [rng.choice(names) for _ in names]
        cc, _, _, ff = agg(sample)
        fs.append(ff)
        ir.append(cc['item_hits'] / cc['items'] if cc['items'] else 0.0)
    return {'precision': p, 'recall': r, 'f1': f,
            'f1_ci95': [float(np.percentile(fs, 2.5)), float(np.percentile(fs, 97.5))],
            'action_item_recall': c['item_hits'] / c['items'] if c['items'] else 0.0,
            'action_item_recall_ci95': [float(np.percentile(ir, 2.5)), float(np.percentile(ir, 97.5))],
            'flags_per_meeting': c['pred'] / len(names), 'flag_rate': c['pred'] / c['utterances'],
            'counts': c}


def best_threshold(meetings, scores, grid):
    best = (-1, None)
    for tau in grid:
        pred = {m: {i for i, s in scores[m].items() if s >= tau} for m in meetings}
        f = summarize(meetings, pred, boot=1)['f1']
        if f > best[0]:
            best = (f, tau)
    return best[1], best[0]


# ---------------------------------------------------------------- BERT
def bert_predictions(meetings, cache):
    out = json.loads(cache.read_text(encoding='utf-8')) if cache.exists() else {}
    for meeting, data in meetings.items():
        if meeting in out:
            continue
        rows = data['rows']
        preds = bert.classify([{'id': n + 1, 'speaker': r['speaker'], 'text': r['text']}
                               for n, r in enumerate(rows)])['predictions']
        out[meeting] = [{'id': r['id'], 'label': p['label'], 'score': p['score'],
                         'action_probability': p.get('action_probability')} for r, p in zip(rows, preds)]
        print('bert', meeting, len(rows), flush=True)
        cache.parent.mkdir(parents=True, exist_ok=True)
        cache.write_text(json.dumps(out), encoding='utf-8')
    return {m: out[m] for m in meetings}


# ---------------------------------------------------------------- LLM pipeline
def units_for(rows, signals, hints=True):
    units = []
    for n, (row, sig) in enumerate(zip(rows, signals)):
        sid = n + 1
        units.append({'source_id': sid, 'text': row['text'], 'speaker': row['speaker'], 'language': 'en',
                      'children': [{'id': sid, 'start': row.get('start'), 'end': row.get('end')}],
                      'parent_id': None, 'parent_text': None, 'parent_offset': 0,
                      'bert_signals': [{'source_id': sid, 'label': sig['label'], 'score': sig['score'],
                                        'action_probability': sig['action_probability']}] if hints else []})
    return units


async def llm_run(rows, signals, hints):
    units = units_for(rows, signals, hints)
    nlp = commitments.annotate(units)
    if not hints:
        for unit in units:  # The raw-LLM ablation sees text and speaker only.
            unit['people'], unit['dates'] = [], []
    rejected = []
    try:
        proposals = await commitments.propose(units, OLLAMA_URL, OLLAMA_MODEL, rejected)
    except commitments.InvalidExtraction as error:
        # Same behaviour as the app: the whole meeting's extraction fails and nothing is saved.
        return {'raw_valid': [], 'rejected': rejected, 'actions': [], 'candidates': [], 'discarded': [],
                'extraction_error': str(error)}
    raw = [{'source_id': p.source_id, 'kind': p.kind, 'task': p.task, 'quote': p.quote} for p in proposals]
    result = {'raw_valid': raw, 'rejected': rejected}
    if hints:
        try:
            grounded = commitments.ground(proposals, units, nlp)
        except Exception as error:  # keep the expensive raw proposals; record the failure
            result['grounding_error'] = repr(error)
            result.update(actions=[], candidates=[], discarded=[])
            return result
        result['actions'] = [{'source_ids': a['evidence'][0]['source_ids'], 'kind': a['kind'], 'status': a['status'],
                              'task': a['task'], 'owner': a['owner'], 'deadline': a['deadline'],
                              'reasons': a['review_reasons']} for a in grounded['actions']]
        result['candidates'] = [{'source_ids': a['evidence'][0]['source_ids'], 'kind': a['kind'], 'task': a['task']}
                                for a in grounded['action_candidates']]
        result['discarded'] = grounded['extraction']['discarded']
    return result


def llm_predictions(meetings, signals, cache_dir, hints):
    cache_dir.mkdir(parents=True, exist_ok=True)
    out = {}
    for meeting, data in meetings.items():
        path = cache_dir / f'{meeting}.json'
        if not path.exists():
            started = time.monotonic()
            result = asyncio.run(llm_run(data['rows'], signals[meeting], hints))
            result['seconds'] = time.monotonic() - started
            path.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
            print('llm', 'hints' if hints else 'plain', meeting, f"{result['seconds']:.0f}s",
                  len(result['raw_valid']), 'proposals', flush=True)
        out[meeting] = json.loads(path.read_text(encoding='utf-8'))
    return out


def to_ids(rows, source_ids):
    return {rows[s - 1]['id'] for s in source_ids if 1 <= s <= len(rows)}


# ---------------------------------------------------------------- main
def main(args):
    output = Path(args.output)
    cache = Path(args.cache) if args.cache else output / 'cache'
    train_rows, manifest = load_split(args.data, 'train')
    val_rows, _ = load_split(args.data, 'validation')
    test_rows, _ = load_split(args.data, 'test')
    train = meetings_with_gold(train_rows, args.ami)
    val = meetings_with_gold(val_rows, args.ami)
    test = meetings_with_gold(test_rows, args.ami)
    if args.subset == 'first-two-per-session':
        # Pre-declared, outcome-blind subset for the slow CPU LLM runs: the first two
        # meetings (chronological IDs) of each test design session that has summaries.
        taken = defaultdict(int)
        keep = []
        for meeting in sorted(test):
            group = session_group(meeting)
            if taken[group] < 2:
                keep.append(meeting); taken[group] += 1
        test = {m: test[m] for m in keep}
    if args.limit:
        test = dict(list(test.items())[:args.limit])
    print('meetings with gold: train', len(train), 'validation', len(val), 'test', len(test), flush=True)

    systems, notes = {}, {}
    # Keyword rules and gold-DA oracle.
    systems['keyword-rules'] = {m: {r['id'] for r in d['rows'] if rules.predict(r['text']) in ACTION_LABELS}
                                for m, d in test.items()}
    systems['gold-DA oracle'] = {m: {r['id'] for r in d['rows'] if r['label'] in ACTION_LABELS} for m, d in test.items()}

    # TF-IDF + LR trained on train action links, threshold on validation.
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    tr = [(r['text'], r['id'] in d['positive']) for d in train.values() for r in d['rows']]
    vec = TfidfVectorizer(ngram_range=(1, 2), min_df=2, sublinear_tf=True, lowercase=True)
    x = vec.fit_transform([t for t, _ in tr])
    clf = LogisticRegression(class_weight='balanced', max_iter=2000, C=1.0, random_state=0)
    clf.fit(x, [y for _, y in tr])

    def lr_scores(meetings):
        return {m: dict(zip([r['id'] for r in d['rows']], clf.predict_proba(vec.transform([r['text'] for r in d['rows']]))[:, 1]))
                for m, d in meetings.items()}
    grid = [round(v, 3) for v in np.linspace(0.05, 0.99, 95)]
    tau_lr, val_f1_lr = best_threshold(val, lr_scores(val), grid)
    s = lr_scores(test)
    systems['tfidf-lr'] = {m: {i for i, v in s[m].items() if v >= tau_lr} for m in test}
    notes['tfidf-lr'] = {'threshold': tau_lr, 'validation_f1': val_f1_lr, 'train_positive': sum(y for _, y in tr),
                         'train_rows': len(tr)}

    # BERT on gold DA boundaries (same in-app classifier, calibration applied).
    b_val = bert_predictions(val, cache / 'bert-validation.json')
    b_test = bert_predictions(test, cache / 'bert-test.json')
    systems['bert-da'] = {m: {p['id'] for p in b_test[m] if p['label'] in ACTION_LABELS} for m in test}
    bscore = lambda b, ms: {m: {p['id']: p['action_probability'] for p in b[m]} for m in ms}
    tau_b, val_f1_b = best_threshold(val, bscore(b_val, val), grid)
    systems['bert-prob'] = {m: {i for i, v in bscore(b_test, test)[m].items() if v >= tau_b} for m in test}
    notes['bert-prob'] = {'threshold': tau_b, 'validation_f1': val_f1_b}

    if not args.skip_llm:
        hinted = llm_predictions(test, b_test, cache / 'llm-hints', hints=True)
        plain = llm_predictions(test, b_test, cache / 'llm-plain', hints=False)
        notes['grounding_errors'] = {m: v['grounding_error'] for m, v in hinted.items() if 'grounding_error' in v}
        notes['extraction_failures'] = {'hints': {m: v['extraction_error'] for m, v in hinted.items() if 'extraction_error' in v},
                                        'plain': {m: v['extraction_error'] for m, v in plain.items() if 'extraction_error' in v}}
        ok = [m for m in test if 'extraction_error' not in hinted[m] and 'extraction_error' not in plain[m]]
        notes['meetings_without_failure'] = ok
        rows = {m: d['rows'] for m, d in test.items()}
        systems['llm-only (any kind)'] = {m: to_ids(rows[m], [p['source_id'] for p in plain[m]['raw_valid']]) for m in test}
        systems['llm-only (commitments)'] = {m: to_ids(rows[m], [p['source_id'] for p in plain[m]['raw_valid'] if p['kind'] == 'commitment']) for m in test}
        systems['llm+hints (any kind)'] = {m: to_ids(rows[m], [p['source_id'] for p in hinted[m]['raw_valid']]) for m in test}
        systems['meetmind (commitments)'] = {m: to_ids(rows[m], [s for a in hinted[m]['actions'] for s in a['source_ids']]) for m in test}
        systems['meetmind (all proposals)'] = {m: to_ids(rows[m], [s for a in hinted[m]['actions'] + hinted[m]['candidates'] for s in a['source_ids']]) for m in test}
        notes['llm'] = {
            'model': OLLAMA_MODEL, 'temperature': 0,
            'seconds_plain': sum(v['seconds'] for v in plain.values()),
            'seconds_hints': sum(v['seconds'] for v in hinted.values()),
            'rejected_quotes_plain': sum(len(v['rejected']) for v in plain.values()),
            'rejected_quotes_hints': sum(len(v['rejected']) for v in hinted.values()),
            'discarded_in_grounding': sum(len(v['discarded']) for v in hinted.values()),
            'bert_offer_additions': sum(sum('found_by_bert_offer_missed_by_language_model' in a['reasons'] for a in v['actions']) for v in hinted.values()),
            'downgraded_commitments': sum(sum(1 for a in v['candidates']) for v in hinted.values()),
            'grounded_owner_rate': (lambda a: sum(x['owner'] is not None for x in a) / len(a) if a else None)([x for v in hinted.values() for x in v['actions']]),
            'grounded_deadline_rate': (lambda a: sum(x['deadline'] is not None for x in a) / len(a) if a else None)([x for v in hinted.values() for x in v['actions']]),
        }

    results = {name: {'exact': summarize(test, pred), 'window2': summarize(test, pred, window=2)}
               for name, pred in systems.items()}
    if notes.get('meetings_without_failure') and len(notes['meetings_without_failure']) < len(test):
        ok = {m: test[m] for m in notes['meetings_without_failure']}
        for name, pred in systems.items():
            results[name]['exact_successful_meetings'] = summarize(ok, pred)
            results[name]['window2_successful_meetings'] = summarize(ok, pred, window=2)
    # Paired bootstrap: MeetMind (all proposals) vs each other system, exact-match F1.
    report = {
        'task': 'AMI action-item utterance detection (gold = DAs linked to <actions> summary sentences)',
        'ami_archive': 'ami_public_manual_1.6.2.zip',
        'dataset_manifest_sha256': sha256(Path(args.data) / 'manifest.json'),
        'bert_weights_sha256': sha256(bert.model_path() / 'model.safetensors'),
        'test_meetings': sorted(test), 'subset': args.subset, 'validation_meetings': sorted(val),
        'gold_stats': {split: {'meetings': len(ms), 'utterances': sum(len(d['rows']) for d in ms.values()),
                               'positive_utterances': sum(len(d['positive'] & {r['id'] for r in d['rows']}) for d in ms.values()),
                               'action_items': sum(len(d['sentences']) for d in ms.values())}
                       for split, ms in [('train', train), ('validation', val), ('test', test)]},
        'systems': results, 'notes': notes,
        'test_use': 'Test meetings were used for DA evaluation before; this is a different task (action-item links). '
                    'No threshold or prompt was tuned on test.',
    }
    output.mkdir(parents=True, exist_ok=True)
    (output / 'results.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    for name, r in results.items():
        e, w = r['exact'], r['window2']
        print(f"{name:28s} P {e['precision']:.3f} R {e['recall']:.3f} F1 {e['f1']:.3f} "
              f"[{e['f1_ci95'][0]:.3f},{e['f1_ci95'][1]:.3f}] itemR {e['action_item_recall']:.3f} "
              f"flags/mtg {e['flags_per_meeting']:.1f} | win2 F1 {w['f1']:.3f} itemR {w['action_item_recall']:.3f}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ami', required=True)
    parser.add_argument('--data', required=True)
    parser.add_argument('--output', required=True)
    parser.add_argument('--skip-llm', action='store_true')
    parser.add_argument('--limit', type=int, default=0)
    parser.add_argument('--cache', default='')
    parser.add_argument('--subset', choices=['all', 'first-two-per-session'], default='all')
    main(parser.parse_args())
