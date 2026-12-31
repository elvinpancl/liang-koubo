"""One resolver for the editing tools and the separately installable workbench."""
import argparse
from functools import lru_cache
import os
from pathlib import Path
import shutil
import subprocess
import sys


class ToolMissing(OSError):
    """A local prerequisite is missing. No conclusion about the media."""


def _paths(name):
    # An explicit setting is a preference, not evidence of a working executable.
    values = [os.getenv(name.upper())]
    if name == "ffmpeg":
        values.append(os.getenv("LIANG_FFMPEG"))
    values.extend([name, f"/opt/homebrew/bin/{name}", f"/usr/local/bin/{name}",
                   f"/Applications/VideoFusion-macOS.app/Contents/Resources/{name}"])
    seen = set()
    for value in values:
        path = shutil.which(os.path.expanduser(value)) if value else None
        if path and os.path.realpath(path) not in seen:
            seen.add(os.path.realpath(path))
            yield os.path.abspath(path)


@lru_cache(maxsize=32)
def _capabilities(path, name, mtime, kind="muxers"):
    try:
        args = ["-hide_banner", "-" + kind] if name == "ffmpeg" else ["-version"]
        if kind == "setts":
            args = ["-hide_banner", "-h", "bsf=setts"]
        run = subprocess.run([path, *args], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.STDOUT, timeout=6, text=True, errors="replace")
    except (OSError, subprocess.TimeoutExpired):
        return None
    if run.returncode:
        return None
    if name == "ffprobe":
        return {"probe"} if "ffprobe version" in run.stdout else None
    if kind == "setts":
        return {line.split()[0] for line in run.stdout.splitlines() if line.lstrip().startswith("-")}
    if kind == "filters":
        return {f[1] for line in run.stdout.splitlines()
                if len(f := line.split()) > 2 and "->" in f[2]}
    muxers = {fields[1] for line in run.stdout.splitlines()
              if len(fields := line.split()) >= 2 and "E" in fields[0] and len(fields[0]) <= 2}
    return muxers if "mp4" in muxers else None


def _resolve(name, required=False, filters=(), prescale=False, setts=False):
    fallback = None
    for path in _paths(name):
        try:
            mtime = Path(path).stat().st_mtime_ns
            supported = _capabilities(path, name, mtime)
            if filters and not set(filters).issubset(_capabilities(path, name, mtime, "filters") or ()):
                continue
            if setts or prescale:
                options = _capabilities(path, name, mtime, "setts") or set()
                if not {"-pts", "-dts", "-duration", "-time_base"}.issubset(options):
                    continue
                if prescale and "-prescale" not in options:
                    continue
                if not {"wav", "streamhash"}.intersection(supported or ()):
                    continue
        except OSError:
            continue
        if not supported:
            continue
        if name == "ffprobe" or "streamhash" in supported:
            return path
        fallback = fallback or path
    if fallback and not required:
        return fallback
    detail = "支持 streamhash 的 FFmpeg" if required else name
    if filters:
        detail += "，所需滤镜 " + "、".join(filters)
    if setts or prescale:
        detail += "，需支持 setts（pts、dts、duration、time_base）及 wav 或 streamhash"
    if prescale:
        detail += "，需支持 prescale 选项"
    raise ToolMissing(f"本机缺少可用的 {detail}，请通过 {name.upper()} 指向可执行文件。尚未核验媒体内容。")


def ffmpeg(*, streamhash=False, filters=(), prescale=False, setts=False):
    return _resolve("ffmpeg", streamhash, filters, prescale, setts)


def timestamp_tool():
    """Return a usable remuxer and the two optional capabilities on that same binary."""
    tool = ffmpeg(setts=True)
    mtime = Path(tool).stat().st_mtime_ns
    return (tool, "-prescale" in _capabilities(tool, "ffmpeg", mtime, "setts"),
            "streamhash" in _capabilities(tool, "ffmpeg", mtime))


def ffprobe():
    return _resolve("ffprobe")


class _Command(os.PathLike):
    """Lazy so listing commands and reading notes need no system media tools."""
    def __init__(self, find):
        self.find = find

    def __fspath__(self):
        return self.find()

    def __str__(self):
        return os.fspath(self)


FF = [_Command(ffmpeg), "-nostdin", "-v", "error", "-xerror"]
PROBE = _Command(ffprobe)


def main():
    parser = argparse.ArgumentParser(description="显示可用的本机媒体工具，默认优先支持逐流比对的版本。")
    parser.add_argument("tool", choices=("ffmpeg", "ffprobe"))
    parser.add_argument("--streamhash", action="store_true", help="要求 FFmpeg 支持逐流哈希")
    parser.add_argument("--setts", action="store_true", help="要求 FFmpeg 可还原导出的时间戳")
    args = parser.parse_args()
    if (args.streamhash or args.setts) and args.tool != "ffmpeg":
        parser.error("--streamhash 和 --setts 仅用于 ffmpeg")
    try:
        print(ffprobe() if args.tool == "ffprobe" else ffmpeg(streamhash=args.streamhash, setts=args.setts))
    except ToolMissing as error:
        sys.exit(str(error))


if __name__ == "__main__":
    main()
