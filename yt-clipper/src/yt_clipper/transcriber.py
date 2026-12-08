import json
from pathlib import Path


def transcribe(source, model='base', language='id', local_only=False):
    from faster_whisper import WhisperModel
    engine = WhisperModel(model, device='cpu', compute_type='int8', local_files_only=local_only)
    segments, _ = engine.transcribe(str(source), language=None if language == 'auto' else language,
                                    word_timestamps=True, vad_filter=True)
    return [dict(start=s.start, end=s.end, text=s.text.strip(),
                 words=[dict(start=w.start, end=w.end, word=w.word) for w in s.words or []]) for s in segments]


def stamp(seconds, ass=False):
    ticks = round(max(0, seconds) * (100 if ass else 1000))
    sec, fraction = divmod(ticks, 100 if ass else 1000)
    minute, sec = divmod(sec, 60)
    hour, minute = divmod(minute, 60)
    return f'{hour}:{minute:02}:{sec:02}.{fraction:02}' if ass else f'{hour:02}:{minute:02}:{sec:02},{fraction:03}'


def escape_ass(text):
    return text.replace('\\', '＼').replace('{', '｛').replace('}', '｝').replace('\n', r'\N')


def subtitles(segments, prefix, width=1080, height=1920, style='modern', size='large', box=False):
    prefix = Path(prefix)
    prefix.with_suffix('.json').write_text(json.dumps(segments, ensure_ascii=False, indent=2))
    prefix.with_suffix('.srt').write_text('\n\n'.join(
        f'{i}\n{stamp(s["start"])} --> {stamp(s["end"])}\n{s["text"]}' for i, s in enumerate(segments, 1)), encoding='utf-8')
    header = f'''[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 2
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{round(height * {'medium':68,'large':76,'xlarge':82}[size]/1920)},&H00FFFFFF,&H0000D4FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,{3 if box else 1},5,2,2,{round(width*.08)},{round(width*.08)},{round(height*.20)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    events = []
    for s in segments:
        words = s.get('words') or []
        if not words:
            parts = s['text'].split()
            step = (s['end']-s['start'])/max(1,len(parts))
            words = [dict(word=w,start=s['start']+i*step,end=s['start']+(i+1)*step) for i,w in enumerate(parts)]
        chunks, chunk = [], []
        for word in words:
            if chunk and (len(chunk) == 4 or word['start']-chunk[-1]['end'] > .6 or sum(len(w['word'])+1 for w in chunk)+len(word['word']) > 32):
                chunks.append(chunk)
                chunk = []
            chunk.append(word)
        if chunk:
            chunks.append(chunk)
        for chunk in chunks:
            for active, word in enumerate(chunk):
                begin = word['start']
                finish = min(word['end']+.08, chunk[active+1]['start']) if active+1 < len(chunk) else word['end']
                if finish <= begin:
                    continue
                parts = []
                for i,w in enumerate(chunk):
                    # Keep a real karaoke duration while also styling the active word.
                    duration = max(1, round((w['end'] - w['start']) * 100))
                    tag = (r'{\kf' + str(duration) + r'}{\1c&H00D4FF&\fscx104\fscy104\t(0,90,\fscx100\fscy100)}'
                           if i == active else r'{\1c&HFFFFFF&\fscx100\fscy100}')
                    parts.append(tag+escape_ass(w['word'].strip()))
                text = ' '.join(parts)
                events.append(f'Dialogue: 0,{stamp(begin,True)},{stamp(finish,True)},Default,,0,0,0,,{text}')
    prefix.with_suffix('.ass').write_text(header + '\n'.join(events), encoding='utf-8')
