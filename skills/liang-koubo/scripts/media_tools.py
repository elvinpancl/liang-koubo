"""The shared resolver lives with the workbench so it also works when installed alone."""
from pathlib import Path
import runpy

source = Path(__file__).resolve().parents[2] / "liang-koubo-review/scripts/media_tools.py"
if not source.is_file():
    raise SystemExit("缺少同包的审核工作台媒体工具，请核对本机 Skill 目录。")
_tools = runpy.run_path(str(source))
ffmpeg, ffprobe, ToolMissing, FF, PROBE = (_tools[k] for k in ("ffmpeg", "ffprobe", "ToolMissing", "FF", "PROBE"))
timestamp_tool = _tools["timestamp_tool"]

if __name__ == "__main__":
    _tools["main"]()
