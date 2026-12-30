"""逐条判断口播交付画幅。只读原片和已有明文工程，不写草稿或裁切。"""
import argparse
import json
from pathlib import Path
import subprocess
import sys

sys.dont_write_bytecode = True

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080), "4:3": (1440, 1080)}
# 备用检测带只用于首次取样。已有手调、逐帧实测优先。
ZONES = {"9:16": (.60, .90), "16:9": (.86, .97), "4:3": (.84, .97)}
# 以 1080 高成片量得的正文可见中心和字高，并非编辑器面板字号。
CAPTIONS = {"16:9": (990, 62), "4:3": (990, 70)}


def aspect_of(size):
    if (not isinstance(size, (list, tuple)) or len(size) != 2 or
            any(type(v) is not int or v <= 0 for v in size)):
        raise ValueError("画布宽高须为两个正整数")
    w, h = size
    # 兼容 1444 × 1080 等旧工程。容差只用于选布局，绝不改写原尺寸。
    for key, (x, y) in SIZES.items():
        if abs(w*y-h*x) <= .005*h*x:
            return key
    raise ValueError(f"{w} × {h} 不属于已知口播画幅，请核对目标比例")


def item_aspect(item):
    if item.get("status") == "pending":
        raise ValueError("横屏交付画幅待定，请先按批次确认 4∶3 或 16∶9")
    if "size" not in item:
        if "aspect" in item:
            raise ValueError("时间线已选画幅但缺少交付宽高")
        return None  # 旧时间线
    key = aspect_of(item["size"])
    if item.get("aspect", key) != key:
        raise ValueError("时间线的画幅与交付宽高不一致")
    return key


def draft_size(draft):
    config = draft.get("canvas_config") or {}
    if not (config.get("width") or config.get("height")):
        return None
    size = [config["width"], config["height"]]
    aspect = aspect_of(size)
    if config.get("ratio") in SIZES and config["ratio"] != aspect:
        raise ValueError("剪映画布比例与尺寸冲突，先核对最新工程")
    return size


def source_size(path):
    from frame_scan import info
    _, width, height = info(path.resolve(strict=True))
    return [width, height]


def choose(sources, *, aspect=None, size=None, draft=None, center_y=None):
    """每次同一条成片。仅主讲素材有投票权，用户指定或现用工程可排除混拍歧义。"""
    saved = draft_size(draft) if draft is not None else None
    if draft is not None and not saved:
        raise ValueError("工程未提供有效画布，请按实际画布指定 --size")
    if size and saved and list(size) != saved:
        raise ValueError("目标尺寸与手调工程冲突，另做版本时请分开指定")
    target = size or saved
    if target:
        key = aspect_of(target)
        if aspect and aspect != key:
            raise ValueError("指定比例与目标画布不一致")
        aspect = key
    if not aspect:
        if sources and all(type(w) is type(h) is int and w>h>0 for w,h in sources):
            return dict(status="pending", orientation="landscape", sources=sources,
                        choices=["4:3", "16:9"], recommended="4:3",
                        question="这批横屏要 4∶3 还是 16∶9？推荐 4∶3。",
                        reason="横屏原片只能确定方向，交付画幅待定。合并本批未定条目问一次，确认前不要开工。")
        ratios = {aspect_of(s) for s in sources}
        if len(ratios) != 1:
            raise ValueError("缺少主讲画幅或主讲素材混拍，请核对本条目标画幅")
        aspect = ratios.pop()
    if not target:
        # 单一尺寸尽量保留原生像素，混分辨率或另转比例时给出常用画布。
        if sources and len(set(map(tuple, sources))) == 1:
            try:
                if aspect_of(sources[0]) == aspect:
                    target = sources[0]
            except ValueError:
                pass  # 明确另转比例时只提示重构图，不替用户裁原片。
        if not target:
            target = SIZES[aspect]
    w, h = target
    plan = dict(aspect=aspect, size=[w, h], zone=list(ZONES[aspect]),
                sources=sources, reframe=[i for i, (x, y) in enumerate(sources, 1) if x*h != w*y])
    if aspect == "4:3":
        # 只提供转正后的原片坐标供试排，保留整段高度。已有手调裁框优先。
        candidates = []
        for i, (x,y) in enumerate(sources,1):
            if x*9 == y*16:
                width = round(y*w/h)
                candidates.append(dict(source=i, x=(x-width)//2, y=0, width=width, height=y))
        if candidates:
            plan["crop_start"] = candidates
    if center_y is not None and (aspect not in CAPTIONS or not 0 < center_y < 1):
        raise ValueError("--center-y 为横屏字幕实际中心距顶占画高的比例")
    if aspect in CAPTIONS:
        center, ink = CAPTIONS[aspect]
        if center_y is not None:
            center = 1080*center_y
            pad = ink/2160 + .02
            plan["zone"] = [max(0, round(center_y-pad, 4)), min(1, round(center_y+pad, 4))]
        plan["caption_px"] = dict(x=w/2, y=round(h*center/1080, 1), height=round(h*ink/1080, 1))
    return plan


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("sources", type=Path, nargs="*", help="同一条成片的主讲原片，不含插图和空镜")
    cli.add_argument("--draft", type=Path, help="最新可读的剪映草稿 JSON")
    cli.add_argument("--aspect", choices=SIZES, help="已确定的交付比例")
    cli.add_argument("--size", type=int, nargs=2, metavar=("宽", "高"), help="已确认的交付宽高")
    cli.add_argument("--center-y", type=float, help="保留横屏旧稿字幕中心距顶占画高的比例")
    args = cli.parse_args()
    try:
        draft = json.loads(args.draft.read_bytes()) if args.draft else None
        if args.draft and not isinstance(draft, dict):
            raise ValueError("草稿不是可读的剪映工程")
        result = choose([source_size(p) for p in args.sources], aspect=args.aspect,
                        size=args.size, draft=draft, center_y=args.center_y)
    except (OSError, ValueError, TypeError, KeyError, AttributeError, ArithmeticError,
            subprocess.SubprocessError) as exc:
        cli.error(f"无法确定画幅，未改动工程。{exc}")
    print(json.dumps(result, ensure_ascii=False))
    if result.get("status") == "pending":
        sys.exit(2)


if __name__ == "__main__":
    main()
