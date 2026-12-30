"""把同一句口播的实际词戳映射到片内动作。只有分层渲染使用 Pillow。"""
import argparse
from fractions import Fraction
import json
from math import ceil, isfinite
from pathlib import Path
import os
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
# 用途、最少和最多动作数。首帧和落定帧都包含在动作内。
RECIPES = {
    "line": ("overlay", 1, 8, "落笔划线"), "ring": ("overlay", 1, 8, "圈定关键词"),
    "swap": ("overlay", 2, 8, "观点换位"),
    "focus": ("cutaways", 1, 6, "截图循迹放大"), "mark": ("cutaways", 1, 6, "原文定位划线"),
}


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def words_for(plan, base):
    if not any("cues" in p or "recipe" in p for p in plan["parts"]):
        return []
    path = base / plan["words"]
    words = json.loads(path.read_text(encoding="utf-8-sig"))
    last = 0
    need(isinstance(words, list) and words, "需提供成片词戳数组")
    for i, w in enumerate(words):
        need(isinstance(w["text"], str) and w["text"].strip() and
             type(w["start"]) is int and type(w["end"]) is int and last <= w["start"] < w["end"],
             f"第 {i} 号词时间或文字无效")
        last = w["end"]
    need(last*Fraction(str(plan["fps"])) <= 1000*(plan["frames"]+1), "词戳超过片尾，核对主轨版本")
    return words


def resolve(plan, p, words):
    """显式索引处理重说，禁止凭文本猜第几次出现。帧号全片绝对，结束帧不含。"""
    if "cues" not in p and "recipe" not in p:
        return []
    name, cues, recipe = p["id"], p["cues"], p.get("recipe")
    if "zone" in plan:
        y0, y1 = plan["zone"]
        need(0 <= y0 < y1 <= 1, "请按画高比例填写字幕带上下沿 zone")
    fps = Fraction(str(plan["fps"]))
    need(isinstance(cues, list) and cues, f"{name} 缺动作")
    if "recipe" in p:
        need(recipe in RECIPES, f"{name} 未知动效")
        stage, low, high, _ = RECIPES[recipe]
        need(stage == plan["stage"] and low <= len(cues) <= high, f"{name} 动效用途或动作数不符")
        if stage == "overlay":
            need(p["kind"] == "card" and p["rows"] == 1 and not p.get("bar"), "逐词贴片只适用单行卡片")
        else:
            need(p.get("plate","").strip(), "需本片专用场景或底图，不能生成默认版式")
        if recipe in ("focus","mark"):
            need(p.get("image","").strip() and p.get("redacted") is True, "先查截图授权、信息揭示顺序与遮敏")
            need("window" in p, "请指定截图窗口")
            x,y,w,h = p["window"]
            need(0 <= x < x+w <= 1 and 0 <= y < y+h <= 1, "本片截图窗口越界")
            if "zone" in plan:
                need(y+h <= y0 or y >= y1, f"{name} 截图窗口占用字幕带")
    out = []
    for c in cues:
        i = c["word"]
        need(type(i) is int and 0 <= i < len(words) and words[i]["text"] == c["quote"],
             f"{name} 第 {i} 号词不匹配，请对照当前成片词戳")
        anchor = ceil(words[i]["start"] * fps / 1000)
        show, done = c.get("show", anchor), c["done"]
        need(type(show) is int and type(done) is int and anchor <= show and
             p["a"] <= show <= done < p["b"], f"{name}「{c['quote']}」提前或越界，最早第 {anchor} 帧")
        need(not out or (i > out[-1]["word"] and show > out[-1]["done"]), f"{name} 动作重叠或词序回退")
        need(isinstance(c["label"], str) and c["label"].strip() and "\n" not in c["label"], f"{name} 缺单行信息")
        if recipe:
            need(c.get("art","").strip(), f"{name} 缺本片设计图层，禁止用纯文字占位")
            if recipe in ("line","ring"):
                need(c.get("stroke","").strip(), f"{name} 缺本片笔迹或路径")
            if recipe=="swap":
                dx,dy = c.get("travel",(0,0))
                need(all(isfinite(v) and abs(v)<=1 for v in (dx,dy)), "请按本片构图给定运动方向")
        if recipe in ("focus","mark"):
            x,y,w,h = c["rect"]
            need(0 <= x < x+w <= 1 and 0 <= y < y+h <= 1, "截图目标框越界")
        out.append(dict(c, show=show))
    for j, c in enumerate(out):
        until = out[j+1]["show"] if j+1 < len(out) else p["b"]
        room = (until-c["done"])*1000 / fps
        if "read_ms" in c:
            need(type(c["read_ms"]) is int and 0 < c["read_ms"] <= room,
                 f"{name}「{c['label']}」落定后只有 {float(room):.0f} 毫秒，重排或简化")
        elif room < 500:
            print(f"复看 {name} 第 {c['done']} 帧「{c['label']}」落定后剩 {float(room):.0f} 毫秒", file=sys.stderr)
    return out


