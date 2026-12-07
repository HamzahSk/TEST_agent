import json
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


def render(source, destination, start, end, ratio, mode, points, ass=None):
    vf = framing(ratio,mode,points)
    if ass:
        # CLI creates controlled filenames in the working directory.
        safe = str(Path(ass).resolve()).replace('\\','\\\\').replace(':',r'\:').replace("'",r"\'")
        vf += f",ass=filename='{safe}'"
    subprocess.run(['ffmpeg','-v','error','-y','-filter_complex_threads','1','-ss',str(start),'-i',str(source),
        '-t',str(end-start),'-filter_complex',f'[0:v]{vf}[out]','-map','[out]','-map','0:a:0',
        '-af','loudnorm=I=-16:TP=-1.5:LRA=11','-c:v','libx264','-threads','2','-preset','fast','-crf','22',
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
    subprocess.run(args+['-filter_complex',';'.join(filters),'-map',f'[{v}]','-map',f'[{a}]',
        '-c:v','libx264','-threads','2','-preset','fast','-pix_fmt','yuv420p','-c:a','aac','-movflags','+faststart',str(destination)],check=True)
