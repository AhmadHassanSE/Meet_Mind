"""Grounded meeting summary (scope 2.1) from the local Ollama model.

Every key point must cite transcript turns and share enough content words, names and numbers with
them; points that do not are dropped and listed, never repaired. The overview may only use details
from the kept points. Action items are not summarised by the model: the meeting's reviewed
commitments are shown instead, so a summary can never add or change a task.
"""
from datetime import datetime, timezone
import json
import os
import re

import httpx
from pydantic import BaseModel, ConfigDict, Field

from . import languages

STOP = set('''a an the and or but if then than so to of in on at by for with from into about as is are was were be been being
it its this that these those there here we you they he she i me my our your their his her them us not no yes do does did
done will would can could should may might must have has had just also very more most some any all each other such only
own same too again further once out up down off over under what which who whom why how when where while during before
after above below both few many much said says say get got going go one two meeting team discussed discuss talked talk
agreed agree mentioned noted point points three four five six seven eight nine ten twelve first second third next
last new'''.split())

SYSTEM_POINTS = """You summarise one part of a meeting transcript. Each input turn has source_id, speaker and text.
Return JSON {"points":[{"text":"...","source_ids":[...]}]} with at most 5 key points: the topics discussed, decisions made and problems raised.
Rules:
- One short, plain English sentence per point.
- Use only facts stated in the turns you cite, and cite every turn the point relies on by its source_id.
- Do not invent names, numbers or dates.
- Do not list action items or who will do what; those are reviewed separately.
- Small talk needs no point. Return {"points":[]} if nothing substantive was said."""

SYSTEM_OVERVIEW = """Write a two or three sentence overview of a meeting from its key points.
Use only facts in the points. Do not add names, numbers or dates that are not in the points. Plain English.
Return JSON {"overview":"..."}."""


class Point(BaseModel):
    model_config = ConfigDict(extra='forbid')
    text: str = Field(min_length=3, max_length=400)
    source_ids: list[int] = Field(min_length=1, max_length=8)


class Points(BaseModel):
    model_config = ConfigDict(extra='forbid')
    points: list[Point] = Field(max_length=8)


class Overview(BaseModel):
    model_config = ConfigDict(extra='forbid')
    overview: str = Field(min_length=10, max_length=800)


class SummaryUnavailable(RuntimeError):
    """The model could not be reached."""


class InvalidSummary(ValueError):
    """The model answered, but nothing usable could be kept."""


def content_words(text):
    return {w for w in re.findall(r"[a-z0-9][a-z0-9'-]*", text.lower()) if len(w) > 2 and w not in STOP}


def numbers(text):
    return set(re.findall(r'\d+(?:[.,:]\d+)*', text))


def names(text):
    """Likely names and places: capitalised words inside a sentence, plus sentence-initial words that
    spaCy tags as proper nouns ("Omar approved..." but not "Additional testers...")."""
    try:
        from .commitments import load_nlp
        doc = load_nlp()[0](text)
        initial_names = {t.idx for t in doc if t.is_sent_start and (t.pos_ == 'PROPN' or t.ent_type_ in
                         {'PERSON', 'ORG', 'GPE', 'LOC', 'NORP', 'FAC', 'PRODUCT'})}
    except Exception:  # spaCy missing: fall back to treating sentence starts as ordinary words
        initial_names = set()
    found = set()
    for match in re.finditer(r"[A-Z][a-zA-Z'-]+", text):
        word, before = match.group(0), text[:match.start()].rstrip()
        initial = not before or before[-1] in '.!?:;"'
        if word.lower() not in STOP and (not initial or match.start() in initial_names):
            found.add(word.lower())
    return found


def check(point, lookup):
    """Return ``None`` when the point is supported by its cited turns, else the reason it is dropped."""
    if any(i not in lookup for i in point.source_ids):
        return 'cites_unknown_turn'
    cited = ' '.join(f"{lookup[i]['speaker'] or ''} {lookup[i]['text']}" for i in point.source_ids)
    if not numbers(point.text) <= numbers(cited):
        return 'number_not_in_cited_turns'
    if not names(point.text) <= {w.lower() for w in re.findall(r"[A-Za-z'-]+", cited)}:
        return 'name_not_in_cited_turns'
    words = content_words(point.text)
    if not words or len(words & content_words(cited)) / len(words) < 0.4:
        return 'not_supported_by_cited_turns'
    return None


