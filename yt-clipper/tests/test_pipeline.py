import os
import subprocess
import tempfile
import unittest
import shutil
from pathlib import Path
from yt_clipper.smart_crop import crop_box, smooth, expression, subject_center, FramingState, scene_cut
from yt_clipper.analyzer import highlights
from yt_clipper.transcriber import subtitles, stamp
from yt_clipper.editor import framing, SIZES, probe, render, output_size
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

    @unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg is required")
    def test_long_tracking_expression_is_bounded_and_executable(self):
        points = [(i * .5, .35 + (i % 9) * .02, .4) for i in range(181)]
        expr = expression(points, 1)
        self.assertLessEqual(expr.count('if('), 39)
        result = subprocess.run([
            'ffmpeg', '-v', 'error', '-f', 'lavfi', '-i',
            'testsrc2=size=640x360:rate=30', '-t', '1', '-vf',
            "crop=w='min(iw,ih*9/16)':h='min(ih,iw*16/9)':"
            f"x='max(0,min(iw-ow,iw*({expr})-ow/2))':y='0',scale=1080:1920",
            '-f', 'null', '-'], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_pipeline_has_no_combined_output(self):
        import yt_clipper.cli as cli
        import yt_clipper.editor as editor
        self.assertNotIn('combined.mp4', Path(cli.__file__).read_text())
        self.assertNotIn('def combine', Path(editor.__file__).read_text())

    def test_scene_cut_resets_face_lock_and_auto_falls_back_to_pad(self):
        state = FramingState()
        face = [(250, 60, 140, 220)]
        for _ in range(3):
            state.update(face, 640, 360)
        self.assertEqual(state.update(face, 640, 360)[2], 'face-lock')
        self.assertEqual(state.update([], 640, 360)[2], 'blur-pad')
        self.assertEqual(state.streak, 0)
        for _ in range(3):
            state.update(face, 640, 360)
        self.assertEqual(state.update(face, 640, 360, cut=True)[2], 'blur-pad')
        self.assertLessEqual(state.streak, 1)
        self.assertTrue(scene_cut(__import__('numpy').zeros((40, 60, 3), dtype='uint8'),
                                 __import__('numpy').full((40, 60, 3), 255, dtype='uint8')))
        auto = framing('9:16', 'auto', [(0,.5,.5,'face-lock',False), (1,.5,.5,'blur-pad',True)])
        self.assertIn("overlay=enable='", auto)
        self.assertIn('lt(t,1.000000)', auto)

    def test_adaptive_output_and_compression_options(self):
        self.assertEqual(output_size(1280, 720, '9:16'), (720, 1280))
        self.assertEqual(output_size(1920, 1080, '9:16'), (1080, 1920))
        import yt_clipper.editor as editor
        calls = []
        original = editor.run_ffmpeg
        original_probe = editor.probe
        editor.run_ffmpeg = lambda args, **kwargs: calls.append(args)
        try:
            # The source probe is mocked to isolate command construction.
            editor.probe = lambda _: {'streams': [{'codec_type':'video','width':1280,'height':720,'avg_frame_rate':'25/1'}]}
            editor.render('source.mp4', 'clip.mp4', 0, 1, '9:16', 'blur-pad', [], crf=24)
        finally:
            editor.run_ffmpeg = original
            editor.probe = original_probe
        args = calls[0]
        for value in ('-crf','24','-maxrate','2500k','-bufsize','5000k','-b:a','128k','-ar','44100'):
            self.assertIn(value, args)

    def test_highlights_snap_to_sentences_and_topic(self):
        segments = [
            dict(start=0, end=8, text='A random introduction.', words=[dict(start=0,end=8,word='A random introduction.')]),
            dict(start=10, end=20, text='Why does audio mastering matter?', words=[dict(start=10,end=20,word='Why does audio mastering matter?')]),
            dict(start=20.4, end=31, text='Audio mastering makes speech clear and consistent.', words=[dict(start=20.4,end=31,word='Audio mastering makes speech clear and consistent.')]),
            dict(start=31.5, end=35, text='That is the key conclusion.', words=[dict(start=31.5,end=35,word='That is the key conclusion.')]),
        ]
        clips = highlights('unused', segments, 40, clip_duration=25, min_duration=20, max_duration=30, max_clips=1, topic='audio mastering')
        self.assertEqual(len(clips), 1)
        self.assertGreaterEqual(clips[0]['start'], 9.8)
        self.assertLessEqual(clips[0]['end'], 31.8)
        self.assertIn('relevance=', clips[0]['reason'])

    def test_subtitles(self):
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)/'subs'
            subtitles([dict(start=0,end=1.25,text='{hi}',words=[dict(start=0,end=1.25,word='hi')])],p,style='karaoke')
            self.assertIn('00:00:01,250',p.with_suffix('.srt').read_text())
            ass = p.with_suffix('.ass').read_text()
            self.assertIn(r'{\kf125}', ass)
            self.assertIn('PlayResX: 1080', ass)
            self.assertIn('PlayResY: 1920', ass)
            self.assertIn(',76,', ass)
            self.assertIn(r'\1c&H00D4FF&', ass)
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
            self.verify(dest,output_size(640,360,ratio))
        for p in clips:
            self.verify(p,output_size(640,360,'9:16'))
        self.assertFalse(any(p.name.startswith("combined.") for p in (root/"results").iterdir()))

    def verify(self,path,size):
        streams = probe(path)['streams']
        v = next(s for s in streams if s['codec_type']=='video')
        a = next(s for s in streams if s['codec_type']=='audio')
        self.assertEqual((v['width'],v['height']),size)
        self.assertEqual(v['codec_name'],'h264')
        self.assertEqual(a['codec_name'],'aac')
