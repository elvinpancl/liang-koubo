"""Scale measured glyph ink heights to a phone preview. Does not perform OCR."""
import argparse
import math

def positive(value):
    number = float(value)
    if not math.isfinite(number) or number <= 0:
        raise argparse.ArgumentTypeError("须为有限正数")
    return number

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--width", type=positive, default=1080, help="成片宽度")
    parser.add_argument("--height", type=positive, help="成片高度，横屏请同时传宽高")
    parser.add_argument("--preview", type=positive, help="指定预览宽度，省略按手机全屏短边 360 计算")
    parser.add_argument("--body", type=positive, nargs="+", help="正文各处实测字高")
    parser.add_argument("--key", type=positive, nargs="+", help="重点各处实测字高")
    parser.add_argument("--scale", type=positive, default=1, help="仅设计阶段填总缩放，成片实测保持 1")
    args = parser.parse_args()
    if not (args.body or args.key):
        parser.error("至少传入一组实测字高")
    preview = args.preview or 360 * args.width / min(args.width, args.height or args.width)
    small = False
    for name, heights, target in (("说明", args.body, 16), ("重点", args.key, 20)):
        for n, px in enumerate(heights or [], 1):
            actual = px * args.scale * preview / args.width
            print(f"{name} {n} 预览宽 {preview:g}，手机等效 {actual:.2f} px，建议起点 {target} px，"
                  + ("需复查放大" if actual < target else "仍需实看"))
            small |= actual < target
    return int(small)

if __name__ == "__main__":
    raise SystemExit(main())
