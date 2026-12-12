"""Record demo/player.html (fed with demo/conversation.json) into demo/caribe_digital_bot_demo.mp4."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
W, H = 540, 960

events = json.loads((HERE / "conversation.json").read_text(encoding="utf-8"))
html = (HERE / "player.html").read_text(encoding="utf-8").replace("__EVENTS__", json.dumps(events, ensure_ascii=False))
tmp = Path(tempfile.mkdtemp())
page_file = tmp / "demo.html"
page_file.write_text(html, encoding="utf-8")

with sync_playwright() as p:
    browser = p.chromium.launch()
    ctx = browser.new_context(viewport={"width": W, "height": H}, record_video_dir=str(tmp),
                              record_video_size={"width": W, "height": H})
    page = ctx.new_page()
    page.goto(page_file.as_uri())
    page.wait_for_function("window.DONE === true", timeout=240_000, polling=500)
    video = page.video.path()
    ctx.close()
    browser.close()

out = HERE / "caribe_digital_bot_demo.mp4"
subprocess.run([imageio_ffmpeg.get_ffmpeg_exe(), "-y", "-loglevel", "error", "-i", str(video),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
                "-vf", "scale=720:1280:flags=lanczos", str(out)], check=True)
shutil.rmtree(tmp, ignore_errors=True)
print("saved", out, out.stat().st_size // 1024, "KB")
sys.exit(0)
