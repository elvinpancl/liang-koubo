"""Offline tests for cutaway speech edges and local face holds."""
from contextlib import redirect_stdout
from fractions import Fraction
import io
import json
import os
from pathlib import Path
import random
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/liang-koubo-cutaways/scripts"))
import check_cutaways as check
import cutaway_faces as faces
from media_tools import ffmpeg

if "--media" in sys.argv:
    sys.argv.remove("--media")


class CutawayEdges(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=os.environ.get("KOUBO_TEST_DIR"))
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.clip = dict(frame=0, frames=80, text="看原文，讲原因。")
        self.data = dict(fps=25, items=[dict(frames=80, clips=[self.clip])])

    def save(self, name, data):
        path = self.folder/name
        path.write_text(data if isinstance(data,str) else json.dumps(data,ensure_ascii=False),encoding="utf8")
        return path

    def run_check(self, shots, *args, fail=None):
        run = subprocess.run([sys.executable, "-B", check.__file__, self.save("base.json",self.data),
                              self.save("shots.json",[shots]), "--json", *args],
                             capture_output=True,text=True)
        if fail:
            self.assertNotEqual(run.returncode, 0)
            self.assertIn(fail, run.stderr)
            self.assertNotIn("Traceback",run.stderr)
            return
        self.assertEqual(run.returncode,0,run.stderr)
        return json.loads(run.stdout)

    def test_group_edges_and_threshold(self):
        src = self.save("preview.srt","1\n00:00:00,000 --> 00:00:01,000\n看原文\n\n"
                                     "2\n00:00:01,000 --> 00:00:03,200\n讲原因\n")
        result = self.run_check([dict(a=4,b=10),dict(a=10,b=50)],"--srt",src)
        self.assertEqual([x["frame"] for x in result["issues"]],[4,50])
        self.assertEqual((result["entries"],result["exits"],result["groups"]), (1,1,1))
        self.assertEqual(result["issues"][0]["elapsed_ms"],160)
        self.assertFalse(self.run_check([dict(a=1,b=9)],"--index-fps","10","--srt",src)["issues"])
        # 100.167 ms left in a sentence exceeds 100 ms even though it rounds to 100.
        flags = list(check.speech_edges([(0,130,1,1)],Fraction(60000,1001),[(1101,2269,"示意")]))
        self.assertEqual(flags[0]["remaining_ms"],100.167)
        self.run_check([], "--srt",self.save("late.srt","1\n00:00:00,000 --> 00:00:04,000\n晚了"),
                       fail="越界")

    def test_words_use_approved_clauses(self):
        tokens = [dict(text=c,start=i*500,end=i*500+500) for i,c in enumerate('看原文讲原因')]
        r = self.run_check([dict(a=5,b=38)],"--words",self.save("w.json",tokens))
        self.assertEqual((r["entries"],r["exits"]), (1,0))
        self.assertIn("看原文", r["issues"][0]["issue"])
        self.clip["text"]="别的原话。"
        self.run_check([], "--words",self.save("w.json",tokens),fail="审定稿")
        for i,row in enumerate(tokens):
            row["clause"]=i//3
        self.assertEqual(self.run_check([dict(a=37,b=51)],"--words",self.save("w.json",tokens))["exits"],1)
        del tokens[-1]["clause"]
        self.run_check([], "--words",self.save("w.json",tokens),fail="clause")
        tokens[-1]["start"]=0
        self.run_check([], "--words",self.save("w.json",tokens),fail="重叠")
        pieces = [dict(text=t,start=i*200,end=(i+1)*200)
                  for i,t in enumerate(("多了","1.5","秒","，","重剪"))]
        lines = check.speech_lines(self.save("w.json",pieces),True,[self.clip],3000)
        self.assertEqual(lines,[(0,800,"多了1.5秒，"),(800,1000,"重剪")])

    def test_never_splice_two_face_tracks(self):
        from PIL import Image
        rand = random.Random(6123)
        def texture():
            return Image.frombytes("L",(48,48),bytes(rand.randrange(256) for _ in range(48*48)))
        left, right = (.1,.1,.15,.15),(.5,.1,.15,.15)
        fixed, other = texture(), texture()
        tracking = [(6*i, {left:fixed, right:texture()}) for i in range(12)]
        flags = faces.frozen_ranges(tracking, 6, 72)
        self.assertEqual(len(flags),1)
        self.assertEqual(flags[0][3],left)
        tracking[6] = (36,{})
        self.assertFalse(faces.frozen_ranges(tracking,6,72))
        disjoint = [(6*i, {left:fixed} if i<6 else {right:other}) for i in range(12)]
        self.assertFalse(faces.frozen_ranges(disjoint,6,72))

    def test_thumbnail_cannot_mask_small_presenter(self):
        from PIL import Image
        rand = random.Random(1990)
        still = Image.frombytes("L",(48,48),bytes(rand.randrange(256) for _ in range(48*48)))
        samples = []
        for i in range(8):
            # Last sample jitters across the threshold for both tracks.
            tiny = (.1,.1,.095 if i == 7 else .065,.09)
            presenter = (.6,.2,.08 if i == 7 else .09,.13)
            patch = still.copy()
            patch.putpixel((12,18),i*30)
            samples.append((5*i, {tiny:still, presenter:patch}))
        flags = faces.frozen_ranges(samples,5,40)
        self.assertEqual(sorted(w for a,b,score,box,w in flags), [.065,.09])

    def moving_background(self):
        video=self.folder/"example.mp4"
        subprocess.run([ffmpeg(), "-v", "error", "-nostdin", "-f", "lavfi", "-i",
                        "testsrc2=duration=3.2:size=320x240:rate=25", "-vf",
                        "drawbox=x=40:y=30:w=80:h=60:c=white:t=fill,drawbox=x=55:y=39:w=30:h=38:c=black:t=fill,"
                        "drawbox=x=200:y=30:w=40:h=30:c=white:t=fill,drawbox=x=210:y=35:w=15:h=18:c=black:t=fill",
                        "-c:v", "libx264", "-threads", "2",video],check=True)
        return video

    def test_static_region_while_background_moves(self):
        # This fixture tests extraction, timing and correlation. Vision boxes are supplied.
        video=self.moving_background()
        def boxes(paths, mode):
            return [dict(faces=[[.125,.125,.25,.25]]) for path in paths]
        args = (video, [(Fraction(5),Fraction(70),1)])
        with patch.object(faces,"vision",boxes):
            stats, findings = faces.scan(*args,[{}],Fraction(25),80)
            self.assertEqual((stats["samples"],len(findings)), (13,1))
            self.assertEqual((findings[0]["frame"],findings[0]["b"]), (5,70))
            stats, findings = faces.scan(*args,[dict(freeze_reason="演示在此定帧圈画")],Fraction(25),80)
            self.assertEqual((len(stats["explained"]),findings), (1,[]))
            with self.assertRaisesRegex(ValueError,"freeze_reason"):
                faces.scan(*args,[dict(freeze_reason="  ")],Fraction(25),80)
            with self.assertRaisesRegex(ValueError,"时基"):
                faces.scan(*args,[{}],Fraction(24),80)
        with patch.object(faces,"vision",lambda paths,mode:[dict(error="模拟识别失败") for path in paths]):
            stats, findings = faces.scan(*args,[dict(freeze_reason="演示暂停")],Fraction(25),80)
            self.assertEqual(len(stats["unchecked"]),13)
            self.assertEqual(findings[0]["kind"],"unchecked")
        def thumbnails(paths, mode):
            return [dict(faces=[[.145,.135,.06,.06]]) for _ in paths]
        with patch.object(faces,"vision",thumbnails):
            shots = [dict(a=0,b=40),dict(a=40,b=80)]
            result = check.check_item(1,self.data["items"][0],shots,Fraction(25),Fraction(25),
                                      Fraction(".8"),report=True,video=video)
            self.assertEqual(result["issues"],[])
            self.assertEqual([t["frame"] for t in result["faces"]["thumbnails"]],[0,40])
            self.assertEqual(len(result["points"]),1)
            self.assertIn("2 处",result["points"][0]["label"])

    def test_only_presenter_blocks_when_thumbnails_share_a_frame(self):
        video=self.moving_background()
        shots=[dict(a=0,b=40),dict(a=40,b=80)]
        def mixed(paths, mode):
            return [dict(faces=[[.64,.135,.06,.06]]+([[.125,.125,.25,.25]] if i<8 else []))
                    for i,_ in enumerate(paths)]
        for explain in (False,True):
            if explain:
                shots[0]["freeze_reason"]="正在展示暂停圈画的位置"
            argv=["check_cutaways",str(self.save("base.json",self.data)),str(self.save("shots.json",[shots])),
                  "--json","--video",str(video)]
            output=io.StringIO()
            with patch.object(faces,"vision",mixed),patch.object(sys,"argv",argv),redirect_stdout(output):
                status=check.main()
            data=json.loads(output.getvalue())
            self.assertEqual(status or 0,0 if explain else 1)
            self.assertEqual([p["shot"] for p in data["issues"]],[] if explain else [1])
            self.assertEqual([p["shot"] for p in data["faces"]["thumbnails"]],[1,2])
            self.assertEqual([p["kind"] for p in data["points"]],["thumbnail_summary"])
            self.assertEqual(len(data["faces"]["explained"]),int(explain))


if __name__=="__main__":
    unittest.main()