def inputs(plan, p):
    paths = []
    if "recipe" in p or "cues" in p:
        paths.append(plan["words"])
    if "recipe" in p:
        paths.append(str(Path(__file__).resolve()))
        paths.extend(p[k] for k in ("plate","image") if k in p)
        paths.extend(c[k] for c in p["cues"] for k in ("art","stroke") if k in c)
    return list(dict.fromkeys(paths))


def pil():
    try:
        from PIL import Image, ImageDraw, ImageOps
        return Image, ImageDraw, ImageOps
    except ImportError as e:
        raise ValueError("分层素材渲染需 Pillow，请用已有含 Pillow 的 Python 运行，见逐词分镜说明") from e


class Shot:
    """只执行本片已有美术层的显隐、移动和镜头动作。任何时刻都不创建默认画面。"""
    def __init__(self, plan, part, zone, base, cues):
        self.w,self.h = plan["size"]
        self.p,self.zone,self.cues = part,zone,cues
        self.subtitle = plan.get("zone")
        self.recipe = part["recipe"]
        self.base = base
        Image,_,ops = pil()
        self.plate = None
        if zone is None:
            with Image.open(base/part["plate"]) as src:
                self.plate = ops.exif_transpose(src).convert("RGBA")
            need(self.plate.size==(self.w,self.h) and self.plate.getchannel("A").getextrema()==(255,255),
                 "底图须为本片全幅不透明设计")
            need(any(lo!=hi for lo,hi in self.plate.getextrema()[:3]),"纯色占位底图不能作为正式画面")
        if self.recipe in ("focus","mark"):
            with Image.open(base / part["image"]) as src:
                source = ops.exif_transpose(src).convert("RGBA")
                need(source.getchannel("A").getextrema()==(255,255),
                     "截图含透明像素，请先用不透明遮罩遮敏并核实实际可见内容")
                self.source = source.convert("RGB")
        self.cache={}

    def layer(self,name):
        if name not in self.cache:
            Image,_,_=pil()
            with Image.open(self.base/name) as src:
                need(src.format=="PNG" and src.size==(self.w,self.h), f"{name} 需全尺寸透明 PNG")
                art=src.convert("RGBA")
            alpha=art.getchannel("A")
            lo,hi=alpha.getextrema()
            box=alpha.getbbox()
            need(lo==0 and hi>0, f"{name} 缺透明区或为空图")
            self.cache[name]=(art.crop(box),box)
        return self.cache[name]

    def evidence(self,img,j,u):
        Image,Draw,_=pil()
        sw,sh=self.source.size
        x,y,w,h=self.p["window"]
        left,top=round(x*self.w),round(y*self.h)
        width,height=round((x+w)*self.w)-left,round((y+h)*self.h)-top
        need(width>0 and height>0,"截图窗口过小")
        def view(rect):
            x,y,rw,rh=rect
            overview=min(width/sw,height/sh)
            scale=overview if self.recipe=="mark" else max(overview,min(width*.86/(rw*sw),height*.86/(rh*sh)))
            def offset(center,extent,bound):
                return (bound-extent)/2 if extent<=bound else max(bound-extent,min(0,bound/2-center*extent))
            return scale,offset(x+rw/2,sw*scale,width),offset(y+rh/2,sh*scale,height)
        prev=view(self.cues[j-1]["rect"] if j else [0,0,1,1])
        scale,ox,oy=(a+(b-a)*u for a,b in zip(prev,view(self.cues[j]["rect"])))
        source=self.source.convert("RGBA")
        mask=Draw.Draw(source)
        for future in self.cues[j+1:]:
            x,y,rw,rh=future["rect"]
            mask.rectangle((int(x*sw),int(y*sh),ceil((x+rw)*sw),ceil((y+rh)*sh)),fill=(0,0,0,0))
        crop=source.transform((width,height),Image.Transform.AFFINE,
            (1/scale,0,-ox/scale,0,1/scale,-oy/scale),Image.Resampling.BICUBIC)
        img.alpha_composite(crop,(left,top))

    def place(self,img,name,progress,mode,travel=(0,0)):
        Image,Draw,_=pil()
        layer,(x,y,_,_)=self.layer(name)
        w,h=layer.size
        if progress<1:
            if mode=="ring":
                mask=Image.new("L",(w,h))
                radius=ceil((w*w+h*h)**.5/2)
                Draw.Draw(mask).pieslice((w//2-radius,h//2-radius,w//2+radius,h//2+radius),
                                         170,170+360*progress,fill=255)
                layer=Image.composite(layer,Image.new("RGBA",layer.size),mask)
            elif mode=="line":
                layer=layer.crop((0,0,max(1,round(w*progress)),h))
            else:
                layer=layer.copy()
                layer.putalpha(layer.getchannel("A").point(lambda a:round(a*progress)))
                x+=round(self.w*travel[0]*(1-progress))
                y+=round(self.h*travel[1]*(1-progress))
        need(0<=x and 0<=y and x+layer.width<=self.w and y+layer.height<=self.h,
             f"{name} 运动路径越界，核对画面与位移")
        if self.zone:
            left,right = self.zone[2:] or (0,self.w)
            need(self.zone[0]<=y and y+layer.height<=self.zone[1] and left<=x and x+layer.width<=right,
                 f"{name} 动效越出贴片安全区")
        elif self.subtitle:
            top,bottom = self.subtitle
            need(y+layer.height <= top*self.h or y >= bottom*self.h, f"{name} 动效占用字幕带")
        img.alpha_composite(layer,(x,y))

    def frame(self,f):
        Image,_,_=pil()
        p,r=self.p,self.recipe
        need(p["a"]<=f<p["b"],"预览帧越界")
        img=self.plate.copy() if self.plate is not None else Image.new("RGBA",(self.w,self.h))
        shown=[c for c in self.cues if c["show"]<=f]
        if not shown:
            return img
        current=shown[-1]
        z=min(1,(f-current["show"]+1)/(current["done"]-current["show"]+1))
        u=z*z*(3-2*z)
        if r in ("focus","mark"):
            self.evidence(img,len(shown)-1,u)
        if r in ("line","ring"):
            self.place(img,current["art"],1,"still")
            self.place(img,current["stroke"],u,r)
        else:
            self.place(img,current["art"],u,r,current.get("travel",(0,0)))
        return img


def render(plan,p,zone,base,cues,path,layers):
    shot = Shot(plan,p,zone,base,cues)
    frames = range(p["a"],p["b"])
    w,h = plan["size"]
    fps = Fraction(str(plan["fps"]))
    need(not path.exists() and not path.is_symlink(), f"保护在用文件，需新输出路径 {path}")
    if zone:
        def argb():
            Image = pil()[0]
            for f in frames:
                red,green,blue,alpha = shot.frame(f).split()
                yield Image.merge("RGBA",(alpha,red,green,blue)).tobytes()
        layers.encode(path,plan,argb(),len(frames))
        return
    need(path.suffix.lower() == ".mp4" and w%2 == h%2 == 0, "全屏动效需偶数宽高、MP4 新路径")
    with tempfile.TemporaryDirectory(dir=path.parent) as tmp:
        out = Path(tmp)/"shot.mp4"
        cmd = layers.FF+["-f","rawvideo","-pixel_format","rgb24","-video_size",f"{w}x{h}",
                         "-framerate",str(fps),"-i","-","-an","-vf","scale=out_color_matrix=bt709",
                         "-c:v","libx264","-crf","15","-pix_fmt","yuv420p","-colorspace","bt709",
                         "-color_primaries","bt709","-color_trc","bt709","-video_track_timescale",str(fps.numerator),str(out)]
        with subprocess.Popen(cmd,stdin=subprocess.PIPE) as proc:
            try:
                for f in frames:
                    proc.stdin.write(shot.frame(f).convert("RGB").tobytes())
            finally:
                proc.stdin.close()
        need(not proc.returncode, "全屏渲染失败")
        layers.check_movie(out,plan["size"],fps,len(frames),False)
        subprocess.run(layers.FF+["-i",str(out),"-f","null","-"],check=True)
        os.link(out,path)


def timing(plan,p,base):
    """本地三维、HyperFrames 或 Remotion 读取同一份片内帧号。"""
    if "aspect" in plan:
        from canvas import item_aspect
        item_aspect(plan)
    fps=Fraction(str(plan["fps"]))
    cues=resolve(plan,p,words_for(plan,base))
    need(cues,"当前镜头尚未标动作")
    table = dict(id=p["id"],fps=str(fps),size=plan["size"],start=p["a"],length=p["b"]-p["a"],
                 cues=[dict(c,show=c["show"]-p["a"],done=c["done"]-p["a"]) for c in cues])
    if "zone" in plan:
        table["zone"] = plan["zone"]
    return table


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--plan",type=Path,required=True)
    cli.add_argument("--id",required=True)
    opts=cli.parse_args()
    try:
        plan=json.loads(opts.plan.read_bytes())
        part, = [p for p in plan["parts"] if p["id"]==opts.id]
        need(type(part["a"]) is int and type(part["b"]) is int and 0<=part["a"]<part["b"]<=plan["frames"]
             and 0<Fraction(str(plan["fps"]))<=240,"区间或帧率不符")
        print(json.dumps(timing(plan,part,opts.plan.resolve().parent),ensure_ascii=False,allow_nan=False))
    except (ValueError,KeyError,OSError,TypeError,IndexError,ArithmeticError) as e:
        cli.error(str(e))
