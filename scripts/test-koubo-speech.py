"""离线验证口播词戳、字幕和实画识字。只使用合成数据。"""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"skills/liang-koubo/scripts"))
import check_srt
import sync_checks
import voice


def box(t="不建议", y=.75):
    return dict(t=t, x=.35, y=y, w=.30, h=.05)


class Checks(unittest.TestCase):
    def setUp(self):
        scratch = Path(os.getenv("KOUBO_TEST_DIR",ROOT/"制作过程/临时"))/"speech"
        scratch.mkdir(parents=True, exist_ok=True)
        def cleanup():
            for d in ([scratch] if os.getenv("KOUBO_TEST_DIR") else [scratch, scratch.parent, scratch.parent.parent]):
                try:
                    d.rmdir()
                except OSError:
                    break
        self.addCleanup(cleanup)
        tmp = tempfile.TemporaryDirectory(dir=scratch)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def save(self, name, data):
        path = self.folder / name
        path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def project(self, text):
        (self.folder/"制作过程").mkdir()
        (self.folder/"source.mov").touch()
        md = "~~口误~~"+text+"。\n## 原片定位与取舍（不念）"
        (self.folder/"稿件.md").write_text(md,encoding="utf-8")
        clip = dict(text=text,frame=0,frames=25,audio_start=0,audio_end=1000,start=0,end=1000,
                    at=0,until=1000,src="source.mov")
        item = dict(script="稿件.md",script_sha256=hashlib.sha256(md.encode()).hexdigest(),
                    frames=25,clips=[clip])
        self.save("制作过程/当前剪辑时间线.json", dict(items=[item],fps=25,audio_hz=48000,speed=1))
        return dict(project=self.folder,item=1)

    def check(self, text, end="01,000", **options):
        with contextlib.redirect_stdout(io.StringIO()):
            return "\n".join(check_srt.check("1\n00:00:00,000 --> 00:00:"+end+"\n"+text,"测试",**options))

    def test_spoken_letters_allow_display_case_only(self):
        opts = self.project("请用DemoLab检查3次")
        self.assertFalse(self.check("请用DemoLAB检查3次",**opts))
        self.assertIn("保留字",self.check("请用DemoLA检查3次",**opts))
        self.assertIn("保留字",self.check("请用DemoLAG检查3次",**opts))
        self.assertIn("数字",self.check("请用DemoLAB检查4次",**opts))
        self.assertIn("大小写",self.check("请用DemoLab检查3次",phrases=["DemoLAB"],**opts))

    def test_kept_text_and_tail(self):
        args = self.project("不建议投入3万元")
        self.assertFalse(self.check("不建议投入3万元",**args))
        self.assertIn("否定",self.check("建议投入3万元",**args))
        self.assertIn("数字",self.check("不建议投入30万元",**args))
        self.assertIn("片尾",self.check("不建议投入3万元",end="01,001",**args))

    def test_approved_edit_is_local(self):
        args = self.project("共三万元")
        edit = dict(cue=1,source="共三万元",subtitle="共3万元",reason="已定数字写法")
        items = self.save("例外.json",[edit])
        self.assertFalse(self.check("共3万元",exceptions=items,**args))
        with self.assertRaises(ValueError):
            self.check("共30万元",exceptions=items,**args)
        self.save("例外.json",[dict(edit,source="共五万元")])
        self.assertIn("保留字",self.check("共3万元",exceptions=items,**args))

    def test_words_offset_and_omission(self):
        path = self.save("words.json",[dict(text="不",start=10,end=200),dict(text="建议",start=200,end=910)])
        self.assertFalse(self.check("不建议",words=path))
        self.assertIn("复听",self.check("建议",words=path))
        self.save("words.json",[dict(text="不建议",start=310,end=900)])
        self.assertIn("起音",self.check("不建议",words=path))
        self.assertIn("尾音",self.check("不建议",end="00,700",words=path))
        self.save("words.json",[dict(text="−3.5%",start=0,end=900)])
        self.assertFalse(self.check("-3.5%",words=path))
        self.assertIn("复听",self.check("35",words=path))

    def test_sample_coverage_and_fold(self):
        def run(ms,*items):
            return self.check("不建议",ocr=self.save("ocr.json",[dict(ms=ms,items=items)]))
        self.assertFalse(run(500,box(),box("页眉",.20)))
        self.assertIn("缺实画",run(1000,box()))
        self.assertIn("掉行",run(500,box("不建"),box("议",.82)))
        self.assertIn("遮挡",run(500))
        self.assertIn("错字",run(500,box("建议")))

    def test_learn_band_and_retry_other_frames(self):
        texts = ["看清条件", "比较价格", "先找客户", "不能少", "确认结果"]
        srt = "\n\n".join(f"{i+1}\n00:00:0{i},000 --> 00:00:0{i+1},000\n{text}"
                          for i, text in enumerate(texts))
        frames = [dict(ms=i*1000+500, items=[box(t, .43), box("动画", .68)])
                  for i, t in enumerate(texts)]
        def run():
            return check_srt.check(srt, "实画", ocr=self.save("实画.json", frames))
        frames[0]["items"].pop(0)
        frames.append(dict(ms=720, items=[box(texts[0], .43)]))
        self.assertFalse(run())
        frames[3]["items"][0]["t"] = "能少"
        self.assertEqual(len(run()), 1)
        self.assertIn("第 4 条", run()[0])

    def test_ocr_minor_changes_and_hard_errors(self):
        def seen(expected, texts):
            samples = [dict(ms=250*n, items=[box(t)] if t else []) for n,t in enumerate(texts, 1)]
            with contextlib.redirect_stdout(io.StringIO()) as out:
                errs = check_srt.check(f"1\n00:00:00,000 --> 00:00:01,000\n{expected}",
                                       "实画", ocr=self.save("帧.json", samples))
            return errs, out.getvalue()
        for expected, wrong in [("我做的项目", "我做项目"), ("自己的", "自已的")]:
            issues, info = seen(expected, [wrong]*3)
            self.assertFalse(issues)
            self.assertIn("轻微", info)
        self.assertFalse(seen("公司", ["工同","公司","公司"])[0])
        for expected, wrong in [("公司", "公私"), ("3万", "8万"), ("建议", "不建议"),
                                ("不是", "是"), ("一万", "十万"), ("全文", ""), ("我做", "我")]:
            with self.subTest(wrong=wrong):
                self.assertEqual(len(seen(expected, [wrong]*3)[0]), 1)
        self.assertTrue(seen("30", ["30","35","35"])[0])
        for expected, wrong in [("拍3条", "拍8条"), ("建议买", "不建议买"), ("钱够", "钱不够")]:
            self.assertTrue(seen(expected, [expected, wrong, expected])[0])
        self.assertTrue(seen("的", ["","",""])[0])
        # 一帧能读出全句，另两帧只漏普通字。不能把整句丢失、否定、专名或错字也抹掉。
        self.assertFalse(seen("那种很憋屈很复杂", ["那种很屈很复杂","那种很憋屈很复杂","那种很屈很复杂"])[0])
        for expected, wrong in [("业务内容","业务内客"), ("不建议","建议"),
                                ("确认3条","确认条"), ("去找李明","去找李"), ("照常拍","")]:
            self.assertTrue(seen(expected,[wrong,expected,wrong])[0])

    def test_scene_words_need_distinct_captions_and_independent_evidence(self):
        texts=["先核对材料","再确认时间","明天再核实","下班就回去","做完先看看","我做的项目"]
        cues=[(i*1000,i*1000+1000,t) for i,t in enumerate(texts)]
        def scene(label="Lee", n=6):
            return [dict(ms=a+500,items=[box(s)]+([dict(box(label,.73),x=.72,w=.12)] if i<n else []))
                    for i,(a,b,s) in enumerate(cues)]
        inspect=lambda records,**kw:sync_checks.inspect_frames(records,cues,(.60,.90),**kw)
        self.assertFalse(inspect(scene()))
        self.assertEqual(len(inspect(scene(n=4)*3)),4)
        for token in ("不","多","A8","三万","Lee5","不是"):
            self.assertEqual(len(inspect(scene(token))),6,token)
        self.assertEqual(len(inspect(scene("Lee"),terms=["Lee"])),6)
        self.assertEqual(len(inspect(scene("材料"))),6)
        wrong=scene()
        wrong[1]["items"][0]["t"]="再确定时间"
        self.assertTrue(any("第 2 条" in s for s in inspect(wrong)))
        wrong[1]["items"].pop(0)
        self.assertTrue(any("第 2 条" in s for s in inspect(wrong)))
        # 每次都多烧在同一行的字，没有独立画面证据，不能按衣服上的字消掉。
        extras=scene("加收")
        for item in extras:
            item["items"][1].update(x=.651,y=.75)
        self.assertEqual(len(inspect(extras)),6)
        repeated=scene("加收")
        for item in repeated:
            item["items"]=item["items"][1:]
        self.assertEqual(len(inspect(repeated)),6)

    def test_minor_caption_numbers_and_rechecks(self):
        cues=[(i*1000,i*1000+1000,t) for i,t in enumerate(("我做的项目","先说一句","自己的","价格多少"))]
        frames=[dict(ms=i*1000+500,items=[box(t)]) for i,t in enumerate(("我做项目","先说一句","自已的","价格多少"))]
        with contextlib.redirect_stdout(io.StringIO()) as s:
            self.assertFalse(sync_checks.inspect_frames(frames,cues,(.60,.90)))
        self.assertIn("第 1、3 条",s.getvalue())

    def test_caption_errors_with_clothing_and_zoom(self):
        edits=[("AI工具","AT工具"),("AI助手","Al助手"),("我的报告","我报告"),
               ("那份文件是我的","那份文件是我"),("白领","自领"),("比如说","此如说"),
               ("三年","二年"),("花了2300元","花了2800元"),("未完成","完成"),
               ("建议","不建议"),("未必","末必"),("作为","做为"),("账目","帐目"),
               ("投入时间和人力","投入时间"),("统一标准","标准统一"),("哒哒哒","哒哒"),
               ("拍短视频","拍视频"),("内容","内客"),("等开会",""),("只放一行","只放一行|只放一行")]
        edits=[("在这里核对","在这里核对")]*6+edits
        cues=[(i*1000,i*1000+1000,t) for i,(t,_) in enumerate(edits)]
        logo=dict(box("Lee",.73),x=.73,w=.11)
        def frame(ms):
            content=edits[ms//1000][1]
            lines=content.split("|")
            return [logo]+[box(t,.75+.05*(k-(len(lines)-1)/2)) for k,t in enumerate(lines) if t]
        def grab(times):
            return [dict(ms=ms,items=frame(ms)) for ms in times]
        def zoom(times,*_):
            return {ms:([frame(ms)]*2,len(edits[ms//1000][1])) for ms in times}
        result=sync_checks.inspect_frames(grab(range(500,len(cues)*1000,1000)),cues,
                                          (.60,.90),retry=grab,recheck=zoom)
        self.assertEqual([int(s.split()[1]) for s in result],list(range(7,len(cues)+1)))

    def test_privacy_in_additional_frames(self):
        visual={}
        def extra(times):
            return [dict(ms=t,items=[box("核验"),box("test@example.org",.13)]) for t in times]
        samples=[dict(ms=500,items=[box("核验"),box("Bearer",.26),dict(box("examplesecret",.26),x=.66)])]
        def zoom(times,*_):
            return {t:([[box("/home/example/Documents",.20)],[box("核对")]],None) for t in times}
        issues=sync_checks.inspect_frames(samples,[(0,1000,"核对")],(.6,.9),retry=extra,
                                          recheck=zoom,visual=visual)
        self.assertFalse(issues)
        self.assertIn((500,"API 密钥"),visual["private"])
        self.assertIn((250,"邮箱"),visual["private"])
        self.assertIn((750,"本机用户路径"),visual["private"])
        self.assertNotIn("examplesecret",str(visual))

    def test_speech_same_sound_and_protected_words(self):
        def compare(want, actual, **kw):
            stamp = self.save("声音.json", [dict(text=actual, start=0, end=950)])
            return self.check(want, words=stamp, **kw)
        for pair in [("他在做", "她在做"), ("再看看","在看看"), ("我的项目","我地项目")]:
            self.assertFalse(compare(*pair))
        for pair in [("不对", "布对"), ("还没做", "还梅做"), ("四个", "似个"),
                     ("三万", "十万"), ("AI", "AR"), ("OpenAI", "OpenA")]:
            self.assertIn("复听", compare(*pair))
        for pair in [("李明说", "李铭说"), ("试试豆包", "试试逗包")]:
            self.assertIn("复听", compare(*pair, terms=["李明", "豆包"]))

    def test_listen_one_stop_per_cue_without_losing_differences(self):
        def compare(text, heard):
            path = self.save("干声.json", [dict(text=heard, start=0, end=990)])
            return self.check(text, dry_words=path)
        # 域 yù 和益 yì 读音不同。相同字幕里有多处差别，只需点一次复听，逐处列清。
        self.assertIn("复听",compare("领域","领益"))
        result = compare("不买3件产品", "买5件产品")
        self.assertEqual(result.count("复听"), 1)
        for part in ("不","3","5"):
            self.assertIn(part,result)

    def test_source_and_dry_before_music(self):
        args = self.project("他说不买")
        path = self.folder/"制作过程/当前剪辑时间线.json"
        data = json.loads(path.read_text())
        clip = data["items"][0]["clips"][0]
        def write(text):
            return self.save(text+".json", [dict(text=text, start=0, end=990)])
        music = write("混音听错了")
        self.assertFalse(self.check("他说不买", **args, words=music, dry_words=write("他说不买")))
        self.assertIn("复听", self.check("他说不买", **args, words=music, dry_words=write("他说买")))
        clip["asr_text"] = "她说不买"
        self.save(path, data)
        self.assertFalse(self.check("他说不买", **args, words=music))
        clip["asr_text"] = "他说买"
        self.save(path, data)
        issue = self.check("他说不买", **args, words=music)
        self.assertIn("复听", issue)
        self.assertNotIn("混音听错", issue)

    def test_homophones_do_not_override_approved_text(self):
        args = self.project("再去看一眼")
        self.assertIn("保留字", self.check("在去看一眼", **args))

    def test_listen_particles_and_tones_only_in_audio(self):
        def compare(want, actual, terms=()):
            return self.check(want, dry_words=self.save("原声.json",
                              [dict(text=actual, start=0, end=990)]), terms=terms)
        for pair in [("谁拍板", "谁排版"), ("隐性知识", "隐形知识"), ("赶快干啊", "赶快干呢"),
                     ("这里面的坑", "这里面坑"), ("先试试", "先试试吧"),
                     ("这个比较高的", "这个比较高"), ("找老张啊", "找老张呢")]:
            self.assertFalse(compare(*pair), pair)
        for pair in [("买这个", "卖这个"), ("去哪里", "去那里"), ("不对", "对"), ("他来", "来"),
                     ("一亿", "一议"), ("绿灯", "路灯"), ("他姓李", "他姓里"), ("李明说", "李铭说"), ("不买", "不卖")]:
            self.assertIn("复听", compare(*pair), pair)
        for want, actual in [("买了么", "买么"), ("他的", "他"), ("隐性", "隐形")]:
            self.assertIn("复听", compare(want, actual, [want]))

    def test_listen_whole_words_and_repetition(self):
        def compare(want, actual, **kw):
            return self.check(want, dry_words=self.save("英语.json",
                              [dict(text=actual, start=0, end=990)]), **kw)
        for want, heard in [("AI说AI先试", "AI说AA先试"), ("AI让AI去做", "AI让i去做"),
                             ("FDE用AI FDE", "FDE用AIFD")]:
            self.assertFalse(compare(want, heard))
        for want, heard, word in [("叫Graphite它说", "叫graphit他说", "graphite"),
                                   ("Vibe Coding", "webcoding", "vibe"), ("用AI", "用AA", "ai"),
                                   ("AI和AI", "AI和AR", "ai"), ("AI和AI", "AI和", "ai"),
                                   ("OpenAI用OpenAI", "OpenAI用OpenA", "openai"),
                                   ("AI和AI不收钱", "AI和AA收钱", "不"),
                                   ("AI和AI3次", "AI和AA8次", "3")]:
            self.assertIn(word, compare(want, heard).lower())
        self.assertIn("复听", compare("FDE用FDE", "FDE用FD", terms=["FDE"]))
        stamps = self.save("起止.json", [dict(text="A", start=0, end=340), dict(text="I", start=350, end=980)])
        self.assertFalse(self.check("AI", dry_words=stamps))
        self.assertIn("尾音", self.check("AI", end="00,700", dry_words=stamps))

    def test_latin_boundaries_and_named_products(self):
        def compare(want, actual):
            path = self.save("原声.json",[dict(text=actual,start=0,end=990)])
            return self.check(want,dry_words=path)
        result = compare("用AI","用AIB")
        self.assertIn("「AI」",result)
        self.assertIn("「AIB」",result)
        for word,heard in [("ChatGPT","ChatGP"), ("GPT","GP"), ("GPT4","GP4"), ("iPhone","iPhon")]:
            self.assertIn("复听", compare(f"用{word}问{word}",f"用{word}问{heard}"))
        self.assertFalse(compare("用AI FDE来做","用aifde来做"))
        self.assertFalse(compare("用AI写","用A I写"))
        self.assertIn("复听",compare("用AI写","用A I不写"))

    def test_reread_two_views_and_actual_errors(self):
        def inspect(want, full, zoom, gray, width=None):
            samples = [dict(ms=500, items=[box(full)] if full else [])]
            def recheck(times, area, references):
                self.assertEqual(times, [500])
                return {500: ([[box(zoom)], [box(gray)]], width)}
            with contextlib.redirect_stdout(io.StringIO()) as out:
                err = sync_checks.inspect_frames(samples, [(0, 1000, want)], (.70, .83), recheck=recheck)
            return err, out.getvalue()
        for want, full, zoom, gray in [("用AI写", "用AT写", "用AI写", "用AT写"),
                                       ("做白领", "做自领", "做自领", "做白领"),
                                       ("举个例子", "", "举个例子", "举个例子")]:
            self.assertFalse(inspect(want, full, zoom, gray)[0])
        for want, wrong in [("用AI写", "用AT写"), ("做白领", "做自领"), ("真的缺字", "真缺字"),
                            ("要去", "不要去"), ("30万", "80万"), ("漏了一行", ""), ("可行", "可形"),
                            ("咵咵咵给你", "吟吟吟给你")]:
            width = len(wrong) if wrong else None
            self.assertEqual(len(inspect(want, wrong, wrong, wrong, width)[0]), 1, wrong)
        for args in [("最后的检查", "最后昀检查", "最后检查", "最后旳检查", 4.96),
                     ("重复性高的", "重复性高", "重复性高", "重复性高", 5.02),
                     ("咵咵咵，给你一百个", "吟吟吟给你一百个", "跨啥哈给你一百个", "跨嗲吟给你一百个", 9.69)]:
            issues, summary = inspect(*args)
            self.assertFalse(issues)
            self.assertIn("轻微", summary)
        self.assertTrue(inspect("工作的流程", "工作流程", "工作流程", "工作流程", 4.03)[0])

    def test_crops_preserve_geometry_and_unconfirmed_omissions(self):
        def run(items, a, b, width, terms=()):
            samples = [dict(ms=500, items=items)]
            return sync_checks.inspect_frames(samples, [(0,1000,"真实的业务")], (.7,.83),
                       terms=terms, recheck=lambda *_: {500: ([[box(a)], [box(b)]],width)})
        right, missing = "真实的业务","真实业务"
        self.assertTrue(run([dict(box(missing), x=0)], right, right, 5))
        self.assertTrue(run([box("真实", .70),box("业务",.79)],right,right,5))
        self.assertTrue(run([box(missing)], missing, missing, None))
        self.assertTrue(run([box(missing)], missing, missing, 4, ["业务"]))
        self.assertTrue(run([box(missing)], "真实不业务","真实不业务", 5))
        self.assertTrue(run([box(missing)], "真实新业务","真实新业务", 5))
        self.assertTrue(run([], "", "", None))
        with self.assertRaises(ValueError):
            list(voice.recognize([Path("crop.png")],lambda *_: []))
        with self.assertRaises(ValueError):
            list(voice.recognize([Path("crop.png")],lambda *_: [dict(error="识字中断")]))

    def test_original_word_indices_and_moved_opening(self):
        args = self.project("后半句先讲")
        timeline = self.folder/"制作过程/当前剪辑时间线.json"
        data = json.loads(timeline.read_bytes())
        clip = data["items"][0]["clips"][0]
        # 原片为「先讲后半句」，剪辑顺序完全由选中的词序决定。
        clip["words"] = [2,3,4,0,1]
        self.save(timeline, data)
        source = self.folder/"制作过程/原片转写.jsonl"
        parts = [dict(text="先 讲 后 半 句", ts=[[i*180,i*180+150] for i in range(5)])]
        self.save(source, dict(src="source.mov", parts=parts))
        self.assertFalse(self.check("后半句先讲", **args, listen=True))
        clip["words"] = [0,1,2,3,4]
        self.save(timeline, data)
        self.assertIn("复听", self.check("后半句先讲", **args, listen=True))
        clip["words"] = [-1]
        self.save(timeline, data)
        with self.assertRaises(ValueError):
            self.check("后半句先讲", **args, listen=True)
        # 同名的另一条原片不能借用这份词戳。
        clip.update(words=[0,1,2,3,4],src="另一个目录/source.mov")
        self.save(timeline, data)
        with self.assertRaises(ValueError):
            self.check("后半句先讲", **args, listen=True)

    def test_single_source_closed_interval(self):
        args = self.project("没花钱")
        p = self.folder/"制作过程/当前剪辑时间线.json"
        data = json.loads(p.read_bytes())
        clip = data["items"][0]["clips"][0]
        clip["word_indices"] = [1,3]
        self.save(p,data)
        self.save("制作过程/原片转写.json",dict(text="我 没 花 钱 啊",timestamp=[[i*200,i*200+160] for i in range(5)]))
        self.assertFalse(self.check("没花钱",**args,listen=True))
        clip["word_indices"] = [2,3]
        self.save(p,data)
        self.assertIn("复听",self.check("没花钱",**args,listen=True))

    def test_native_rechecks_only_doubtful_cues(self):
        calls = []
        def grab(video, times, root):
            calls.append(times)
            return [dict(ms=t, items=[box("没花钱" if t!=1500 else "花钱")]) for t in times]
        with patch.object(voice,"frames",side_effect=grab):
            text = "1\n00:00:00,000 --> 00:00:01,000\n没花钱\n\n2\n00:00:01,000 --> 00:00:02,000\n没花钱"
            self.assertFalse(check_srt.check(text,"一条",video=Path("原片.mp4")))
        self.assertEqual(calls, [[500,1500],[1250,1750]])

    def test_normalize_and_terms(self):
        part = dict(text="用 hyframes。",timestamp=[[0,300],[300,900]])
        records = voice.canonical([dict(sentence_info=[part])])
        self.assertEqual([w["text"] for w in records],["用","hyframes"])
        sample = [dict(ms=600,items=[box("HyperFrames")])]
        self.assertIn("hyframes",next(voice.compare_terms(records,sample,["HyperFrames"])))
        self.assertIn("第 1 条",self.check("hyperframes",phrases=["HyperFrames"]))
        self.assertFalse(self.check("HyperFrames",phrases=["HyperFrames"]))
        for bad in ([dict(part, timestamp=[[10,20]])],[records[1],records[0]],[],
                    [dict(sentence_info=[dict(text="一句",start=10,end=20)])]):
            with self.assertRaises(ValueError):
                voice.canonical(bad)

    def test_funasr_signed_decimal(self):
        for amount, count in (("−3.5%",2), ("－３．５％",1), ("-3.5%",1)):
            with self.subTest(amount=amount,count=count):
                stamp = [[900*i//count,900*(i+1)//count] for i in range(count)]
                data = [dict(sentence_info=[dict(text=amount,timestamp=stamp)])]
                out = voice.canonical(data)
                self.assertEqual(len(out),count)
                self.assertEqual("".join(w["text"] for w in out), amount)
                words = self.save("raw.json",data)
                self.assertFalse(self.check("-3.5%",words=words))
                for wrong in ("35","3.5%","-35%","-3.5"):
                    self.assertIn("复听",self.check(wrong,words=words))
        self.assertEqual(voice.stamped_terms("用 HyperFrames，下降−3.5%。",6),
                         ("用","HyperFrames","下","降","−3.","5%"))
        self.assertEqual(voice.stamped_terms("用AI。",3),("用","A","I"))
        with self.assertRaisesRegex(ValueError,"未核"):
            voice.stamped_terms("AI 35",3)

    def test_missing_or_inconsistent_ocr(self):
        words = [dict(text="HyperFrames",start=0,end=900)]
        def compare(items):
            return list(voice.compare_terms(words,[dict(ms=500,items=items)],["HyperFrames"]))
        self.assertFalse(compare([box("HyperFrames")]))
        self.assertIn("Hyperframes",compare([box("Hyperframes")])[0])
        for items in ([],[box("HyperFramesX")],[box("无关文字")]):
            self.assertIn("未核",compare(items)[0])

    def test_find_repeated_passages(self):
        text = "这句话需要留着吗"
        words = [dict(text=ch,start=i*100,end=(i+1)*100) for i,ch in enumerate(text*2)]
        self.assertEqual(list(voice.retakes(words)),[(0,len(text)*100,text)])


if __name__ == "__main__":
    unittest.main()
