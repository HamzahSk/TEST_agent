import json
import logging
import re
import subprocess
from pathlib import Path
from .smart_crop import expression

SIZES = {'9:16':(1080,1920),'16:9':(1920,1080),'1:1':(1080,1080),'4:5':(1080,1350)}


def probe(path):
    return json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams','-show_format','-of','json',str(path)]))


def framing(ratio, mode, points=()):
    w,h = SIZES[ratio]
    if mode == 'blur-pad' and ratio != '16:9':
        return f'split[bg][fg];[bg]scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},boxblur=20:2[b];[fg]scale={w}:{h}:force_original_aspect_ratio=decrease[f];[b][f]overlay=(W-w)/2:(H-h)/2,setsar=1'
    if ratio == '16:9':
        return f'scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1'
    x = expression(points,1) if mode == 'smart-track' else '.5'
    y = expression(points,2) if mode == 'smart-track' else '.5'
    return (f"crop=w='min(iw,ih*{w}/{h})':h='min(ih,iw*{h}/{w})':"
            f"x='max(0,min(iw-ow,iw*({x})-ow/2))':y='max(0,min(ih-oh,ih*({y})-oh*.4))',"
            f'scale={w}:{h},setsar=1')


def run_ffmpeg(args, **kwargs):
    try:
        return subprocess.run(args, capture_output=True, text=True, **kwargs)
    except subprocess.CalledProcessError as exc:
        logging.error('FFmpeg failed (exit %s):\n%s', exc.returncode, exc.stderr)
        raise


def pacing_ranges(source, start, end, segments):
    """Remove only acoustically silent intervals that contain no timed speech."""
    result = run_ffmpeg(['ffmpeg','-v','info','-ss',str(start),'-t',str(end-start),'-i',str(source),
                         '-vn','-af','silencedetect=noise=-38dB:d=0.9','-f','null','-'],check=True)
    pending, cuts = None, []
    speech = [w for s in segments for w in (s.get('words') or [s])]
    for kind,value in re.findall(r'silence_(start|end): ([0-9.]+)', result.stderr):
        value = float(value)
        if kind == 'start':
            pending = value
        elif pending is not None:
            left,right = pending+.18, value-.18
            if right > left and not any(w['start'] < right and w['end'] > left for w in speech):
                cuts.append((left,right))
            pending = None
    ranges, cursor = [], 0.
    for left,right in cuts:
        ranges.append((cursor,left))
        cursor = right
    ranges.append((cursor,end-start))
    return [(a,b) for a,b in ranges if b-a > .03]


def retime_segments(segments, start, ranges, fade=.03):
    """Map relative subtitle timestamps through the kept relative ranges."""
    result, offset = [], 0.
    for a,b in ranges:
        for s in segments:
            left,right = max(s['start'],a), min(s['end'],b)
            if right <= left:
                continue
            words = [dict(word=w['word'],start=offset+max(a,w['start'])-a,
                          end=offset+min(b,w['end'])-a) for w in s.get('words',[])
                     if w['start'] < b and w['end'] > a]
            result.append(dict(start=offset+left-a,end=offset+right-a,text=s['text'],words=words))
        offset += b-a-fade
    return result


def render(source, destination, start, end, ratio, mode, points, ass=None, ranges=None):
    ranges = ranges or [(0,end-start)]
    filters = []
    if len(ranges) > 1:
        n = len(ranges)
        filters += ['[0:v]split='+str(n)+''.join(f'[vs{i}]' for i in range(n)),
                    '[0:a]asplit='+str(n)+''.join(f'[as{i}]' for i in range(n))]
        for i,(a,b) in enumerate(ranges):
            filters += [f'[vs{i}]trim=start={a}:end={b},setpts=PTS-STARTPTS[v{i}]',
                        f'[as{i}]atrim=start={a}:end={b},asetpts=PTS-STARTPTS[a{i}]']
        v,a,total = 'v0','a0',ranges[0][1]-ranges[0][0]
        for i,(left,right) in enumerate(ranges[1:],1):
            filters += [f'[{v}][v{i}]xfade=transition=fade:duration=0.03:offset={total-.03}[vx{i}]',
                        f'[{a}][a{i}]acrossfade=d=0.03[ax{i}]']
            v,a,total = f'vx{i}',f'ax{i}',total+right-left-.03
        video,audio = f'[{v}]',f'[{a}]'
    else:
        video,audio = '[0:v]','[0:a]'
    vf = 'fps=30,' + framing(ratio,mode,points)
    # Slow six-percent punch-in, resetting gently every eight seconds.
    w,h = SIZES[ratio]
    vf += f",zoompan=z='1+0.03*(1-cos(2*PI*on/240))':x='iw/2-iw/zoom/2':y='(ih-ih/zoom)*.38':d=1:s={w}x{h}:fps=30"
    if ass:
        safe = str(Path(ass).resolve()).replace('\\','\\\\').replace(':',r'\:').replace("'",r"\'")
        vf += f",ass=filename='{safe}'"
    filters += [f'{video}{vf}[out]',f'{audio}highpass=f=80,acompressor=threshold=0.125:ratio=2:attack=15:release=180,loudnorm=I=-16:TP=-1.5:LRA=11[aout]']
    run_ffmpeg(['ffmpeg','-v','error','-y','-filter_complex_threads','1','-ss',str(start),'-t',str(end-start),'-i',str(source),
        '-filter_complex',';'.join(filters),'-map','[out]','-map','[aout]',
        '-c:v','libx264','-threads','2','-preset','fast','-crf','22',
        '-pix_fmt','yuv420p','-r','30','-c:a','aac','-ar','48000','-ac','2','-movflags','+faststart',str(destination)],check=True)


def combine(clips, destination, transition=.35):
    if len(clips) == 1:
        import shutil
        shutil.copyfile(clips[0],destination)
        return
    durations = [float(probe(p)['format']['duration']) for p in clips]
    transition = min(transition,min(durations)/4)
    args = ['ffmpeg','-v','error','-y','-filter_complex_threads','1']
    for p in clips:
        args += ['-i',str(p)]
    filters = [f'[{i}:v]settb=AVTB,setpts=PTS-STARTPTS[v{i}];[{i}:a]asetpts=PTS-STARTPTS[a{i}]' for i in range(len(clips))]
    v,a,total = 'v0','a0',durations[0]
    for i in range(1,len(clips)):
        filters += [f'[{v}][v{i}]xfade=transition=fade:duration={transition}:offset={total-transition}[x{i}]',
                    f'[{a}][a{i}]acrossfade=d={transition}[s{i}]']
        v,a,total = f'x{i}',f's{i}',total+durations[i]-transition
    run_ffmpeg(args+['-filter_complex',';'.join(filters),'-map',f'[{v}]','-map',f'[{a}]',
        '-c:v','libx264','-threads','2','-preset','fast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(destination)],check=True)
