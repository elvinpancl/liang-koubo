"""逐词揭示与自备图层回归。仅在临时目录构造像素探针，不生成示例图库。"""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/"skills/liang-koubo/scripts"
sys.path.insert(0, str(TOOLS))
import layers
import motion

MEDIA = "--media" in sys.argv
if MEDIA:
    sys.argv.remove("--media")


class Motion(unittest.TestCase):
    def setUp(self):
        folder = Path(os.getenv("KOUBO_TEST_DIR", ROOT/"制作过程/临时"))/"motion-tests"
        folder.mkdir(parents=True, exist_ok=True)
        self.addCleanup(self.remove_empty, folder)
        tmp = tempfile.TemporaryDirectory(dir=folder)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.words = [dict(text="先",start=101,end=300), dict(text="后",start=601,end=850)]
        (self.base/"词.json").write_text(json.dumps(self.words))
        self.plan = dict(stage="overlay", fps="30000/1001", frames=42, size=[180,320],
                         basis=["主轨"], words="词.json", top=15, margin=5)
        self.cues = [dict(word=0,quote="先",label="先问",done=6,read_ms=300,art="a.png",stroke="s1.png"),
                     dict(word=1,quote="后",label="后答",done=22,read_ms=300,art="b.png",stroke="s2.png")]
        self.p = dict(id="demo",a=1,b=40,recipe="line",kind="card",role="强调",content="先问后答",
                      rows=1,ink=12,heads={1:83,20:85,39:84},output="强调.mov",cues=self.cues)
        self.plan["parts"] = [self.p]

    @staticmethod
    def remove_empty(folder):
        try:
            folder.rmdir()
        except OSError:
            pass  # A second invocation may still be running.

    def test_fractional_reveal_and_guards(self):
        resolved = motion.resolve(self.plan, self.p, self.words)
        self.assertEqual([c["show"] for c in resolved],[4,19])
        self.assertNotIn("show",self.cues[0])
        for i,change,why in [(0,dict(show=3),"提前"), (1,dict(quote="错"),"不匹配"),
                             (0,dict(read_ms=434),"落定"), (0,dict(done=19),"重叠"),
                             (1,dict(done=40),"越界")]:
            with self.subTest(change=change), self.assertRaisesRegex(ValueError,why):
                cues = [dict(c) for c in self.cues]
                cues[i].update(change)
                motion.resolve(self.plan,dict(self.p,cues=cues),self.words)

    def test_words_and_stage(self):
        self.assertEqual(motion.words_for(self.plan,self.base),self.words)
        with self.assertRaises(ValueError):
            motion.resolve(self.plan,dict(self.p,recipe="mark"),self.words)
        with self.assertRaises(ValueError):
            motion.resolve(self.plan,dict(self.p,rows=2),self.words)
        self.words[1]["start"] = 250
        (self.base/"词.json").write_text(json.dumps(self.words))
        with self.assertRaisesRegex(ValueError,"时间"):
            motion.words_for(self.plan,self.base)

    def test_landscape_areas(self):
        self.plan.update(size=[320,180],zone=[.85,.95],aspect="16:9")
        self.p.pop("heads")
        self.p["safe"]={1:[.60,.10,.35,.8],20:[.65,.15,.30,.8],39:[.60,.10,.30,.8]}
        _,zones=layers.validate(self.plan,self.base)
        self.assertEqual(zones["demo"],(27,153,208,288))
        self.assertEqual(motion.timing(self.plan,self.p,self.base)["zone"],[.85,.95])
        with self.assertRaises(ValueError):
            layers.validate(dict(self.plan,aspect="4:3"),self.base)
        self.p["safe"][20]=[0,.1,.15,.6]
        with self.assertRaisesRegex(ValueError,"安全宽度"):
            layers.validate(self.plan,self.base)
        self.p["safe"].pop(20)
        with self.assertRaisesRegex(ValueError,"首中末"):
            layers.validate(self.plan,self.base)
        stream=dict(width=320,height=180)
        self.assertTrue(layers.canvas_matches(stream,[320,180]))
        self.assertFalse(layers.canvas_matches(dict(stream,tags={"rotate":"90"}),[320,180]))
        self.assertFalse(layers.canvas_matches(dict(stream,sample_aspect_ratio="4:3"),[320,180]))

    def test_landscape_type(self):
        tool=ROOT/"skills/liang-koubo-effects/scripts/check_type.py"
        for width in ("1920","1440"):
            cmd=[sys.executable,"-B",tool,"--width",width,"--height","1080","--body","48","--key","60"]
            self.assertIn("16.00 px",subprocess.check_output(cmd,text=True))
            self.assertEqual(subprocess.run(cmd+["--preview","360"],capture_output=True).returncode,1)

    @unittest.skipUnless(MEDIA,"需 Pillow 和 FFmpeg")
    def test_side_sticker_pixels_and_caption_band(self):
        from PIL import Image
        self.plan.update(size=[240,180],zone=[.85,.95])
        self.p.pop("heads")
        self.p["safe"]={i:[.5,.1,.4,.6] for i in (1,20,39)}
        box=layers.validate(self.plan,self.base)[1]["demo"]
        self.assertEqual(box,(18,126,120,216))
        cues=motion.resolve(self.plan,self.p,self.words)
        def position(x):
            for key in ("art","stroke"):
                im=Image.new("RGBA",(240,180))
                im.paste("red",(x,45,x+20,60))
                im.save(self.base/cues[0][key])
        path=self.base/cues[0]["art"]
        position(120)
        self.assertTrue(next(layers.segment(self.plan,self.p,box,path)))
        self.assertTrue(motion.Shot(self.plan,self.p,box,self.base,cues).frame(6).getbbox())
        position(119)
        with self.assertRaisesRegex(ValueError,"左右边缘"):
            next(layers.segment(self.plan,self.p,box,path))
        with self.assertRaisesRegex(ValueError,"安全区"):
            motion.Shot(self.plan,self.p,box,self.base,cues).frame(6)
        self.screenshot()
        self.plan.update(size=[180,320],zone=[.66,.8])
        with self.assertRaisesRegex(ValueError,"字幕带"):
            motion.resolve(self.plan,self.p,self.words)

    def test_external_timing(self):
        del self.p["recipe"]
        for cue in self.cues:
            del cue["art"], cue["stroke"]
        self.cues[1]["show"] = 20
        expected = dict(id="demo",fps="30000/1001",size=[180,320],start=1,length=39,
                        cues=[dict(self.cues[0],show=3,done=5),dict(self.cues[1],show=19,done=21)])
        self.assertEqual(motion.timing(self.plan,self.p,self.base),expected)
        spec = self.base/"独立渲染.json"
        spec.write_text(json.dumps(self.plan))
        cmd = [sys.executable,"-B",TOOLS/"motion.py","--plan",spec,"--id","demo"]
        self.assertEqual(json.loads(subprocess.check_output(cmd,timeout=10)),expected)
        self.assertEqual({p.name for p in self.base.iterdir()},{spec.name,"词.json"})

    @unittest.skipUnless(MEDIA,"需要 FFmpeg")
    def test_external_only_rebuild_affected_shot(self):
        (self.base/"主轨").write_bytes(b"same source")
        p=dict(id="scene",kind="shot",a=1,b=40,role="解释",content="先问",
               asset="单镜.mp4",cues=[dict(self.cues[0])])
        self.plan.update(stage="cutaways",parts=[p])
        cmd=[sys.executable,"-B",TOOLS/"layers.py",self.base/"方案.json"]
        subprocess.run(layers.FF+["-f","lavfi","-i","color=teal:s=180x320:r=30000/1001",
                      "-frames:v","39","-c:v","libx264",self.base/p["asset"]],check=True)
        def run(action,ok=True):
            (self.base/"方案.json").write_text(json.dumps(self.plan))
            (self.base/"词.json").write_text(json.dumps(self.words))
            r=subprocess.run(cmd+[action,"--id","scene"],capture_output=True,text=True,timeout=15)
            self.assertEqual(r.returncode==0,ok,r.stderr)
        run("build")
        self.words.append(dict(text="另",start=1340,end=1370))
        run("verify")
        run("build")
        self.words[0]["start"]+=50
        run("verify",False)
        run("build",False)

    @unittest.skipUnless(MEDIA,"需 FFmpeg")
    def test_motion_alpha_ramp_roundtrip(self):
        from unittest.mock import patch
        raw=b"".join(bytes([n,120,92,50]) for n in range(256))*32
        movie=self.base/"所有透明度.mov"
        with patch.dict(os.environ,LIANG_KOUBO_ALPHA="ffmpeg"):
            layers.encode(movie,dict(size=[256,32],fps=30),[raw],1)
            decoded,=layers.decoded(movie,[256,32],1)
            self.assertEqual(decoded[::4],raw[::4])

    def test_only_text_and_real_evidence_stay_flat(self):
        self.assertEqual(set(motion.RECIPES),{"line","ring","swap","focus","mark"})
        for old in ("meter","pair","route","cause","stack","paper"):
            with self.subTest(old=old), self.assertRaisesRegex(ValueError,"未知动效"):
                motion.resolve(dict(self.plan,stage="cutaways"),dict(self.p,recipe=old),self.words)

    def test_art_required(self):
        for recipe in ("line","ring","swap"):
            for missing in ("art","stroke"):
                cues = [dict(c) for c in self.cues]
                del cues[1][missing]
                part = dict(self.p,recipe=recipe,cues=cues)
                with self.subTest(recipe=recipe, missing=missing):
                    if recipe == "swap" and missing == "stroke":
                        del cues[0]["stroke"]
                        self.assertEqual(len(motion.resolve(self.plan,part,self.words)),2)
                    else:
                        with self.assertRaises(ValueError):
                            motion.resolve(self.plan,part,self.words)
        for recipe in ("focus","mark"):
            part = dict(self.p,recipe=recipe,kind="shot")
            with self.subTest(recipe=recipe), self.assertRaisesRegex(ValueError,"底图"):
                motion.resolve(dict(self.plan,stage="cutaways"),part,self.words)
        out = self.base/"gallery.html"
        result = subprocess.run([sys.executable,"-B",TOOLS/"motion.py","--out",out],
                                capture_output=True,timeout=10)
        self.assertNotEqual(result.returncode,0)
        self.assertFalse(out.exists())

    def art(self,overlay):
        from PIL import Image, ImageDraw
        for i,cue in enumerate(self.cues):
            base = Image.new("RGBA",(180,320))
            y = 38 if overlay else 262
            x = 36+i*42
            ImageDraw.Draw(base).polygon([(x,y),(x+26,y-2),(x+30,y+18),(x+1,y+14)],"#52bec9")
            base.save(self.base/cue["art"])
            if overlay:
                stroke = Image.new("RGBA",base.size)
                ImageDraw.Draw(stroke).line([(x,y+17),(x+6,y+21),(x+30,y+20)],"#ead94a",3)
                stroke.save(self.base/cue["stroke"])

    def screenshot(self):
        from PIL import Image
        self.art(False)
        plate = Image.linear_gradient("L").resize((180,320)).convert("RGB")
        plate.save(self.base/"plate.png")
        im = Image.new("RGB",(180,154),"white")
        im.paste("#ff0000",(120,96,146,116))
        im.save(self.base/"示意.png")
        self.cues[0]["rect"] = [.1,.12,.23,.15]
        self.cues[1]["rect"] = [.65,.60,.2,.2]
        self.plan["stage"] = "cutaways"
        for c in self.cues:
            del c["stroke"]
        self.p.update(kind="shot",role="解释",recipe="mark",image="示意.png",plate="plate.png",window=[0,.2,1,.48],
                      asset="证据.mp4",redacted=True)
        del self.p["output"]

    @unittest.skipUnless(MEDIA,"需 Pillow")
    def test_empty_or_wrong_art(self):
        from PIL import Image
        self.art(True)
        def reject(zone):
            cues = motion.resolve(self.plan,self.p,self.words)
            with self.assertRaises(ValueError):
                shot = motion.Shot(self.plan,self.p,zone,self.base,cues)
                shot.frame(6)
        for key in ("art","stroke"):
            path = self.base/self.cues[0][key]
            original = path.read_bytes()
            for size in ((180,320),(179,320)):
                with self.subTest(key=key,size=size):
                    image = Image.new("RGBA",size)
                    if size[0] != 180:
                        image.paste("blue",(52,45,58,49))
                    image.save(path)
                    reject((15,78))
            path.write_bytes(original)
        reject((15,30))
        self.screenshot()
        Image.new("RGB",(180,320),"white").save(self.base/"plate.png")
        reject(None)

    @unittest.skipUnless(MEDIA,"需 Pillow")
    def test_hide_future_answer(self):
        self.screenshot()
        for missing in ("plate","window","redacted"):
            p = dict(self.p)
            del p[missing]
            with self.subTest(missing=missing), self.assertRaises(ValueError):
                motion.resolve(self.plan,p,self.words)
        for recipe in ("mark","focus"):
            with self.subTest(recipe=recipe):
                self.p["recipe"] = recipe
                cues = motion.resolve(self.plan,self.p,self.words)
                shot = motion.Shot(self.plan,self.p,None,self.base,cues)
                def red(frame):
                    return shot.frame(frame).getcolors(maxcolors=180*320)
                # Check random access too. Seeking back from the answer must hide it again.
                for frame,visible in [(22,True),(18,False),(4,False)]:
                    self.assertEqual(any(pixel[:3]==(255,0,0) for _,pixel in red(frame)),visible)

    @unittest.skipUnless(MEDIA,"需 Pillow")
    def test_never_reveal_hidden_screenshot_rgb(self):
        from PIL import Image
        self.screenshot()
        Image.new("RGBA",(180,154),(255,0,0,0)).save(self.base/self.p["image"])
        with self.assertRaisesRegex(ValueError,"透明"):
            motion.Shot(self.plan,self.p,None,self.base,motion.resolve(self.plan,self.p,self.words))

    @unittest.skipUnless(MEDIA,"需 macOS 原生编码器和 FFmpeg")
    def test_build_verify_protect_and_invalidate(self):
        (self.base/"主轨").write_bytes(b"input")
        for overlay in (True,False):
            if overlay:
                self.art(True)
            else:
                self.screenshot()
            spec = self.base/(self.plan["stage"]+".json")
            target = self.base/self.p["output" if overlay else "asset"]
            def run(action, error=None):
                spec.write_text(json.dumps(self.plan))
                args = ["--id","demo"] if action=="build" else []
                r = subprocess.run([sys.executable,"-B",TOOLS/"layers.py",spec,action,*args],
                                   text=True,capture_output=True,timeout=90)
                self.assertEqual(r.returncode == 0, error is None, r.stderr)
                if error:
                    self.assertIn(error,r.stderr)
            run("build")
            run("verify")
            checksum = layers.digest(target)
            run("build","保护")
            self.assertEqual(layers.digest(target),checksum)
            frames = list(layers.decoded(target,self.plan["size"],39))
            if overlay:
                self.assertFalse(any(frames[2][::4]))
                self.assertTrue(any(frames[3][::4]))
            else:
                # The red probe must stay hidden until the second keyword.
                offset = 4*(170*180+132)
                for f,visible in ((18,False),(22,True)):
                    _,r,g,b = frames[f-1][offset:offset+4]
                    self.assertEqual(r-max(g,b)>100,visible)
            path = self.base/self.cues[0]["art"]
            content = path.read_bytes()
            path.write_bytes((self.base/self.cues[1]["art"]).read_bytes())
            run("verify","过期")
            path.write_bytes(content)
            run("verify")
            self.words[1]["start"] += 1
            (self.base/"词.json").write_text(json.dumps(self.words))
            run("verify","过期")


if __name__=="__main__":
    unittest.main()
