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


def subtitles(segments, prefix, width=1080, height=1920, style='modern'):
    prefix = Path(prefix)
    prefix.with_suffix('.json').write_text(json.dumps(segments, ensure_ascii=False, indent=2))
    prefix.with_suffix('.srt').write_text('\n\n'.join(
        f'{i}\n{stamp(s["start"])} --> {stamp(s["end"])}\n{s["text"]}' for i, s in enumerate(segments, 1)), encoding='utf-8')
    header = f'''[Script Info]
ScriptType: v4.00+
PlayResX: {width}
PlayResY: {height}
WrapStyle: 0
[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,DejaVu Sans,{round(width/23)},&H00FFFFFF,&H0000D7FF,&H00101010,&H80000000,-1,0,0,0,100,100,0,0,1,3,1,2,50,50,{round(height*.09)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
'''
    events = []
    for s in segments:
        words = s.get('words', [])
        text = escape_ass(s['text'])
        if style == 'karaoke' and words:
            text = ''.join(r'{\kf' + str(max(1, round((w['end']-w['start'])*100))) + '}' + escape_ass(w['word']) + ' ' for w in words)
        events.append(f'Dialogue: 0,{stamp(s["start"],True)},{stamp(s["end"],True)},Default,,0,0,0,,{text}')
    prefix.with_suffix('.ass').write_text(header + '\n'.join(events), encoding='utf-8')
