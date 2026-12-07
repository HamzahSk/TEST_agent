import argparse
import logging
from pathlib import Path
from .downloader import download
from .transcriber import transcribe, subtitles
from .analyzer import highlights
from .smart_crop import track
from .editor import SIZES, probe, render, combine


def main(argv=None):
    p = argparse.ArgumentParser(description='Local YouTube highlight production')
    source = p.add_mutually_exclusive_group(required=True)
    source.add_argument('--url')
    source.add_argument('--input',type=Path,help='Video lokal untuk pemrosesan tanpa YouTube')
    p.add_argument('--aspect-ratio',choices=SIZES,default='9:16')
    p.add_argument('--crop-mode',choices=['smart-track','center','blur-pad'],default='smart-track')
    p.add_argument('--clip-duration',type=float,default=45)
    p.add_argument('--max-clips',type=int,default=3)
    p.add_argument('--subtitle-style',choices=['modern','karaoke'],default='karaoke')
    p.add_argument('--whisper-model',default='base')
    p.add_argument('--language',default='id')
    p.add_argument('--local-model-only',action='store_true')
    p.add_argument('--burn-subtitles',action=argparse.BooleanOptionalAction,default=True)
    p.add_argument('--output-dir',type=Path,default=Path('output/yt-clipper'))
    args = p.parse_args(argv)
    if args.clip_duration <= 0 or args.max_clips <= 0:
        p.error('clip-duration dan max-clips harus positif')
    args.output_dir.mkdir(parents=True,exist_ok=True)
    logging.basicConfig(level=logging.INFO,handlers=[logging.FileHandler(args.output_dir/'execution.log'),logging.StreamHandler()],force=True)
    try:
        video = args.input or download(args.url,args.output_dir)
        logging.info('Transcribing %s',video)
        transcript = transcribe(video,args.whisper_model,args.language,args.local_model_only)
        subtitles(transcript,args.output_dir/'transcript',*SIZES[args.aspect_ratio],args.subtitle_style)
        duration = float(probe(video)['format']['duration'])
        windows = highlights(video,transcript,duration,args.clip_duration,args.max_clips)
        clips = []
        for i, window in enumerate(windows,1):
            start,end = window['start'],window['end']
            shifted = []
            for s in transcript:
                if s['start'] < end and s['end'] > start:
                    shifted.append(dict(start=max(0,s['start']-start),end=min(end,s['end'])-start,text=s['text'],words=[dict(start=max(0,w['start']-start),end=min(end,w['end'])-start,word=w['word']) for w in s['words'] if w['start']<end and w['end']>start]))
            prefix = args.output_dir/f'clip-{i:02}'
            subtitles(shifted,prefix,*SIZES[args.aspect_ratio],args.subtitle_style)
            points = track(video,start,end) if args.crop_mode == 'smart-track' else []
            import json
            prefix.with_suffix('.tracking.json').write_text(json.dumps(points))
            render(video,prefix.with_suffix('.mp4'),start,end,args.aspect_ratio,args.crop_mode,points,prefix.with_suffix('.ass') if args.burn_subtitles else None)
            clips.append(prefix.with_suffix('.mp4'))
            logging.info('Rendered %s',clips[-1])
        combine(clips,args.output_dir/'combined.mp4')
        logging.info('Pipeline selesai')
    except Exception:
        logging.exception('Pipeline gagal')
        raise


if __name__ == '__main__':
    main()
