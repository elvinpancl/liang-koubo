"""第 5 步实物镜头。--media 在 macOS 编译场景，所有素材在临时目录内制造。"""
import argparse
from copy import deepcopy
import contextlib
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import wave

sys.dont_write_bytecode = True
HOME = Path(__file__).resolve().parents[1]/"skills/liang-koubo-cutaways/assets/physical"
sys.path.insert(0, str(HOME))
import render
import plan

MEDIA = "--media" in sys.argv
if MEDIA:
    sys.argv.remove("--media")


def dump(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf8")
    return path


def make(part="摆件", **kw):
    return dict(id="A", scene=part, length=16, camera=[[0,[0,1.5,0],-6,10,16,6.7]],
                cues=[dict(show=3,done=13)], stills=[1,8,15], **kw)


def props(name, x=0, **kw):
    return dict(object=name, at=[x,0,0], **kw)


def account(mode="ratio", states=None, places=0):
    return dict(mode=mode, states=states or [["1","4"],["3","4"]], places=places, basis="构造的测试数据")


class Project(unittest.TestCase):
    def setUp(self):
        area = tempfile.TemporaryDirectory(prefix="单镜 拍摄「小样」")
        self.addCleanup(area.cleanup)
        self.base = Path(area.name)
        self.opts = argparse.Namespace(file=self.base/"方案.json", original=False, plan=None, id=None,
                                       timing=None, check=False, report=self.base/"字高.tsv", backend="cpu",
                                       audio=None, out_dir=None)
        self.cfg = dict(fps=20,size=[360,640],zone=[.72,.81],lift=.1,minimum=16,samples=1,
                        font="PingFangSC-Semibold",palette={},labels=[],audio={"file":"原声.wav"},
                        outputs=dict(silent="成片.mp4",preview="试看.mp4",sheet="拼图.jpg"),shots=[make(props=[props("desk")])])

    def build(self):
        dump(self.opts.file,self.cfg)
        return plan.compile_plan(self.opts)

    def execute(self):
        dump(self.opts.file,self.cfg)
        with contextlib.redirect_stdout(io.StringIO()):
            render.render(self.opts)


class Checks(Project):
    def test_landscape_uses_requested_framing_without_overwriting_tuned_camera(self):
        self.cfg.update(size=[1440,1080],aspect="4:3",zone=[.87,.96])
        shot=make("换牌",faces=["原来","现在"],lift=.053)
        self.cfg["shots"]=[shot]
        for mode,wide,keep in [(None,False,True),("manual",False,True),("layout",True,True),("auto",True,False)]:
            with self.subTest(mode=mode):
                if mode:
                    shot["framing"]=mode
                _,_,cfg,settings,shots=self.build()
                entry=shots[0]
                self.assertEqual(settings["zone"],[.87,.96])
                self.assertEqual(entry["lift"],.053)
                self.assertEqual("wide" in entry,wide)
                self.assertEqual(entry["camera"]==shot["camera"],keep)
        self.opts.aspect="16:9"
        with self.assertRaisesRegex(ValueError,"画幅冲突"):
            self.build()

    def test_action_contracts(self):
        for shot, why in [
            (make("连锁",links=["环"]*6),"最多 5 环.*拆成两镜"),
            (make("拆层",layers=[{"text":"层"}]*5),"最多 4 层.*拆成两镜"),
            (make("项目核算",stack=dict(books=6,level=2)),"最多 5 册.*拆成两镜"),
            (make("连锁",links=["先","后"],stop=0),"stop"),
            (make("连锁",links=["先","后"],stop=3),"stop"),
            (make("换牌",faces=["先","后","再来"]),"正反"),
            (make("换牌",faces=["是吗","答案"],verdict="false"),"布尔值"),
            (make("换牌",faces=["","对"]),"短字"),
            (make("拆层",layers=[{"text":"上"},{"text":"下"}]),"打开"),
            (make("拆层",layers=["资料","规矩"]),"items"),
            (make("拆层",layers=[{"text":"上","items":["folder"]},{"text":"下"}]),"object"),
            (make("实物贴图",surface="paper",media=[{}],highlight={"line":0,"cue":0}),"read"),
            (make("实物贴图",surface="paper",media=[{"read":[{"text":"原话","box":[.1,.2,.55,.1],"in":4}]}],
                  highlight={"line":0,"cue":0}),"一直可见"),
        ]:
            self.cfg["shots"]=[shot]
            with self.subTest(why=why),self.assertRaisesRegex(ValueError,why):
                self.build()

    def test_chain_breaks_are_explicit_or_at_safe_boundaries(self):
        self.cfg["shots"]=[make("连锁",links=["甲\n乙","AI\r\n自己猜","返工"])]
        _,_,_,settings,shots=self.build()
        self.assertEqual([entry["text"] for entry in settings["labels"]],["甲","乙","AI","自己猜","返工"])
        self.assertEqual(shots[0]["lowerSlots"],[1,3,-1])
        for invalid in ("\n需求","需求\n ","需求\n没\n讲清","需求\r没讲清"):
            self.cfg["shots"][0]["links"][1]=invalid
            with self.subTest(invalid=invalid),self.assertRaisesRegex(ValueError,"第 2 环.*换行"):
                self.build()
        for text in ("AI 自己猜","AI自己猜"):
            self.assertEqual(plan.safe_break(text),("AI","自己猜"))
        self.assertEqual(plan.safe_break("客户 信以为真"),("客户","信以为真"))
        self.assertEqual(plan.safe_break("使用AI"),("使用","AI"))
        for text in ("需求没讲清","客户信以为真","123万元","GPT-6"):
            self.assertIsNone(plan.safe_break(text))

    def test_numbers(self):
        labels = []
        f = plan.arithmetic(account("difference",[["2.3","1.9"]],1),labels)
        self.assertEqual([x["text"] for x in labels],["-0.4","1.9 − 2.3"])
        self.assertEqual(f[0]["slot"],0)
        self.assertEqual(plan.arithmetic(account("ratio",[["1","3"]],2),[])[0]["text"],"≈33.33%")
        for item in (account("difference",[["2.30","3.00"]]),account("ratio",[["1","0"]]),
                     account("values",[[4]]),account("ratio",[["7","3"]]),dict(account(),basis="")):
            with self.subTest(item=item),self.assertRaises(ValueError):
                plan.arithmetic(item,[])

    def test_read_actual_motion_table(self):
        self.cfg["shots"] = [make("翻牌", account=account()),dict(make(),id="B",scene="无关镜头")]
        self.opts.id = "A"
        word = dict(start=133,end=267,text="差")
        dump(self.base/"词.json",[word])
        part = dict(a=2,b=17,id="A",cues=[dict(word=0,quote="差",label="翻牌",done=6,read_ms=300)])
        whole = dict(fps=20,size=[360,640],frames=20,stage="cutaways",words="词.json",parts=[part])
        self.opts.plan = dump(self.base/"全片.json",whole)
        data = self.build()[-1][0]
        self.assertEqual((data["start"],data["length"],data["cues"][0]["show"],data["cues"][0]["done"]),(2,15,1,4))
        result = subprocess.check_output([sys.executable,plan.motion.__file__,"--plan",self.opts.plan,"--id","A"])
        self.opts.plan = None
        self.opts.timing = dump(self.base/"帧表.json",json.loads(result))
        self.assertEqual(self.build()[-1][0]["cues"],data["cues"])
        self.opts.timing = dump(self.opts.timing,dict(json.loads(result),zone=[.84,.95]))
        with self.assertRaisesRegex(ValueError,"字幕带"):
            self.build()
        self.opts.timing = dump(self.opts.timing,dict(json.loads(result),fps="30"))
        with self.assertRaisesRegex(ValueError,"帧率"):
            self.build()

    def test_reject_bad_path_or_cue(self):
        for bad in (dict(cues=[dict(show=0,done=17)]),dict(camera=[]),dict(props=[]),dict(props=[props("desk",scale=[1,0,1])]),
                    dict(props=[props("stamp",track=True)]),dict(compare={}),dict(scene="翻牌"),
                    dict(scene="翻牌",account=account(states=[["3","4"]])),
                    dict(scene="实物贴图",surface="phone",media=[dict(read=[dict(box=[0,0,1.1,.6],text="字")])] )):
            with self.subTest(bad=bad),self.assertRaises(ValueError):
                self.cfg["shots"] = [dict(make(),**bad)]
                self.build()

    def test_locks(self):
        for name in ("成片.mp4","试看.mp4","拼图.jpg","字高.tsv"):
            dest=self.base/name
            dest.write_bytes(b"keep")
            with self.assertRaisesRegex(ValueError,"已有文件"):
                self.execute()
            self.assertEqual(dest.read_bytes(),b"keep")
            dest.rename(self.base/("旧"+name))
        (self.base/"成片.mp4").symlink_to("失效链接")
        with self.assertRaisesRegex(ValueError,"已有文件"):
            self.execute()
        self.assertFalse((self.base/"失效链接").exists())

    def test_sample_boundaries(self):
        self.opts.file=HOME/"样例.json"
        self.opts.original=True
        root,rate,cfg,settings,shots=plan.compile_plan(self.opts)
        self.assertEqual([p["length"] for p in shots],[558,360])
        self.assertEqual([p["start"] for p in shots],[0,558])
        self.assertTrue(all(p["lift"]==0 for p in shots))
        self.assertLess((HOME/"认可样片.jpg").stat().st_size,300000)
        self.assertEqual({p["scene"] for p in shots},{"装订","团队接入"})

    def test_second_example_and_voice_tail(self):
        self.opts.file=HOME/"征收环节.json"
        root,rate,cfg,_,shots=plan.compile_plan(self.opts)
        self.assertEqual([s["scene"] for s in shots],["征收环节"])
        shot=shots[0]
        self.assertEqual(shot["length"],613)
        self.assertEqual(shot["length"],cfg["shots"][0]["length"])
        self.assertLess(max(shot["stills"]),shot["length"])
        self.assertGreaterEqual(shot["length"]-shot["cues"][-1]["done"],24)
        self.assertLess((HOME/"征收环节.jpg").stat().st_size,200000)
        audio=cfg["audio"]
        self.assertFalse(Path(audio["file"]).is_absolute())
        self.assertLess(audio["cuts"][-1][1],181230)
        self.assertLess(abs(sum(b-a for a,b in audio["cuts"])-1000*shot["length"]/rate),1)

    def test_stack_example(self):
        self.opts.file=HOME/"项目核算.json"
        _,rate,cfg,_,shots=plan.compile_plan(self.opts)
        self.assertEqual([(s["scene"],s["length"],rate) for s in shots],[("项目核算",504,60)])
        self.assertLess(max(shots[0]["stills"]),504)
        self.assertGreaterEqual(504-shots[0]["cues"][-1]["done"],24)
        self.assertLess((HOME/"项目核算.jpg").stat().st_size,200000)
        self.assertFalse(Path(cfg["audio"]["file"]).is_absolute())
        self.cfg=cfg
        for stack in (dict(books=5,level=5),dict(books=6,level=3),dict(books=4,level=3),dict(books=5,level=2.5),None):
            with self.subTest(stack=stack),self.assertRaises(ValueError):
                self.cfg["shots"][0]["stack"]=stack
                if stack is None:
                    self.cfg["shots"][0].pop("stack")
                self.opts.file=self.base/"方案.json"
                self.build()


@unittest.skipUnless(MEDIA,"加 --media 编译与回读实际视频")
class Movies(Project):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory(prefix="镜头编译 ")
        cls.addClassCleanup(tmp.cleanup)
        original=render.compiler
        built={}
        def real_build(header,folder):
            if header not in built:
                cache=Path(tmp.name)/str(len(built))
                cache.mkdir()
                built[header]=original(header,cache)
            return built[header]
        use=patch.object(render,"compiler",real_build)
        use.start()
        cls.addClassCleanup(use.stop)

    def setUp(self):
        super().setUp()
        with wave.open(str(self.base/"原声.wav"),"wb") as sound:
            sound.setparams((1,2,48000,0,"NONE","none"))
            sound.writeframes((b"\x00\x38"+bytes(9598))*70)

    def lines(self):
        return [s.split("\t") for s in self.opts.report.read_text().splitlines()]

    def check_phone(self,name,total):
        self.opts.file=HOME/(name+".json")
        self.opts.report=self.base/(name+".tsv")
        self.opts.check=True
        with contextlib.redirect_stdout(io.StringIO()):
            render.render(self.opts)
        rows=self.lines()
        self.assertEqual(len(rows),total)
        seen={}
        for row in rows:
            self.assertEqual(row[3],"0")
            for field in row[4:]:
                _,px,_,_,why,show,_,text=field.split(",",7)
                if show=="1":
                    self.assertGreaterEqual(float(px),16)
                if why=="ok" and show=="1":
                    seen.setdefault(json.loads(text),set()).add(int(row[1]))
        if name=="样例":
            labels=plan.entries(json.loads(self.opts.file.read_text())["labels"])
            self.assertTrue(labels[29]["required"])
            self.assertEqual(labels[24]["text"],labels[29]["text"])
            # 第四行两格的左票都要看清票名，票号不能顶到字面。
            for i in (103,379):
                marks=[s.split(",",7) for s in rows[i][4:]]
                title,number=(next(p for p in marks if p[0]==key) for key in ("4","22"))
                self.assertEqual([title[4],number[4]],["ok","ok"])
                self.assertGreaterEqual((float(number[2])-float(title[3]))*640,float(title[1])/2)
            self.assertTrue(set(range(477))<=seen["已报销"])
            self.assertTrue(set(range(558))<=seen["实操经验"])
            self.assertTrue(set(range(185,360))<=seen["已核对"])
        elif name=="项目核算":
            self.assertTrue(set(range(400,504))<=seen["项目款"]&seen["成本"])
            self.assertTrue(set(range(414,504))<=seen["亏"])
            self.assertTrue(all(seen[word] for word in ("人力","时间","物力","精力","重做")))
        else:
            self.assertIn("收税",seen)
            self.assertTrue(set(range(588,613))<=seen["已征"])

    def test_phone_tickets(self):
        self.check_phone("样例",918)

    def test_phone_levy(self):
        self.check_phone("征收环节",613)

    def test_phone_stack(self):
        self.check_phone("项目核算",504)

    def test_action_sheet_bill_row(self):
        # 直接对成图验三格。左右对应已认可的成本和亏牌，中格要能看到正在落下的钱。
        def crop(name,x,y):
            return subprocess.check_output(plan.FF+["-i",HOME/name,"-vf",f"crop=360:460:{x}:{y},scale=90:115",
                                                    "-pix_fmt","gray","-f","rawvideo","-"])
        picture=plan.probe(HOME/"动作一览.jpg")[0]
        w,h=picture["width"],picture["height"]
        self.assertGreater(h,4500)
        row=[crop("动作一览.jpg",w-1124+370*i,h-512) for i in range(3)]
        for i,frame in [(0,1),(2,5)]:
            ref=crop("项目核算.jpg",0,640*frame+10)
            self.assertLess(sum(abs(x-y) for x,y in zip(row[i],ref))/len(ref),5)
        mid=row[1]
        def light(y):
            return sum(mid[y*90+33:y*90+70])/37
        self.assertGreater(min(light(38),light(72)),light(51)+35)

    def frames(self):
        raw=subprocess.check_output(plan.FF+["-i",self.base/"成片.mp4","-pix_fmt","rgb24","-f","rawvideo","-"])
        size=360*640*3
        return [raw[i:i+size] for i in range(0,len(raw),size)]

    def test_no_invented_digits_and_three_outputs(self):
        self.cfg["shots"] = [make("翻牌",account=account()),dict(make("翻牌",account=account("difference")),id="B")]
        self.execute()
        a,b=[plan.probe(self.base/name) for name in ("成片.mp4","试看.mp4")]
        self.assertEqual([x["codec_type"] for x in a],["video"])
        self.assertEqual([x["codec_type"] for x in b],["video","audio"])
        self.assertEqual(int(a[0]["nb_frames"]),32)
        self.assertEqual(plan.probe(self.base/"拼图.jpg")[0]["width"],360)
        self.assertEqual(len(self.lines()),32)
        hidden=0
        for part,t,_,bad,*glyphs in self.lines():
            self.assertEqual(bad,"0")
            ids=[int(g.split(",")[0]) for g in glyphs]
            start=0 if part=="A" else 4
            expected=start+(2 if int(t)>=8 else 0)
            if not ids:
                hidden+=1
                self.assertTrue(3<int(t)<13)
            else:
                self.assertCountEqual(ids,[expected,expected+1])
                self.assertTrue(all(float(g.split(",")[1])>=16 for g in glyphs))
        self.assertGreater(hidden,0)
        self.assertNotEqual(self.frames()[0],self.frames()[15])

    def test_board_only(self):
        self.opts.board=True
        self.cfg.pop("audio")
        self.cfg["shots"]=[make("翻牌",account=account())]
        self.execute()
        self.assertEqual([row[1] for row in self.lines()],["1","8","15"])
        self.assertEqual(plan.probe(self.base/"拼图.jpg")[0]["height"],3*640)
        self.assertFalse(list(self.base.glob("*.mp4")))

    def test_landscape_camera_and_caption_clearance(self):
        self.opts.silent=True
        self.cfg.pop("audio")
        shot=make("翻牌",account=account(),framing="auto")
        self.cfg.update(shots=[shot],zone=[.84,.95],lift=.06)
        for w in (640,480):
            with self.subTest(width=w):
                self.cfg["size"]=[w,360]
                self.cfg["aspect"]="16:9" if w==640 else "4:3"
                folder=self.base/str(w)
                self.opts.out_dir=folder
                self.opts.report=self.base/f"{w}.tsv"
                self.execute()
                movie=plan.probe(folder/"成片.mp4")[0]
                panel=plan.probe(folder/"拼图.jpg")[0]
                self.assertEqual((movie["width"],movie["height"]),(w,360))
                self.assertEqual((panel["width"],panel["height"]),(w,3*360))
                self.assertEqual(len(self.lines()),16)
                self.assertTrue(all(float(row[2])<=.84 and row[3]=="0" for row in self.lines()))
                self.assertIn("25%",self.lines()[0][-1])
                self.assertIn("75%",self.lines()[-1][-1])
                self.assertTrue(all(float(g.split(",")[1])>=16 and ",ok,1," in g
                                    for row in self.lines() for g in row[4:]))

    def check_framing(self,source,aspect,*,safe=False):
        self.opts.file=source
        self.opts.aspect=aspect
        self.opts.report=self.base/(source.stem+aspect.replace(":","")+".tsv")
        self.opts.check=True
        _,_,_,settings,shots=plan.compile_plan(self.opts)
        self.assertEqual(plan.aspect_of(settings["size"]),aspect)
        if aspect!="9:16":
            self.assertEqual(settings["size"],list(plan.SIZES[aspect]))
        log=io.StringIO()
        with contextlib.redirect_stdout(log):
            render.render(self.opts)
        rows=self.lines()
        self.assertNotIn("落定时有实物出画",log.getvalue())
        self.assertEqual(len(rows),sum(s["length"] for s in shots))
        lengths={}
        for s in shots:
            name=s["id"]
            lengths[name]=s["length"]
            self.assertEqual(s.get("wide","9:16"),aspect)
            frames=[r for r in rows if r[0]==name]
            self.assertEqual([int(r[1]) for r in frames],list(range(s["length"])))
            sizes=[]
            for row in frames:
                self.assertLessEqual(float(row[2]),settings["zone"][0])
                self.assertEqual(row[3],"0")
                for field in row[4:]:
                    idx,px,_,_,why,show,_,text=field.split(",",7)
                    if show=="1":
                        self.assertGreaterEqual(float(px),16,text)
                    if settings["labels"][int(idx)].get("required"):
                        self.assertEqual((why,show),("ok","1"),(name,row[1],text))
                        sizes.append(float(px))
            self.assertTrue(sizes,name)
            result=re.search(rf'{name} 落定帧 {s["length"]-1}，主体占字幕带以上 ([\d.]+)%，'
                             r'左留 ([\d.]+)%、右留 ([\d.]+)%，'
                             r'上下 ([\d.]+)%～([\d.]+)%，必读字最小 ([\d.]+) px',log.getvalue())
            self.assertIsNotNone(result,log.getvalue())
            height,left,right,top,bottom,smallest=map(float,result.groups())
            if safe:
                self.assertGreaterEqual(min(left,right),4,(name,left,right))
            self.assertTrue(0<=top<bottom<=settings["zone"][0]*100,(name,top,bottom))
            if aspect!="9:16":
                self.assertTrue(60<=height<=80,(name,height))
                self.assertGreaterEqual(bottom,70,(name,top,bottom))
            self.assertAlmostEqual(smallest,min(sizes),delta=.006)
        return lengths

    def test_landscape_nine_actions_every_frame(self):
        for aspect in ("4:3","16:9"):
            with self.subTest(aspect=aspect):
                lengths={}
                for name in ("动作","样例","征收环节","项目核算"):
                    lengths.update(self.check_framing(HOME/(name+".json"),aspect))
                self.assertEqual(lengths,dict(count=90,compare=90,team=360,archive=558,move=613,
                                              layers=132,chain=96,turn=90,bill=504))

    def test_change_chain_and_layer_counts_every_frame(self):
        data=plan.read(HOME/"动作.json")
        shots={s["id"]:s for s in data["shots"]}
        data["shots"]=[]
        for n,words in enumerate((["没人管","丢单了"],shots["chain"]["links"],
                                  ["没写清","AI 猜","客户信了","返工"],
                                  ["没写清","AI 猜","客户信了","返工","赔钱"]),2):
            s=dict(shots["chain"],id=f"chain{n}",links=words)
            s.pop("camera")
            data["shots"].append(s)
        for n in (2,3,4):
            layers=shots["layers"]["layers"]
            s=dict(shots["layers"],id=f"layers{n}",layers=(layers+layers[:1])[:n])
            s.pop("camera")
            data["shots"].append(s)
        for aspect in ("9:16","4:3","16:9"):
            with self.subTest(aspect=aspect):
                self.check_framing(dump(self.base/"换内容.json",data),aspect,safe=True)
        # 只改条数而保留原机位，口播帧表较短，字幕带按竖屏主轨预留。
        s=dict(shots["layers"],layers=data["shots"][-1]["layers"],length=66,
               cues=[dict(show=7,done=25),dict(show=41,done=57)],stills=[3,33,60])
        data.update(zone=[.60,.90],size=[1080,1920],shots=[s])
        self.check_framing(dump(self.base/"提前合回.json",data),"9:16",safe=True)

    def test_dense_chain_and_partial_stop(self):
        data=plan.read(HOME/"动作.json")
        s=next(s for s in data["shots"] if s["id"]=="chain")
        s["links"]=["确认\n需求","分派\n任务","收集\n结果","交叉\n核对","复盘\n改进"]
        longer=["提需求\n没讲清","问模型\n靠猜测","拿结果\n就执行","交付后\n才发现","全团队\n忙返工"]
        data["shots"]=[s,dict(s,id="stop",stop=2),dict(s,id="long",links=longer),
                       dict(s,id="short",links=longer[:2])]
        for aspect in ("9:16","4:3","16:9"):
            with self.subTest(aspect=aspect):
                self.check_framing(dump(self.base/"中断.json",data),aspect,safe=True)

    def test_chain_respects_marked_phrases_in_every_frame(self):
        data=plan.read(HOME/"动作.json")
        s=next(s for s in data["shots"] if s["id"]=="chain")
        s["links"]=["需求\n没讲清","AI\n自己猜","客户\n信以为真","全部返工"]
        data["shots"]=[s]
        for aspect in ("9:16","4:3","16:9"):
            with self.subTest(aspect=aspect):
                self.check_framing(dump(self.base/"手标.json",data),aspect,safe=True)
                for row in self.lines():
                    ink={json.loads(field.split(",",7)[7]):float(field.split(",")[1]) for field in row[4:]}
                    self.assertEqual(set(ink),{"需求","没讲清","AI","自己猜","客户","信以为真","全部返工"})
                    for top,bottom in (("需求","没讲清"),("AI","自己猜"),("客户","信以为真")):
                        # 铭牌在透视平面上，上下两行在短边 360 的预览里相差不到一像素。
                        self.assertLess(abs(ink[top]-ink[bottom]),1)

    def test_chain_flags_unmarked_words_before_export(self):
        self.cfg=plan.read(HOME/"动作.json")
        s=next(s for s in self.cfg["shots"] if s["id"]=="chain")
        self.cfg["shots"]=[s]
        s["links"]=["需求没讲清","AI 自己猜","客户信以为真","全部返工"]
        for aspect,mode in (("9:16","check"),("4:3","board"),("4:3","silent")):
            self.opts.aspect=aspect
            self.opts.check,self.opts.board,self.opts.silent=mode=="check",mode=="board",mode=="silent"
            with self.subTest(aspect=aspect,mode=mode),self.assertRaises(ValueError) as err:
                self.execute()
            message=str(err.exception)
            for item in ("第 1 环「需求没讲清」","第 3 环「客户信以为真」",r"需求\n没讲清","改短"):
                self.assertIn(item,message)
            self.assertNotIn("第 2 环",message)
            self.assertFalse(self.opts.report.exists())
            self.assertFalse(list(self.base.glob("*.mp4"))+list(self.base.glob("*.jpg")))
        self.opts.silent=False
        self.check_framing(dump(self.base/"宽屏.json",self.cfg),"16:9",safe=True)
        self.assertEqual(len(self.lines()[0][4:]),4)

    def test_chain_tries_single_line_before_safe_break(self):
        self.cfg=plan.read(HOME/"动作.json")
        s=next(s for s in self.cfg["shots"] if s["id"]=="chain")
        self.cfg["shots"]=[dict(s,id=f"case{i}",links=["确认需求",word,"致电客户","全部返工"])
                           for i,word in enumerate(("AI 自己猜","AI自己猜","自己 猜测"))]
        self.cfg["shots"].append(dict(s,id="fits",links=["AI 猜","写错"]))
        self.opts.check=True
        self.execute()
        rows={r[0]:{json.loads(f.split(",",7)[7]) for f in r[4:]} for r in self.lines()}
        for name in ("case0","case1"):
            self.assertEqual(rows[name],{"确认需求","AI","自己猜","致电客户","全部返工"})
        self.assertEqual(rows["case2"],{"确认需求","自己","猜测","致电客户","全部返工"})
        self.assertIn("AI 猜",rows["fits"])

    def test_chain_identifies_overlong_marked_row(self):
        self.cfg=plan.read(HOME/"动作.json")
        s=next(s for s in self.cfg["shots"] if s["id"]=="chain")
        self.cfg["shots"]=[s]
        s["links"]=["需求\r\n所以全部重新返工了","自己猜","客户","返工"]
        self.opts.aspect="9:16"
        self.opts.check=True
        with self.assertRaisesRegex(ValueError,"第 1 环「需求／所以全部重新返工了」.*调整断点或改短") as err:
            self.execute()
        self.assertNotIn("第 2 环",str(err.exception))

    def test_compare_items_and_long_amounts(self):
        data=plan.read(HOME/"动作.json")
        count,pair=data["shots"][:2]
        data["shots"]=[]
        for n in (2,6):
            s=dict(deepcopy(pair),id=f"compare{n}")
            for items in s["compare"].values():
                del items[n:]
                items.extend(props("papers",x=(i-3)*1.25,count=14) for i in range(4,n))
            data["shots"].append(s)
        for n in (6,12):
            value=account("difference",[["1"*n,"3"*n],["7"*n,"9"*n]])
            data["shots"].append(dict(count,id=f"count{n}",account=dict(value,unit="元")))
        for aspect in ("9:16","4:3","16:9"):
            with self.subTest(aspect=aspect):
                self.check_framing(dump(self.base/"数量.json",data),aspect,safe=True)
                self.assertTrue(any("222222222222元" in r[-1] for r in self.lines() if r[0]=="count12"))

    def test_two_books_keep_the_gauge_and_result(self):
        data=plan.read(HOME/"项目核算.json")
        s,=data["shots"]
        s.update(stack=dict(books=2,level=1),cues=s["cues"][:2]+s["cues"][-4:])
        data["labels"]=data["labels"][:2]+data["labels"][-3:]
        for aspect in ("9:16","4:3","16:9"):
            with self.subTest(aspect=aspect):
                self.check_framing(dump(self.base/"两册.json",data),aspect,safe=True)
                # 两根长立柱本来就能撑满画高，另查横梁上方的结算字是否随账册放大。
                result=[float(field.split(",")[1]) for row in self.lines() for field in row[4:] if "亏" in field]
                self.assertGreaterEqual(min(result),24)

    def test_settled_prop_must_fit_even_without_text(self):
        self.opts.report=None
        shot=make(props=[props("stamp",x=1.45)],space_reason="留出讲解位置",settle=14)
        shot["camera"]=[[0,[0,.6,0],0,10,18,3.8]]
        self.cfg.update(shots=[shot],zone=[.84,.96])
        for w,h in ((360,640),(480,360),(640,360)):
            self.cfg.update(size=[w,h])
            for board in (True,False):
                self.opts.board,self.opts.check=board,not board
                with self.subTest(size=(w,h),board=board),self.assertRaisesRegex(ValueError,"出画.*edge_reason"):
                    self.execute()
                self.assertFalse((self.base/"拼图.jpg").exists())
            shot["edge_reason"]=" "
            with self.assertRaisesRegex(ValueError,"特意贴边"):
                self.build()
            shot["edge_reason"]="只展示印章左侧的压纹"
            self.execute()
            shot.pop("edge_reason")

    def test_close_up_does_not_waive_required_type(self):
        self.cfg=plan.read(HOME/"动作.json")
        s=next(s for s in self.cfg["shots"] if s["id"]=="chain")
        self.cfg["shots"]=[s]
        self.opts.report=None
        self.opts.check=True
        self.opts.aspect="16:9"
        s.update(links=["没写清","AI 猜","客户信了","返工"],framing="layout",
                 camera=plan.read(HOME/"横屏取景.json")["chain"]["16:9"])
        with self.assertRaisesRegex(ValueError,"留边不足 4%"):
            self.execute()
        s["edge_reason"]="特写倒牌相接的位置"
        self.execute()
        s["links"].append("赔钱")
        with self.assertRaisesRegex(ValueError,"必读字.*最多 5 环.*拆成两镜"):
            self.execute()

    def test_landscape_screen_and_paper_every_frame(self):
        data=plan.read(HOME/"贴图.json")
        for s in data["shots"]:
            m=s["media"][0]
            m["redacted"]=True
            subprocess.run(plan.FF+["-f","lavfi","-i","color=white:s=960x540:r=30",
                                    "-frames:v","90" if m["kind"]=="video" else "1",self.base/m["file"]],check=True)
        for aspect in ("4:3","16:9"):
            with self.subTest(aspect=aspect):
                self.assertEqual(self.check_framing(dump(self.base/"贴图.json",data),aspect),
                                 dict(monitor=90,line=90))
        data["shots"]=data["shots"][1:]
        data["shots"][0]["media"][0]["file"]="竖稿.png"
        subprocess.run(plan.FF+["-f","lavfi","-i","color=white:s=960x1440",
                                "-frames:v","1",self.base/"竖稿.png"],check=True)
        for aspect in ("4:3","16:9"):
            with self.subTest(portrait=aspect):
                self.assertEqual(self.check_framing(dump(self.base/"竖稿.json",data),aspect),dict(line=90))

    def test_small_subject_board_check_and_deliberate_space(self):
        shot=self.cfg["shots"][0]
        shot.update(camera=[[0,[0,1,0],0,17,25,20]],settle=14)
        self.cfg.update(size=[480,360],zone=[.84,.97])
        self.opts.board=True
        dump(self.opts.file,self.cfg)
        log=io.StringIO()
        with contextlib.redirect_stdout(log):
            render.render(self.opts)
        self.assertIn("落定帧 14",log.getvalue())
        self.assertIn("主体太小",log.getvalue())
        self.assertEqual(plan.probe(self.base/"拼图.jpg")[0]["height"],4*360)
        self.opts.board=False
        self.opts.check=True
        self.opts.report=None
        with self.assertRaisesRegex(ValueError,"需重排"):
            self.execute()
        shot["space_reason"]=" "
        with self.assertRaisesRegex(ValueError,"特意留空"):
            self.build()
        shot["space_reason"]="给一旁的真人演示留出位置"
        self.execute()
        self.cfg["zone"]=[.2,.72]
        with self.assertRaisesRegex(ValueError,"需重排"):
            self.execute()

    def test_action_guide_all_frames(self):
        self.cfg=plan.read(HOME/"动作.json")
        self.opts.check=True
        self.execute()
        rows=self.lines()
        self.assertEqual(len(rows),sum(s["length"] for s in self.cfg["shots"]))
        self.assertEqual({r[0] for r in rows},{"count","compare","layers","chain","turn"})
        self.assertTrue(all(r[3]=="0" and all(",ok,1," in g and float(g.split(",")[1])>=16
                                           for g in r[4:]) for r in rows))
        self.assertGreaterEqual(plan.probe(HOME/"动作一览.jpg")[0]["width"],3*360)

    def test_silent_sign_switch_no_early_answer(self):
        self.cfg.pop("audio")
        self.cfg["outputs"].pop("preview")
        self.opts.silent=True
        self.cfg["shots"]=[make("换牌",faces=["先招人","先理流程"])]
        self.execute()
        self.assertEqual([s["codec_type"] for s in plan.probe(self.base/"成片.mp4")],["video"])
        self.assertTrue((self.base/"拼图.jpg").is_file())
        labels=[r[4:] for r in self.lines()]
        self.assertIn("先招人",labels[0][0])
        self.assertIn("先理流程",labels[-1][0])
        self.assertEqual(labels[8],[])
        self.assertNotIn("先理流程",str(labels[:8]))
        with self.assertRaisesRegex(ValueError,"受保护"):
            self.execute()

    def test_layers_open_and_return(self):
        shot=make("拆层",layers=[{"text":"资料","items":[props("papers")]},{"text":"规矩"}])
        shot.update(cues=[dict(show=1,done=5),dict(show=10,done=14)],
                    camera=[[0,[0,2.3,0],-4,24,18,6.88]])
        self.cfg["shots"]=[shot]
        self.opts.silent=True
        self.execute()
        rows=self.lines()
        self.assertEqual(rows[0][4:],rows[-1][4:])
        self.assertEqual(rows[0][4],rows[8][4])
        self.assertGreater(float(rows[0][5].split(",")[2])-float(rows[8][5].split(",")[2]),.07)
        self.assertNotEqual(self.frames()[0],self.frames()[8])

    def test_sign_can_reveal_without_judging(self):
        shot=make("换牌",faces=["猜测","结果"])
        shot["camera"]=[[0,[0,1.77,0],0,9,16,6.21]]
        self.cfg["shots"]=[shot,dict(shot,verdict=False,id="neutral")]
        self.opts.silent=True
        self.execute()
        frames=self.frames()
        def red_cross(img):
            return sum(img[i]>100 and img[i]>1.8*img[i+1] for y in range(200,270)
                       for i in range((360*y+50)*3,(360*y+115)*3,3))
        self.assertGreater(red_cross(frames[0]),120)
        self.assertLess(red_cross(frames[16]),15)
        self.assertIn("结果",self.lines()[-1][-1])

    def test_chain_stop_holds_last_upright(self):
        first=make("连锁",links=["没交代","答错","投诉"],stop=2)
        first.update(camera=[[0,[0,1.94,0],0,16,22,9.45]])
        self.cfg["shots"]=[first,dict(first,stop=3,id="B")]
        self.opts.silent=True
        self.execute()
        frames=self.frames()
        def change(x,idx):
            indices=[3*(y*360+u)+k for y in range(188,232) for u in range(x-4,x+4) for k in range(3)]
            return sum(abs(frames[0][i]-frames[idx][i]) for i in indices)/len(indices)
        self.assertGreater(change(34,15),35)
        self.assertGreater(change(123,15),35)
        self.assertLess(change(213,15),10)
        self.assertGreater(change(213,31),35)
        self.assertTrue(all(len(row)==7 for row in self.lines()))

    def test_stroke_tracks_selected_line(self):
        img=self.base/"操作单.png"
        subprocess.run(plan.FF+["-f","lavfi","-i","color=white:s=512x512","-frames:v","1",img],check=True)
        areas=[dict(text="第一行",box=[.25,.14,.5,.12]),dict(text="第二行",box=[.25,.51,.5,.12])]
        shot=make("实物贴图",surface="paper",media=[dict(file=img.name,kind="image",redacted=True,read=areas)],
                  highlight=dict(line=1,cue=0))
        shot.update(camera=[[0,[0,.255,0],0,89,15,5]])
        self.cfg.update(shots=[shot],palette={"AMBER":"ffdf24"})
        self.opts.silent=True
        self.execute()
        frames=self.frames()
        def ink(frame,index):
            # 正俯视下方形原图宽 3.1，笔迹中线在字框下 0.27 个字高，计入纸面中心偏移。
            _,top,_,height=areas[index]["box"]
            y=round(640*(.5-self.cfg["lift"])+(3.1*(top+1.27*height-.5)+.07)*360/shot["camera"][0][-1])
            return sum(frame[i]-frame[i+2]>85 for v in range(y-4,y+5)
                       for i in range(3*(360*v+130),3*(360*v+230),3))
        self.assertLess(ink(frames[0],1),10)
        self.assertLess(ink(frames[-1],0),10)
        self.assertGreater(ink(frames[-1],1),475)
        self.assertTrue(all(len(r)==6 and all(",ok,1," in g for g in r[4:]) for r in self.lines()))

    def test_failure_blocks_export(self):
        self.cfg["shots"]=[make("翻牌",account=account())]
        self.cfg["minimum"]=90
        with self.assertRaisesRegex(ValueError,"需重排"):
            self.execute()
        self.assertFalse(list(self.base.glob("*.mp4")))
        self.assertIn(",small,0,",self.opts.report.read_text())

    def test_compare_with_identical_camera(self):
        a=props("stamp")
        b=props("stamp",colors={"TEAL":"SILVER"})
        p=make(compare={"before":[a],"after":[b]})
        p["camera"]=[[0,[0,.7,0],0,12,16,2.4]]
        self.cfg["shots"]=[p]
        self.execute()
        frame=self.frames()[0]
        def extent(dx):
            hits=[]
            for y in range(100,400):
                for x in range(180):
                    start=(360*y+x+dx)*3
                    r,g,b=frame[start:start+3]
                    if r>g+65 and r>g*2 and r>b*2:
                        hits.append((x,y))
            self.assertTrue(hits)
            return [min(r) for r in zip(*hits)]+[max(r) for r in zip(*hits)]
        left,right=extent(0),extent(180)
        self.assertTrue(all(abs(x-y)<=2 for x,y in zip(left,right)),(left,right))
        # 实物手柄的两种材质在相同的局部坐标显示。
        green=3*(360*230+90)
        self.assertGreater(frame[green+540]-frame[green],25)

    def test_follow_moving_prop(self):
        moving=props("stamp",track=True,moves=[dict(cue=0,to=[1.4,.3,.52])])
        p=make(props=[moving,props("papers",x=-1.38)],edge_reason="跟拍印章，左边静止的纸堆随运镜离开画面")
        p["camera"]=[[0,[0,.6,0],0,16,12,4.42],[.75,[0,.6,0],7,18,13,4.32]]
        self.cfg["shots"]=[p]
        self.execute()
        frames=self.frames()
        def center(raw):
            xs=[(i//3)%360 for i in range(0,len(raw),3) if raw[i]>raw[i+1]+60 and raw[i]>raw[i+2]+60]
            return sum(xs)/len(xs)
        self.assertLess(abs(center(frames[0])-center(frames[-1])),10)
        self.assertNotEqual(frames[0],frames[-1])

    def test_natural_spine_aspect_survives_resizing(self):
        self.cfg["labels"]=[dict(text="实操经验",required=True)]
        self.cfg["samples"]=2
        items=[]
        for i,scale in enumerate(([1,1,1],[.9,1.21,1])):
            p=make(props=[props("folder",labels={"0":0},scale=scale)])
            p.update(id="book"+str(i),camera=[[0,[0,.4855*scale[1],0],0,0,18,7.6]])
            items.append(p)
        self.cfg["shots"]=items
        self.execute()
        # 工牌中央的纸面只含深色墨迹。按实际解码后墨迹外框验证中文字形比例。
        frames=self.frames()
        ratios=[]
        for frame in (frames[0],frames[16]):
            pts=[]
            for y in range(240,272):
                for x in range(110,250):
                    pos=(y*360+x)*3
                    if max(frame[pos:pos+3])<116:
                        pts.append((x,y))
            self.assertTrue(pts)
            width,height=[max(axis)-min(axis)+1 for axis in zip(*pts)]
            self.assertGreaterEqual(height,16)
            ratios.append(width/height)
        self.assertTrue(all(3.8<value<4.72 for value in ratios),ratios)
        self.assertLess(abs(ratios[1]-ratios[0]),.22)

    def test_folder_labels_and_blocking(self):
        self.cfg["labels"]=[dict(text="讲清楚",required=True)]
        p=make(props=[props("folder",labels={"0":0}),props("folder")])
        p["props"][1]["at"]=[0,0,1.27]
        p["camera"]=[[0,[0,.59,0],0,4,16,8]]
        self.cfg["shots"]=[p]
        self.opts.check=True
        with self.assertRaisesRegex(ValueError,"需重排"):
            self.execute()
        self.assertIn(",hidden,0,",self.opts.report.read_text())
        p["props"].pop()
        self.opts.report=self.base/"复查.tsv"
        self.cfg["zone"]=[.385,.5]
        with self.assertRaisesRegex(ValueError,"需重排"):
            self.execute()
        self.assertTrue(all(row[3]=="1" for row in self.lines()))

    def media(self):
        w,h=144,90
        rgba=["-f","rawvideo","-video_size",f"{w}x{h}","-pixel_format","rgba","-framerate","20","-i","-"]
        red=bytes((254,6,5,255))*w*h
        blue=bytes((6,3,255,255))*w*h
        subprocess.run(plan.FF+rgba+["-frames:v","16","-c:v","ffv1",self.base/"屏幕.mkv"],check=True,input=red*8+blue*8)
        subprocess.run(plan.FF+rgba+["-frames:v","1","-c:v","png",self.base/"演示.png"],check=True,
                       input=bytes((253,0,0,0))*w*h)

    def test_real_decoded_surfaces_and_alpha(self):
        self.media()
        items=[]
        for name,tilt in (("monitor",9),("paper",60),("phone",61)):
            v=name=="monitor"
            m=dict(file="屏幕.mkv" if v else "演示.png",kind="video" if v else "image",redacted=True)
            if v:
                m["read"]=[dict(text="区域",box=[.1,.2,.5,.26])]
            s=make("实物贴图",surface=name,media=[m],targets=[dict(cue=0,at=[.56,.55],zoom=1.19)])
            s.update(id=name,camera=[[0,[0,2.576 if v else .27,0],-6,tilt,15,7.22]])
            items.append(s)
        self.cfg["shots"]=items
        self.opts.check=True
        self.execute()
        self.assertGreater(float(self.lines()[15][4].split(",")[1]),float(self.lines()[0][4].split(",")[1]))
        self.opts.check=False
        self.opts.report=self.base/"贴图.tsv"
        self.execute()
        frames=self.frames()
        def pixel(i):
            pos=(256*360+180)*3
            return frames[i][pos:pos+3]
        self.assertTrue(pixel(0)[0]>210 and pixel(15)[2]>210)
        self.assertTrue(max(pixel(16))<32 and max(pixel(32))<32)

    def test_surface_guard(self):
        self.media()
        m=dict(file="屏幕.mkv",kind="video",redacted=False)
        p=make("实物贴图",surface="monitor",media=[m])
        self.cfg["shots"]=[p]
        with self.assertRaisesRegex(ValueError,"遮敏"):
            self.execute()
        m["redacted"]=True
        m["read"]=[dict(text="过小",box=[.1,.1,.1,.02])]
        self.opts.check=True
        self.opts.report=self.base/"测字.tsv"
        with self.assertRaisesRegex(ValueError,"需重排"):
            self.execute()
        self.assertIn(",small,0,",self.opts.report.read_text())
        m.pop("read")
        m["start_ms"]=510
        self.opts.check=False
        self.opts.report=self.base/"缺帧.tsv"
        with self.assertRaisesRegex(ValueError,"渲染器出错|解码失败"):
            self.execute()
        self.assertFalse(list(self.base.glob("*.mp4")))


if __name__=="__main__":
    unittest.main()
