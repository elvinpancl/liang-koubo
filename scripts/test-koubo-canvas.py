"""横竖屏共用流程的画幅、字幕和真实媒体检查。测试只在临时目录创建素材。"""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
TOOLS = ROOT/"skills/liang-koubo/scripts"
sys.path.insert(0, str(TOOLS))
sys.path.insert(0, str(ROOT/"skills/liang-koubo-captions/scripts"))
from media_tools import ffmpeg
import canvas
import check_draft
import check_srt
import check_timeline
import frame_scan

SRT = "1\n00:00:00,000 --> 00:00:01,000\n单行字幕"
MEDIA = "--media" in sys.argv
if MEDIA:
    sys.argv.remove("--media")


def caption_draft(w,h,ty,size=15):
    material = dict(id="a", font_name="示例字体",font_size=size,alignment=1,letter_spacing=0,
                    text_color="#ffffff",shadow_color="#000000", has_shadow=True,shadow_alpha=.9,
                    shadow_angle=-45,shadow_distance=5,shadow_smoothing=.19,
                    content=json.dumps(dict(text="单行字幕",styles=[dict(size=size,font=dict(path="Example.ttf"))])))
    clip = dict(scale=dict(x=1,y=1),transform=dict(x=0,y=ty))
    segment = dict(target_timerange=dict(start=0,duration=1000000), material_id="a",clip=clip)
    return dict(canvas_config=dict(width=w,height=h),materials=dict(texts=[material]),
                tracks=[dict(name="口播字幕",type="text",segments=[segment])])


