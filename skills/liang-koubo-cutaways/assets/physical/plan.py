"""读取单镜方案。片段起点只在接入全片的那一刻换算一次。"""
from decimal import Decimal, ROUND_HALF_UP, localcontext
from fractions import Fraction
import json
import math
from pathlib import Path
import re
import sys

HOME = Path(__file__).resolve().parent
sys.path.insert(0, str(HOME.parents[2]/"liang-koubo/scripts"))
import motion
from canvas import SIZES, ZONES, aspect_of, item_aspect
from layers import FF, need, probe, read

MATERIALS = "DARK GUN STEEL SILVER GOLD BRASS PCB GLASS WHITE LED AMBER ICE DIM OAK IVORY TEAL PAPER CORAL MINT GROUND GROUND2 INK STAMP TOPAZ GLAZE TAN THIN".split()


def number(x):
    return type(x) in (int, float) and math.isfinite(x)


def vector(xs, n):
    return isinstance(xs, list) and len(xs) == n and all(map(number, xs))


def entries(values):
    return [dict(text=e) if isinstance(e,str) else dict(e) for e in values]


def arithmetic(data, labels):
    with localcontext() as ctx:
        ctx.prec = 80
        return decimal_faces(data, labels)


def decimal_faces(data, labels):
    """只显示来源数据或精确计算结果。整张牌在背面换字，不用逐位插值。"""
    kind = data["mode"]
    places = data["places"]
    need(kind in ("values","difference","ratio") and type(places) is int and 0 <= places <= 8,
         "数字方式或小数位无效")
    need(data["basis"].strip() and isinstance(data["states"],list) and data["states"], "请写数据出处和实际状态")
    states = []
    for raw in data["states"]:
        need(isinstance(raw,list) and len(raw)==(1 if kind=="values" else 2), "运算缺少原值或对照值")
        need(all(isinstance(x,str) and len(x)<=32 and re.fullmatch(r"-?\d+(?:\.\d+)?",x) for x in raw),
             "用十进制字符串保留原始精度")
        values = list(map(Decimal, raw))
        unit = data.get("unit","")
        if kind=="ratio":
            need(0 <= values[0] <= values[1] and values[1]>0, "占比须有正分母，范围为 0 到 100%")
            value = values[0]*100/values[1]
            unit = "%"
        else:
            value = values[0] if kind=="values" else values[1]-values[0]
        shown = value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP)
        if kind!="ratio":
            need(shown==value,"数字精度不够，不能静默四舍五入原始数据或差额")
        text = ("≈" if value!=shown else "")+format(shown,"f")+unit
        font=data.get("font","HelveticaNeue-Bold")
        states.append(dict(slot=len(labels),text=text))
        labels.append(dict(text=text,font=font,required=True))
        if kind!="values":
            if kind=="ratio":
                states[-1]["ratio"]=float(value/100)
                equation=f"{raw[0]} / {raw[1]}"
            else:
                a,b=(f"({x})" if x.startswith("-") else x for x in raw)
                equation=f"{b} − {a}"
            if data.get("equation",True):
                states[-1]["formula"]=len(labels)
                labels.append(dict(text=equation,font=font,required=True))
    return states


def clock(shot,rate):
    total = shot["length"]
    need(type(total) is int and total>0,"镜内帧数须为正整数")
    cues, beats = shot.get("cues",[]), shot.get("beats",[])
    need(not beats or len(beats)==len(cues), "每段动作需对应一个口述时刻")
    last = -1
    knots = {0:0,total:shot.get("duration",float(total/rate))}
    for i,cue in enumerate(cues):
        a,b=cue["show"],cue["done"]
        need(type(a) is type(b) is int and last<a<=b<total, "动作须按片内帧递增，不能重叠或越界")
        last=b
        if beats:
            need(vector(beats[i],2),"每段锚点须有起止秒")
            for f,t in zip((a,b),beats[i]):
                need(f not in knots or knots[f]==t,"同一帧不能对应两个时刻")
                knots[f]=t
    shot["knots"]=sorted(knots.items()) if beats else []
    need(all(a[1]<=b[1] for a,b in zip(shot["knots"],shot["knots"][1:])), "动作时钟倒退")
    path=shot["camera"]
    need(path and path[0][0]==0,"机位须从第 0 秒开始")
    if not beats:
        # 换成口播帧表后，收放机位仍要跟着牌和托盘，不能沿用示例的绝对秒数。
        if shot.get("fitChain"):
            path[-1][0]=float(total/rate)
        if shot.get("fitLayers") and len(cues)==2:
            close=cues[1]["done"]
            for key,frame in zip(path[1:],(cues[0]["done"],cues[1]["show"],(close+total-1)/2)):
                key[0]=round(float(frame/rate),2)
    prev=0
    for at,center,pan,tilt,distance,width in path:
        need(vector([at,pan,tilt,distance,width],5) and at>=prev and distance>.35 and width>0 and
             vector(center,3),"机位时间、中心、距离或视野无效")
        prev=at


