"""Local workbench regression. --browser adds isolated, offline Playwright round-trip."""
import importlib.util
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/"skills/liang-koubo/scripts"
sys.path.insert(0,str(TOOLS))
sys.dont_write_bytecode = True
import review

BROWSER = "--browser" in sys.argv
if BROWSER:
    sys.argv.remove("--browser")


class Workbench(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        work = Path(os.environ.get("KOUBO_TEST_DIR",ROOT/"制作过程/临时"))
        work.mkdir(exist_ok=True,parents=True)
        temp = tempfile.TemporaryDirectory(prefix="审核 测试 ",dir=work)
        cls.addClassCleanup(temp.cleanup)
        cls.base=Path(temp.name)
        cls.movies=[]
        for name,size,rate,vf in [
                ("竖屏 #1 %.mp4","216x384","30","null"),
                ("同名 & 16-9.mp4","448x252","60000/1001","null"),
                ("四比三.mp4","320x240","25","select=not(mod(n\\,3))+between(n\\,23\\,60)")]:
            path=cls.base/name
            subprocess.run([*review.FF,"-f","lavfi","-i",f"testsrc2=size={size}:r={rate}:duration=4",
                            "-vf",vf,"-vsync","vfr","-threads","2","-c:v","libx264","-pix_fmt","yuv420p",
                            "-movflags","+faststart",path],check=True)
            cls.movies.append(path)

    def setUp(self):
        tmp=tempfile.TemporaryDirectory(dir=self.base)
        self.addCleanup(tmp.cleanup)
        self.work=Path(tmp.name)
        self.board=self.work/"审核工作台.html"
        self.movie=self.work/self.movies[0].name
        shutil.copyfile(self.movies[0],self.movie)
        self.sub=self.work/"字幕.srt"
        self.sub.write_text("1\n00:00:00,000 --> 00:00:01,200\n第一句\n\n"
                            "2\n00:00:01,200 --> 00:00:02,500\n第二句\n\n"
                            "3\n00:00:02,501 --> 00:00:03,900\n</script>测试\n",encoding="utf8")

    def write(self,name,obj):
        path=self.work/name
        path.write_text(json.dumps(obj,ensure_ascii=False),encoding="utf8")
        return path

    def cli(self,*args,failure=None,timeout=40):
        p=subprocess.run([sys.executable,"-B",review.__file__,*args],cwd=self.work,
                         text=True,capture_output=True,timeout=timeout,
                         env={**os.environ,"HOME":str(self.work)})
        if failure:
            self.assertNotEqual(p.returncode,0,p.stdout)
            self.assertNotIn("Traceback",p.stderr)
            self.assertIn(failure,p.stderr)
        else:
            self.assertEqual(p.returncode,0,p.stderr)
            return json.loads(p.stdout)

    def build(self,*args,stage="cutaways",**kw):
        return self.cli("build",self.movie,"--stage",stage,"--no-strip",*args,**kw)

    def note(self):
        m=review.load_page(self.board)
        c=m["clips"][0]
        return dict(schema=review.VERSION,review=m["id"],media=[x["sha256"] for x in m["clips"]],
                    stage=m["stage"],notes=[dict(id="N001",clip=1,kind="人声",status="open",
                    a=3,b=10,frame=5,startUs=c["pts"][3],endUs=c["pts"][10],atUs=c["pts"][5],
                    shapes=[dict(type="rect",color=review.COLORS[0],points=[[.2,.2],[.8,.7]])],
                    text="这几个字慢一点")])

    def with_sound(self,seconds=4):
        movie=self.work/f"停顿 {seconds}.mp4"
        subprocess.run([*review.FF,"-i",self.movie,"-f","lavfi","-i",
                        f"sine=frequency=730:sample_rate=48000:duration={seconds}",
                        "-af","volume=0:enable='between(t,1,2)'","-map","0:v","-map","1:a",
                        "-c:v","copy","-c:a","aac",movie],check=True)
        return movie

    def pause_reports(self,movie):
        tl=self.write("时间线.json",dict(fps=30,speed=1,items=[dict(frames=120,clips=[
            dict(frame=0,audio_start=0),dict(frame=60,audio_start=2000)])]))
        def run(name,*args):
            out=subprocess.check_output([sys.executable,"-B",TOOLS/"pauses.py",movie,*args],cwd=self.work)
            return self.write(name+".json",json.loads(out))
        return run("剪前","--fps","30"),run("剪后","--post",tl,"--item","1")

    def test_pause_reports_and_frames(self):
        movie=self.with_sound()
        before,after=self.pause_reports(movie)
        doc=json.loads(before.read_text())
        self.assertEqual(len(doc["candidates"]),1)
        a,b=doc["candidates"][0]["frames"]
        self.cli("build",movie,"--stage","cut","--report",f"1={before}","--report",f"1={after}")
        clip=review.load_page(self.board)["clips"][0]
        remaining,proposal,edit=clip["cues"]
        self.assertTrue(29<=remaining["frame"]<=32)
        self.assertEqual((proposal["frame"],proposal["end"]),(a,clip["pts"][b]))
        self.assertEqual(edit["frame"],60)
        self.assertIn("拼接",edit["label"])
        self.assertTrue(all(c["type"]=="气口" for c in clip["cues"]))
        self.build("--replace","--report",f"1={after}",failure="另一条视频")
        row=doc["candidates"][0]
        row["frames"]=[a,125]
        with self.assertRaisesRegex(ValueError,"气口帧号越界"):
            review.marks(self.write("错时.json",doc),movie,clip)
        row.update(frames=None,pause_ms=None,listen_only=["保护区"])
        self.assertIn("保护区",review.marks(self.write("只听.json",doc),movie,clip)[0]["label"])

    def test_tail_mismatch_rejected_before_replace(self):
        self.cli("build",self.with_sound(4.1),"--stage","sound")
        before=self.board.read_bytes()
        for extra in (4.25,4.7):
            self.cli("build",self.with_sound(extra),"--stage","sound","--replace",failure="仅多余静音可截去")
            self.assertEqual(self.board.read_bytes(),before)

    def test_same_batch_pts_and_escaped_content(self):
        result=self.cli("build",self.movie,*self.movies[1:],"--stage","captions","--srt",f"2={self.sub}",
                        "--title","</script><img src=xx>","--name","1=测试竖屏")
        data=review.load_page(self.board)
        a,b,c=data["clips"]
        self.assertEqual([i["frames"] for i in result["clips"]],[120,240,59])
        self.assertFalse(b["variable"])
        self.assertEqual(b["fps"],"60000/1001")
        self.assertEqual(b["cues"][1]["frame"],72)
        self.assertEqual(b["pts"][72],1201200)
        self.assertTrue(c["variable"])
        self.assertEqual(c["pts"][1],120000)
        self.assertEqual(c["size"],[320,240])
        self.assertEqual(a["name"],"测试竖屏")
        self.assertTrue(all(x["strip"] for x in data["clips"]))
        raw=self.board.read_text(encoding="utf8")
        self.assertNotIn("</script><img",raw)
        self.assertNotIn("</script>测试",raw)
        self.assertNotIn(str(self.base),raw)
        self.assertIn("%23",a["src"])
        self.assertEqual(self.cli("read",self.board,"--notes",self.write("导出.json",self.note()))["total"],1)

    def test_timecode_uses_nominal_rate_and_preserves_frame_positions(self):
        for rate,n,code in [("60000/1001",5930,"00:01:38:50"),("60000/1001",18442,"00:05:07:22"),
                            ("30000/1001",108000,"01:00:00:00"),("24000/1001",23,"00:00:00:23"),
                            ("25",25,"00:00:01:00"),("120",119,"00:00:00:119")]:
            self.assertEqual(review.timecode(dict(fps=rate,variable=False),n),code)
        vfr=review.timing(self.movies[2])
        codes=[review.timecode(vfr,n) for n in range(len(vfr["pts"]))]
        self.assertEqual(len(set(codes)),len(codes))
        self.assertEqual(codes[1],"00:00:00:01")
        self.assertEqual(codes[10],"00:00:01:00")

    def test_cues_from_cut_layer_export_and_mix(self):
        docs=[dict(movie=str(self.movie),fps="30",frames=120,points=[dict(frame=10,kind="拼接")],
                   issues=[dict(frame=1,issue="回听")]),
              dict(stage="overlay",fps="30",frames=120,parts=[dict(id="H1",a=2,b=17,content="要点")]),
              dict(movie=str(self.movie),media=dict(frames=120,fps="30"),points=[dict(frame=2,label="落点")]),
              dict(inputs=dict(mix=str(self.movie)),events=[dict(at_ms=166.7,label="提示音")],issues=[])]
        args=[]
        for i,doc in enumerate(docs):
            args.extend(["--report","1="+str(self.write(f"点{i}.json",doc))])
        self.build(*args,"--offset","1=900")
        doc=review.load_page(self.board)
        self.assertEqual([c["frame"] for c in doc["clips"][0]["cues"]],[1,2,2,5,10])
        payload=self.note()
        n=self.cli("read",self.board,"--notes",self.write("notes.json",payload))["notes"][0]
        self.assertEqual(n["timeline"],dict(a=903,b=910,frame=905))
        self.assertEqual(n["cues"],["要点","提示音"])
        self.assertEqual(n["shapes"][0]["bounds"],[43,77,172,268])

    def test_stale_and_protected_paths(self):
        self.board.write_text("已有用户文件",encoding="utf8")
        self.build(failure="入口已存在")
        self.build("--replace",failure="不是工作台")
        self.assertEqual(self.board.read_text(encoding="utf8"),"已有用户文件")
        page=self.work/"工作台.html"
        self.build("--out",page)
        self.board=page
        original=self.write("反馈.json",self.note())
        self.build("--out",page,"--replace",stage="sound")
        old=self.cli("read",page,"--notes",original)
        self.assertTrue(old["historical"] and old["requires_relocation"])
        wrong=dict(self.note(),review="0"*24)
        self.cli("read",page,"--notes",self.write("其他.json",wrong),failure="其他阶段或视频版本")
        self.build("--out",page,"--replace")
        self.movie.write_bytes(self.movies[1].read_bytes())
        self.cli("read",page,"--notes",original,failure="版本已变")

    def test_previous_notes_with_overwritten_video_and_legacy_page(self):
        self.build("--srt","1="+str(self.sub),"--offset","1=400")
        old=review.load_page(self.board)
        # Simulate the original page, before revision numbers and history were added.
        del old["history"],old["revision"]
        encoded=json.dumps(old).replace("<",r"\u003c")
        self.board.write_text(review.MANIFEST+encoded+"</script>",encoding="utf8")
        bundle=self.note()
        self.write(f'口播批注-{old["id"]}-1000000000001.json',bundle)
        shutil.copyfile(self.movies[2],self.movie)
        self.assertEqual(self.build("--replace")["revision"],2)
        self.assertEqual(self.build("--replace")["revision"],2)
        self.build("--replace","--title","终审")
        new=review.load_page(self.board)
        self.assertEqual([v["revision"] for v in new["history"]],[2,1])
        self.assertFalse(any("strip" in c for v in new["history"] for c in v["clips"]))
        result=self.cli("read",self.board,"--frames","图")
        self.assertEqual((result["revision"],result["current_revision"]),(1,3))
        self.assertIn("重新定位",result["warning"])
        row=result["notes"][0]
        self.assertEqual((row["frame"],row["timeline"]["frame"],row["cues"]),(5,405,["第一句"]))
        self.assertIsNone(row["video"])
        self.assertNotIn("image",row)
        self.assertFalse((self.work/"图").exists())
        self.assertIn("未从新版取图",row["warning"])
        self.assertEqual(row["shapes"][0]["bounds"],[43,77,172,268])
        bundle["media"][0]=new["clips"][0]["sha256"]
        self.cli("read",self.board,"--notes",self.write("异片.json",bundle),failure="视频标识不一致")

    def test_old_or_unrelated_downloads_are_ignored(self):
        self.build()
        payload=self.note()
        prefix="口播批注-"+payload["review"]+"-"
        self.write("口播批注-others-1234567891234.json",payload)
        self.cli("read",self.board,failure="尚未找到本版")
        self.write(prefix+"1000000000001.json",payload)
        payload["notes"][0]["status"]="resolved"
        new=self.write(prefix+"1000000000002.json",payload)
        self.assertEqual(self.cli("read",self.board)["unresolved"],0)
        self.assertEqual(self.cli("read",self.board)["notes"],[])
        self.assertEqual(self.cli("read",self.board,"--all")["source"],str(new))
        self.write(prefix+"1000000000002 (1).json",{})
        self.cli("read",self.board,failure="同次导出")

    def test_invalid_replies_cannot_write_frames(self):
        self.build()
        for key,value,msg in [("a",-2,"越界"),("b",5,"越界"),("frame",3.0,"越界"),
                              ("atUs",100,"时间"),("status","closed","状态"),("clip",2,"视频不存在"),
                              ("id","../notes","标识"),
                              ("shapes",[dict(type="pen",color="#ffffff",points=[[0,1],[2,1]])],"坐标")]:
            payload=self.note()
            payload["notes"][0][key]=value
            with self.subTest(key=key):
                self.cli("read",self.board,"--notes",self.write("test.json",payload),"--frames","图",failure=msg)
                self.assertFalse((self.work/"图").exists())
        payload=self.note()
        payload["notes"]*=2
        self.cli("read",self.board,"--notes",self.write("test.json",payload),failure="编号重复")

    def test_invalid_positions_and_media(self):
        wrong=self.write("异版.json",dict(movie=str(self.movies[1]),points=[]))
        self.build("--report",f"1={wrong}",failure="另一条")
        self.write(wrong.name,dict(frames=119,points=[]))
        self.build("--report",f"1={wrong}",failure="帧数不符")
        self.write(wrong.name,dict(points=[dict(frame=120,label="越界")]))
        self.build("--report",f"1={wrong}",failure="帧号越界")
        self.build("--srt","2="+str(self.sub),failure="序号")
        self.cli("build",self.movies[2],"--stage","cut","--offset","1=9",failure="恒定帧率")

    @unittest.skipUnless(importlib.util.find_spec("PIL"),"Pillow needed for annotated stills")
    def test_stills_are_exact_and_independent(self):
        from PIL import Image
        self.build()
        payload=self.note()
        ref=payload["notes"][0]
        payload["notes"].extend([dict(ref,id="N002",shapes=[]),dict(ref,id="N003",frame=9,atUs=300000,shapes=[])])
        f=self.write("反馈.json",payload)
        rows=self.cli("read",self.board,"--notes",f,"--frames","图")["notes"]
        marked,dry,other=[Image.open(n["image"]).convert("RGB") for n in rows]
        self.assertEqual(marked.size,(216,384))
        self.assertEqual(marked.getpixel((70,77)),(255,96,74))
        self.assertNotEqual(marked.tobytes(),dry.tobytes())
        self.assertNotEqual(dry.tobytes(),other.tobytes())
        raw=subprocess.check_output([*review.FF,"-i",self.movie,"-vf","select=eq(n\\,5)","-frames:v","1",
                                     "-pix_fmt","rgb24","-f","rawvideo","-"])
        self.assertEqual(raw,dry.tobytes())
        self.cli("read",self.board,"--notes",f,"--frames","图",failure="不能覆盖")

    @unittest.skipUnless(BROWSER,"--browser needs installed Playwright")
    def test_round_trip_browser(self):
        # Opening the installed asset must never redirect to another project.
        checkout=self.work/"liang-koubo"
        entry=checkout/"skills/liang-koubo/assets/review/index.html"
        entry.parent.mkdir(parents=True)
        shutil.copyfile(review.ASSETS/"index.html",entry)
        self.board=checkout/"审核工作台.html"
        self.cli("build",self.movie,*self.movies[1:],"--stage","captions","--srt","2="+str(self.sub),
                 "--out",self.board)
        js=Path(__file__).with_suffix(".cjs")
        res=subprocess.run(["node",js,self.board,entry],text=True,capture_output=True,timeout=90)
        self.assertEqual(res.returncode,0,res.stderr+res.stdout)
        notes=self.cli("read",self.board,"--all","--frames",self.work/"回读")["notes"]
        self.assertEqual([(n["clip"],n["frame"]) for n in notes],[(1,30),(2,72),(3,11)])
        self.assertEqual([s["type"] for s in notes[0]["shapes"]],["ellipse","rect","arrow","pen"])
        self.assertEqual([notes[0]["a"],notes[0]["b"]],[28,39])
        self.assertAlmostEqual(notes[0]["shapes"][0]["pixels"][0][0],43,delta=2)
        self.assertEqual(notes[1]["cues"],["第二句"])
        self.assertEqual(notes[2]["status"],"resolved")
        self.assertEqual(self.cli("read",self.board)["unresolved"],2)

    @unittest.skipUnless(BROWSER,"--browser needs installed Playwright")
    def test_timeline_browser(self):
        self.cli("build",self.movie,self.movies[1],"--stage","cut")
        js=Path(__file__).with_suffix(".cjs")
        res=subprocess.run(["node",js,self.board,"--timeline"],text=True,capture_output=True,timeout=80)
        self.assertEqual(res.returncode,0,res.stderr+res.stdout)
        rows=self.cli("read",self.board,"--all")["notes"]
        self.assertEqual([(n["id"],n["clip"],n["text"],n["frame"],n["timecode"]) for n in rows],
                         [("N001",1,"开头",14,"00:00:00:14"),("N002",1,"片尾改动",92,"00:00:03:02"),
                          ("N003",1,"最后一句",105,"00:00:03:15"),("N004",2,"另一条",72,"00:00:01:12")])
        self.assertEqual([n["id"] for n in self.cli("read",self.board)["notes"]],["N002","N003","N004"])

    @unittest.skipUnless(BROWSER,"--browser needs installed Playwright")
    def test_recovery_browser(self):
        movie=self.with_sound()
        before,after=self.pause_reports(movie)
        proposal=json.loads(before.read_text())["candidates"][0]["frames"][0]
        first=self.cli("build",movie,self.movies[1],"--stage","cut","--report","1="+str(before),
                       "--report","1="+str(after),"--srt","1="+str(self.sub),"--no-strip")
        page1=self.work/"old.html"
        shutil.copyfile(self.board,page1)
        second=self.cli("build",self.movies[2],self.movie,"--stage","cut","--replace","--no-strip")
        page2=self.work/"new.html"
        shutil.copyfile(self.board,page2)
        self.cli("build",self.movie,"--stage","cut","--replace","--no-strip")
        page3=self.work/"third.html"
        shutil.copyfile(self.board,page3)
        shutil.copyfile(page1,self.board)
        js=Path(__file__).with_suffix(".cjs")
        res=subprocess.run(["node",js,self.board,"--history",page2,page3,str(proposal)],
                           text=True,capture_output=True,timeout=75,cwd=self.work)
        self.assertEqual(res.returncode,0,res.stderr+res.stdout)
        def result(version):
            src,=self.work.glob("口播批注-"+version["review"]+"-*.json")
            return self.cli("read",self.board,"--notes",src,"--frames",self.work/version["review"])
        prev=result(first)
        self.assertTrue(prev["historical"])
        self.assertIn("旧版 V1",prev["warning"])
        self.assertEqual([r["frame"] for r in prev["notes"]],[proposal,72])
        self.assertEqual(prev["notes"][0]["shapes"][0]["type"],"ellipse")
        self.assertIn("第一句",prev["notes"][0]["cues"])
        self.assertTrue(all(Path(r["image"]).exists() for r in prev["notes"]))
        draft=result(second)["notes"][0]
        self.assertEqual((draft["draft"],draft["frame"],draft["text"]),(True,17,"先别切走"))


if __name__=="__main__":
    unittest.main()
