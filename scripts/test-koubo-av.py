"""Offline cut and mix checks on local synthetic clips. No editor or network."""
import array
import json
import math
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

ROOT = Path(__file__).resolve().parents[1]
CUT = ROOT/"skills/liang-koubo/scripts/review_cuts.py"
MIX = ROOT/"skills/liang-koubo/scripts/check_mix.py"
sys.path.insert(0,str(CUT.parent))
from media_tools import ffmpeg, timestamp_tool
import check_mix
import match_color as color
from layers import probe


class MatchColor(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="调色「测试」 ")
        self.addCleanup(tmp.cleanup)
        self.d = Path(tmp.name)
        self.roi = [.35,.30,.3,.4]

    def clip(self, name, ev=0, blue=1, bg=.02, full=False, sd=False, sat=1):
        # 在 16 位线性光中施加已知偏差，再编码。暗部、肤色和亮背景的面积刻意不同。
        path = self.d/(name+".mp4")
        rgb = (.32,.225,.17)
        y = color.luma(rgb)
        shade = [y+(x-y)*sat for x in rgb]
        gains = (blue**-.5,1,blue**.5)
        k = y*2**ev/color.luma([x*g for x,g in zip(shade,gains)])
        def camera(v):
            return round((4.5*v if v < .018 else 1.099*v**.45-.099)*65535)
        data = array.array("H")
        for c in (1,2,0):
            edge = camera(bg)
            mid = camera(min(1,shade[c]*gains[c]*k))
            data.extend(([edge]*32+[mid]*64+[edge]*32)*144)
        code = 6 if sd else 1
        meta = "smpte170m" if sd else "bt709"
        vf = f"zscale=min=0:rin=1:pin=1:tin=1:m={code}:p={code}:t={code}:r={int(full)},format=yuv444p10le"
        cmd = color.FF+["-f","rawvideo","-s","128x144","-r","10","-pix_fmt","gbrp16le","-i","-",
                         "-vf",vf,"-color_range","pc" if full else "tv","-color_trc",meta,"-colorspace",meta,
                         "-color_primaries",meta,"-c:v","libx264","-crf","0","-threads","1",path]
        subprocess.run(cmd,input=data.tobytes()*10,check=True)
        return path

    def compare(self,a,b,name="三格.jpg"):
        out = self.d/name
        cmd = [sys.executable,color.__file__,a,b,"--mode","main","--ref","0","0.9","--clip","0.1","1","--ref-roi",
               *map(str,self.roi),"--roi",*map(str,self.roi),"--out",out,"--json"]
        return json.loads(subprocess.check_output(cmd)),out,cmd

    def test_half_stop_blue_preview_and_filter_round_trip(self):
        a,b = self.clip("主镜"),self.clip("换机",-.5,1.18,bg=.78)
        before = [p.read_bytes() for p in (a,b)]
        r,out,cmd = self.compare(a,b)
        self.assertIn("暗半档，偏蓝",r["summary"])
        self.assertAlmostEqual(r["ev"],-.5,delta=.025)
        self.assertAlmostEqual(r["blue_red_pct"],18,delta=1.5)
        # 同一个暖色块加蓝后，原始 (max-min)/Y 会下降约 25%。校正时不能再补两次。
        self.assertAlmostEqual(r["saturation_pct"],-25.38,delta=3)
        self.assertEqual(probe(out)[0]["width"],1620)
        tmp = self.d/"只用测试副本.mp4"
        subprocess.run(color.FF+["-i",b,"-vf",r["filter"],*r["color_args"],"-c:v","libx264","-crf","1",tmp],check=True)
        stream=probe(tmp)[0]
        self.assertEqual([stream[k] for k in ("pix_fmt","color_range","color_space","color_transfer","color_primaries")],
                         ["yuv444p10le","tv","bt709","bt709","bt709"])
        corrected,_,_ = self.compare(a,tmp,"复核.jpg")
        self.assertAlmostEqual(corrected["ev"],0,delta=.04)
        self.assertLess(abs(corrected["blue_red_pct"]),4)
        self.assertLess(abs(corrected["saturation_pct"]),5)
        self.assertEqual([p.read_bytes() for p in (a,b)],before)
        old = out.read_bytes()
        self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
        self.assertEqual(out.read_bytes(),old)

    def test_same_sdr_across_matrix_and_range(self):
        a = self.clip("参照")
        for i,b in enumerate([a,self.clip("全范围",full=True),self.clip("标清",sd=True)]):
            with self.subTest(b=b.name):
                r,_,_=self.compare(a,b,str(i)+".jpg")
                self.assertIn("不用调",r["summary"])
                self.assertEqual(r["filter"],"null")
                self.assertAlmostEqual(r["ev"],0,delta=.025)

    def test_cutaway_is_a_pair_without_a_verdict(self):
        a,b=self.clip("主讲"),self.clip("窗边",-2,bg=.97)
        out=self.d/"并排.jpg"
        cmd=[sys.executable,color.__file__,a,b,"--mode","cutaway","--out",out]
        data=json.loads(subprocess.check_output(cmd+["--json"]))
        self.assertFalse({"summary","replace","filter","color_args","ev","blue_red_pct","saturation_pct"} & data.keys())
        self.assertEqual(probe(out)[0]["width"],1080)
        cmd[-1]=self.d/"原样.jpg"
        line=subprocess.check_output(cmd,text=True).replace(str(cmd[-1]),"")
        self.assertNotRegex(line,r"调色|建议|换素材|偏蓝|不用调|-vf|档")

    def test_camera_tolerances(self):
        for ev,br,sat,ok in [(.42,.085,.125,True),(-.42,-.085,-.125,True),
                              (.421,0,0,False),(0,-.086,0,False),(0,0,.126,False)]:
            with self.subTest(ev=ev,br=br,sat=sat):
                self.assertEqual(color.close_enough(ev,br,sat),ok)
        a=self.clip("主讲")
        r,_,_=self.compare(a,self.clip("相邻段",-.41))
        self.assertEqual(r["filter"],"null")
        self.assertIn("不用调",r["summary"])

    def test_saturation_cap_and_no_forcing(self):
        a = self.clip("正常")
        r,_,_ = self.compare(a,self.clip("暗场",-2))
        self.assertFalse(r["replace"])
        self.assertIn("差得多，建议在剪映里手调",r["summary"])
        self.assertEqual(r["filter"],"null")
        r,_,_ = self.compare(a,self.clip("弱光",-.7),"限幅.jpg")
        self.assertTrue(all(abs(float(pair.split("=")[1]))<2
                            for pair in r["filter"].split("colorchannelmixer=")[1].split(",")[0].split(":")))
        r,_,_ = self.compare(a,self.clip("淡",sat=.84),"降低饱和度.jpg")
        self.assertAlmostEqual(r["saturation_pct"],-16,delta=3)
        # 不把测试片的 4:4:4 色度和 10 位深降到 4:2:0、8 位。
        self.assertTrue(r["filter"].endswith("format=yuv444p10le"))

    def test_prioritize_dominant_face_or_explicit_roi(self):
        faces = [{"faces":[[.02,.03,.06,.08],[.25,.2,.5,.6]]}]*3
        a,b = self.clip("深墙"),self.clip("亮墙",bg=.84)
        with patch.object(color,"vision",return_value=faces) as mocked:
            ref = color.measure(a,None,None)
            self.assertEqual(ref["region"],"主脸内侧")
            target = color.measure(b,None,self.roi)
            self.assertEqual(color.suggest(ref,target)["filter"],"null")
            self.assertEqual(mocked.call_count,1)
        with patch.object(color,"vision",return_value=[{"error":"不可用"}]*3):
            self.assertIn("手选",color.measure(a,None,None)["region"])
        for span,roi in [([.2,3],None),(None,[.99,.9,.5,.1])]:
            with self.assertRaises(ValueError):
                color.measure(a,span,roi)

    def test_unsupported_curves_never_silently_assumed(self):
        for trc,tags in [("smpte2084",{}),("arib-std-b67",{}),("log_sqrt",{}),("bt709",{"gamma":"Apple Log"}),
                         ("bt709",{"profile":"S-Log3"}),("bt709",{"capture":"LogC4"})]:
            with self.subTest(trc=trc,tags=tags),self.assertRaisesRegex(ValueError,"HDR 或 Log"):
                color.profile(dict(pix_fmt="yuv420p",color_transfer=trc),tags)
        with self.assertRaisesRegex(ValueError,"高位深"):
            color.profile({"pix_fmt":"yuv420p10le"},{})
        self.assertIn("标记不全",color.profile({"pix_fmt":"yuv420p"},{})[1])