def chain_rows(shot, words):
    """只有方案中写明的换行才直接生效。自动候选要先在原机位验读。"""
    rows={}
    for i,word in enumerate(words,1):
        lines=word.replace("\r\n","\n").split("\n")
        need(len(lines)<=2 and all(line.strip() and line.splitlines()==[line] for line in lines),
             f'{shot["id"]} 第 {i} 环只允许一个换行，两行都要有字')
        if len(lines)==2:
            rows[word]=tuple(line.strip() for line in lines)
    if rows:
        raise_plaques(shot)
    return rows


def raise_plaques(shot):
    if not shot.get("fitChain"):
        return
    wide=shot.get("wide")
    n=len(shot["links"])
    for frame in shot["camera"]:
        frame[1][1]+={None:.10 if n==2 else .34,"4:3":0,"16:9":.21}[wide]
    if wide=="16:9" and n==2:
        shot["camera"][0][-1]*=1.025


def safe_break(word):
    """候选只取现成空白或中英交界。汉字之间和数字单位之间不猜断点。"""
    cuts=r"[ \t　]+|(?<=[A-Za-z])(?=[一-鿿])|(?<=[一-鿿])(?=[A-Za-z])"
    pairs=[(word[:m.start()].strip(),word[m.end():].strip()) for m in re.finditer(cuts,word)]
    return min((p for p in pairs if all(p)),key=lambda p:max(map(len,p)),default=None)


def actions(s, labels):
    scene, cues = s.get("scene"), s.get("cues", [])
    if scene in ("拆层","连锁","换牌"):
        words = s[{"拆层":"layers","连锁":"links","换牌":"faces"}[scene]]
        need(isinstance(words,list) and len(words)>=2, "至少要有两层、两环或两面")
        if scene=="拆层":
            need(len(cues)==2, "拆层需要打开、合回两个动作")
            words=[x["text"] for x in words]
        elif scene=="连锁":
            stop=s.setdefault("stop",len(words))
            need(len(cues)==1 and type(stop) is int and 1<=stop<=len(words),
                 f"连锁用一个动作，stop 填 1 到 {len(words)}。需要全部倒下时去掉 stop")
        else:
            need(len(words)==2 and len(cues)==1,"换牌需要正反两面和一个动作")
            need(type(s.get("verdict",True)) is bool,"verdict 用布尔值，揭晓原因时设为 false")
        need(all(c["done"]-c["show"]>=2 for c in cues), "请给实物动作留出中间帧")
        need(all(isinstance(x,str) and x.strip() for x in words),"每处都需填写短字")
        if scene!="连锁":
            need(all(x.splitlines()==[x] for x in words),"每处都需填写单行短字")
        rows=chain_rows(s,words) if scene=="连锁" else {}
        s["slots"]=[]
        if rows:
            s["lowerSlots"]=[]
        for word in words:
            s["slots"].append(len(labels))
            if rows:
                s["lowerSlots"].append(len(labels)+1 if word in rows else -1)
            labels.extend(dict(text=x,required=True) for x in rows.get(word,[word]))
    if "highlight" in s:
        need(scene=="实物贴图","荧光笔只用于实物贴图")
        i,j=s["highlight"]["line"],s["highlight"]["cue"]
        boxes=s["media"][0].get("read",[])
        need(type(i) is type(j) is int and 0<=i<len(boxes) and 0<=j<len(cues),"划线须指向 read 字面和动作，从 0 数")
        area,c=boxes[i],cues[j]
        need(area["in"]<=c["show"] and c["done"]<area["out"] and c["done"]-c["show"]>=4,
             "落笔到抬笔时，所划字面须一直可见")
        _,y,_,h=area["box"]
        need(y+1.42*h<1,"给荧光笔在字下留一点白边")