def batches(turns, limit=6000):
    current, size = [], 0
    for turn in turns:
        length = len(json.dumps(turn, ensure_ascii=False))
        if current and size + length > limit:
            yield current
            current, size = [], 0
        current.append(turn)
        size += length
    if current:
        yield current


async def ask(client, url, model, system, payload, schema):
    response = await client.post(f'{url}/api/chat', json={
        'model': model, 'stream': False, 'format': schema.model_json_schema(),
        'options': {'temperature': 0, 'num_ctx': 8192, 'num_predict': 1200},
        'messages': [{'role': 'system', 'content': system}, {'role': 'user', 'content': json.dumps(payload, ensure_ascii=False)}]})
    response.raise_for_status()
    body = response.json()
    if body.get('done_reason') == 'length':
        raise InvalidSummary('The model output was cut off.')
    return schema.model_validate(json.loads(body['message']['content']))


def english_turns(meeting):
    """Turns to summarise, using stored English translations for Urdu/Roman Urdu meetings."""
    turns = [{'source_id': s['id'], 'speaker': s.get('speaker'), 'text': s['text']} for s in meeting['segments']]
    if not languages.needs_translation(meeting):
        return turns, None
    stored = (((meeting.get('dialogue_analysis') or {}).get('language_processing') or {}).get('translations')) or []
    english = {t['source_id']: t['english'] for t in stored}
    if not all(t['source_id'] in english for t in turns):
        return None, 'translation_needed'
    return [{**t, 'text': english[t['source_id']]} for t in turns], 'from_machine_translation'


async def summarise(meeting, url, model, turns=None, note=None):
    if turns is None:
        turns, note = english_turns(meeting)
    lookup = {t['source_id']: t for t in turns}
    kept, dropped = [], []
    try:
        async with httpx.AsyncClient(timeout=httpx.Timeout(float(os.getenv('OLLAMA_TIMEOUT_SECONDS', '600')), connect=10)) as client:
            for batch in batches(turns):
                result = await ask(client, url, model, SYSTEM_POINTS, batch, Points)
                allowed = {t['source_id'] for t in batch}
                for point in result.points:
                    reason = 'cites_turn_outside_this_part' if not set(point.source_ids) <= allowed else check(point, lookup)
                    if reason:
                        dropped.append({'text': point.text, 'source_ids': point.source_ids, 'reason': reason})
                    else:
                        kept.append({'text': point.text.strip(), 'source_ids': sorted(set(point.source_ids))})
            if not kept:
                raise InvalidSummary('No summary point could be matched to the transcript; nothing was saved.')
            overview = (await ask(client, url, model, SYSTEM_OVERVIEW, [p['text'] for p in kept], Overview)).overview.strip()
    except (httpx.HTTPError, OSError) as error:
        raise SummaryUnavailable('Summary unavailable. Check that local Ollama is running.') from error
    except (ValueError, KeyError, json.JSONDecodeError) as error:
        if isinstance(error, InvalidSummary):
            raise
        raise InvalidSummary('The model returned an invalid summary; nothing was saved.') from error
    warnings = []
    point_text = ' '.join(p['text'] for p in kept)
    if not (numbers(overview) <= numbers(point_text) and names(overview) <= names(point_text) | content_words(point_text)):
        warnings.append('overview_removed_unsupported_detail')
        overview = None
    if note == 'from_machine_translation':
        warnings.append('summarised_from_machine_translation')
    if dropped:
        warnings.append('some_points_dropped')
    return {'overview': overview, 'points': kept, 'dropped': dropped, 'warnings': warnings, 'model': model,
            'generated_at': datetime.now(timezone.utc).isoformat(), 'turns': len(turns)}
