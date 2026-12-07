import json
import os
import subprocess
import urllib.request
import numpy as np


def highlights(source, segments, duration, clip_duration=45, max_clips=3):
    if duration <= 0 or clip_duration <= 0 or max_clips <= 0:
        raise ValueError('Durasi dan jumlah klip harus positif')
    length = min(duration, clip_duration)
    raw = subprocess.check_output(['ffmpeg','-v','error','-i',str(source),'-vn','-ar','8000','-ac','1','-f','f32le','-'])
    audio = np.frombuffer(raw, dtype=np.float32)
    candidates = []
    for start in sorted({0.0, *[min(s['start'], duration-length) for s in segments]}):
        end = start + length
        speech = [s for s in segments if s['start'] < end and s['end'] > start]
        density = sum(max(0, min(end,s['end'])-max(start,s['start'])) for s in speech)/length
        hooks = sum(word in ' '.join(s['text'].lower() for s in speech) for word in ['rahasia','kenapa','ternyata','penting','how','why','secret','amazing'])
        chunk = audio[int(start*8000):int(end*8000)]
        energy = float(np.sqrt(np.mean(chunk**2))) if len(chunk) else 0
        candidates.append(dict(start=start,end=end,score=density+hooks*.3+energy))
    endpoint = os.getenv('YT_CLIPPER_LLM_URL')
    if endpoint:
        request = urllib.request.Request(endpoint, data=json.dumps(dict(model=os.getenv('YT_CLIPPER_LLM_MODEL','local'),
            messages=[dict(role='user',content='Return JSON object with scores array, one numeric interest score 0..1 per window: '+json.dumps(candidates)+' Transcript: '+json.dumps(segments))],
            response_format={'type':'json_object'})).encode(), headers={'Content-Type':'application/json','Authorization':'Bearer '+os.getenv('YT_CLIPPER_LLM_KEY','')})
        try:
            with urllib.request.urlopen(request, timeout=60) as response:
                scores = json.loads(json.loads(response.read())['choices'][0]['message']['content'])['scores']
            if len(scores) != len(candidates) or any(not isinstance(x,(int,float)) or not 0 <= x <= 1 for x in scores):
                raise ValueError('Invalid LLM scores')
            for c, score in zip(candidates, scores):
                c['score'] += score
        except Exception as exc:
            import logging
            logging.warning('LLM gagal, menggunakan skor lokal: %s', exc)
    selected = []
    for c in sorted(candidates,key=lambda c:c['score'],reverse=True):
        if all(c['end'] <= x['start'] or c['start'] >= x['end'] for x in selected):
            selected.append(c)
        if len(selected) == max_clips:
            break
    return sorted(selected,key=lambda c:c['start'])