def arrange(s, labels, backend):
    dual="compare" in s
    if dual:
        need(backend=="cpu","同机位并排请用 CPU 渲染")
        need(set(s["compare"])=={"before","after"} and all(isinstance(x,list) for x in s["compare"].values()),
             "compare 需要 before、after 两组摆件")
        need(not s.get("targets") and not s.get("account"),"同机位对照使用摆件或自定义场景")
    groups=[s.get("props",[])]+list(s.get("compare",{}).values())
    if s.get("scene")=="拆层":
        need(isinstance(s.get("layers"),list) and all(isinstance(layer,dict) and
             isinstance(layer.get("items",[]),list) for layer in s["layers"]), "各层用 text 写字，items 放摆件列表")
        groups.extend(layer.get("items",[]) for layer in s["layers"])
    tracks=0
    def index(step,prev):
        i=step["cue"]
        need(type(i) is int and prev<i<len(s.get("cues",[])), "动作索引须递增且在帧表内")
        return i
    for items in groups:
        for p in items:
            need(isinstance(p,dict) and isinstance(p.get("object"),str),"摆件需要 object 和 at")
            need(vector(p["at"],3) and vector(p.get("angles",[0,0,0]),3) and
                 vector(p.get("scale",[1,1,1]),3) and min(p.get("scale",[1]))>0,"物件坐标、角度或尺寸无效")
            p["colors"]={str(MATERIALS.index(k)):MATERIALS.index(v) for k,v in p.get("colors",{}).items()}
            need(all(k.isdecimal() and int(k)<96 and type(v) is int and -1<=v<len(labels)
                     for k,v in p.get("labels",{}).items()), "物件字面编号无效")
            need(type(p.get("count",6)) is int and 1<=p.get("count",6)<=100, "纸堆数量须在 1 到 100")
            prev=-1
            for step in p.get("moves",[]):
                prev=index(step,prev)
                need(vector(step["to"],3),"物件终点需三个坐标")
            if p.get("track"):
                tracks+=1
                need(prev>=0 and not dual, "跟拍只用于单一移动物件")
    prev=-1
    for stop in s.get("targets",[]):
        prev=index(stop,prev)
        need(vector(stop["at"],2) and all(0<=v<=1 for v in stop["at"]) and
             number(stop["zoom"]) and stop["zoom"]>0,"跟拍需贴图内坐标与正倍率")
    need(tracks+bool(s.get("targets"))<=1, "每镜只跟一个目标")
    for item in s.get("media",[]):
        lo=item.get("in",0)
        hi=item.get("out",s["length"])
        for area in item.get("read",[]):
            need(vector(area["box"],4) and area["text"].strip(), "需标注要读的原图字面和矩形")
            x,y,w,h=area["box"]
            need(0<=x<x+w<=1 and 0<=y<y+h<=1,"原图文字坐标越界")
            a,b=area.setdefault("in",lo),area.setdefault("out",hi)
            need(type(a) is type(b) is int and lo<=a<b<=hi,"原图文字超出显示区间")
            area["slot"]=len(labels)
            labels.append(dict(text=area["text"],required=True,sourceBox=True))
    if s.get("scene")=="摆件":
        need(any(groups), "摆件场景不能只留地面")
        if s.get("fitCompare"):
            arrange_folios(s)
    if s.get("scene")=="实物贴图":
        need(len(s["media"])==1 and s["surface"] in ("monitor","phone","paper"),"实物贴图需要单份素材与承载物")
    actions(s,labels)
    if s.get("scene")=="翻牌":
        need("account" in s,"翻牌缺少数据")
    if s.get("scene")=="项目核算":
        need("stack" in s,"项目核算缺少 stack")
        books,level=s["stack"]["books"],s["stack"]["level"]
        need(type(books) is int and 2<=books<=5, "成本一镜至少 2 册、最多 5 册。超过 5 册请拆成两镜")
        need(type(level) is int and 1<=level<books, "现金须平齐其中较低的一册")
        need(len(s.get("cues",[]))==books+4, "动作依次为每册成本、两批现金、铜尺下压、立牌")
        need(len(labels)>=books+3, "字面依次为各册成本、现金铭牌、成本铭牌、立牌")
    if "account" in s:
        s["states"]=arithmetic(s["account"],labels)
        for face in s["states"]:
            if "formula" not in face:
                continue
            formula=labels[face["formula"]]
            if len(formula["text"])>=14:
                first,second=formula["text"].split(" ",1)
                formula["text"]=first
                face["continuation"]=len(labels)
                labels.append(dict(formula,text=second))
        need(len(s["states"])==len(s.get("cues",[]))+1, "每次翻牌需一个口述动作")
        need(all(c["done"]-c["show"]>=2 for c in s.get("cues",[])), "翻牌请预留翻转时间")


