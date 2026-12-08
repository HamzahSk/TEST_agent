"""Sentence-safe deterministic editorial ranking with optional LLM reranking."""
import json
import logging
import math
import os
import re
import urllib.request
from collections import Counter

STOP = set('yang dan di ke dari ini itu untuk dengan adalah dalam pada saya kita the a an is of to and in it you we i'.split())


def tokens(text):
    return [w for w in re.findall(r'\w+', text.lower()) if len(w) > 2 and w not in STOP]


def sentences(segments):
    """Merge Whisper fragments until punctuation; split only at timed words."""
    result, pending = [], []
    for segment in segments:
        words = segment.get('words') or [dict(start=segment['start'], end=segment['end'], word=segment['text'])]
        for word in words:
            pending.append(word)
            if re.search(r'[.!?]["\u201d\u2019]*$', word['word'].strip()):
                result.append(dict(start=pending[0]['start'], end=pending[-1]['end'], text=' '.join(w['word'].strip() for w in pending)))
                pending = []
    if pending:
        result.append(dict(start=pending[0]['start'], end=pending[-1]['end'], text=' '.join(w['word'].strip() for w in pending)))
    return result


def highlights(source, segments, duration, clip_duration=45, max_clips=3,
               topic='', min_duration=None, max_duration=None):
    lo = min_duration if min_duration is not None else clip_duration * 2 / 3
    hi = max_duration if max_duration is not None else clip_duration * 4 / 3
    if not 0 < lo <= hi or duration <= 0 or max_clips <= 0:
        raise ValueError('Rentang durasi dan jumlah klip harus positif')
    lo = min(lo, duration)
    units = sentences(segments)
    keywords = set(tokens(topic)) if topic.strip() else set(w for w, _ in Counter(tokens(' '.join(s['text'] for s in units))).most_common(12))
    candidates = []
    for i, first in enumerate(units):
        for j in range(i, len(units)):
            last = units[j]
            start = max(0, first['start'] - .2)
            end = min(duration, last['end'] + .3, units[j+1]['start'] if j+1 < len(units) else duration)
            length = end-start
            if length > hi:
                break
            if length < lo:
                continue
            text = ' '.join(s['text'] for s in units[i:j+1])
            words = tokens(text)
            relevance = sum(w in keywords for w in words)/max(1, len(words))
            if topic.strip():
                relevance += len(set(words) & keywords)/max(1, len(keywords))
                relevance += float(topic.lower() in text.lower())
            opening = ' '.join(s['text'] for s in units[i:j+1] if s['start'] < first['start']+5).lower()
            hook = bool(re.search(r'\?|\d|\b(why|how|secret|but|never|kenapa|mengapa|ternyata|rahasia|jangan|namun)\b', opening))
            density = min(1, sum(s['end']-s['start'] for s in units[i:j+1])/length)
            closure = bool(re.search(r'\b(so|finally|therefore|jadi|akhirnya|kesimpulan|itulah)\b', last['text'].lower()))
            score = 4*relevance + .8*hook + density + .4*closure + .3*min(1,len(set(words))/max(1,len(words))) - .2*abs(length-clip_duration)/hi
            candidates.append(dict(start=start,end=end,score=score,reason=f'relevance={relevance:.2f}; hook={hook}; speech={density:.2f}; closure={closure}',text=text))
    # Bound API payload while retaining the strongest local candidates.
    candidates = sorted(candidates,key=lambda c:c['score'],reverse=True)[:200]
    endpoint = os.getenv('SCRIPT_API_ENDPOINT') or os.getenv('YT_CLIPPER_LLM_URL')
    key = os.getenv('SCRIPT_API_KEY') or os.getenv('YT_CLIPPER_LLM_KEY')
    if endpoint and key and candidates:
        payload = dict(model=os.getenv('YT_CLIPPER_LLM_MODEL','local'), messages=[dict(role='user',content='Rank complete editorial clips for topic '+repr(topic)+'. Return JSON {"clips":[{"id":0,"score":0.9,"reason":"editorial rationale"}]}; score 0..1. Do not change boundaries. Candidates: '+json.dumps(candidates,ensure_ascii=False))],response_format={'type':'json_object'})
        request = urllib.request.Request(endpoint,data=json.dumps(payload).encode(),headers={'Content-Type':'application/json','Authorization':'Bearer '+key})
        try:
            with urllib.request.urlopen(request,timeout=45) as response:
                ranked = json.loads(json.loads(response.read())['choices'][0]['message']['content'])['clips']
            updates = {}
            for item in ranked:
                idx, score, reason = item['id'], item['score'], item['reason']
                if type(idx) is not int or not 0 <= idx < len(candidates) or idx in updates or type(score) not in (int,float) or not math.isfinite(score) or not 0 <= score <= 1 or not isinstance(reason,str):
                    raise ValueError('Invalid clip ranking')
                updates[idx] = (score,reason)
            for idx,(score,reason) in updates.items():
                candidates[idx]['score'] += 2*score
                candidates[idx]['reason'] = reason
        except Exception as exc:
            logging.warning('LLM ranking unavailable (%s); using local ranking',type(exc).__name__)
    selected = []
    for c in sorted(candidates,key=lambda c:c['score'],reverse=True):
        if all(c['end'] <= x['start'] or c['start'] >= x['end'] for x in selected):
            selected.append(c)
        if len(selected) == max_clips:
            break
    return sorted(selected,key=lambda c:c['start'])