class Canvas(unittest.TestCase):
    def test_sources(self):
        for w,h,ratio in ((1920,1080,"16:9"),(1440,1080,"4:3"),(1444,1080,"4:3"),
                          (1920,1439,"4:3"),(1080,1920,"9:16"),(3840,2160,"16:9")):
            layout = canvas.choose([[w,h]],aspect=ratio if w>h else None)
            self.assertEqual((layout['aspect'],layout['size']),(ratio,[w,h]))
            self.assertEqual(layout["reframe"],[])
        self.assertEqual(canvas.choose([],aspect="4:3")["caption_px"]["height"],70)
        self.assertEqual(canvas.choose([],aspect="4:3",center_y=965/1080)["caption_px"]["y"],965)
        self.assertEqual(canvas.choose([],aspect="16:9")["caption_px"]["y"],990)

    def test_landscape_needs_a_decision(self):
        for sources in ([[1920,1080]],[[1440,1080]],[[1920,1080],[1440,1080]],[[2048,1080]]):
            result=canvas.choose(sources)
            self.assertEqual(result["status"],"pending")
            self.assertEqual(result["choices"],["4:3","16:9"])
            self.assertEqual(result["recommended"],"4:3")
            for field in ("aspect","size","zone","caption_px","crop_start"):
                self.assertNotIn(field,result)
            with self.assertRaisesRegex(ValueError,"待定"):
                canvas.item_aspect(result)
        main=[[1920,1080],[3840,2160]]
        crop=canvas.choose(main,aspect="4:3")
        self.assertEqual(crop["crop_start"],[dict(source=1,x=240,y=0,width=1440,height=1080),
                                              dict(source=2,x=480,y=0,width=2880,height=2160)])
        self.assertEqual(crop["caption_px"],dict(x=720,y=990,height=70))
        self.assertEqual(canvas.choose(main,size=[1920,1080])["aspect"],"16:9")
        self.assertNotIn("crop_start",canvas.choose(main,aspect="16:9"))
        self.assertEqual(canvas.choose(main,draft={"canvas_config":{"width":1440,"height":1080}})["size"],[1440,1080])

    def test_mixed_and_hand_edits(self):
        mixed = [[1920,1080],[1080,1920]]
        for bad in (mixed,[],[[100,100]],[[0,0]]):
            with self.assertRaises(ValueError):
                canvas.choose(bad)
        self.assertEqual(canvas.choose(mixed,aspect="9:16")["reframe"],[1])
        draft = {"canvas_config":{"width":1920,"height":1440,"ratio":"4:3"}}
        picked = canvas.choose(mixed,draft=draft)
        self.assertEqual(picked["size"],[1920,1440])
        self.assertEqual(picked["reframe"],[1,2])
        with self.assertRaises(ValueError):
            canvas.choose(mixed,draft=draft,aspect="16:9")
        with self.assertRaises(ValueError):
            canvas.choose([],size=[1920,1080],aspect="9:16")
        with self.assertRaises(ValueError):
            canvas.item_aspect(dict(aspect="4:3",size=[1920,1080]))
        self.assertIsNone(canvas.item_aspect({}))

    def test_display_size(self):
        stream = dict(width=1440,height=1080,sample_aspect_ratio="4:3",duration="1")
        def size():
            with patch.object(frame_scan,"PROBE","ffprobe"), patch.object(
                    subprocess,"check_output",return_value=json.dumps(dict(streams=[stream]))):
                return canvas.source_size(Path(__file__))
        self.assertEqual(size(),[1920,1080])
        stream["tags"] = {"rotate":"-90"}
        self.assertEqual(size(),[1080,1920])
        stream["side_data_list"] = [dict(rotation=180)]
        self.assertEqual(size(),[1920,1080])
        stream["side_data_list"] = [dict(rotation=45)]
        with self.assertRaises(ValueError):
            size()

    def test_draft(self):
        for w,cy in ((1920,990),(1440,990)):
            d = caption_draft(w,1080,1-2*cy/1080,9 if w==1440 else 15)
            self.assertFalse(check_draft.compare(d,SRT))
            self.assertTrue(check_draft.compare(d,SRT,font_size=14))
            with self.assertRaises(ValueError):
                check_draft.compare(d,SRT,aspect="9:16")
            wrong = caption_draft(w,1080,-800/1920)
            self.assertTrue(check_draft.compare(wrong,SRT))
            self.assertFalse(check_draft.compare(wrong,SRT,center_y=(1+800/1920)/2))
        self.assertFalse(check_draft.compare(caption_draft(1440,1080,1-2*965/1080),SRT,center_y=965/1080))
        self.assertFalse(check_draft.compare(caption_draft(1080,1920,-800/1920,14),SRT))
        self.assertTrue(check_draft.compare(caption_draft(1080,1920,-800/1920,15),SRT))

    def test_measured_4_3_only(self):
        sample=caption_draft(1440,1080,-900/1080,9)
        self.assertFalse(check_draft.compare(sample,SRT))
        changed=caption_draft(1440,1080,-900/1080,12)
        self.assertIn("字号","".join(check_draft.compare(changed,SRT)))
        self.assertFalse(check_draft.compare(changed,SRT,font_size=12))
        sample["tracks"][0]["segments"][0]["clip"]["scale"]=dict(x=1.2,y=1.2)
        self.assertIn("缩放","".join(check_draft.compare(sample,SRT)))
        for w,h in ((1920,1080),(1920,1440)):
            self.assertFalse(check_draft.compare(caption_draft(w,h,-900/1080,12),SRT))

    def test_native_4_3_panel_fields(self):
        for key, value in (("font_name","Alternate"),("letter_spacing",2),("alignment",2),
                           ("text_color","#ffff00"),("has_shadow",False),("shadow_color","#0000ff"),
                           ("shadow_alpha",.3),("shadow_smoothing",.29),("shadow_distance",3),
                           ("shadow_angle",45)):
            with self.subTest(key=key):
                sample=caption_draft(1440,1080,-900/1080,9)
                sample["materials"]["texts"][0][key]=value
                self.assertIn(key,"".join(check_draft.compare(sample,SRT,font_name="示例字体")))
        for axis, value in (("x",.015),("y",-880/1080)):
            with self.subTest(axis=axis):
                sample=caption_draft(1440,1080,-900/1080,9)
                sample["tracks"][0]["segments"][0]["clip"]["transform"][axis]=value
                self.assertIn(axis.upper(),"".join(check_draft.compare(sample,SRT)))

    def test_project_fonts_and_missing_glyphs(self):
        for w,h,y,size in [(1440,1080,-900/1080,9),(1080,1920,-800/1920,14)]:
            draft=caption_draft(w,h,y,size)
            material=draft["materials"]["texts"][0]
            material["font_name"]="当前所选"
            self.assertFalse(check_draft.compare(draft,SRT,font_name="当前所选",font_file="Example.ttf"))
            self.assertTrue(check_draft.compare(draft,SRT,font_file="Other.otf"))
            self.assertTrue(check_draft.compare(draft,SRT,font_name="另一个字体"))
            self.assertTrue(check_draft.compare(draft,SRT,fallback={"字":"Alternate.ttf"}))
            seg=draft["tracks"][0]["segments"][0]
            draft["tracks"][0]["segments"].append(dict(seg,material_id="b",
                target_timerange=dict(start=1000000,duration=1000000)))
            other=dict(material,id="b",content=material["content"].replace("Example.ttf","Other.ttf"))
            draft["materials"]["texts"].append(other)
            both=SRT+"\n\n2\n00:00:01,000 --> 00:00:02,000\n单行字幕"
            self.assertIn("第 2 条","".join(check_draft.compare(draft,both)))
            other["content"]=material["content"]
            self.assertFalse(check_draft.compare(draft,both))

    def test_native_4_3_font_and_existing_edits(self):
        sample=caption_draft(1440,1080,-.83333331,9)
        mat=sample["materials"]["texts"][0]
        mat.update(font_name="Example",shadow_alpha=.89999998,shadow_smoothing=.189999998)
        self.assertFalse(check_draft.compare(sample,SRT))
        content=json.loads(mat["content"])
        content["styles"][0]["font"]["path"]="Alternate.ttf"
        mat["content"]=json.dumps(content)
        self.assertIn("字体","".join(check_draft.compare(sample,SRT,font_file="Example.ttf")))
        # An unrelated font for the whole line is not a one-character fallback.
        self.assertTrue(check_draft.compare(sample,SRT,font_file="Example.ttf",fallback={"字":"Alternate.ttf"}))
        content["styles"]=[dict(size=9,font=dict(path=font+".ttf"),range=span)
                           for font,span in (("Example",[0,2]),("Alternate",[2,3]),("Example",[3,4]))]
        mat["content"]=json.dumps(content)
        self.assertFalse(check_draft.compare(sample,SRT,fallback={"字":"Alternate.ttf"}))
        for w,h,params in ((1440,1080,{"center_y":965/1080,"font_size":12}),
                           (1920,1080,{}),(1920,1440,{})):
            edited=caption_draft(w,h,1-2*params.get("center_y",990/1080),12)
            edited["materials"]["texts"][0].update(font_name="Alternate",has_shadow=False)
            self.assertFalse(check_draft.compare(edited,SRT,**params))

    @unittest.skipUnless(MEDIA, "需 FFmpeg 及 ffprobe")
    def test_three_exports(self):
        with tempfile.TemporaryDirectory(dir=os.getenv("KOUBO_TEST_DIR")) as tmp:
            root=Path(tmp)
            (root/"制作过程").mkdir()
            script = root/"稿件.md"
            script.write_text("单行字幕")
            items = []
            timeline = root/"制作过程/当前剪辑时间线.json"
            meta=dict(fps=25,speed=1,audio_hz=48000,items=items)
            for idx,(w,h,aspect,cy) in enumerate(((128,72,"16:9",.917),(96,72,"4:3",.894),(72,128,"9:16",.765)),1):
                file=root/f"横竖 {idx}.mp4"
                subprocess.run([ffmpeg(),"-nostdin","-v","error","-f","lavfi","-i",
                    f"color=blue:s={w}x{h}:r=25:d=1","-f","lavfi","-i","sine=sample_rate=48000:duration=1",
                    "-ac","2","-c:a","aac","-c:v","libx264","-colorspace","bt709",file],check=True)
                probe=[sys.executable,"-B",TOOLS/"canvas.py",file]
                if w>h:
                    pending=subprocess.run(probe,capture_output=True)
                    self.assertEqual(pending.returncode,2)
                    self.assertEqual(json.loads(pending.stdout)["status"],"pending")
                    probe+=["--aspect",aspect]
                output = subprocess.check_output(probe)
                self.assertEqual(json.loads(output)["aspect"],aspect)
                clip = dict(text="单行字幕",src=file.name,start=0,end=1000,audio_start=0,audio_end=1000,
                            frame=0,frames=25,at=0,until=1000)
                items.append(dict(aspect=aspect,size=[w,h],frames=25,script=script.name,video=file.name,
                                  script_sha256=hashlib.sha256(script.read_bytes()).hexdigest(),clips=[clip]))
                timeline.write_text(json.dumps(meta))
                ocr = root/"字幕.json"
                ocr.write_text(json.dumps([dict(ms=500,items=[dict(t="单行字幕",x=.3,y=cy-.025,w=.4,h=.05)])]))
                self.assertFalse(check_srt.check(SRT,"实画",ocr=ocr,project=root,item=idx))
                cmd = [sys.executable,"-B",ROOT/"skills/liang-koubo-export/scripts/audit_export.py",
                       file,"--project",root,"--item",str(idx)]
                report=json.loads(subprocess.check_output(cmd))
                self.assertEqual(report["media"]["aspect"],aspect)
                self.assertFalse(report["issues"]+report["errors"])
            self.assertFalse(check_timeline.check(root,verify_video=True))
            items[2].update(aspect="16:9",size=[128,72])
            timeline.write_text(json.dumps(meta))
            self.assertTrue(check_timeline.check(root,verify_video=True))
            fault=subprocess.run(cmd,capture_output=True)
            self.assertEqual(fault.returncode,1)
            self.assertIn("实际尺寸",fault.stdout.decode())


if __name__=="__main__":
    unittest.main()
