"""本地素材检索、遮挡、权限与过期检查。--media 增测 FFmpeg + macOS Vision。"""
from contextlib import chdir
from argparse import Namespace
import hashlib
import inspect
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
sys.path.insert(0, str(ROOT/'skills/liang-koubo-cutaways/scripts'))
import footage as f
import frame_scan

MEDIA = '--media' in sys.argv
if MEDIA:
    sys.argv.remove('--media')


def run(*cmd, code=0):
    result = subprocess.run([sys.executable, '-B', str(f.HERE), *cmd], text=True, capture_output=True)
    if result.returncode != code:
        raise AssertionError(result.stderr + result.stdout)
    return json.loads(result.stdout) if result.stdout else result.stderr


class TestFootage(unittest.TestCase):
    def test_display_rotation(self):
        info = dict(width=1440,height=1080,sample_aspect_ratio='4:3',duration='1',tags={'rotate':'90'})
        with patch.object(frame_scan,'PROBE','ffprobe'), patch.object(frame_scan.subprocess,'check_output',
                side_effect=lambda cmd:json.dumps(dict(streams=[info]))):
            self.assertEqual(frame_scan.info(f.HERE),(1.,1080,1920))
            info.update(side_data_list=[dict(rotation=-180)])
            self.assertEqual(frame_scan.info(f.HERE),(1.,1920,1080))
            info['side_data_list'][0]['rotation']=90.5
            with self.assertRaisesRegex(ValueError,'旋转角'):
                frame_scan.info(f.HERE)

    def test_one_index_three_aspects(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            src=Path('素材.mp4').resolve()
            src.write_bytes(b'placeholder')
            idx=Path('index.json')
            samples=[dict(t=.5,faces=[[.08,.3,.15,.3]])]
            clip=dict(path=str(src),size=[1920,1080],duration=1,sha256=f.digest(src),
                      shots=[dict(start=0,end=1,quality=[],samples=samples)])
            idx.write_text(json.dumps(dict(format=f.FORMAT,clips=[clip],notes=None,method=f.method(False))))
            original=idx.read_bytes()
            for ratio,crop,risk in [('16:9',[0,0,1,1],''),('4:3',[.125,0,.75,1],'切脸'),
                                    ('9:16',[175/512,0,81/256,1],'裁掉脸')]:
                hit,=run('search',idx,'--aspect',ratio,'--preview','画幅.html')
                self.assertEqual(hit['crop'],crop)
                self.assertEqual(hit['aspect'],ratio)
                self.assertEqual([s for s in hit['issues'] if '脸' in s],['0.50s '+risk] if risk else [])
                self.assertIn(ratio,Path('画幅.html').read_text())
            self.assertEqual(idx.read_bytes(),original)

    def test_faces(self):
        args = Namespace(video=Path('clip.mp4'), start=0., end=1., fps='2',
                         crop=[.3,0,.4,1], avoid=[[0,0,1,.2]])
        rows = [{'t':0.,'faces':[[.4,.4,.1,.1]]}, {'t':.5,'faces':[[.24,.1,.1,.3]]}]
        with patch.object(frame_scan,'info',return_value=(1., 1920, 1080)), patch.object(frame_scan,'samples',return_value=rows):
            result = frame_scan.faces(args)
            self.assertEqual(result['status'], 'risk')
            self.assertEqual(len(result['issues']), 2)
            rows[1] = {'t':.5,'faces':[]}
            self.assertEqual(frame_scan.faces(args)['status'], 'unknown')
            rows[1] = {'t':.5,'faces':[[.4,.6,.2,.2]]}
            self.assertEqual(frame_scan.faces(args)['status'], 'sampled')
        self.assertEqual(run('faces','不存在.mp4',code=2)['status'],'unknown')

    def test_proof(self):
        shot = dict(start=0,end=2,quality=[],samples=[dict(t=.2, ocr='报销单', labels=['document'])])
        clip = dict(path='1.mov', sha256='', crop=[.3,0,.4,1])
        note = dict(source='原始操作', rights='本期已获公开许可')
        part = dict(start=0,end=1,role='举证',verified=True,box=[.25,.2,.2,.4])
        def find(): return f.candidate(clip,shot,note,part,['报销单'],'举证')
        self.assertIsNone(find())
        part['proof'] = '仅证明出现字段'
        self.assertIn('切主体',find()['issues'])
        part['verified'] = False
        self.assertIsNone(find())
        part.update(verified=True, role='演示')
        self.assertIsNone(find())
        part.update(role='举证',start=.8)
        self.assertIsNone(find())  # 区间外的识别词不能冒充举证。

    def test_chinese_keywords(self):
        def find(kw, label, path="本地/一条.mov"):
            clip = dict(path=path, sha256="", crop=[0,0,1,1])
            shot = dict(start=0, end=1, quality=[], samples=[dict(t=.3, labels=[label])])
            return f.candidate(clip, shot, {}, {}, [kw], None)
        for query, label in [("星空","sky"), ("蜡烛","candle"), ("纸箱","box"),
                             ("玩手机","phone"), ("玩手机","cell_phone"), ("玩手机","screen")]:
            with self.subTest(label=label):
                hit = find(query,label)
                self.assertTrue(hit and any("标签" in s for s in hit["reasons"]), hit)
                self.assertIn("未核", " ".join(hit["issues"]))
        self.assertIsNone(find("纸箱","boxing"))
        self.assertIsNone(find("玩手机","sunscreen"))
        for name in ("内卷","AI替代人","认知战"):
            a = find(name, "street", f"/片库/{name}/子目录/演讲.mov")
            b = find(name, "street", f"/片库/{name}演讲.mov")
            self.assertGreater(a["score"], b["score"])
            self.assertIn("文件夹", a["reasons"][0])
            self.assertIn("文件名", b["reasons"][0])

    def test_complete_system_dictionary(self):
        data=json.loads(f.ALIASES.read_text(encoding="utf8"))
        labels=data["labels"]
        self.assertEqual(len(labels),1303)
        self.assertEqual(hashlib.sha256("\n".join(sorted(labels)).encode()).hexdigest(),
                         "5b6b42f4eb32889cfe92aa564f72a5ec79fd204a9fa77e8b2db016b5c3d33e96")
        for tag,words in labels.items():
            self.assertTrue(isinstance(words,list) and words,tag)
            for word in words:
                self.assertRegex(word,r"[一-鿿]",tag)
                self.assertNotRegex(word,r"[\ufffd?\x00-\x1f]|锟斤拷|Ã|Â",tag)
            self.assertIn(f.normalized(tag),f.vocabulary()[f.normalized(words[0])])
            self.assertTrue(f.match([words[0]], Path("Q.mov"), "", [tag], "")[0],tag)
        self.assertTrue(all(k in labels and set(v)<=labels.keys() for k,v in data["children"].items()))

    def test_chinese_parents_and_specific_labels(self):
        def hit(term,tag):
            return f.match([term],Path("库/素材.mov"),"",[tag],"")[0]>0
        for term,tag in [("动物","dog"),("动物","cat"),("车","car"),("车","truck"),
                         ("人","people"),("人","adult"),("成年人","adult"),("小孩","child"),
                         ("桌子","table"),("窗户","window"),("雪","snow"),("西装","suit"),
                         ("植物","plant"),("汽车","car"),("汽车","truck"),("键盘","computer_keyboard"),
                         ("键盘","keyboard"),("汽车","suv"),("轿车","limousine"),
                         ("车","semi_truck"),("动物","corgi"),("植物","rose"),("人","baby")]:
            self.assertTrue(hit(term,tag),(term,tag))
        for term,tag in [("猫","dog"),("轿车","truck"),("汽车","carpet"),("人","plant"),
                         ("人","adult_cat"),("成年人","adult_cat"),("轿车","engine_vehicle"),
                         ("轿车","suv"),("汽车","car_seat"),("人","stuffed_animals")]:
            self.assertFalse(hit(term,tag),(term,tag))

    def test_spoken_names_and_partial_chinese(self):
        lookup = {"键盘":"keypad", "喇叭":"megaphone", "玻璃":"raw_glass", "木板":"wood_processed",
                  "军人":"military_uniform", "卫衣":"hoodie", "手写":"handwriting", "演讲":"podium",
                  "屏幕":"computer_monitor", "礼帽":"fedora", "标志":"sign",
                  "外套":"jacket", "灯":"light lamp", "木头":"wood_processed", "云":"cloudy",
                  "夜景":"night_sky", "晚上":"night_sky", "海边":"ocean", "冰":"frozen",
                  "士兵":"military_uniform", "唱歌":"singer", "舞台":"performance", "画":"painting",
                  "油画":"painting", "漫画":"illustrations", "布":"textile",
                  "箱子":"cardboard_box carton luggage", "墙":"brick", "砖墙":"brick", "电线":"cord",
                  "笔记":"handwriting", "流程图":"diagram", "年轻人":"teen", "手提包":"purse", "旅行箱":"luggage"}
        def hit(q,tag):
            return bool(f.match([q],Path("x.mov"),"",[tag],"")[0])
        for q,tags in lookup.items():
            for tag in tags.split():
                with self.subTest(q=q,tag=tag): self.assertTrue(hit(q,tag))
        for q,tag in (("军","military_uniform"),("键","keypad"),("喇叭","daffodil"),
                      ("汽车","car_seat"),("汽车","engine_vehicle"),("成年人","adult_cat"),("笔记","laptop")):
            self.assertFalse(hit(q,tag),(q,tag))

    def test_unrelated_compounds_in_filenames_and_ocr(self):
        for q,other in (("成年人","成年猫"),("成年人","adult_cat"),("汽车","汽车座椅"),
                        ("汽车","car_seat"),("喇叭","喇叭水仙"),("键","键盘")):
            with self.subTest(query=q,other=other):
                path=Path(other)/f"看看_{other}.mov"
                self.assertFalse(f.match([q],path,other,[],other)[0])
                self.assertTrue(f.match([q],path,other,[],other+" 和 "+q)[0])
                self.assertTrue(f.match([other],path,"",[],"")[0])

    def test_index_version_tracks_analysis_only(self):
        # 改了切镜或采样算法就增加版本，并登记新算法。检索和说明改动不参与。
        code="".join(inspect.getsource(fn) for fn in (f.segments,f.analyze))
        body="\n".join(s.rstrip() for s in code.splitlines() if s.strip() and not s.lstrip().startswith("#"))
        self.assertEqual((f.INDEX_VERSION,hashlib.sha256(body.encode()).hexdigest()),
                         ("shots-1","04f2ea0484c01888e2eaf5c55497400bdfa156492d908d43433593889ba586d6"))
        with patch.object(f,"digest",side_effect=lambda p:p.name):
            self.assertEqual(f.method(False),"shots-1:screen_privacy.py:frame_scan.py:vision.js")
            self.assertTrue(f.method(True).endswith(":off"))

    def test_index_reuse_stat_and_legacy_redaction(self):
        with tempfile.TemporaryDirectory() as d:
            # 建索引存的是真实路径。Mac 的临时目录是链接，不展开就对不上。
            src,idx=Path(d).resolve()/"原片.mp4",Path(d).resolve()/"索引.json"
            src.write_bytes(b"abc")
            item=dict(path=str(src),sha256=f.digest(src),crop=[0,0,1,1],duration=1,
                      shots=[dict(start=0,end=1,quality=[],samples=[dict(t=.2,labels=["lamp"],ocr="demo@example.org")])])
            old="dd203d498881bb8296794f3f6515ec7dbf691360ce35bd2e1e66d0fd44f19cde:"+f.method(False).split(":",2)[-1]
            idx.write_text(json.dumps(dict(format=f.FORMAT,clips=[item],notes=None,method=old)))
            params=Namespace(index=idx,inputs=[src],no_vision=False,notes=None,refresh=False,
                             limit=5,query=["灯"],role=None,preview=None)
            before=idx.read_bytes()
            self.assertNotIn("example.org",f.search(params)[0]["ocr"])
            self.assertEqual(idx.read_bytes(),before)
            with patch.object(f,"analyze",side_effect=AssertionError("不该重跑识图")):
                f.build(params)
                with patch.object(f,"digest",wraps=f.digest) as hashes:
                    self.assertTrue(f.search(params))
                    self.assertNotIn((src,),[c.args for c in hashes.call_args_list])
                    t=src.stat().st_mtime_ns+2_000_000_000
                    os.utime(src,ns=(t,t))
                    self.assertTrue(f.search(params))
                    hashes.assert_any_call(src)
                f.build(params)
            self.assertNotIn("example.org",idx.read_text())
            src.write_bytes(b"xyz")
            os.utime(src,ns=(t+1000000000,)*2)
            with self.assertRaisesRegex(ValueError,"换源"): f.search(params)
            src.write_bytes(b"xyz!")
            os.utime(src,ns=(t,t))
            with self.assertRaisesRegex(ValueError,"换源"): f.search(params)
            with patch.object(f,"INDEX_VERSION","shots-2"),self.assertRaisesRegex(ValueError,"重新索引"):
                f.search(params)

    def test_suggestions_and_folder_first(self):
        with tempfile.TemporaryDirectory() as tmp, chdir(tmp):
            clips = []
            for name in ("内卷/片段.mp4", "厨房/内卷.mp4", "外景/别的.mp4"):
                p = Path(name).resolve()
                p.parent.mkdir()
                p.write_bytes(b"simulated")
                shots = [dict(start=0,end=1,quality=[],samples=[dict(t=.2,labels=["candle","phone"])])]
                clips.append(dict(path=str(p), sha256=f.digest(p), duration=1, shots=shots, crop=[0,0,1,1]))
            index = Path("idx.json")
            index.write_text(json.dumps(dict(format=f.FORMAT, clips=clips, notes=None,
                                              method=f.method(False))), encoding="utf8")
            self.assertIn("/内卷/", run("search",index,"内卷")[0]["path"])
            bad = subprocess.run([sys.executable,"-B",f.HERE,"search",index,"蜡竹"],
                                 capture_output=True,text=True,check=True)
            self.assertEqual(json.loads(bad.stdout), [])
            self.assertIn("candle", bad.stderr)

    def test_sensitive_scan_offline(self):
        for value in ("Alice@sample.org","13812345678","/home/example/工作","Bearer examplesecret",
                      "110101199001010010"):
            self.assertNotIn(value, f.redact(value))

    @unittest.skipUnless(MEDIA, '启用 --media')
    def test_local(self):
        base = Path(os.getenv("KOUBO_TEST_DIR", ROOT/"制作过程/临时"))/"footage"
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(dir=base) as tmp, chdir(tmp):
            src = Path('练习.mp4')
            subprocess.run([*f.FF, '-f','lavfi','-i','color=black:s=320x180:d=1:r=25',
                '-f','lavfi','-i','color=white:s=320x180:d=1:r=25',
                '-filter_complex','[0:v][1:v]concat=n=2:v=1:a=0','-c:v','libx264',str(src)], check=True)
            index = '索引.json'
            Path("._练习.mp4").write_bytes(b"apple metadata")
            self.assertEqual(run('index',index,'.')[0]['shots'],2)
            self.assertTrue(any('整体偏暗' in s['issues'] for s in run('search',index)))
            self.assertEqual(run('search',index,'练习','--role','演示'),[])
            note = [dict(path=str(src),sha256=f.digest(src),source='自制',rights='可用作演示',
                         shots=[dict(start=.1,end=.9,role='演示',verified=True,scene='办公室',
                                     action='比对',keywords=['<工单>'])])]
            file = Path('标注.json')
            file.write_text(json.dumps(note), encoding='utf-8')
            run('index',index,src,'--notes',file)
            hits = run('search',index,'比对','--role','演示','--preview','预览.html')
            self.assertEqual((hits[0]['start'],hits[0]['end']),(.1,.9))
            self.assertIn('&lt;工单&gt;',Path('预览.html').read_text(encoding='utf-8'))
            empty = run('faces',src,'--fps','2',code=2)
            self.assertEqual(empty['status'],'unknown')
            self.assertEqual(len(empty['samples']),4)
            file.write_text('[]',encoding='utf-8')
            self.assertIn('标注有变',run('search',index,code=2))
            file.write_text(json.dumps(note),encoding='utf-8')
            src.write_bytes(b'replaced')
            self.assertIn('换源',run('search',index,code=2))


if __name__ == '__main__':
    unittest.main()
