"""第 7 步合成媒体回归。不访问剪映、网络或项目原片。"""
import hashlib
import json
from fractions import Fraction
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/liang-koubo/scripts"))
from media_tools import ffmpeg
import rewrap
AUDIT = ROOT / "skills/liang-koubo-export/scripts/audit_export.py"
LAYERS = ROOT / "skills/liang-koubo/scripts/layers.py"


class Export(unittest.TestCase):
    def setUp(self):
        base = Path(os.getenv("KOUBO_TEST_DIR", ROOT/"制作过程/临时"))/"export-test"
        base.mkdir(parents=True, exist_ok=True)
        self.addCleanup(lambda: base.rmdir() if base.exists() and not any(base.iterdir()) else None)
        tmp = tempfile.TemporaryDirectory(dir=base)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def spec(self, name, data):
        file = self.folder / name
        file.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
        return file

    def test_native_packet_grid_and_audio(self):
        for i, (fps, frames, bframes) in enumerate((("30000/1001",60,0), ("25",50,2), ("60000/1001",120,2))):
            src=self.folder/f"原生 {i}.mov"
            dest=self.folder/f"新封装 {i}.mp4"
            subprocess.run([ffmpeg(),"-nostdin","-v","error","-f","lavfi","-i",
                f"testsrc2=size=144x108:rate={fps}:duration=2","-f","lavfi","-i",
                "sine=frequency=510:sample_rate=44100:duration=2","-c:v","libx264","-bf",str(bframes),
                "-c:a","aac","-video_track_timescale","600",src],check=True)
            data=rewrap.rewrap(src,dest,Fraction(fps),frames)
            self.assertEqual(data["decode_offset_frames"],bframes)
            self.assertEqual(data["frames"],frames)
            self.assertLessEqual(data["max_rounding_ms"],.834)
            self.assertTrue(dest.is_file())
            with self.assertRaisesRegex(ValueError,"覆盖"):
                rewrap.rewrap(src,dest,Fraction(fps),frames)
            bad=self.folder/"拒绝.mp4"
            with self.assertRaisesRegex(ValueError,"帧数"):
                rewrap.rewrap(src,bad,Fraction(fps),frames+1)
            with self.assertRaisesRegex(ValueError,"帧率|时长|解码"):
                rewrap.rewrap(src,bad,Fraction(24))
            self.assertFalse(bad.exists())

    def test_timestamp_resolver_uses_one_capable_binary(self):
        tools = ffmpeg.__globals__
        legacy, compatible = [self.folder / name for name in ("legacy", "compatible")]
        for p in (legacy, compatible):
            p.touch()
        required = {"-pts", "-dts", "-duration", "-time_base"}
        available = {legacy: {"muxers": {"mp4", "streamhash"}}, compatible: {
            "muxers": {"mp4", "wav"}, "setts": required.copy()}}
        def capabilities(path, name, mtime, kind="muxers"):
            return available[path].get(kind, set())
        with patch.dict(tools, {"_paths": lambda _: iter(available), "_capabilities": capabilities}):
            self.assertEqual(ffmpeg(), legacy)
            self.assertEqual(rewrap.timestamp_tool(), (compatible, False, False))
            available[compatible]["muxers"].add("streamhash")
            available[compatible]["setts"].add("-prescale")
            self.assertEqual(rewrap.timestamp_tool(), (compatible, True, True))
            available[compatible]["setts"].remove("-time_base")
            with self.assertRaisesRegex(OSError, "setts"):
                rewrap.timestamp_tool()

    def test_packet_fallback_checks_offsets_bytes_and_both_streams(self):
        movie = self.folder / "test.mov"
        movie.write_bytes(b"V1A1V2")
        def packet(pos, payload):
            return dict(pos=str(pos), size=str(len(payload)),
                        data_hash="SHA256:"+hashlib.sha256(payload).hexdigest())
        video = [packet(0, b"V1"), packet(4, b"V2")]
        audio = [packet(2, b"A1")]
        media = (None, None, video, audio)
        self.assertEqual(rewrap.packet_hashes(movie, media),
                         (hashlib.sha256(b"V1V2").digest(), hashlib.sha256(b"A1").digest()))
        movie.write_bytes(b"V1B1V2")
        with self.assertRaisesRegex(ValueError,"逐包字节"):
            rewrap.packet_hashes(movie, media)
        audio[0]["pos"] = "5"
        with self.assertRaisesRegex(ValueError,"范围"):
            rewrap.packet_hashes(movie, media)

    def test_reject_reordered_frames_and_changed_sound(self):
        packets=[dict(pts=n*10,dts=(i-1)*10,duration=10,flags="__",data_hash=str(i),size=100)
                 for i,n in enumerate((0,2,1,3))]
        fps=Fraction(60)
        order,offset,_=rewrap.grid(packets,"1/600",fps)
        self.assertEqual((order,offset),([0,2,1,3],1))
        video=dict(avg_frame_rate="60/1",time_base="1/600",duration_ts=40)
        original=(video,{},packets,[dict(pts=0,duration=61)])
        with self.assertRaisesRegex(ValueError,"音频包"):
            rewrap.validate(original,(video,{},packets,[dict(pts=0,duration=1024)]),fps,order,offset)
        with self.assertRaisesRegex(ValueError,"显示顺序"):
            rewrap.validate(original,original,fps,sorted(order),offset)
        with self.assertRaisesRegex(ValueError,"内容变化"):
            rewrap.validate(original,(video,{},[dict(p,data_hash="x") for p in packets],original[3]),fps,order,offset)
        with self.assertRaisesRegex(ValueError,"空缺或重复"):
            rewrap.grid(packets[:3]+[dict(packets[-1],pts=20)],"1/600",fps)
        with self.assertRaisesRegex(ValueError,"显示时间"):
            rewrap.grid(packets[:3]+[dict(packets[-1],pts=31)],"1/600",fps)

    def test_exact_frame_grid_has_no_spare_tick(self):
        packets=[dict(pts=i*10,dts=(i-1)*10,duration=10,flags="__") for i in range(4)]
        for field,delta,reason in (("dts",1,"解码"),("duration",-1,"时长"),("duration",1,"时长")):
            with self.subTest(field=field,delta=delta):
                bad=[dict(p) for p in packets]
                bad[2][field]+=delta
                with self.assertRaisesRegex(ValueError,reason):
                    rewrap.grid(bad,"1/600",Fraction(60))

    def test_one_decoding_clock_for_the_whole_movie(self):
        # The measured 1/600 exports round the initial -20.02 ticks to -20 first.
        fps=Fraction(60000,1001)
        step=Fraction(1001,100)
        def packets(start):
            return [dict(pts=round(i*step), dts=round(start+i*step), duration=10,flags="__")
                    for i in range(200)]
        absolute,relative=packets(-2*step),packets(-20)
        for rows in (absolute,relative):
            order,delay,error=rewrap.grid(rows,"1/600",fps)
            self.assertEqual((order,delay),(list(range(200)),2))
            self.assertAlmostEqual(error,1000/1200)
        with self.assertRaisesRegex(ValueError,"解码"):
            rewrap.grid(absolute[:100]+relative[100:],"1/600",fps)

    def movie(self, name, color, *, defects=False, silent_track=False, rate=48000,
              channels=2, seconds=1, vf=None, mute=False):
        path = self.folder / name
        seconds = 3 if defects else seconds
        args = [ffmpeg(), "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                f"color=c={color}:s=72x128:r=25:d={seconds}"]
        if not silent_track:
            args += ["-f", "lavfi", "-i", f"sine=sample_rate={rate}:duration={seconds}",
                     "-ac", str(channels), "-c:a", "aac"]
        if vf:
            args += ["-vf", vf]
        if mute:
            args += ["-af", "volume=0"]
        if defects:
            args += ["-vf", "drawbox=w=iw:h=ih:color=black:t=fill:enable='between(n,35,40)'",
                     "-af", "volume=0:enable='between(t,1,1.9)'"]
        subprocess.run([*args, "-c:v", "libx264", "-colorspace", "bt709", path], check=True)
        return path

    def cli(self, movie, *args, code=0):
        run = subprocess.run([sys.executable, "-B", AUDIT, movie, "--size", "72", "128",
                              "--fps", "25", *args], text=True, capture_output=True)
        self.assertEqual(run.returncode, code, run.stderr + run.stdout)
        if run.stdout:
            return json.loads(run.stdout)
        self.assertEqual(code, 2)
        self.assertNotIn("Traceback", run.stderr)
        return run.stderr

    def test_insert_map_and_custom_handwriting(self):
        video=self.movie("插入后.mp4","blue")
        (self.folder/"制作过程").mkdir()
        main=self.spec("制作过程/当前剪辑时间线.json",dict(fps=25,items=[dict(frames=20,
             main_points=[dict(frame=f,label=str(f)) for f in (4,5,19)])]))
        original=main.read_bytes()
        clips=[dict(frame=0,frames=5,base_frame=0),dict(frame=5,frames=5,insert="反应后转场"),
               dict(frame=10,frames=15,base_frame=5)]
        data=dict(fps=25,items=[dict(base_frames=20,frames=25,clips=clips)])
        edit=self.spec("审片时间线.json",data)
        self.spec("词.json",[dict(text="点",start=400,end=500)])
        layer=self.spec("手写.json",dict(stage="overlay",fps=25,size=[72,128],frames=25,words="词.json",
            parts=[dict(id="right",a=10,b=22,dense=13,content="文字",sides=[dict(side="R")],
                    cues=[dict(label="落笔",word=0,quote="点",show=10,done=12)])]))
        cmd=("--project",self.folder,"--item","1","--edit-map",edit,"--overlay-cues",layer)
        result=self.cli(video,*cmd)
        self.assertEqual([p["frame"] for p in result["points"] if p["label"].isdigit()],[4,10,24])
        self.assertTrue(any(p["frame"]==13 and "最密" in p["label"] for p in result["points"]))
        self.assertIn("自定义花字","".join(result["unchecked"]))
        self.assertEqual(main.read_bytes(),original)
        self.spec("手写.stamps.json",{})
        self.assertIn("已登记","".join(self.cli(video,*cmd,code=2)["errors"]))
        for invalid in (dict(base_frame=6),dict(base_frame=4),dict(frame=11),dict(frames=16)):
            clips[-1]=dict(dict(frame=10,frames=15,base_frame=5),**invalid)
            self.spec(edit.name,data)
            self.assertIn("插入段",self.cli(video,*cmd,code=2))

    def test_manual_music_and_sound_positions(self):
        movie=self.movie("手调.mp4","blue")
        spec=dict(fps=25,frames=25,music=True,events=[dict(id="手调",a=3,b=10,action=4)],
                  music_segments=[dict(a=0,b=10),dict(a=16,b=25,label="收束")],
                  removed=[dict(id="旧音效",a=12,b=14)])
        src=self.spec("声音.json",spec)
        result=self.cli(movie,"--events",src)
        self.assertEqual([e["action"] for e in result["sound"]],[4])
        self.assertEqual([e["a"] for e in result["music_segments"]],[0,16])
        self.assertFalse(result["music"]["reference"])
        self.assertFalse(result["levels"]["assistant_mix"])
        assistant = self.cli(movie,"--events",src,"--assistant")
        self.assertTrue(assistant["levels"]["assistant_mix"])
        self.assertEqual(assistant["levels"]["true_peak_dbtp"],result["levels"]["true_peak_dbtp"])
        self.assertLess(assistant["levels"]["true_peak_dbtp"],-1)
        self.assertIn("--events",self.cli(movie,"--assistant",code=2))
        spec["music_segments"][-1]["b"]=26
        self.assertIn("配乐段","".join(self.cli(movie,"--events",self.spec(src.name,spec),code=2)["errors"]))

    def test_caption_issue_or_failure(self):
        movie = self.movie("原生.mp4", "blue")
        srt = self.folder/"字幕.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nAI 好用\n", encoding="utf8")
        # 字幕格式检查先于取帧，即使没有系统识字也应返回疑点。
        r = self.cli(movie, "--srt", srt, code=1)
        self.assertFalse(r["errors"])
        self.assertIn("空格", r["issues"][0]["issue"])
        self.assertTrue(self.cli(movie, "--srt", self.folder/"缺.srt", code=2)["errors"])
        srt.write_text("1\n00:00:00,200 --> 00:00:01,000\n不建议\n", encoding="utf8")
        ocr = self.spec("画面.json", [dict(ms=500, items=[dict(x=.3, y=.73, w=.4, h=.06, t="建议")])])
        r = self.cli(movie, "--srt", srt, "--ocr", ocr, code=1)
        self.assertFalse(r["errors"])
        self.assertIn("错字", r["issues"][0]["issue"])
        self.assertLessEqual(abs(r["issues"][0]["at_ms"] - 500), 20)
        self.assertTrue(self.cli(movie, "--srt", srt, "--ocr", self.spec("坏.json", []), code=2)["errors"])

    def test_audio_alignment_modes_reach_export_report(self):
        base = self.movie("图像.mp4", "blue")
        movie, voice = self.folder/"试听.mp4", self.folder/"参考.wav"
        # Use the sample clock in the container, independent of the video encoder.
        subprocess.run([rewrap.timestamp_tool()[0], "-nostdin", "-v", "error", "-i", base,
                        "-af", "atrim=end_sample=48000", "-c:v", "copy", "-c:a", "aac",
                        "-movie_timescale", "48000", movie], check=True)
        subprocess.run([ffmpeg(), "-nostdin", "-v", "error", "-i", movie, "-vn",
                        "-af", "atrim=end_sample=48000", voice], check=True)
        plan = self.spec("对时.json", dict(fps=25, frames=25, music=False, events=[]))
        args = ("--events", plan, "--voice", voice)
        strict = self.cli(movie, *args, "--assistant")
        self.assertEqual(strict["encoding_tail"]["target_samples"], 48000)
        self.assertNotIn("estimated_alignment", strict)
        manual = self.cli(movie, *args, "--estimated")
        self.assertEqual(manual["estimated_alignment"]["target_samples"], 48000)
        self.assertNotIn("encoding_tail", manual)
        self.assertIn("--estimated", self.cli(movie, *args, "--assistant", "--estimated", code=2))
        self.assertIn("--voice", self.cli(movie, "--events", plan, "--estimated", code=2))

    def test_mix_failure_or_issue(self):
        movie = self.movie("混音.mp4", "blue", mute=True)
        events = self.spec("动作.json", dict(fps=25, frames=25, events=[dict(id="提示", a=4, b=9)]))
        r = self.cli(movie, "--events", events, code=1)
        self.assertFalse(r["errors"])
        self.assertTrue(any("近静音" in x["issue"] and x["frame"] == 4 for x in r["issues"]))
        self.assertTrue(self.cli(movie, "--events", self.folder/"缺.json", code=2)["errors"])

    def test_music_reference_reaches_mix_check(self):
        movie = self.movie("成片.mp4", "blue")
        reference = self.movie("对照.mp4", "red")
        silent = self.movie("静音轨.mp4", "green", mute=True)
        events = self.spec("无音效.json", dict(fps=25, frames=25, events=[], music=True))
        args = ["--events", events, "--voice", silent, "--music", reference]
        r = self.cli(movie, *args)
        self.assertEqual(r["music"]["gain"], 1)
        self.assertEqual(r["sound"], [])
        missing = self.movie("漏混.mp4", "red", mute=True)
        r = self.cli(missing, *args, code=1)
        self.assertTrue(any("配乐疑似漏混" in i["issue"] for i in r["issues"]))
        self.assertTrue(self.cli(movie, *args[:-1], self.folder/"缺.wav", code=2)["errors"])
        self.cli(movie, "--music", reference, code=2)

    def test_crash_is_not_a_completed_report(self):
        sys.path.insert(0, str(AUDIT.parent))
        import audit_export
        tool = self.folder/"有空格的检查器.py"
        for src in ("raise RuntimeError('中途崩溃')", "print('{}')", "print('{\"issues\":[]}'); exit(1)"):
            tool.write_text(src,encoding="utf8")
            with self.assertRaises(ValueError):
                audit_export.job(tool,diagnostics=True)
        # 旧混音检查把疑点写进报告但返回 0，仍保留实际疑点。
        report = dict(issues=[dict(issue="声道待查", at_ms=160)])
        for status in (0, 1):
            tool.write_text(f"print({json.dumps(report)!r})\nraise SystemExit({status})", encoding="utf8")
            self.assertEqual(audit_export.job(tool,diagnostics=True),report)

    def test_sample_rates(self):
        self.assertFalse(self.cli(self.movie("正常.mp4", "blue", rate=44100))["issues"])
        for rate, channels in [(48000, 1), (32000, 2)]:
            r = self.cli(self.movie(f"{rate}.mp4", "blue", rate=rate, channels=channels), code=1)
            self.assertIn("声道", r["issues"][0]["issue"])

    def test_hold_black_and_freeze(self):
        normal = self.movie("停留.mp4", "white", seconds=1.8)
        self.assertIn("1.80", " ".join(self.cli(normal)["summary"]))
        for mute in (True, False):
            r = self.cli(self.movie(f"长停{mute}.mp4", "white", seconds=2.2, mute=mute), code=1)
            self.assertEqual(any("卡顿" in i["issue"] for i in r["issues"]), not mute)
        flash = self.movie("黑闪.mp4", "blue", vf="drawbox=w=iw:h=ih:color=black:t=fill:enable='eq(n,9)'")
        issues = self.cli(flash, code=1)["issues"]
        self.assertTrue(any("黑场" in x["issue"] and x["frame"] == 9 for x in issues))

    def test_compression_jitter_and_slow_fade(self):
        sys.path.insert(0, str(AUDIT.parent))
        import audit_export
        def scan(frames):
            events = []
            with patch.object(audit_export, "small_frames", return_value=frames):
                audit_export.picture(None,25,{},lambda n,s: events.append((n,s)),[2000]*300,[])
            return [n for n,s in events if "卡顿" in s]
        still = bytes([140])*(72*128)
        jitter = bytes([142])*360 + still[360:]
        self.assertEqual(scan([jitter]*4+[still]*46), [0])
        # 静止后编码器逐步收敛，首尾局部最多差两个灰阶，不应切掉卡顿两端。
        jitter = bytes([142])*612 + still[612:]
        self.assertEqual(scan([jitter]*4+[still]*46), [0])
        # 每帧只变少量像素，和开头比较时却是缓慢推进。
        fade = [bytes([140+n//12])*(72*128) for n in range(70)]
        self.assertFalse(scan(fade))

    def test_freeze_behind_changing_subtitles_and_hand_motion(self):
        sys.path.insert(0, str(AUDIT.parent))
        import audit_export
        def frames(hand=False,top=96):
            # 30 帧，0 到 599。中间一段只有字幕换，另造一版在同一高度移动手。
            for i in range(600):
                value = 100 if 180 <= i <= 360 else 76+i%3*20
                f = bytearray([value])*(72*128)
                x = 8+(i//32)%3*13
                for y in range(top,top+5):
                    f[72*y+x:72*y+x+12] = b"\xee"*12
                if hand:
                    x = 3+i%41
                    for y in range(top+6,top+10):
                        f[72*y+x:72*y+x+7] = b"\xb0"*7
                yield bytes(f)
        def scan(**opts):
            hits=[]
            with patch.object(audit_export,"small_frames",return_value=frames(**opts)):
                audit_export.picture(None,30,{},lambda n,s:hits.append((n,s)),[1500]*2000,[])
            return hits
        hits=scan()
        self.assertEqual([at for at,_ in hits],[180])
        self.assertIn("第 360 帧",hits[0][1])
        self.assertFalse(scan(hand=True))
        self.assertFalse(scan(top=53))  # 备用范围不能同时忽略任意高度的运动

    def test_export_uses_actual_band(self):
        # 在非默认高度烧一行每秒换位置的字块，字幕带必须由三条读对的字幕投票。
        vf=",".join(f"drawbox=x={4+i*16}:y=52:w=13:h=5:color=white:t=fill:enable='between(n,{i*25},{i*25+24})'"
                    for i in range(3))
        movie=self.movie("字幕换.mp4","gray",seconds=3,vf=vf)
        self.assertFalse(self.cli(movie)["issues"])
        lines=["第一个问题","第二个问题","第三个问题"]
        srt=self.folder/"上半屏.srt"
        srt.write_text("\n\n".join(f"{i+1}\n00:00:0{i},000 --> 00:00:0{i+1},000\n{s}"
                                   for i,s in enumerate(lines)),encoding="utf8")
        frames=[dict(ms=500+i*1000,items=[dict(t=s,x=.28,y=.40,w=.45,h=.052)]) for i,s in enumerate(lines)]
        data=self.cli(movie,"--srt",srt,"--ocr",self.spec("上半屏.json",frames),code=1)
        self.assertEqual(len(data["issues"]),1)
        self.assertIn("卡顿",data["issues"][0]["issue"])

    def test_subtitle_gap_and_gradual_gesture(self):
        sys.path.insert(0, str(AUDIT.parent))
        import audit_export
        def scan(gesture):
            frames=[]
            for i in range(96):
                f=bytearray([110])*(72*128)
                # 每次旧字消失一帧再出新字。手势只有很小一块在缓慢、连续变化。
                if i%24:
                    x=72*95+8+i//24*7
                    f[x:x+32]=b"\xee"*32
                if gesture:
                    for y in range(99,104):
                        f[72*y:72*y+10]=bytes([80+i])*10
                frames.append(bytes(f))
            hits=[]
            with patch.object(audit_export,"small_frames",return_value=frames):
                audit_export.picture(None,30,{},lambda n,s:hits.append((n,s)),[2000]*320,[])
            return hits
        self.assertEqual([n for n,_ in scan(False)],[0])
        self.assertFalse(scan(True))

    def test_offline_ocr_without_captions(self):
        movie=self.movie("录屏.mp4","blue")
        def scan(txt,name,code):
            data=[dict(ms=400,items=[dict(t=txt,x=.1,y=.36,w=.5,h=.06)])]
            return self.cli(movie,"--ocr",self.spec(name+".json",data),code=code)
        report=scan("请联系 +86 138-1234-5678","电话",1)
        self.assertEqual(report["issues"][0]["at_ms"],400)
        self.assertNotIn("5678",str(report))
        # 字幕格式有疑点时，现成的整帧识字结果仍然可以查。
        srt=self.folder/"带空格.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\nAI 工具\n",encoding="utf8")
        report=self.cli(movie,"--srt",srt,"--ocr",self.folder/"电话.json",code=1)
        self.assertTrue(any("手机号" in p["issue"] for p in report["issues"]))
        for n,value in enumerate(["订单号 13812345678","13812345678.00 元","123456789012345678"]):
            self.assertFalse(scan(value,str(n),0)["issues"])

    def test_screen_privacy_before_filter_and_no_raw_values(self):
        movie=self.movie("录屏.mp4","blue")
        srt=self.folder/"定稿.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n注意这一步\n",encoding="utf8")
        def box(t,y,x=.1,w=.5):
            return dict(t=t,x=x,y=y,w=w,h=.04)
        values=["138 1234 5678","11010519491231002X","test@example.org","sk-abcdefghij","/home/example/private"]
        frames=[dict(ms=400,items=[box("注意这一步",.74),*(box(t,.04+i*.09) for i,t in enumerate(values))])]
        report=self.cli(movie,"--srt",srt,"--ocr",self.spec("全屏.json",frames),code=1)
        self.assertEqual(len(report["issues"]),5)
        for issue in report["issues"]:
            self.assertEqual(issue["at_ms"],400)
            self.assertIn("遮敏",issue["issue"])
        for raw in values:
            self.assertNotIn(raw,json.dumps(report,ensure_ascii=False))
        frames[0]["items"]=[box("注意这一步",.74),box("138",.12,.1,.08),box("12345678",.12,.185,.24)]
        again=self.cli(movie,"--srt",srt,"--ocr",self.spec("分栏.json",frames),code=1)
        self.assertIn("手机号",again["issues"][0]["issue"])
        frames[0]["items"]=[box("注意这一步",.74),box("总计12345678901",.11),
                            box("11010519491331002X",.2),box("110105194912310021",.3),
                            box("流水号2026138123456789",.4),box("138****5678",.5)]
        self.assertFalse(self.cli(movie,"--srt",srt,"--ocr",self.spec("普通数字.json",frames))["issues"])

    def test_continuous_privacy_uses_first_and_last_sample(self):
        movie=self.movie("连续录屏.mp4","blue")
        values=["138 1234 5678","11010519491231002X","test@example.org","sk-abcdefghij","/home/example/private"]
        def sample(ms,words):
            return dict(ms=ms,items=[dict(t=t,x=.1,y=.08+i*.09,w=.5,h=.04) for i,t in enumerate(words)])
        frames=[sample(t,values if t<600 else values[1:]) for t in (0,200,400,600)]
        self.assertEqual(sum(len(f["items"]) for f in frames),19)
        def scan(seq,name):
            return [p for p in self.cli(movie,"--ocr",self.spec(name,seq),code=1)["issues"] if "遮敏" in p["issue"]]
        hits=scan(frames,"五类.json")
        self.assertEqual(len(hits),5)
        self.assertEqual(sorted((p["at_ms"],p["end_ms"]) for p in hits),[(0,400)]+[(0,600)]*4)
        self.assertTrue(all("至" in p["issue"] for p in hits))
        # 抽帧之间也可能有字，打码范围要伸到下一个没识到的时刻，后面没有取样就到片尾。
        self.assertEqual([p["cover_ms"] for p in hits if "手机号" in p["issue"]],[[0,600]])
        self.assertTrue(all(p["cover_ms"][1]>600 for p in hits if "手机号" not in p["issue"]))
        self.assertFalse(any(v in str(hits) for v in values))
        srt=self.folder/"定稿.srt"
        srt.write_text("1\n00:00:00,000 --> 00:00:01,000\n请看这一步\n",encoding="utf8")
        with_text=[sample(f["ms"],[v["t"] for v in f["items"]]+["请看这一步"]) for f in frames]
        report=self.cli(movie,"--srt",srt,"--ocr",self.spec("联查.json",with_text),code=1)
        self.assertEqual([p for p in report["issues"] if "遮敏" in p["issue"]],hits)
        hits=scan(frames+[sample(800,values[:1])],"中间消失.json")
        self.assertEqual([(p["at_ms"],p["end_ms"]) for p in hits if "手机号" in p["issue"]],[(0,400),(800,800)])
        self.assertEqual([p["cover_ms"][0] for p in hits if "手机号" in p["issue"]],[0,600])

    def test_half_rate_only_on_speaker(self):
        sys.path.insert(0, str(AUDIT.parent))
        import audit_export
        frames = [bytes([70+(i//2)%2*65])*(72*128) for i in range(180)]
        def run(spans):
            warnings, notes = [], []
            with patch.object(audit_export, "small_frames", return_value=frames):
                audit_export.picture(None, 60, {}, lambda n,s: warnings.append((n,s)), [], notes,
                                     cutaways=spans)
            return warnings, " ".join(notes)
        for spans in ([(0, 180)], [(0, 90), (90, 180)], None):
            warnings, notes = run(spans)
            self.assertFalse(warnings)
            self.assertIn("3.00", notes)
            self.assertIn("交替", notes)
        self.assertIn("主讲", run([])[0][0][1])
        warnings, notes = run([(0, 80)])
        self.assertEqual(warnings[0][0], 80)
        self.assertIn("1.33", notes)

    def test_doubled_main_video(self):
        video = self.folder/"主讲降帧.mp4"
        subprocess.run([ffmpeg(),"-nostdin","-v","error","-f","lavfi","-i",
                        "testsrc2=s=144x256:r=30:d=2","-f","lavfi","-i","sine=duration=2:sample_rate=48000",
                        "-ac","2","-c:a","aac","-vf","fps=60","-colorspace","bt709",
                        "-c:v","libx264","-crf","10",video],check=True)
        opts = ["--size","144","256","--fps","60"]
        unknown = self.cli(video,*opts)
        self.assertIn("缺分轨依据","".join(unknown["summary"]))
        main = self.cli(video,*opts,"--main-only",code=1)
        self.assertEqual(len(main["issues"]),1)
        self.assertIn("主讲",main["issues"][0]["issue"])

    def test_real_crop_pipeline_and_one_missing_glyph(self):
        # 色底上的白条模拟固定字距。末两行识字结果完全一样，只有最后一行真短一格。
        sys.path.insert(0, str(LAYERS.parent))
        import sync_checks
        source = self.folder/"实画 复认.mp4"
        subprocess.run([ffmpeg(),"-nostdin","-v","error","-f","lavfi","-i",
                        "color=c=navy:s=360x640:r=12:d=5","-vf",
                        "drawbox=x=96:y=480:w=168:h=19:c=white:t=fill:enable='lt(t,4)',"
                        "drawbox=x=110:y=480:w=140:h=19:c=white:t=fill:enable='gte(t,4)'",
                        "-c:v","libx264",source],check=True)
        calls = []
        def read(files, mode):
            self.assertEqual(mode,"captions")
            results = []
            for f in files:
                ms = int(f.stem.split("-")[0])
                if f.suffix == ".png":
                    self.assertGreaterEqual(ms, 3000)
                    data = f.read_bytes()
                    self.assertEqual(int.from_bytes(data[16:20],"big"),720)
                    self.assertEqual(data[25], 2 if "zoom" in f.name else 0)  # 彩色 / 灰度
                    calls.append(f)
                s = "到最后的复盘" if ms < 3000 else "到最后复盘"
                results.append(dict(items=[dict(t=s,x=.27,w=.46,y=.74,h=.05)]))
            return results
        cues = [(i*1000,i*1000+1000,"到最后的复盘") for i in range(5)]
        issues = sync_checks.inspect_video(source,cues,(.60,.90),reader=read)
        self.assertEqual(len(issues),1,issues)
        self.assertIn("第 5 条",issues[0])
        self.assertIn("短约",issues[0])
        self.assertTrue(calls)
        self.assertFalse(any(f.exists() for f in calls))

    def test_legacy_cutaway_timebase(self):
        sys.path.insert(0, str(AUDIT.parent))
        import audit_export
        folder = self.folder/"制作过程/解释性空镜"
        folder.mkdir(parents=True)
        path = folder/"画面时间线.json"
        timeline = dict(fps=30, items=[dict(frames=200), dict(frames=180)])
        self.assertIsNone(audit_export.legacy_cutaways(self.folder, timeline, 2, 60))
        path.write_text(json.dumps([[dict(a=2,b=14)], [dict(a=30,b=80)]]))
        self.assertEqual(audit_export.legacy_cutaways(self.folder, timeline, 2, 60), [(60,160)])
        path.write_text(json.dumps([[], [dict(a=30,b=181)]]))
        self.assertIsNone(audit_export.legacy_cutaways(self.folder, timeline, 2, 60))

    def test_defects_and_read_only_preview(self):
        movie = self.movie("成片 & 验收.mp4", "white", defects=True)
        original = movie.read_bytes()
        events = self.spec("音效.json", dict(fps=25, frames=75, events=[dict(id="点按", a=30, b=38)]))
        page = self.folder / "联看.html"
        report = self.cli(movie, "--events", events, "--html", page, code=1)
        self.assertEqual(report["errors"], [])
        self.assertEqual(report["sound"][0]["id"], "点按")
        issues = report["issues"]
        self.assertIn("近静帧", " ".join(report["summary"]))
        self.assertFalse(any("近静帧" in x["issue"] for x in issues))
        for word, frame in [("黑场", 35), ("近静音", 30)]:
            self.assertTrue(any(word in i["issue"] and i["frame"] == frame and
                                i["at_ms"] == frame*40 for i in issues), issues)
        self.assertTrue(any("静音约" in i["issue"] and 24 <= i["frame"] <= 27 for i in issues), issues)
        html = page.read_text(encoding="utf8")
        self.assertIn('data-time="0.400000"', html)
        self.assertIn(movie.as_uri(), html)
        self.cli(movie, "--html", page, code=2)
        self.assertEqual(page.read_text(encoding="utf8"), html)
        self.assertEqual(movie.read_bytes(), original)
        self.cli(movie, "--voice", movie, code=2)
        self.cli(movie, "--project", self.folder, code=2)

    def test_export_maps_main_points_without_changing_the_movie(self):
        movie = self.movie("带效果的成片.mp4", "blue")
        original = movie.read_bytes()
        (self.folder/"制作过程").mkdir()
        entry = dict(frames=50, main_points=[dict(frame=49, label="转头看脸缘"),
                    dict(frame=12, label="反问 <留停顿>"),dict(frame=0, label="调色")])
        timeline = dict(fps=50, items=[dict(frames=100),entry])
        name = "制作过程/当前剪辑时间线.json"
        source = self.spec(name,timeline)
        page = self.folder/"定位.html"
        args = ["--project",self.folder,"--item","2"]
        report = self.cli(movie,*args,"--html",page)
        self.assertEqual([(p["frame"],p["label"]) for p in report["points"]],
                         [(0,"调色"),(6,"反问 <留停顿>"),(24,"转头看脸缘")])
        self.assertIn("反问 &lt;留停顿&gt;",page.read_text())
        self.assertEqual(json.loads(source.read_text()),timeline)
        entry["frames"]=51
        self.spec(name,timeline)
        mismatched = self.cli(movie,*args,code=1)
        self.assertEqual(mismatched["points"],[])
        self.assertTrue(any("未沿用主轨定位点" in note for note in mismatched["unchecked"]))
        entry["frames"]=50
        entry["main_points"][0]["label"]=" "
        self.spec(name,timeline)
        self.assertIn("缺少复看说明",self.cli(movie,*args,code=2)["errors"][0])
        self.assertEqual(movie.read_bytes(),original)

    def test_shot_with_audio_and_context(self):
        original = self.movie("无字.mp4","white",defects=True)
        shot = self.movie("独立.mp4","blue",silent_track=True)
        plan = dict(stage="cutaways", size=[72,128], fps=25,frames=75, basis=[original.name],
                    parts=[dict(id="s2",a=10,b=35,kind="shot",role="解释",
                                content="示意",asset=shot.name)])
        file = self.spec("当前空镜.json",plan)
        subprocess.run([sys.executable,"-B",LAYERS,file,"build","--id","s2"],check=True,capture_output=True)
        preview = self.folder/"单镜预览.mp4"
        cmd = [sys.executable,"-B",LAYERS.with_name("preview_shot.py"),file,
               "--id","s2","--source",original,"--out",preview,"--context","0.4"]
        subprocess.run(cmd,check=True)
        self.assertNotEqual(subprocess.run(cmd,capture_output=True).returncode,0)
        raw=subprocess.check_output([ffmpeg(),"-v","error","-i",preview,
               "-map","0:v:0","-vf","scale=4:4","-pix_fmt","rgb24","-f","rawvideo","-"])
        self.assertEqual(len(raw),45*48)
        self.assertEqual([i for i in range(45) if raw[i*48+2]-raw[i*48]>100],list(range(10,35)))

    def test_external_cue_requires_new_media(self):
        shot = self.movie("外部.mp4","white",silent_track=True)
        self.spec("词.json",[dict(text="变",start=120,end=380)])
        cue=dict(word=0,quote="变",label="原声",done=6)
        plan=dict(stage="cutaways",size=[72,128],fps=25,frames=25,basis=[shot.name],words="词.json",
                  parts=[dict(id="s",a=0,b=25,kind="shot",role="解释",content="测试",
                              asset=shot.name,cues=[cue])])
        file=self.spec("空镜.json",plan)
        cmd=[sys.executable,"-B",LAYERS,file,"build","--id","s"]
        subprocess.run(cmd,check=True,capture_output=True)
        cue["done"]=7
        self.spec(file.name,plan)
        result=subprocess.run(cmd,capture_output=True,text=True)
        self.assertNotEqual(result.returncode,0)
        self.assertIn("片内动作已变",result.stderr)

    def test_registered_shot_and_stale_plan(self):
        sample = self.movie("空镜.mp4", "white", silent_track=True)
        native = self.movie("正常.mp4", "white")
        missing = self.movie("缺段.mp4", "blue")
        self.cli(sample, code=2)  # 导出必须含声音
        plan = dict(stage="cutaways", size=[72,128], fps=25, frames=25, basis=[native.name],
                    parts=[dict(id="s1", a=0, b=25, kind="shot", role="解释",
                                content="说明<甲>", asset=sample.name)])
        file = self.spec("空镜.json", plan)
        subprocess.run([sys.executable, "-B", LAYERS, file, "build", "--id", "s1"],
                       check=True, capture_output=True)
        stamp = file.with_suffix(".stamps.json")
        prior = stamp.read_bytes()
        clean = self.cli(native, "--plan", file)
        self.assertEqual(clean["compared_frames"], 1)
        self.assertEqual([p["frame"] for p in clean["points"]], [0,24])
        self.assertEqual(clean["issues"], [])
        (self.folder/"制作过程").mkdir()
        point = dict(frame=12, label="听反问后的停顿")
        self.spec("制作过程/当前剪辑时间线.json",
                  dict(fps=25, items=[dict(frames=25, main_points=[point])]))
        combined = ("--plan",file,"--project",self.folder,"--item","1")
        both = self.cli(native, *combined)
        self.assertEqual(both["points"],[clean["points"][0],point,clean["points"][1]])
        self.assertEqual(both["issues"],[])
        diff = self.cli(missing, "--plan", file, code=1)
        self.assertTrue(any(i["frame"] == 12 and "s1" in i["issue"] and "画面差异" in i["issue"]
                            for i in diff["issues"]), diff)
        plan["parts"][0]["content"] = "版本已变"
        self.spec(file.name, plan)
        stale = self.cli(native, *combined, code=2)
        self.assertIn("已过期", "".join(stale["errors"]))
        self.assertEqual(stale["points"],[point])
        self.assertEqual(stamp.read_bytes(), prior)


if __name__ == "__main__":
    unittest.main()