class Checks(unittest.TestCase):
    def setUp(self):
        work = Path(os.getenv("KOUBO_TEST_DIR", ROOT/"制作过程/临时"))/"av"
        work.mkdir(parents=True, exist_ok=True)
        self.temp = tempfile.TemporaryDirectory(dir=work)
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)

    def data(self, name, obj):
        p = self.folder/name
        p.write_text(json.dumps(obj), encoding="utf8")
        return p

    def cli(self, script, *args, fails=""):
        result = subprocess.run([sys.executable, "-B", script, *args], text=True, capture_output=True)
        if fails:
            self.assertNotEqual(result.returncode, 0)
            if script == MIX:
                self.assertEqual(result.returncode, 2)
            self.assertIn(fails, result.stderr)
            return
        data = json.loads(result.stdout)
        self.assertEqual(result.returncode, int(script == MIX and bool(data["issues"])), result.stderr)
        return data

    def movie(self, name, color):
        path = self.folder/name
        subprocess.run([ffmpeg(), "-v", "error", "-nostdin",
                        "-f", "lavfi", "-i", "color=red:s=80x144:r=25:d=1",
                        "-f", "lavfi", "-i", f"color={color}:s=80x144:r=25:d=1",
                        "-f", "lavfi", "-i", "sine=frequency=400:sample_rate=48000:duration=2",
                        "-filter_complex", "[0:v][1:v]concat=n=2:v=1:a=0,drawbox=w=iw:h=ih:color=white:t=fill:enable='eq(n,12)'[v]",
                        "-map", "[v]", "-map", "2:a:0", "-c:v", "libx264", "-c:a", "aac", path], check=True)
        return path

    def test_join_and_take(self):
        video = self.movie("音画 & 切点.mp4", "blue")
        ref = self.movie("对照.mp4", "green")
        # One removed pause and a source change. All times on the declared grid.
        clips = [dict(src="试说.mp4", frame=0, start=0, end=1200, audio_start=0, audio_end=1200,
                      pause_cuts=[[280, 480]]),
                 dict(src="补录.mp4", frame=25, start=1500, end=2500, audio_start=1510, audio_end=2510)]
        timeline = self.data("cuts.json", dict(fps=25, speed=1, pause_unit="source_ms",
                                               items=[dict(clips=clips, frames=50)]))
        words = self.data("词戳.json", [dict(text="不<可>", start=950, end=1100)])
        page = self.folder/"review.html"
        args = [video, "--post", timeline, "--item", "1", "--words", words, "--compare", ref,
                "--html", page, "--take", ref, "25", "980", words]
        report = self.cli(CUT, *args)
        self.assertEqual([r["frame"] for r in report["points"]], [7, 25])
        self.assertEqual(report["takes"][0]["points"][0]["frame"], 24)
        self.assertNotEqual(report["points"][1]["levels"][-1], report["points"][1]["reference"])
        for tag in ("曝光", "白平衡", "接点画面跳变", "闪变", "词内", "同帧差异"):
            self.assertTrue(any(tag in r["issue"] for r in report["issues"]), tag)
        html = page.read_text(encoding="utf8")
        for tag in ("data:image/png;base64", "<svg", "<audio", "不&lt;可&gt;", "补录.mp4", "#t="):
            self.assertIn(tag, html)
        self.cli(CUT, *args, fails="File exists")
        self.cli(CUT, video, "--fps", "30", "--at", "400", fails="帧率")
        self.cli(CUT, video, "--fps", "25", "--at", "2100", fails="越界")
        self.cli(CUT, video, "--fps", "25", "--at", "0", "--roi", "0", "0", "2", "1", fails="画面内")
        for start, end in [(199, 300), (200.5, 300), (200, 300.5)]:
            self.data("词戳.json", [dict(text="不", start=100, end=200), dict(text="可", start=start, end=end)])
            self.cli(CUT, video, "--fps", "25", "--at", "200", "--words", words, fails="不重叠的整数毫秒")

    def test_main_points_stay_on_review_frames_without_becoming_cuts(self):
        movie = self.movie("主讲.mp4", "blue")
        points = [dict(frame=49, label="美颜 · 转头看脸缘"), dict(frame=0, label="调色 · 同场肤色"),
                  dict(frame=26, label="反问 <留停顿>")]
        item = dict(frames=50, clips=[dict(frame=0, audio_start=0, audio_end=2000)], main_points=points)
        timeline = self.data("主轨.json", dict(fps=25, speed=1, items=[item]))
        words = self.data("原话.json", [dict(text="吗", start=1000, end=1080)])
        page = self.folder/"联看.html"
        result = self.cli(CUT, movie, "--post", timeline, "--item", "1", "--words", words, "--html", page)
        self.assertEqual([(p["frame"],p["label"]) for p in result["points"]],
                         [(0,points[1]["label"]),(26,points[2]["label"]),(49,points[0]["label"])])
        self.assertTrue(all(not p["flags"] for p in result["points"]))
        self.assertIn("反问 &lt;留停顿&gt;",page.read_text())
        for n in (-1,50,True,5.5):
            item["main_points"] = [dict(frame=n,label="位置")]
            self.data(timeline.name,dict(fps=25,speed=1,items=[item]))
            self.cli(CUT, movie, "--post", timeline, "--item", "1", fails="剪后帧号")

    def audio(self, name, fx_gain, with_voice=True, extra=False, clip=False, n=48000, bed=0,
              *, levels=None, noise=False):
        path = self.folder/name
        samples = array.array("h")
        # Optional test tone keyed by 20 ms block, plus repeatable stereo noise to exercise AAC.
        amplitudes = {j: 32768*10**(level/20) for j, level in (levels or {}).items()}
        rng = random.Random(7)
        for i in range(n):
            v = int(6000*math.sin(2*math.pi*300*i/48000)) if with_voice else 0
            fx = int(5000*math.sin(2*math.pi*700*i/48000)) if 9600 <= i < 19200 or extra and i >= 38400 else 0
            # Independent probe, with fades, a level change and deliberate silence.
            ramp = max(0, min(1, (i-4800)/2400, (38400-i)/2400))
            probe = int((600 if i < 24000 else 1000)*ramp*math.sin(2*math.pi*1100*i/48000))
            value = 32767 if clip and i == 100 else v + fx_gain*fx + bed*probe
            if i//960 in amplitudes:
                value += round(amplitudes[i//960]*math.sin(2*math.pi*1000*i/48000))
            if noise:
                samples.extend([value+rng.randint(-1000,1000), -value+rng.randint(-1000,1000)])
            else:
                samples.extend([value, -value])
        if sys.byteorder == "big":
            samples.byteswap()
        with wave.open(str(path), "wb") as w:
            w.setparams((2, 2, 48000, n, "NONE", "NONE"))
            w.writeframes(samples.tobytes())
        return path

    def test_master_levels(self):
        # A quarter-rate tone has both peaks between samples at this initial phase.
        def fixture(amp):
            path = self.folder/f"采样间峰值{amp}.wav"
            samples = array.array("h")
            for i in range(48000):
                value = amp * math.sin((i+.5)*math.pi/2) * math.sin(math.pi*i/48000)**2
                samples.append(round(value*32767))
            if sys.byteorder == "big":
                samples.byteswap()
            with wave.open(str(path), "wb") as output:
                output.setparams((1,2,48000,48000,"NONE","NONE"))
                output.writeframes(samples.tobytes())
            return path
        events = self.data("音量.json", dict(fps=25,frames=25,music=False,events=[]))
        path = fixture(.95)
        prior = path.read_bytes()
        normal = self.cli(MIX, path, "--events", events)
        self.assertLess(normal["peak_dbfs"], -3)
        self.assertFalse(normal["issues"])
        owned = self.cli(MIX, path, "--events", events, "--assistant")
        self.assertAlmostEqual(owned["true_peak_dbtp"], -.45, delta=.1)
        self.assertAlmostEqual(owned["true_peak_at_ms"], 500, delta=15)
        self.assertFalse(any("真峰值" in s for s in owned["unchecked"]))
        self.assertTrue(any("−1 dBTP" in r["issue"] for r in owned["issues"]))
        self.assertEqual(path.read_bytes(), prior)
        hand = fixture(1.1)
        prior = hand.read_bytes()
        result = self.cli(MIX, hand, "--events", events)
        self.assertGreater(result["true_peak_dbtp"], 0)
        self.assertTrue(any("手调版只提示" in r["issue"] for r in result["issues"]))
        self.assertEqual(hand.read_bytes(), prior)

    def test_sound_staging(self):
        tool = ROOT/"skills/liang-koubo-sound/scripts/stage_sound.py"
        schema = self.data("draft_info.json", dict(version=360000,new_version="110.0.0",
            platform={"device_id":"DO_NOT_COPY_SCHEMA_VALUES"}, materials=dict(videos=["DO_NOT_COPY_SCHEMA_VALUES"],audios=[],speeds=[]),
            keyframes=dict(videos=[],audios=[])))
        movie = self.folder/"单画面.mp4"
        subprocess.run([ffmpeg(),"-v","error","-nostdin","-f","lavfi","-i","color=red:s=80x144:r=25:d=1",
                        "-an","-c:v","libx264",movie],check=True)
        voice = self.audio("主声.wav",0)
        self.audio("A 单击.wav",1,False,n=9600)
        fx = self.audio("另一个.wav",1,False,n=9600)
        stage = self.folder/"staging"/"独立声音"
        spec = dict(frames=25,fps=25,size=[80,144],music=False,events=[
            dict(id="A",a=5,b=10,label="单击",gain_db=-6,track="提示"),
            dict(id="B",a=12,b=17,label="切换",file=fx.name,track="切换")])
        def run(*args, fails=""):
            path = self.data("声音表.json", spec)
            p = subprocess.run([sys.executable,"-B",tool,path,"--schema",schema,"--picture",movie,
                                "--voice",voice,"--parts",self.folder,"--staging",stage,*args],
                               capture_output=True,text=True)
            if fails:
                self.assertNotEqual(p.returncode,0)
                self.assertIn(fails,p.stderr)
            else:
                self.assertEqual(p.returncode,0,p.stderr)
                return json.loads(p.stdout)
        self.assertFalse(run("--check")["staged"])
        spec["events"][0]["a"] = 6
        run(fails="帧段长度")
        spec["events"][0]["a"] = 5
        spec["events"][1].update(a=6,b=11,track="提示")
        run(fails="轨内重叠")
        spec["events"][1].update(track="切换")
        spec.update(music=True,music_segments=[dict(id="M",a=0,b=5,file=fx.name)])
        run(fails="选定依据")
        self.assertFalse(stage.exists())
        response = run("--music-choice","合成测试信号，只用于本机测试")
        self.assertFalse(response["installed"])
        draft = stage/"draft_content.json"
        prior = draft.read_text()
        self.assertNotIn("DO_NOT_COPY_SCHEMA_VALUES",prior)
        content = json.loads(prior)
        self.assertEqual([len(t["segments"]) for t in content["tracks"]],[1]*5)
        self.assertEqual(content["tracks"][0]["segments"][0]["volume"],0)
        self.assertAlmostEqual(content["tracks"][2]["segments"][0]["volume"],10**(-6/20))
        self.assertEqual(content["tracks"][3]["segments"][0]["target_timerange"],dict(start=240000,duration=200000))
        run(fails="拒绝覆盖")
        self.assertEqual(draft.read_text(),prior)

    def test_mix(self):
        dry = self.audio("干声.wav", 0)
        fx = self.audio("收藏参考.wav", 1, False)
        event = dict(id="a", a=5, b=10, action=5, label="提示")
        manifest = self.data("events.json", dict(fps=25, frames=25, events=[event]))
        args = ["--events", manifest, "--voice", dry, "--effects", fx]
        mix = self.audio("正常.wav", 1)
        result = self.cli(MIX, mix, *args)
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["events"][0]["gain"], 1)
        self.assertEqual(result["events"][0]["onset_ms"], 200)
        self.assertEqual(result["events"][0]["observed_onset_ms"], 200)
        self.assertTrue(any("独立" in s for s in self.cli(MIX, mix, "--events", manifest)["unchecked"]))
        silent = self.audio("静音.wav", 0, False)
        muted = self.cli(MIX, silent, "--events", manifest, "--effects", fx)
        self.assertTrue(any("混音静音" in r["issue"] for r in muted["issues"]))
        for tag, path in [("漏混", self.audio("漏.wav", 0)), ("重复", self.audio("双.wav", 2)),
                          ("抢字", self.audio("抢字.wav", 4)),
                          ("多响", self.audio("多.wav", 1, extra=True)),
                          ("削波", self.audio("削.wav", 1, clip=True))]:
            self.assertTrue(any(tag in r["issue"] for r in self.cli(MIX, path, *args)["issues"]), tag)
        mismatch = self.audio("不齐.wav", 1, n=42000)
        self.cli(MIX, mismatch, *args, fails="长度不一致")
        self.data("events.json", dict(fps=25, events=[event, event]))
        self.cli(MIX, mix, *args, fails="重复")
        self.data("events.json", dict(fps=25, events=[dict(event, b=26)]))
        self.cli(MIX, mix, *args, fails="越出")
        # The audio tail extends a frame beyond the declared picture duration.
        self.data("events.json", dict(fps=25, frames=24, events=[dict(event, action=24)]))
        self.cli(MIX, mix, *args, fails="动作帧无效")
        self.data("events.json", dict(fps=25, events=[dict(event, action=1)]))
        self.assertTrue(any("动作" in r["issue"] for r in self.cli(MIX, mix, *args)["issues"]))

    def test_transient_is_not_a_sustained_mask(self):
        # Real PCM at 48 kHz. Only adjacent 20 ms speech windows count.
        def make(name,peak,spans,voice=4400,solo=False):
            path = self.folder/(name+".wav")
            buf=array.array("h")
            for i in range(48000):
                v=0 if solo else int(voice*math.sin(2*math.pi*300*i/48000))
                audible=any(48*a <= i < 48*b for a,b in spans)
                x=int(32767*10**(peak/20)*math.sin(2*math.pi*1000*i/48000)) if audible else 0
                buf.extend((v+x,-v-x))
            if sys.byteorder=="big":
                buf.byteswap()
            with wave.open(str(path),"wb") as file:
                file.setparams((2,2,48000,0,"NONE","NONE"))
                file.writeframes(buf.tobytes())
            return path
        src=self.data("短响.json",dict(fps=50,frames=50,music=False,events=[dict(id="e",a=5,b=40)]))
        def check(name,peak,spans,voice=4400):
            dry=make("人声",peak,[],voice)
            result=self.cli(MIX,make(name,peak,spans,voice),"--voice",dry,"--events",src)
            return result["events"][0],result["issues"]
        e,flags=check("两次短响",-4,[(120,260),(300,440)])
        self.assertGreater(e["relative_db"][1],0)
        self.assertEqual(e["mask_ms"],140)
        self.assertFalse(flags)
        e,flags=check("长响",-4,[(120,440)])
        self.assertEqual(e["mask_ms"],320)
        self.assertTrue(any("抢字" in r["issue"] and r["at_ms"]==120 for r in flags))
        e,flags=check("轻声底噪",-4,[(120,460)],voice=200)
        self.assertEqual(e["mask_ms"],0)
        self.assertFalse(flags)
        e,flags=check("偏轻",-22,[(120,320)])
        self.assertAlmostEqual(e["peak_dbfs"],-22,delta=.02)
        self.assertTrue(any("偏轻" in r["issue"] for r in flags))
        stem=make("独立轻声",-22,[(120,320)],solo=True)
        self.assertTrue(any("偏轻" in r["issue"] for r in self.cli(
            MIX,make("另测",-22,[(120,320)]),"--effects",stem,"--events",src)["issues"]))
        # A loud reference must not hide a cue attenuated in the mix itself.
        result=self.cli(MIX,make("压过头",-22,[(120,320)]),"--voice",make("同轴干声",0,[]),
                        "--effects",make("偏响参考",-4,[(120,320)],solo=True),"--events",src)
        self.assertAlmostEqual(result["events"][0]["peak_dbfs"],-22,delta=.02)
        self.assertTrue(any("偏轻" in r["issue"] for r in result["issues"]))
        e,flags=check("连续八窗",-4,[(120,280)])
        self.assertEqual(e["mask_ms"],160)
        self.assertTrue(any("抢字" in r["issue"] for r in flags))

    def test_peak_excludes_neighbour_and_tail_adjustment_is_explicit(self):
        mix=self.audio("试听.wav",1)
        events=self.data("事件.json",dict(fps=25,frames=25,music=False,events=[dict(id="A",a=5,b=10)]))
        short=self.audio("略短.wav",0,n=47700)
        self.cli(MIX,mix,"--events",events,"--voice",short,fails="长度不一致")
        r=self.cli(MIX,mix,"--events",events,"--voice",short,"--estimated")
        self.assertEqual(r["estimated_alignment"]["trim_samples"]["voice"],-300)
        self.cli(MIX,mix,"--events",events,"--voice",short,"--estimated","--assistant",fails="手调版")
        self.cli(MIX,mix,"--events",events,"--voice",self.audio("太短.wav",0,n=44000),
                 "--estimated",fails="超过一帧")
        # Loud signal outside the frame interval, but within its first meter block.
        mono=array.array("h",[600]*48000)
        mono[4840]=17000
        path=self.folder/"同窗越界.wav"
        samples=array.array("h",(v for x in mono for v in (x,x)))
        if sys.byteorder=="big":
            samples.byteswap()
        with wave.open(str(path),"wb") as f:
            f.setparams((2,2,48000,0,"NONE","NONE"))
            f.writeframes(samples.tobytes())
        events=self.data("窗口.json",dict(fps=100,frames=100,music=False,events=[dict(id="A",a=11,b=15)]))
        event=self.cli(MIX,mix,"--effects",path,"--events",events)["events"][0]
        self.assertAlmostEqual(event["peak_dbfs"],-34.75,delta=.03)

    def test_only_assistant_gets_one_low_median_notice(self):
        dry = self.audio("人声.wav", 0)
        quiet = [-10]*5 + [-3]*3  # median below the line, arithmetic mean above
        for levels, assistant, expected in [(quiet, True, 1), (quiet, False, 0),
                                            (quiet[:7], True, 0), ([-8]*8, True, 0), ([-5]*8, True, 0)]:
            with self.subTest(levels=levels, assistant=assistant):
                cues = {2*i+1:level for i,level in enumerate(levels)}
                events = [dict(id=str(j), a=j, b=j+1) for j in cues]
                plan = self.data("动作.json", dict(fps=50, frames=50, music=False, events=events))
                mix = self.audio("混音.wav", 0, levels=cues)
                args = ["--assistant"] if assistant else []
                r = self.cli(MIX, mix, "--voice", dry, "--events", plan, *args)
                notices = [x["issue"] for x in r["issues"] if "音效整体偏轻" in x["issue"]]
                self.assertEqual(len(notices), expected)
                if expected:
                    self.assertIn("-10.00 dBFS", notices[0])
                    self.assertIn("−4 至 −5 dBFS", notices[0])

    def encoded_preview(self, name, dry, filters="anull", offset=None, bitrate="288k"):
        mp4 = self.folder / (name + ".mp4")
        # Exact packet lengths need a sample-rate movie timescale. The remuxer may lack x264.
        subprocess.run([timestamp_tool()[0], "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                        "color=s=100x100:r=60:d=0.6", *(["-itsoffset", str(offset)] if offset else []),
                        "-i", dry, "-af", filters, "-map", "0:v", "-map", "1:a",
                        "-c:v", "mjpeg", "-c:a", "aac", "-b:a", bitrate, "-movie_timescale", "48000",
                        mp4], check=True)
        return mp4

    def test_clean_aac_residue_is_one_unchecked_note(self):
        dry = self.audio("参考.wav", 0, n=28800, noise=True)
        preview = self.encoded_preview("原样编码", dry, bitrate="192k")
        plan = self.data("无音效.json", dict(fps=60, frames=36, music=False, events=[]))
        r = self.cli(MIX, preview, "--assistant", "--voice", dry, "--events", plan)
        self.assertFalse(r["issues"])
        self.assertEqual(sum("编码前的无损混音" in t for t in r["unchecked"]), 1)

    def test_aac_100_ms_residual_is_timed_but_does_not_fail(self):
        dry = self.audio("参考.wav", 0, n=28800, noise=True)
        extra = self.audio("短差异.wav", 0, n=28800, noise=True, levels={j:-6 for j in range(16,21)})
        preview = self.encoded_preview("短差异", extra, bitrate="192k")
        plan = self.data("无音效.json", dict(fps=60, frames=36, music=False, events=[]))
        r = self.cli(MIX, preview, "--assistant", "--voice", dry, "--events", plan)
        self.assertFalse(r["issues"])
        notes = [t for t in r["unchecked"] if "有损编码" in t]
        self.assertEqual(len(notes), 1)
        self.assertIn("00:00:00.320（100 毫秒）", notes[0])
        self.assertIn("编码前的无损混音已通过就不用处理", notes[0])

    def test_aac_still_flags_an_unplanned_long_sound_at_its_start(self):
        dry = self.audio("参考.wav", 0, n=28800, noise=True)
        extra = self.audio("多一声.wav", 0, n=28800, noise=True, levels={j:-6 for j in range(16,27)})
        preview = self.encoded_preview("未登记长响", extra, bitrate="192k")
        plan = self.data("无音效.json", dict(fps=60, frames=36, music=False, events=[]))
        r = self.cli(MIX, preview, "--assistant", "--voice", dry, "--events", plan)
        self.assertEqual([e["at_ms"] for e in r["issues"] if "计划外" in e["issue"]], [320])

    def test_lossless_keeps_a_single_weak_window_even_in_m4a(self):
        dry = self.audio("参考.wav", 0)
        extra = self.audio("短响.wav", 0, levels={9:-34})
        plan = self.data("无音效.json", dict(fps=50, frames=50, music=False, events=[]))
        alac = self.folder/"无损.m4a"
        subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-i", extra, "-c:a", "alac", alac], check=True)
        for source in (extra, alac):
            with self.subTest(source=source):
                r = self.cli(MIX, source, "--assistant", "--voice", dry, "--events", plan)
                self.assertEqual([e["at_ms"] for e in r["issues"] if "计划外" in e["issue"]], [180])
                self.assertFalse(any("有损编码" in t for t in r["unchecked"]))

    def test_lossy_residue_needs_eight_consecutive_full_windows_within_12_db(self):
        limit = .1 * 10**(-12/20)
        # A weak window breaks the run. The last run ends at EOF or in a partial window.
        diffs = [.04, .04, .02] + [limit]*3 + [0] + [limit]*8 + [0] + [.04]*8
        blocks = [dict(peak=.2, mix=.1, voice=.1, diff=d) for d in diffs]
        for duration in (460, 470, 480):
            with self.subTest(duration=duration):
                rows = blocks[:math.ceil(duration/20)]
                r = check_mix.inspect(dict(fps=50, music=False, events=[]), rows, duration,
                                      {"mix":"试听", "voice":"原声"}, lossy=True)
                self.assertEqual([e["at_ms"] for e in r["issues"]], [140, 320] if duration == 480 else [140])
                notes = [t for t in r["unchecked"] if "有损编码" in t]
                self.assertEqual(len(notes), 1)
                self.assertIn("00:00:00.060（60 毫秒）", notes[0])
                self.assertNotIn("00:00:00.140", notes[0])
                self.assertEqual("00:00:00.320（140 毫秒）" in notes[0], duration < 480)

    def test_only_verified_aac_end_padding_is_allowed(self):
        # 36 frames at 60 fps. The final packet holds 128 valid samples, 896 padding.
        n = 28800
        dry = self.audio("原声.wav", 0, n=n)
        movie = self.encoded_preview("试听", dry)
        src = self.data("短片.json", dict(fps=60, frames=36, music=False, events=[]))
        args = ("--assistant", "--events", src, "--voice")
        report = self.cli(MIX, movie, *args, dry)
        self.assertAlmostEqual(report["duration_ms"], 600)
        self.assertEqual(report["encoding_tail"]["padded_samples"], 896)
        self.assertIn(report["encoding_tail"]["trimmed_samples"], (0, 896))
        for diff in (-20, 20, 896):
            bad = self.audio(f"长度{diff}.wav", 0, n=n+diff)
            self.cli(MIX, movie, *args, bad, fails="长度不一致")
        short = self.encoded_preview("短了", dry, "atrim=end_sample=28780")
        self.cli(MIX, short, *args, dry, fails="长度不一致")

    def test_aac_head_offset_is_not_end_padding(self):
        dry = self.audio("人声.wav", 0, n=28800)
        src = self.data("时间.json", dict(fps=60, frames=36, music=False, events=[]))
        args = ("--assistant", "--events", src, "--voice", dry)
        delayed = self.encoded_preview("偏移", dry, offset=.06)
        self.cli(MIX, delayed, *args, fails="起点错位")
        # Even with timestamps reset and the length preserved, a shifted signal must fail.
        slipped = self.encoded_preview("头部错位", dry, "adelay=40S|40S,atrim=end_sample=28800")
        self.cli(MIX, slipped, *args, fails="波形错位")

    def test_embedded_cue_is_not_a_second_effect(self):
        cue = dict(id="original", a=5, b=10, origin="embedded", in_effects_stem=False)
        plan = dict(fps=25, frames=25, music=False, events=[], embedded=[cue])
        src = self.data("自带声.json", plan)
        mix, dry = self.audio("成片.wav", 1), self.audio("人声.wav", 0)
        params = ("--assistant", "--events", src, "--voice", dry)
        result = self.cli(MIX, mix, *params)
        self.assertFalse(result["issues"])
        self.assertIn("画面原声", "".join(result["unchecked"]))
        duplicate = self.cli(MIX, mix, *params, "--effects", self.audio("又加一次.wav", 1, False))
        self.assertTrue(any("独立音效轨在计划外" in e["issue"] for e in duplicate["issues"]))
        self.data("自带声.json", dict(plan, embedded=[dict(cue, b=30)]))
        self.cli(MIX, mix, *params, fails="帧段越界")

    def test_music_and_actions(self):
        dry = self.audio("人声.wav", 0)
        fx = self.audio("提示.wav", 1, False)
        music = self.audio("分轨.wav", 0, False, bed=1)
        events = self.data("动作.json", dict(fps=25, frames=25, music=True,
                                          events=[dict(id="按下", a=5, b=10, action=5)]))
        args = ["--events", events, "--voice", dry, "--music", music, "--effects", fx]
        mix = self.audio("正常.wav", 1, bed=1)
        result = self.cli(MIX, mix, *args)
        self.assertEqual(result["issues"], [])
        self.assertEqual(result["music"]["gain"], 1)
        self.assertEqual(result["events"][0]["gain"], 1)
        self.assertEqual(result["events"][0]["observed_onset_ms"], 200)
        # A continuous bed must neither mask a missing cue nor count as an extra one.
        for tag, gain in [("漏混", 0), ("重复", 2)]:
            r = self.cli(MIX, self.audio(tag+".wav", gain, bed=1), *args)
            self.assertTrue(any(tag in i["issue"] and i["id"] == "按下" for i in r["issues"]))
        r = self.cli(MIX, self.audio("额外.wav", 1, bed=1, extra=True), *args)
        self.assertTrue(any("计划外" in i["issue"] for i in r["issues"]))
        r = self.cli(MIX, mix, "--events", events, "--voice", dry, "--effects", fx)
        self.assertFalse(r["issues"])
        self.assertTrue(any("缺少配乐" in s for s in r["unchecked"]))
        self.assertNotIn("gain", r["events"][0])

    def test_music_without_effects(self):
        dry = self.audio("人声.wav", 0)
        music = self.audio("参考.wav", 0, False, bed=1)
        events = self.data("无音效.json", dict(fps=25, frames=25, music=True, events=[]))
        args = ["--events", events, "--voice", dry, "--music", music]
        mix = self.audio("混音.wav", 0, bed=1)
        result = self.cli(MIX, mix, *args)
        self.assertEqual(result["issues"], [])
        self.assertFalse(any("独立音效" in s for s in result["unchecked"]))
        for tag, gain in [("漏混", 0), ("重复", 2), ("抢字", 6)]:
            r = self.cli(MIX, self.audio(tag+".wav", 0, bed=gain), *args)
            self.assertTrue(any("配乐" in i["issue"] and tag in i["issue"] for i in r["issues"]))
        r = self.cli(MIX, mix, "--events", events, "--music", music)
        self.assertTrue(any("未核配乐" in s for s in r["unchecked"]))
        self.cli(MIX, mix, *args[:-1], dry, fails="同一文件")
        self.cli(MIX, mix, *args[:-1], self.audio("短.wav", 0, False, n=24000), fails="长度不一致")
        self.data(events.name, dict(fps=25, music=False, events=[]))
        self.cli(MIX, mix, *args, fails="无配乐")
        self.assertFalse(self.cli(MIX, self.audio("纯人声.wav", 0), *args[:-2])["issues"])
        self.data(events.name, dict(fps=25, music="false", events=[]))
        self.cli(MIX, mix, *args, fails="true 或 false")


if __name__ == "__main__":
    unittest.main()