def arrange_folios(shot):
    """沿用内置档案册时，散放在桌上的纸另排两列。自定物件只调相机。"""
    sides=list(shot["compare"].values())
    if shot.get("props") or not all(group and group[0]["object"]=="folder" and
            group[0]["at"]==[0,0,0] and group[0].get("scale")==[.55,.85,.79] and
            not group[0].get("moves") and all(p["object"]=="papers" for p in group[1:])
            and not any(p.get("angles") for p in group) for group in sides):
        return
    loose=[[p for p in group[1:] if p["at"][1]==0 and not p.get("moves") and "scale" not in p]
           for group in sides]
    for row in loose:
        for i,p in enumerate(row):
            p["at"]=[.76 if i%2==0 else -.76,0,-3.1-1.56*(i//2)]
    if shot.get("wide")=="4:3" and not any(loose):
        # 对开画幅较窄，增加书脊高度，纸堆及其动作随封面一起抬高。
        for folder,*papers in sides:
            folder["scale"][1]+=.38
            for p in papers:
                if p["at"][1]>=.85:
                    p["at"][1]+=.37
                    for move in p.get("moves",[]):
                        if move["to"][1]>=.85:
                            move["to"][1]+=.37


def vary_framing(shot, key, aspect, original):
    """用同一动作的条数调整物件、相机起落和视野。只在自动取景时调用。"""
    vertical=aspect=="9:16"
    i=("9:16","4:3","16:9").index(aspect)
    path=shot["camera"]
    if key=="chain":
        n=len(shot["links"])
        if original and vertical:
            # 认可样例两侧约 3%，仅保留原有留边，出画仍须拦截。
            shot.pop("minMargin")
            return
        shot["fitChain"]=True
        if n==3 and aspect=="4:3":
            path[-1][1][0]=-.04
        # 每组依次是直立和倒下的视野，间距在实物台上调整，字牌按实测字宽分配。
        widths={2:((7.45,7.15),(10.35,8.95),(13.1,10.9)),
                3:((9.65,9.60),None,None),
                4:((9.82,9.78),(11.40,10.10),(14.0,11.85)),
                5:((10.6,10.38),(11.80,10.74),(14.4,12.35))}
        if widths[n][i]:
            path[0][-1],path[-1][-1]=widths[n][i]
        if type(shot.get("stop")) is int and shot["stop"]<n and not vertical:
            # 还有牌直立，保留全高，不切到倒牌后的俯视近景。
            path[-1]=[path[-1][0],list(path[0][1]),3,15,23,11.95 if i==1 else 15.15]
    elif key=="layers":
        n=len(shot["layers"])
        if not original:
            shot["fitLayers"]=True
        if n==3:
            return
        # 合回时紧跟顶盖，打开时留出导柱和两端托盘的位置。
        closed,opened,near,far=(
            ((1.34,2.22,6.45,6.66),(1.30,1.90,7.84,9.32),(1.30,1.90,9.95,12.50))
            if n==2 else
            ((2.25,4.06,6.84,8.14),(2.21,3.15,10.38,13.02),(2.21,3.15,13.55,17.26))
        )[i]
        for k,frame in enumerate(path):
            frame[1][1],frame[-1]=(opened,far) if k in (1,2) else (closed,near)
    elif key=="compare" and not original:
        shot["fitCompare"]=True
    elif key=="bill" and not original:
        shot["fitBill"]=True
        if vertical:
            path[-1][-1]=7.08
            path[-2][-1]=path[-3][-1]=7.18


def framing(shot, aspect, cfg):
    """只替换内置机位。手调镜头可选择固定机位或只沿用横向摆位。"""
    scene=shot.get("scene")
    for prop in ("wide","portrait_camera","fitChain","fitLayers","fitCompare","fitBill","lowerSlots","minMargin"):
        shot.pop(prop,None)
    key={"翻牌":"count","装订":"archive","团队接入":"team","拆层":"layers",
         "连锁":"chain","换牌":"turn","征收环节":"move","项目核算":"bill"}.get(scene)
    if scene=="摆件" and "compare" in shot:
        key="compare"
    if scene=="实物贴图":
        key={"monitor":"monitor","paper":"line"}.get(shot.get("surface"))
    if key=="chain":
        links=shot.get("links")
        need(isinstance(links,list) and 2<=len(links)<=5,
             "连锁一镜至少 2 环、最多 5 环。超过 5 环请拆成两镜，按因果接续")
        need(all(isinstance(x,str) for x in links),"每环请填写短字")
    if key=="layers":
        layers=shot.get("layers")
        need(isinstance(layers,list) and 2<=len(layers)<=4,
             "拆层一镜至少 2 层、最多 4 层。超过 4 层请拆成两镜，分组展示")
    if not key or not aspect or "source" in shot:
        return
    preset=shot.get("framing")
    need(preset in (None,"auto","manual","layout"),"framing 仅支持 auto、manual 或 layout")
    example={"archive":"样例","team":"样例","bill":"项目核算","move":"征收环节"}.get(key,"动作")
    defaults=next((s for s in read(HOME/(example+".json"))["shots"] if s["id"]==key),{})
    if shot.get("edge_reason") and shot["edge_reason"]==defaults.get("edge_reason") and (
            aspect!="9:16" or shot.get("camera")!=defaults.get("camera")):
        shot.pop("edge_reason")
    # 上一版三环样例显式写有 stop=3，与现在的默认含义相同。
    original=preset is None and (shot==defaults or key=="chain" and shot==dict(defaults,stop=3))
    if key in ("chain","layers"):
        shot["minMargin"]=.04
    if preset=="manual" or (not preset and "camera" in shot and shot["camera"]!=defaults.get("camera")):
        return
    if aspect!="9:16":
        shot["wide"]=aspect
    if preset!="layout":
        if aspect=="9:16":
            if not defaults:
                return
            shot["camera"]=defaults["camera"]
        else:
            cameras=read(HOME/"横屏取景.json")[key]
            shot["camera"]=cameras[aspect]
            if key=="line":
                shot["portrait_camera"]=cameras["portrait"][aspect]
            shot.setdefault("lift",.5-cfg["zone"][0]*.51)
        vary_framing(shot,key,aspect,original)
        if key=="layers" and aspect=="9:16" and "lift" not in shot and cfg["zone"][0]<.72:
            # 竖屏主轨的字幕带可能比示例高。只在打开时多留顶盖余量。
            n=len(shot["layers"])
            tight=min(1,(.72-cfg["zone"][0])/.12)
            shot["lift"]=.09+tight*(.07,.092,.102)[n-2]
            for frame in shot["camera"][1:3]:
                frame[-1]*=1+tight*(0,.05,.065)[n-2]
    if key=="move" and shot.get("timing")==defaults["timing"]:
        # 内置演示时刻沿用原片。外部帧表仍须严格匹配。
        shot["timing"]["size"]=cfg["size"]


def compile_plan(args):
    root=args.file.resolve().parent
    cfg=read(args.file)
    target=getattr(args,"aspect",None)
    if target:
        need(not cfg.get("aspect") or cfg["aspect"]==target,"参数与方案画幅冲突")
        if aspect_of(cfg["size"])!=target:
            cfg.update(size=list(SIZES[target]),zone=list(ZONES[target]))
        cfg["aspect"]=target
    rate=Fraction(str(cfg["fps"]))
    need(0<rate<=240 and type(cfg.get("samples",2)) is int and cfg.get("samples",2) in (1,2,4),"帧率或采样设置无效")
    need(len(cfg["size"])==2 and all(type(n) is int and 2<=n<=8192 and n%2==0 for n in cfg["size"]),
         "宽高须为偶数，最大 8192")
    aspect=item_aspect(cfg) if "aspect" in cfg else None
    if not aspect:
        try:
            aspect=aspect_of(cfg["size"])
        except ValueError:
            pass
    zone=cfg["zone"]
    need(vector(zone,2) and 0<=zone[0]<zone[1]<=1 and number(cfg["minimum"]) and cfg["minimum"]>=16, "字幕带越界或手机字高低于 16")
    original=args.original
    labels=entries(cfg["labels"])
    palette={str(MATERIALS.index(k)):int(v,16) for k,v in cfg["palette"].items()}
    need(all(re.fullmatch(r"[0-9a-fA-F]{6}",v) for v in cfg["palette"].values()),"材质色使用六位十六进制")
    need(cfg["font"].strip() and all(l["text"].strip() and "\n" not in l["text"] for l in labels),"文字或字体为空")
    need(not (args.plan or args.timing) or args.id or len(cfg["shots"])==1,"请用 --id 指定一个镜头")
    need(len({s["id"] for s in cfg["shots"]})==len(cfg["shots"]), "镜头编号重复")
    need(all(not item.get("sourceBox") for item in labels), "实物文字请在 media[].read 标字面")
    parts=[]
    start=0
    for s in cfg["shots"]:
        name=s["id"]
        need(re.fullmatch(r"[A-Za-z0-9_-]+",name),"镜头编号只能含英文、数字、下划线和短横线")
        if args.id and name!=args.id:
            start+=s["length"]
            continue
        framing(s,aspect,cfg)
        table=s.get("timing")
        if args.plan:
            data=read(args.plan)
            need(data["stage"]=="cutaways","只读取第 5 步动作")
            p,=[p for p in data["parts"] if p["id"]==name]
            need(type(p["a"]) is type(p["b"]) is int and 0<=p["a"]<p["b"]<=data["frames"],"动作不在主轨内")
            table=motion.timing(data,p,args.plan.resolve().parent)
        if args.timing:
            table=json.load(sys.stdin) if str(args.timing)=="-" else read(args.timing)
        if isinstance(table,str):
            table=read(root/table)
        if table is not None:
            need(table["id"]==name and Fraction(str(table["fps"]))==rate and table["size"]==cfg["size"],
                 "帧表与镜头编号、画幅或帧率不匹配")
            need(table.get("zone",zone)==zone, "字幕带与本次主轨不符，请按实际字幕重新构图")
            need(type(table["start"]) is int and table["start"]>=0,"帧表起点无效")
            s.update(length=table["length"],cues=table["cues"])
            s["start"]=table["start"]
        clock(s,rate)
        s.setdefault("settle",s["length"]-1)
        need(type(s["settle"]) is int and 0<=s["settle"]<s["length"],"落定帧越界")
        if "space_reason" in s:
            need(isinstance(s["space_reason"],str) and s["space_reason"].strip(),"请写清特意留空的理由")
        if "edge_reason" in s:
            need(isinstance(s["edge_reason"],str) and s["edge_reason"].strip(),"请写清特意贴边或特写的理由")
        s.setdefault("start",start)
        need(type(s["start"]) is int and s["start"]>=0, "镜头起点无效")
        if parts:
            need(s["start"]==parts[-1]["start"]+parts[-1]["length"],"原声不连续，请按 --id 分镜渲染")
        s["lift"]=0 if original else s.get("lift",cfg["lift"])
        need(number(s["lift"]) and abs(s["lift"])<1, "上移量按画幅高度比例填写")
        arrange(s, labels, args.backend)
        if s.get("wide") and s.get("scene")=="团队接入":
            # 主机的结果必须能读。笔记本上的缩略状态仍由勾号表达。
            s["summarySlot"]=len(labels)
            labels.append(dict(labels[13],required=True))
        if "source" in s:
            path=(root/s["source"]).resolve(strict=True)
        else:
            path=(HOME/"scenes"/(s["scene"]+".hpp")).resolve(strict=True)
            need(path.parent==HOME/"scenes","外部场景请明确指定 source")
        need(path.suffix==".hpp" and not any(c in str(path) for c in '"\n\\'),"场景头文件路径无效")
        s["header"]=str(path)
        if original:
            need(not s.get("source") and s.get("scene") in ("装订","团队接入") and
                 cfg["size"]==[1080,1920] and rate==60 and s["length"]=={"装订":558,"团队接入":360}[s["scene"]],
                 "原样复现只支持认可样片的原时基和镜长")
        if args.backend=="metal":
            need(not s.get("media"),"贴图视频或照片请用 cpu 渲染")
        parts.append(s)
        start=s["start"]+s["length"]
    need(parts,"未找到镜头")
    need(len(labels)<= (32 if args.backend=="metal" else 96),"字形贴图数量超限")
    settings=dict(size=cfg["size"],fps=float(rate),zone=zone,labels=labels,original=original,
                  minimum=cfg["minimum"],samples=cfg.get("samples",2),font=cfg["font"],palette=palette,
                  metal=args.backend=="metal",check=args.check)
    return root,rate,cfg,settings,parts
