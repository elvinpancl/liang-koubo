"""Offline tests for sentence-aware rough-cut pause previews and read-only checks."""
import json
import math
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import wave
from fractions import Fraction
from statistics import median

sys.dont_write_bytecode = True
TOOLS = Path(__file__).resolve().parents[1]/"skills/liang-koubo/scripts"
sys.path.insert(0, str(TOOLS))
import pauses


def words(left="这句话", right="没说完", gap=240):
    return [dict(text=left, start=0, end=500),
            dict(text=right, start=500+gap, end=1000+gap)]


def preview(script, *, tokens=None, gap=240, fps=Fraction(60000,1001), speed=1, protect=(), keep=40):
    peaks = [5000]*50 + [0]*(gap//10) + [5000]*50
    speech = pauses.speech_boundaries(tokens or words(gap=gap), script, len(peaks)*10)
    return pauses.propose(peaks, -38, fps, keep, speed, protect, speech=speech)[0]


class SpeechPauses(unittest.TestCase):
    def test_keep_after_speed_and_snap(self):
        for fps in (Fraction(60000,1001), Fraction(30)):
            for speed in (1, 1.12, 1.15):
                result = [preview("这句话没说完。",gap=n,speed=speed,fps=fps) for n in range(150,281,10)]
                if fps > 50:
                    self.assertAlmostEqual(median(r["remaining_ms"] for r in result),40,delta=2)
                for row in result:
                    self.assertEqual(row["kind"], "句中")
                    a, b = row["pause_ms"]
                    self.assertGreaterEqual(a,510)
                    self.assertLessEqual(b,row["quiet_ms"][1]-10)
                    self.assertAlmostEqual((b-a)/speed,row["saved_ms"],delta=.06)
                    # At lower frame rates the next frame may cross the guard on either side.
                    guard = 10*speed
                    lo = math.ceil((500+guard)*fps/1000)
                    hi = math.floor((row["quiet_ms"][1]-guard)*fps/1000)
                    delta = abs(row["remaining_ms"]-40)
                    if delta > 500/fps/speed + .05:
                        self.assertEqual(row["frames"],[lo,hi])
        self.assertAlmostEqual(preview("这句话没说完",keep=66)["remaining_ms"],66,delta=9)

    def test_same_silence_different_meaning(self):
        for left,punct,right,kind,target in [
            ("这句话","。","没说完","句间",70),
            ("可以吗","？","没说完","提问或反问",70),
            ("这句话","，","但是没说完","转折",40),
            ("结果","。","所以不用","结论",70),
            ("现在讲","","第七步","数字或分点",125),
            ("已经花了","","20分钟","数字或分点",125),
            ("请列出","","一些候选","句中",40),
            ("我们知道","，","一条内容","句中",40),
            ("叙事","、","转折和重点","句中",40),
            ("即便","","到最后","句中",40)]:
            row = preview(left+punct+right,tokens=words(left,right,gap=4300),gap=4300)
            self.assertEqual(row["kind"],kind)
            self.assertFalse(row["listen_only"])
            self.assertEqual(row["target_ms"],target)
            self.assertAlmostEqual(row["remaining_ms"],target,delta=9)
            self.assertIn("听后定",row["review"])
        demo = preview("剪……嗯",tokens=words("剪","嗯"))
        self.assertIn("示范或刻意停顿",demo["listen_only"])
        self.assertIsNone(demo["frames"])
        self.assertEqual(demo["saved_ms"],0)
        row=preview("这句话没说完",protect=[(730,760)])
        self.assertIsNone(row["frames"])
        self.assertIn("保护区",row["listen_only"])

    def test_keep_reaction_only_after_a_demonstrated_hesitation(self):
        for prefix in ("剪……嗯", "剪...呃", "剪——啊"):
            demo = preview(prefix+"。那所以呢",tokens=words(prefix,"那所以呢"))
            self.assertIn("示范或刻意停顿",demo["listen_only"])
            self.assertIsNone(demo["frames"])
        spoken = preview("嗯。那所以呢",tokens=words("嗯","那所以呢"))
        self.assertEqual(spoken["target_ms"],70)

    def test_script_and_word_mismatch(self):
        raw = "# 不念\n> 备注\n这句话~~说完了~~没说完。\n## 原片定位与取舍（不念）\n备注"
        self.assertTrue(preview(raw)["frames"])
        with self.assertRaisesRegex(ValueError, "保留字"):
            preview("这句话说完")
        with self.assertRaisesRegex(ValueError, "保留字"):
            preview("用了50%",tokens=words("用了","50"))
        with self.assertRaisesRegex(ValueError, "删除线"):
            preview("这句话~~没说完")
        with self.assertRaisesRegex(ValueError, "超出"):
            preview("这句话没说完",tokens=words(gap=400))
        self.assertTrue(preview("交给AI处理",tokens=words("交给","ai处理"))["frames"])

    def test_local_mismatch_only_blocks_affected_words(self):
        for wrong,right in (("他","它"),("简","剪"),("的","地"),("scale","Skill")):
            stamps = [dict(text=wrong,start=0,end=100),dict(text="应该先",start=100,end=500),
                      dict(text="处理画面",start=740,end=1240)]
            row=preview(right+"应该先处理画面。",tokens=stamps)
            self.assertTrue(row["frames"])
            self.assertIn(right,row["context"])
            row=preview("先处理好"+right+"的画面",tokens=words("先处理好",wrong+"的画面"))
            self.assertIsNone(row["frames"])
            self.assertIn("接点旁识别有出入",row["listen_only"])
        with self.assertRaisesRegex(ValueError, "保留字"):
            preview("请按四倍速度播放",tokens=words("请按","三倍速度播放"))
        with self.assertRaisesRegex(ValueError, "保留字"):
            preview("另外一段文字")

    def test_aligned_nearby_gaps_and_guard(self):
        peaks = [5000]*50 + [0]*21 + [5000]*12 + [0]*27 + [5000]*50
        tokens = [dict(text="看完",start=0,end=500),dict(text="好",start=710,end=830),
                  dict(text="继续",start=1100,end=1600)]
        sp=pauses.speech_boundaries(tokens,"看完。好，继续",1600)
        rows=pauses.propose(peaks,-38,60,40,1,[],speech=sp)
        self.assertEqual([r["target_ms"] for r in rows],[70,40])
        rows=pauses.propose(peaks,-38,60,40,1,[(850,910)],speech=sp)
        self.assertTrue(rows[0]["frames"])
        self.assertIsNone(rows[1]["frames"])
        self.assertEqual(rows[1]["remaining_ms"],270)

    def test_no_cut_inside_word_or_at_uncertain_boundary(self):
        one = [dict(text="这句话没说完",start=0,end=1240)]
        self.assertIsNone(preview("这句话没说完",tokens=one)["frames"])
        many = [dict(text="这",start=0,end=500),dict(text="句",start=520,end=540),
                dict(text="话",start=640,end=1240)]
        self.assertIsNone(preview("这句话",tokens=many)["frames"])
        continuous = words()
        continuous[0]["end"] = continuous[1]["start"] = 620
        self.assertIsNone(preview("这句话没说完",tokens=continuous)["frames"])
        self.assertTrue(preview("这句话，没说完",tokens=continuous)["frames"])
        continuous[0]["end"] = continuous[1]["start"] = 755
        self.assertTrue(preview("这句话，没说完",tokens=continuous)["frames"])
        self.assertIsNone(preview("这句话没说完",tokens=continuous)["frames"])
        continuous[0]["end"] = continuous[1]["start"] = 790
        self.assertIsNone(preview("这句话，没说完",tokens=continuous)["frames"])

    def test_joint_trim_stays_at_a_single_clear_seam(self):
        def check(frames, kind="拼接", reasons=()):
            row = dict(kind="数字或分点",quiet_ms=[500,750],listen_only=reasons)
            points = [dict(at_ms=f*10,frame=f,flags=[],kind=kind) for f in frames]
            pauses.advise_joins([row],points,Fraction(100))
            return row.get("timeline_trim_frames")
        # Keep the existing edit even when the quiet audio spans mostly one side.
        for seam in (54,62,72):
            a,b = check([seam])
            self.assertTrue(52 <= a <= seam <= b <= 73)
            self.assertLessEqual(abs(250-(b-a)*10-125),5)
        self.assertIsNone(check([50]))
        self.assertIsNone(check([58,63]))
        self.assertIsNone(check([62],"收气口"))
        self.assertIsNone(check([62],reasons=["保护区"]))

    def test_pre_and_post_cli(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("KOUBO_TEST_DIR")) as folder:
            d=Path(folder)
            sound=d/"主讲.wav"
            with wave.open(str(sound),"wb") as f:
                f.setparams((1,2,16000,0,"NONE",""))
                tone=b"\x00\x30"*8000
                f.writeframes(tone+b"\0\0"*3840+tone)
            script=d/"审定稿.md"
            script.write_text("这句话没说完。")
            tokens=d/"词戳.json"
            tokens.write_text(json.dumps(words()))
            args=[sys.executable,"-B",TOOLS/"pauses.py",sound,"--words",tokens,"--script",script]
            def report(*extras):
                return json.loads(subprocess.check_output([*args,*extras]))
            pre=report("--fps","60","--keep","66")
            self.assertEqual(pre["keep_ms"],66)
            self.assertGreater(pre["saved_ms"],0)
            default=report("--fps","60")
            self.assertEqual(default["keep_ms"],40)
            self.assertGreater(default["saved_ms"],pre["saved_ms"])
            old=report("--post")
            self.assertFalse(old["checked_joins"])
            self.assertEqual(len(old["remaining_ms"]),1)
            self.assertEqual(old["remaining_details"][0]["kind"],"句中")
            timeline=d/"时间线.json"
            timeline.write_text(json.dumps(dict(fps=25,items=[dict(frames=31,clips=[dict(frame=0,frames=31)])])))
            after=report("--post",timeline,"--item","1","--protect","520","620")
            self.assertTrue(after["checked_joins"])
            self.assertIn("保护区",after["remaining_details"][0]["listen_only"])
            self.assertEqual(after["remaining_ms"],old["remaining_ms"])
            self.assertEqual(after["frames"],31)
            timeline.write_text(json.dumps(dict(fps=25,items=[dict(frames=31,clips=[
                dict(frame=0,frames=15),dict(frame=15,frames=16)])])))
            script.write_text("这句话。没说完。")
            joined=report("--post",timeline,"--item","1")
            detail=joined["remaining_details"][0]
            self.assertEqual((detail["join_frame"],detail["target_ms"]),(15,70))
            a,b=detail["timeline_trim_frames"]
            self.assertTrue(500 < a*40 <= 600 <= b*40 < 740)
            self.assertIn("听后定",detail["review"])
            self.assertIn(detail["review"],joined["listen"][0]["flags"])
            self.assertNotIn("pause_ms",detail)
            guarded=report("--post",timeline,"--item","1","--protect","520","620")
            self.assertNotIn("timeline_trim_frames",guarded["remaining_details"][0])
            self.assertEqual(guarded["remaining_ms"],joined["remaining_ms"])
            self.assertEqual(len(list(d.iterdir())),4)


if __name__ == "__main__":
    unittest.main()
