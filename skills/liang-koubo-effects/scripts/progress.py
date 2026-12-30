"""按已定主轨生成无声顶部细条，或从成片逐帧检查合成位置。"""
import argparse
from fractions import Fraction
from pathlib import Path
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "liang-koubo/scripts"))
from layers import FF, check_movie, need, save_new
from review import timing


def pixels(i, width, frames):
    # One visible pixel at the head, the entire width on the very last frame.
    return max(1, i * width // (frames - 1))


def render(target, width, height, fps, frames):
    front = bytes.fromhex("71e5c6") * width
    back = bytes.fromhex("213338") * width
    cmd = [*FF, "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{width}x{height}",
           "-r", str(fps), "-i", "-", "-an", "-vf",
           "scale=out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1",
           "-c:v", "libx264", "-preset", "veryfast", "-crf", "10", "-bf", "0",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709",
           "-movflags", "+faststart", "-n", str(target)]
    with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
        with proc.stdin:
            for i in range(frames):
                x = 3 * pixels(i, width, frames)
                proc.stdin.write((front[:x] + back[x:]) * height)
    need(proc.returncode == 0, "进度条编码失败")


def check(path, width, height, frames):
    """Compare all rows, including edges, so gaps, shifts and resets cannot pass."""
    cmd = [*FF, "-i", str(path), "-map", "0:v:0", "-vf",
           f"extractplanes=y,crop={width}:{height}:0:0,format=gray",
           "-vsync", "0", "-f", "rawvideo", "-"]
    mask = bytes(int(y >= 115) for y in range(256))
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        try:
            for i in range(frames):
                x = pixels(i, width, frames)
                row = b"\1" * x + bytes(width - x)
                frame = proc.stdout.read(width * height)
                need(frame.translate(mask) == row * height, f"第 {i} 帧顶部细条与预期 {x} 像素不符")
            need(not proc.stdout.read(1) and not proc.wait(), "进度条多帧或解码失败")
        finally:
            if proc.poll() is None:
                proc.terminate()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path, help="同尺寸、同帧率、零起点的审片版或带条成片")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--out", type=Path, help="写入新 MP4，不覆盖原文件")
    mode.add_argument("--check-top", action="store_true", help="检查输入成片最上沿")
    parser.add_argument("--height", type=int, help="偶数像素，短边 1080 时默认 4")
    args = parser.parse_args()
    meta = timing(args.video.resolve(strict=True))
    width, h = meta["size"]
    frames, fps = len(meta["pts"]) - 1, Fraction(meta["fps"])
    need(frames > 1 and not meta["variable"], "请先定版为恒定帧率，核对首尾时间与总帧数")
    height = args.height if args.height is not None else max(2, 2 * round(min(width, h) / 540))
    need(width % 2 == 0 and 2 <= height < h and height % 2 == 0, "细条宽高必须为正偶数，高度须小于画面")
    if args.out:
        dest = args.out.absolute()
        need(dest.suffix.lower() == ".mp4" and not dest.exists() and not dest.is_symlink(),
             "请用新的 .mp4 文件名，不能覆盖已有文件")
        with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
            track = Path(tmp) / "strip.mp4"
            render(track, width, height, fps, frames)
            check_movie(track, [width, height], fps, frames, False)
            check(track, width, height, frames)
            save_new(track, dest)
    else:
        check(args.video, width, height, frames)
    print(f"逐帧核对通过。顶部 {width} × {height}，{fps} 帧/秒，共 {frames} 帧，首帧 1 像素，末帧 {width} 像素。")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as error:
        sys.exit(f"进度条未完成，{error}")
