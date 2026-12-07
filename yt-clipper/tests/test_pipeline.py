import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from yt_clipper.smart_crop import crop_box, smooth, expression, subject_center
from yt_clipper.transcriber import subtitles, stamp
from yt_clipper.editor import framing, SIZES, probe, render, combine
from yt_clipper.cli import main


class UnitTests(unittest.TestCase):
    def test_subjects(self):
        self.assertEqual(subject_center([],100,100),(.5,.5))
        self.assertEqual(subject_center([(60,10,20,20)],100,100),(.7,.2))
        self.assertEqual(subject_center([(0,0,20,20),(80,0,20,20)],100,100),(.5,.1))

    def test_coordinates(self):
        for ratio in (9/16,16/9,1,4/5):
            for cx in (0,.2,.5,1):
                x,y,w,h = crop_box(1920,1080,ratio,cx,.2)
                self.assertGreaterEqual(x,0)
                self.assertGreaterEqual(y,0)
                self.assertLessEqual(x+w,1920)
                self.assertLessEqual(y+h,1080)
        self.assertEqual(smooth(.5,.51),.5)
        self.assertAlmostEqual(smooth(.5,.9),.6)
        self.assertIn('if(lt(t',expression([(0,.5,.5),(1,.8,.5)],1))

    def test_subtitles(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'subs'
            subtitles([dict(start=0,end=1.25,text='{hi}',words=[dict(start=0,end=1.25,word='hi')])],p,style='karaoke')
            self.assertIn('00:00:01,250',p.with_suffix('.srt').read_text())
            self.assertIn(r'{\kf125}',p.with_suffix('.ass').read_text())
            self.assertEqual(stamp(59.9999),'00:01:00,000')

    def test_filters(self):
        for ratio,(w,h) in SIZES.items():
            for mode in ('center','smart-track','blur-pad'):
                self.assertIn(f'{w}:{h}',framing(ratio,mode))


@unittest.skipUnless(os.getenv('YT_CLIPPER_INTEGRATION') == '1','Explicit real Whisper integration')
class IntegrationTests(unittest.TestCase):
    def test_real_pipeline(self):
        root = Path(os.environ.get('YT_CLIPPER_TEST_OUTPUT','/tmp/yt-clipper-test'))
        root.mkdir(parents=True,exist_ok=True)
        wav = root/'speech.wav'
        subprocess.run(['espeak-ng','-w',str(wav),'-s','145','Why is this important? Today we discover a secret. This is an amazing example of local video processing. Watch closely and learn how this works.'],check=True)
        video = root/'synthetic.mp4'
        subprocess.run(['ffmpeg','-v','error','-y','-f','lavfi','-i','testsrc2=size=640x360:rate=30','-i',str(wav),'-shortest','-c:v','libx264','-threads','2','-c:a','aac',str(video)],check=True)
        main(['--input',str(video),'--whisper-model','tiny','--local-model-only','--language','en','--clip-duration','4','--max-clips','2','--output-dir',str(root/'results')])
        import json
        self.assertTrue(json.loads((root/'results/transcript.json').read_text()))
        clips = sorted((root/'results').glob('clip-*.mp4'))
        self.assertEqual(len(clips),2)
        for ratio in SIZES:
            dest = root/f'format-{ratio.replace(":","-")}.mp4'
            render(video,dest,0,1,ratio,'blur-pad',[])
            self.verify(dest,SIZES[ratio])
        for p in [*clips,root/'results/combined.mp4']:
            self.verify(p,(1080,1920))
        subprocess.run(['ffmpeg','-v','error','-i',str(root/'results/combined.mp4'),'-f','null','-'],check=True)

    def verify(self,path,size):
        streams = probe(path)['streams']
        v = next(s for s in streams if s['codec_type']=='video')
        a = next(s for s in streams if s['codec_type']=='audio')
        self.assertEqual((v['width'],v['height']),size)
        self.assertEqual(v['codec_name'],'h264')
        self.assertEqual(a['codec_name'],'aac')
