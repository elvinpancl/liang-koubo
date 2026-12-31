"""Offline regression tests for local koubo editing tools. Use --media on macOS."""
import ast
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
import wave
from fractions import Fraction

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/"skills/liang-koubo/scripts"
sys.path.insert(0, str(TOOLS))
import check_srt
import check_timeline
import layers
import pauses
import step

MEDIA = "--media" in sys.argv
if MEDIA:
    sys.argv.remove("--media")


def foreign_steps(owner, body, modules=None):
    """脚本只认本步和总控。连 Path 分段拼出的目录名也查。"""
    allowed = {"liang-koubo", owner, "liang-layers-1"}  # 最后一项为旧版文件格式名
    names = set(re.findall(r"(?<![\w-])liang-[a-z0-9_-]+", body))
    if modules is not None:
        for node in ast.walk(ast.parse(body)):
            imports = []
            if isinstance(node, ast.Import):
                imports = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom):
                imports = [node.module or ""]
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                if node.value.endswith(".py"):
                    imports = [Path(node.value).stem]
            for name in imports:
                providers = modules.get(name.split(".")[0], set())
                if not providers.intersection(allowed):
                    names.update(providers)
    return sorted(names - allowed)


class Workflow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory(dir=os.environ.get("KOUBO_TEST_DIR"))
        self.addCleanup(self.tmp.cleanup)
        self.folder = Path(self.tmp.name)

    def test_script_boundaries(self):
        owner = "liang-koubo-cut"
        self.assertFalse(foreign_steps(owner, '"liang-koubo/scripts" + "liang-koubo-cut"'))
        for bad in ('"../liang-koubo-captions/scripts/check_srt.py"',
                    'base / "liang-koubo-sound" / "scripts"', 'f"liang-koubo-{other}/scripts"'):
            self.assertTrue(foreign_steps(owner, bad), bad)
        directories = list((ROOT/"skills").glob("liang-koubo*/scripts"))
        modules = {}
        for directory in directories:
            for file in directory.parent.rglob("*.py"):
                modules.setdefault(file.stem, set()).add(directory.parent.name)
        self.assertTrue(foreign_steps(owner, "from check_cutaways import check", modules))
        self.assertFalse(foreign_steps(owner, "import check_timeline", modules))
        failures = []
        for directory in directories:
            for file in directory.parent.rglob("*"):
                if file.suffix not in {".py", ".sh", ".js", ".m", ".mm", ".hpp", ".cpp", ".swift", ".mjs"}:
                    continue
                script_modules = modules if file.suffix == ".py" else None
                for name in foreign_steps(directory.parent.name, file.read_text(encoding="utf8"), script_modules):
                    # These two forwarding modules share the standalone workbench implementation.
                    if file in (TOOLS/"review.py", TOOLS/"media_tools.py") and name == "liang-koubo-review":
                        continue
                    failures.append(f"{file.relative_to(ROOT)} 调用了 {name}")
            for document in directory.parent.rglob("*.md"):
                for link in re.findall(r"\]\(([^)]+\.(?:py|js|mjs|sh))\)",document.read_text(encoding="utf8")):
                    if "://" in link:
                        continue
                    target = (document.parent / link).resolve()
                    if not target.is_file() or (directory.parent not in target.parents and target.parent!=TOOLS):
                        failures.append(f"{document.relative_to(ROOT)} 指向外部或缺失脚本 {link}")
        self.assertFalse(failures, "\n".join(failures))

    def test_legacy_commands(self):
        commands = {"cut": ["pauses","review_cuts","check_timeline"], "script": ["voice"],
                    "captions": ["check_srt"], "sound": ["check_mix"]}
        for step_name, names in commands.items():
            for name in names:
                with self.subTest(tool=name):
                    step_dir = ROOT/"skills"/f"liang-koubo-{step_name}"/"scripts"
                    old, shared = (subprocess.check_output([sys.executable,"-B",d/(name+".py"),"--help"])
                                   for d in (step_dir,TOOLS))
                    self.assertEqual(old, shared)
        data = self.folder/"字幕 核对.srt"
        data.write_text("1\n00:00:00,000 --> 00:00:01,000\n不建议\n", encoding="utf8")
        # 总控的纯 SRT 校验仍可单文件运行。
        standalone = self.folder/"check_srt.py"
        standalone.write_bytes((TOOLS/"check_srt.py").read_bytes())
        subprocess.run([sys.executable, "-B", standalone, data], check=True, capture_output=True)

    def test_text_first(self):
        """只有文字时可以开工。全文与手改取舍应完整传给粗剪。"""
        start = subprocess.run([sys.executable, "-B", TOOLS / "step.py", "--start"],
                               cwd=self.folder, input="first-text", text=True,
                               capture_output=True, check=True)
        self.assertEqual(start.stdout.strip(), "script")
        original = "每人每天花二十分钟，\n每组每天花二十分钟，周末除外。"
        marked = "~~每人每天花二十分钟，~~\n每组每天花二十分钟，周末除外。"
        self.assertEqual(marked.replace("~~", ""), original)
        def check(body, actual):
            md = ("# 逐字稿\n> 取消删除线就会保留。\n" + body
                  + "\n## 原片定位与取舍（不念）\n原文第 1 段，重说。")
            return check_timeline.compare_review(md, [{"text": actual}])
        kept = original.splitlines()[1]
        self.assertIsNone(check(marked, kept))
        self.assertIsNone(check(original, original))
        self.assertIsNotNone(check(original, kept))
        self.assertIsNotNone(check(marked, "每组每天花二十分钟。"))
        self.assertIsNotNone(check(marked.replace("，~~\n", "，\n~~"), kept))
        self.assertFalse(list(self.folder.glob("*.mp4")))

    def test_spoken_text_entry(self):
        """用真实第一步入口读取带时间的重复口播，不替人删掉重录。"""
        words = [{"text": text, "start": i * 3000, "end": i * 3000 + 2500}
                 for i, text in enumerate(("先把录好的素材转成文字", "先把录好的素材转成文字，再看第二遍"))]
        source, result = self.folder/"词戳.json", self.folder/"核对.json"
        source.write_text(json.dumps(words, ensure_ascii=False), encoding="utf8")
        tool = ROOT / "skills/liang-koubo-script/scripts/voice.py"
        output = subprocess.check_output([sys.executable, "-B", tool, "--words",
                                          source, "--out", result], text=True)
        self.assertIn("重说候选", output)
        self.assertEqual(json.loads(result.read_text(encoding="utf8")), words)
        self.assertEqual(json.loads(source.read_text(encoding="utf8")), words)

    def test_flow(self):
        order = ("script","cut","captions","overlay","cutaways","sound","export")
        self.assertEqual(step.ORDER, order)
        self.assertEqual(step.next_stage("sample", style="overlay:A"), "overlay")
        for previous, following in zip(order, order[1:]):
            with self.subTest(previous=previous):
                self.assertEqual(step.next_stage(previous), step.SAMPLES.get(following, following))
                step.claim(self.folder, previous, previous)
                with self.assertRaises(ValueError):
                    step.claim(self.folder, previous, following)
        self.assertEqual(step.STAGES, order + ("sample", "cutaway-sample"))
        with self.assertRaisesRegex(ValueError, "成片导出"):
            step.next_stage("export")

    def test_cutaways_first_preserves_review_stops(self):
        for previous, expected in (("captions", "cutaway-sample"), ("cutaway-sample", "cutaways"),
                                   ("cutaways", "sample"), ("sample", "overlay"),
                                   ("overlay", "sound"), ("sound", "export")):
            request = "approved-" + previous
            chosen = subprocess.check_output([sys.executable, "-B", TOOLS/"step.py",
                                              "--after", previous, "--cutaways-first",
                                              *(["--style", expected + ":B"] if expected in step.SAMPLES else [])],
                                             input=request, text=True, cwd=self.folder)
            self.assertEqual(chosen.strip(), expected)
            step.claim(self.folder, request, expected, verify=True)
            with self.assertRaises(ValueError):
                step.claim(self.folder, request, previous)
        with self.assertRaises(ValueError):
            step.next_stage("export", cutaways_first=True)

    def test_visual_styles_are_independent_on_continue_and_direct_entry(self):
        ledger = self.folder/"制作过程/.koubo-step.json"
        def run(key, *args, expected=None, error=None):
            saved = ledger.read_bytes() if ledger.exists() else None
            result = subprocess.run([sys.executable, "-B", TOOLS/"step.py", *args],
                                    cwd=self.folder, input=key, text=True, capture_output=True)
            if error:
                self.assertNotEqual(result.returncode, 0)
                self.assertIn(error, result.stderr)
                self.assertEqual(ledger.read_bytes() if ledger.exists() else None, saved)
            else:
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertEqual(result.stdout.strip(), expected)
                step.claim(self.folder, key, expected, verify=True)
        for previous, layer, sample, other in (("captions", "overlay", "sample", "cutaways"),
                                               ("overlay", "cutaways", "cutaway-sample", "overlay")):
            run("continue-"+previous, "--after", previous, expected=sample)
            run("direct-"+layer, "--only", layer, expected=sample)
            run("direct-"+layer, "--only", layer, "--style", layer+":A", error="已锁定")
            run("resume-"+sample, "--after", sample, error="先让用户选定")
            run("skip-"+sample, "--after", layer, error="不能当作")
            run("wrong-"+sample, "--after", sample, "--style", other+":B", error="不能代选")
            run("guess-"+sample, "--only", layer, "--style", layer+":继续", error="不能代选")
            run("chosen-"+sample, "--after", sample, "--style", layer+":B", expected=layer)
            run("chosen-"+sample, "--after", sample, "--style", layer+":A", error="选款依据")
            run("reuse-"+layer, "--only", layer, "--style", layer+":沿用", expected=layer)
            run("fix-"+layer, "--only", layer, "--style", layer+":局部", expected=layer)
        run("progress", "--only", "overlay", "--style", "overlay:进度条", expected="overlay")
        run("other", "--only", "sound", "--style", "overlay:A", error="只用于")

    def test_explicit_visual_instructions_stay_in_the_current_layer(self):
        self.assertEqual(step.next_stage("captions", style="overlay:指定"), "overlay")
        self.assertEqual(step.next_stage("overlay", style="cutaways:A+B"), "cutaways")
        self.assertEqual(step.next_stage("captions", cutaways_first=True, style="cutaways:授权"), "cutaways")
        for source, bad in (("sample", "overlay:局部"), ("sample", "overlay:进度条"),
                            ("cutaway-sample", "overlay:C"), ("cutaway-sample", "cutaways:推荐")):
            with self.assertRaises(ValueError):
                step.next_stage(source, style=bad)

    def test_legacy_sound_before_cutaways(self):
        # 旧项目的音效记录只证明领过该步，不能替代画面完成后的声音复核。
        step.claim(self.folder, "old", "sound")
        ledger = self.folder/"制作过程/.koubo-step.json"
        original = ledger.read_bytes()
        step.claim(self.folder, "old", "sound", verify=True)
        self.assertEqual(ledger.read_bytes(), original)
        for request, flag, stage, expected in (
                ("visual", "--only", "cutaways", "cutaway-sample"),
                ("picked", "--after", "cutaway-sample", "cutaways"),
                ("mix", "--after", "cutaways", "sound"),
                ("video", "--after", "sound", "export")):
            result = subprocess.run([sys.executable, "-B", TOOLS/"step.py", flag, stage,
                                     *(["--style", "cutaways:A"] if request == "picked" else [])],
                                    cwd=self.folder, input=request, text=True, capture_output=True, check=True)
            self.assertEqual(result.stdout.strip(), expected)
            step.claim(self.folder, request, expected, verify=True)
        with self.assertRaises(ValueError):
            step.claim(self.folder, "old", "sound")

    def test_music_choice_stays_in_sound(self):
        # 风格建议、用户选曲后混音都在第 6 步，只有新一轮获准推进才导出。
        for request, flag, stage, expected in (
                ("style-advice", "--after", "cutaways", "sound"),
                ("user-selected-track", "--only", "sound", "sound"),
                ("mix-approved-continue", "--after", "sound", "export")):
            result = subprocess.run([sys.executable, "-B", TOOLS/"step.py", flag, stage],
                                    cwd=self.folder, input=request, text=True, capture_output=True, check=True)
            self.assertEqual(result.stdout.strip(), expected)
            if expected == "sound":
                with self.assertRaisesRegex(ValueError, "本轮已锁定 sound"):
                    step.claim(self.folder, request, "export")
            step.claim(self.folder, request, expected, verify=True)

    def test_retry_and_rework(self):
        step.claim(self.folder, "a", "captions")
        ledger = self.folder/"制作过程/.koubo-step.json"
        key = hashlib.sha256(b"a").hexdigest()
        ledger.write_text(json.dumps(dict(request=key,stage="captions")))  # prior schema
        step.claim(self.folder, "b", "overlay")
        stable = ledger.read_bytes()
        step.claim(self.folder, "b", "overlay")
        step.claim(self.folder, "b", "overlay", verify=True)
        for token, name, verify in (("a","sound",False), ("a","captions",False),
                                    ("a","captions",True), ("c","captions",True)):
            with self.assertRaises(ValueError):
                step.claim(self.folder, token, name, verify=verify)
        self.assertEqual(ledger.read_bytes(),stable)
        step.claim(self.folder, "c", "captions")
        step.claim(self.folder, "c", "captions", verify=True)
        ledger.write_text("{")
        with self.assertRaises(ValueError):
            step.claim(self.folder, "d", "overlay")
        self.assertEqual(ledger.read_text(),"{")

    def test_concurrent_workers(self):
        commands = [[sys.executable, TOOLS/"step.py", "--only", stage]
                    for stage in ("captions", "sound")]
        jobs = [subprocess.Popen(cmd, cwd=self.folder, stdin=subprocess.PIPE,
                                 stdout=subprocess.PIPE, stderr=subprocess.PIPE) for cmd in commands]
        for job in jobs:
            job.stdin.write(b"same")
            job.stdin.flush()
        for job in jobs:
            job.stdin.close()
            job.stdin = None
        results = [job.communicate(timeout=10) for job in jobs]
        self.assertEqual(sorted(job.returncode for job in jobs), [0,2])
        self.assertIn("已锁定", b"".join(err for out,err in results).decode())
        winner = b"".join(out for out,err in results).decode().strip()
        step.claim(self.folder, "same", winner, verify=True)

    def test_number_positions(self):
        def check(source, *clips):
            return check_timeline.compare_review("# 标题\n~~删~~"+source+"\n## 原片定位与取舍",
                                                 [dict(text=c) for c in clips])
        for before, after in [("3.5万","35万"), ("−5%","5%"), ("5%","5"), ("1/2","12"),
                              ("+7.2%","7.2%"), ("5‰","5%"), ("6℃","6"), ("3万","3亿"),
                              ("付3.5万再付35万","付35万再付3.5万")]:
            with self.subTest(before=before):
                self.assertTrue(check(before, after))
        self.assertIsNone(check("先扣−3.5亿元，再减2%。", "先扣-3", ".", "5 亿", "元再减 2 %"))
        self.assertIsNone(check("收入增速为－6．4％","收入增速为−6.4%"))
        self.assertIsNone(check("第一段，第二段。","第一段","第二段"))

    def test_caption_numbers(self):
        root = self.folder
        (root/"制作过程").mkdir()
        (root/"sample.mov").touch()
        raw = "先问~~多余~~金额−3.5万元，净利率5%。\n## 原片定位与取舍"
        (root/"稿件.md").write_text(raw)
        clip = dict(text="先问金额−3.5万元净利率5%",frame=0,frames=30,audio_start=0,
                    audio_end=1000,start=0,end=1000,at=0,until=1000,src="sample.mov")
        item = dict(script="稿件.md",script_sha256=hashlib.sha256(raw.encode()).hexdigest(),
                    frames=30,clips=[clip])
        spec = root/"制作过程/当前剪辑时间线.json"
        def check(text):
            spec.write_text(json.dumps(dict(items=[item],fps=30,audio_hz=48000,speed=1)))
            srt = "1\n00:00:00,000 --> 00:00:01,000\n"+text
            with contextlib.redirect_stdout(io.StringIO()):
                return check_srt.check(srt,"字幕",project=root,item=1)
        self.assertFalse(check("先问金额-３．５万元净利率5％"))
        for wrong in ("35万元", "3.5万元", "−3.5亿元", "−35万元"):
            self.assertTrue(check("先问金额"+wrong+"净利率5%"))
        self.assertTrue(check("先问金额-3.5万元净利率5"))
        clip["text"] = "先问金额−35万元净利率5%"
        self.assertTrue(check(clip["text"]))  # matching mistakes cannot validate one another
        self.assertEqual(check_timeline.quantities("原价￥−.5及20℃"),["¥-.5","20℃"])

    def test_moved_number(self):
        review = "先问~~多余~~总额，下降−3.5%。\n## 原片定位与取舍"
        opening = [dict(a=4,b=8,text="下降-3.5%",retain=False)]
        def check(text):
            return check_timeline.compare_review(review,[dict(text=text)],opening)
        self.assertIsNone(check("下降−3.5%先问总额"))
        self.assertTrue(check("下降35%先问总额"))
        opening[0]["text"] = "下降3.5%"
        self.assertTrue(check("下降−3.5%先问总额"))

    def test_repeated_phrase(self):
        def check(second,counts=()):
            cues = ["AI FDE", *second.split("|")]
            raw = "\n\n".join(f"{i+1}\n00:00:0{i},000 --> 00:00:0{i+1},000\n{word}"
                              for i,word in enumerate(cues))
            with contextlib.redirect_stdout(io.StringIO()):
                return check_srt.check(raw,"字幕",["AI FDE"],counts)
        for spelling in ("AI、FDE", "AI、fde", "AI Fde", "AI,FDe", "ai|fde"):
            with self.subTest(spelling=spelling):
                self.assertIn("第 2 条",check(spelling)[0])
        self.assertFalse(check("AI FDE", [2]))
        self.assertFalse(check("AI FDEX"))
        self.assertFalse(check("AI"))
        self.assertTrue(check("AI", [2]))
        with self.assertRaises(ValueError):
            check("AI",[1,2])

    def test_opening(self):
        review = "# 标题\n先说~~废话~~案例。结果如何？\n## 原片定位与取舍（不念）\n建议"
        opening = [dict(a=4,b=6,text="结果",retain=False)]
        check = lambda text: check_timeline.compare_review(review,[dict(text=text)],opening)
        self.assertIsNone(check("结果先说案例如何"))
        self.assertTrue(check("结果先说案例结果如何"))
        opening[0]["retain"] = True
        self.assertIsNone(check("结果先说案例结果如何"))
        opening[0]["a"] = 3
        self.assertTrue(check("结果先说案例结果如何"))

    def test_breath(self):
        peaks = [5000]*80 + [0]*28 + [490]*2 + [0]*30 + [6000]*100
        fps = Fraction(60000,1001)
        proposed = pauses.propose(peaks, -38, fps, 200, 1.15, [])
        self.assertEqual(len(proposed),1)
        self.assertEqual(proposed[0]["quiet_ms"], [800,1400])
        a,b = proposed[0]["pause_ms"]
        self.assertTrue(915 <= a < b <= 1285)
        self.assertIsNone(pauses.propose(peaks,-38,fps,200,1,[(850,900)])[0]["frames"])
        self.assertFalse(pauses.propose([1000]*100,-38,fps,200,1,[]))
        item = {"frames":60, "clips":[dict(frame=0,audio_start=1000,audio_end=3400,speed=1.1,
                pause_cuts=[[1550,1650],[2200,2300]])]}
        data = dict(fps=30,speed=1,items=[item],pause_unit="source_ms")
        self.assertEqual([r["at_ms"] for r in pauses.joins(data,1,peaks[:200],-38)], [500,1000])
        with self.assertRaisesRegex(ValueError, "长度不符"):
            pauses.joins(data,1,peaks,-38)
        item["clips"][0]["pause_cuts"] = [[300,500]]
        with self.assertRaises(ValueError):
            pauses.joins(data,1,peaks[:200],-38)

    def test_rendered_pause_frame(self):
        clip = dict(frame=0, frames=60, speed=1.1, audio_start=1000, audio_end=3300,
                    pause_cuts=[[1550,1650]], spans=[dict(frame=0,frames=14),dict(frame=14,frames=46)])
        data = dict(fps=30,items=[dict(frames=60,clips=[clip])],pause_unit="source_ms")
        def point():
            return pauses.joins(data, 1, [0]*200, -38)[0]
        self.assertEqual((point()["frame"], point()["at_ms"]), (14,466.7))
        for bad in ([], [dict(frame=0,frames=55)], [dict(frame=1,frames=60)],
                    [dict(frame=0,frames=14),dict(frame=13,frames=47)]):
            clip["spans"] = bad
            with self.assertRaisesRegex(ValueError, "片内"):
                point()
        del clip["spans"]
        self.assertTrue(point()["estimated"])
        self.assertEqual(point()["at_ms"], 500)

    def test_cutaway_joins_with_inserts(self):
        task = ROOT/"skills/liang-koubo-cutaways/scripts/check_cutaways.py"
        clip = dict(frame=0,frames=120,spans=[dict(frame=0,frames=60),dict(frame=60,frames=60)])
        data = dict(fps=30,items=[dict(frames=120,clips=[clip])])
        edits = dict(fps=30,items=[dict(base_frames=120,frames=126,clips=[
            dict(base_frame=0,frame=0,frames=20),dict(insert="insert.mp4",frame=20,frames=6),
            dict(base_frame=20,frame=26,frames=100)])])
        src, shots, mapping = (self.folder/n for n in ("base.json","shots.json","edits.json"))
        mapping.write_text(json.dumps(edits))
        def run(groups, *args, fail=None, timeline=src):
            src.write_text(json.dumps(data))
            shots.write_text(json.dumps(groups))
            p = subprocess.run([sys.executable,task,timeline,shots,"--json",*args],
                               text=True,capture_output=True)
            if fail:
                self.assertNotEqual(p.returncode,0)
                self.assertIn(fail,p.stderr)
                return
            self.assertEqual(p.returncode,0,p.stderr)
            return json.loads(p.stdout)
        # The final shot ends at frame 64. The join moves once, from 60 to 66.
        args = ("--edit-map",mapping,"--index-fps","15")
        one = [[dict(a=16,b=32)]]
        result = run(one,*args)
        self.assertEqual((result["frames"],result["inner_cuts"],result["estimated_cuts"]), (126,1,0))
        self.assertEqual([(r["frame"],r["b"]) for r in result["issues"]], [(26,32),(64,66)])
        self.assertFalse(run([[dict(a=0,b=33),dict(a=33,b=37)]],*args)["issues"])
        self.assertFalse(run([[dict(a=0,b=33)]],*args)["issues"])
        run(one,timeline=mapping,fail="--edit-map")
        run([[dict(a=0,b=67)]],*args,fail="越界")
        clip["spans"][1]["frame"] += 1
        run(one,*args,fail="不连续")
        clip.pop("spans")
        clip.update(pause_cuts=[[2000,2100]],audio_start=0,audio_end=4100,speed=1)
        run(one,*args,fail="source_ms")
        data["pause_unit"] = "source_ms"
        self.assertEqual(run(one,*args)["estimated_cuts"], 1)
        data["items"] *= 2
        run([[],[]],fail="--item")
        self.assertEqual(run([[],[]],"--item","2")["item"],2)

    def test_read_only_silence(self):
        f = self.folder/"silence.wav"
        with wave.open(str(f),"wb") as audio:
            audio.setparams((1,2,16000,0,"NONE",""))
            audio.writeframes(bytes(32000))
        self.assertEqual(pauses.levels(f),[0]*100)
        out = subprocess.check_output([sys.executable, TOOLS/"pauses.py",f,"--fps","60"])
        self.assertEqual(json.loads(out)["saved_ms"],0)
        self.assertEqual(list(self.folder.iterdir()),[f])

    @unittest.skipUnless(MEDIA, "需 FFmpeg")
    def test_top_progress_in_three_aspects(self):
        tool=ROOT/"skills/liang-koubo-effects/scripts/progress.py"
        for w,h in ((192,108),(144,108),(108,192)):
            dst=self.folder/f"{w}-{h}.mp4"
            bar=self.folder/f"{w}-{h}-top.mp4"
            subprocess.run([*layers.FF,"-f","lavfi","-i",f"color=black:s={w}x{h}:r=60000/1001",
                            "-frames:v","81","-c:v","libx264",dst],check=True)
            cmd=[sys.executable,"-B",tool,dst,"--height","4"]
            subprocess.run([*cmd,"--out",bar],check=True,capture_output=True)
            layers.check_movie(bar,[w,4],Fraction(60000,1001),81,False)
            original=bar.read_bytes()
            self.assertNotEqual(subprocess.run([*cmd,"--out",bar],capture_output=True).returncode,0)
            self.assertEqual(original,bar.read_bytes())
            out=self.folder/f"{w}-{h}-preview.mp4"
            subprocess.run([*layers.FF,"-i",dst,"-i",bar,"-filter_complex","overlay=0:0",
                           "-c:v","libx264","-crf","12",out],check=True)
            subprocess.run([sys.executable,"-B",tool,out,"--height","4","--check-top"],
                           check=True,capture_output=True)
            wrong=subprocess.run([*cmd,"--check-top"],capture_output=True,text=True)
            self.assertNotEqual(wrong.returncode,0)
            self.assertIn("第 0 帧",wrong.stderr)

    def test_no_hardlinks_no_overwrite(self):
        import errno
        from unittest.mock import patch
        src, dst = self.folder/"片段.mov", self.folder/"交付.mov"
        src.write_bytes(b"video")
        with patch.object(layers.os,"link",side_effect=OSError(errno.ENOTSUP,"unsupported")):
            layers.save_new(src,dst)
            self.assertEqual(dst.read_bytes(),b"video")
            src.write_bytes(b"new")
            with self.assertRaises(FileExistsError):
                layers.save_new(src,dst)
            self.assertEqual(dst.read_bytes(),b"video")
            bad=self.folder/"未写完.mov"
            with patch.object(layers.shutil,"copyfileobj",side_effect=OSError(errno.ENOSPC,"full")):
                with self.assertRaises(OSError):
                    layers.save_new(src,bad)
            self.assertFalse(bad.exists())
            self.assertEqual(src.read_bytes(),b"new")

    def test_layout(self):
        doc = (TOOLS.parent/"references/画面与返修.md").read_text()
        plan = json.loads(doc.split("```json")[1].split("```")[0])
        self.assertEqual(layers.validate(plan)[1]["c1"],(210,378))
        part = plan["parts"][1]
        for name,bad in (("status","推断"),("heads",{"160":410}),("rows",3),("a",130),("id","n1")):
            with self.subTest(field=name), self.assertRaises(ValueError):
                layers.validate({**plan, "parts":[plan["parts"][0],{**part,name:bad}]})
        with self.assertRaises(ValueError):
            layers.validate({**plan,"events":[dict(a=165,b=170,block=True,label="占位")]})

    @unittest.skipUnless(MEDIA, "需 Mac 原生编码器")
    def test_media(self):
        root = self.folder
        spec = root/"贴片.json"
        (root/"主轨依据").write_bytes(b"1")
        for name,y in (("A",46),("B",50),("bad",26)):
            cmd = layers.FF + ["-f","lavfi","-i","color=c=black@0:s=180x320,format=rgba,"
                      f"drawbox=x=20:y={y}:w=100:h=12:color=red@1:t=fill:replace=1",
                      "-frames:v","1",str(root/(name+".png"))]
            subprocess.run(cmd,check=True)
        nav = dict(id="N",kind="nav",a=2,b=15,coverage=[2,15],ink=12,bar=3,rows=1,
                   heads={2:92,8:88,14:89},role="导航",content="问题",asset="A.png",output="n.mov")
        card = dict(id="C",kind="card",a=15,b=25,ink=12,rows=1,
                    heads={15:90,19:91,24:92},role="强调",content="判断",asset="A.png",output="c.mov")
        plan = dict(stage="overlay", size=[180,320], frames=30, fps="30000/1001", basis=["主轨依据"],
                    top=36, margin=6, track="track.mov", parts=[nav,card])

        def run(action,*args,fail=""):
            spec.write_text(json.dumps(plan))
            r = subprocess.run([sys.executable,TOOLS/"layers.py",spec,action,*args],capture_output=True,text=True)
            self.assertEqual(r.returncode != 0, bool(fail),r.stderr)
            if fail:
                self.assertIn(fail, r.stderr)

        run("build","--id","N")
        stable = layers.digest(root/"n.mov")
        run("build","--id","C")
        run("join")
        run("verify")
        frames = [frame[::4] for frame in layers.decoded(root/"track.mov",[180,320],30)]
        self.assertFalse(any(frames[0]) or any(frames[25]))
        self.assertLess(frames[2].count(255),frames[14].count(255))
        card["content"] = "修订"
        run("verify",fail="过期")
        run("build","--id","C",fail="更新画面素材")
        card.update(asset="bad.png",output="new.mov")
        run("build","--id","C",fail="越出安全区")
        self.assertFalse((root/"new.mov").exists())
        card["asset"] = "B.png"
        run("build","--id","C")
        run("verify",fail="整轨")
        plan["track"] = "newtrack.mov"
        run("join")
        run("verify")
        self.assertEqual(layers.digest(root/"n.mov"),stable)
        compare = [sys.executable, TOOLS/"compare_edit.py",root/"track.mov",root/"newtrack.mov"]
        subprocess.run(compare+["--allow","15","25"],check=True)
        self.assertNotEqual(subprocess.run(compare,capture_output=True).returncode,0)
        (root/"主轨依据").write_bytes(b"2")
        run("verify",fail="过期")
        plan.update(stage="cutaways",parts=[dict(id="S",kind="shot",role="解释",content="前后",
                                                 a=5,b=15,asset="new.mov")])
        plan.pop("track")
        spec = root/"空镜.json"
        run("build","--id","S")
        run("verify")
        plan["parts"][0]["b"] += 1
        run("verify",fail="过期")


if __name__ == "__main__":
    unittest.main()
