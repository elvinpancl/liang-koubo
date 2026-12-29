"""第 6 步实物镜头。--media 在 macOS 编译场景，所有素材在临时目录内制造。"""
import argparse
import contextlib
import io
import json
from pathlib import Path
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
    def test_action_contracts(self):
        for shot, why in [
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
        first.update(camera=[[0,[0,1.94,0],0,16,22,9.38]])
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
        p=make(props=[moving,props("papers",x=-1.38)])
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
