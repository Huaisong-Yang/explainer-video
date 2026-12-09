#!/usr/bin/env python3
"""Render animated HTML5/SVG/Canvas explainer scenes via Headless Chrome/Edge CDP + FFmpeg."""

from __future__ import annotations

import argparse
import asyncio
import base64
import json
import os
import shutil
import socket
import subprocess
import tempfile
import threading
import time
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import imageio_ffmpeg
import websockets

SKILL_ROOT = Path(__file__).resolve().parent.parent
TEMPLATES_DIR = SKILL_ROOT / "templates"
FONTS_DIR = SKILL_ROOT / "resources" / "fonts"


def get_ffmpeg() -> str:
    return imageio_ffmpeg.get_ffmpeg_exe()


def find_browser(explicit_path: str | None = None) -> str:
    """Locate Chrome, Edge, or Chromium executable across Windows, macOS, and Linux."""
    if explicit_path:
        p = Path(explicit_path)
        if p.exists():
            return str(p)
        raise FileNotFoundError(f"Specified browser not found: {explicit_path}")

    candidates = [
        shutil.which("chrome"),
        shutil.which("google-chrome"),
        shutil.which("chromium"),
        shutil.which("msedge"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
        "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
        "/usr/bin/google-chrome",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ]
    for c in candidates:
        if c and Path(c).exists():
            return str(c)
    raise FileNotFoundError(
        "Could not find Chrome, Edge, or Chromium. Pass --browser <path> to specify it."
    )


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


class _AssetHandler(SimpleHTTPRequestHandler):
    """Serve templates, local fonts, and project assets cleanly over localhost."""

    def __init__(self, *args, assets_dir: Path | None = None, **kwargs):
        self.assets_dir = assets_dir
        super().__init__(*args, **kwargs)

    def translate_path(self, path: str) -> str:
        clean = path.split("?", 1)[0].split("#", 1)[0]
        if clean.startswith("/fonts/"):
            rel = clean[len("/fonts/"):].lstrip("/")
            return str(FONTS_DIR / rel)
        if clean.startswith("/assets/") and self.assets_dir:
            rel = clean[len("/assets/"):].lstrip("/")
            return str(self.assets_dir / rel)
        rel = clean.lstrip("/") or "stage.html"
        return str(TEMPLATES_DIR / rel)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return


class _QuietHTTPServer(ThreadingHTTPServer):
    """ThreadingHTTPServer that ignores benign client socket reset errors."""

    def handle_error(self, request, client_address) -> None:
        import sys

        _, exc, _ = sys.exc_info()
        if isinstance(exc, (ConnectionResetError, BrokenPipeError)):
            return
        super().handle_error(request, client_address)


class LocalAssetServer:
    """Context manager running a background HTTP server on 127.0.0.1:<port>."""

    def __init__(self, assets_dir: Path | None = None) -> None:
        self.assets_dir = assets_dir
        self.server: ThreadingHTTPServer | None = None
        self.thread: threading.Thread | None = None
        self.port: int = 0

    def __enter__(self) -> "LocalAssetServer":
        handler = partial(_AssetHandler, assets_dir=self.assets_dir)
        self.server = _QuietHTTPServer(("127.0.0.1", 0), handler)
        self.port = int(self.server.server_address[1])
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        if self.server:
            self.server.shutdown()
            self.server.server_close()


class CDPBrowserTab:
    """Async context manager managing an isolated headless browser instance & CDP tab."""

    def __init__(self, browser_exe: str, width: int = 1920, height: int = 1080) -> None:
        self.browser_exe = browser_exe
        self.width = width
        self.height = height
        self.port = _free_port()
        self.user_data_dir = Path(tempfile.mkdtemp(prefix="explainer_cdp_"))
        self.proc: subprocess.Popen | None = None
        self.ws = None
        self._msg_id = 0

    async def __aenter__(self) -> "CDPBrowserTab":
        cmd = [
            self.browser_exe,
            "--headless=new",
            "--disable-gpu",
            "--no-sandbox",
            f"--remote-debugging-port={self.port}",
            f"--user-data-dir={self.user_data_dir}",
            f"--window-size={self.width},{self.height}",
            "--no-first-run",
            "--no-default-browser-check",
            "--hide-scrollbars",
            "--mute-audio",
            "--disable-background-timer-throttling",
            "--disable-renderer-backgrounding",
            "about:blank",
        ]
        self.proc = subprocess.Popen(
            cmd,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        ws_url = None
        deadline = time.monotonic() + 20.0
        while time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(
                    f"http://127.0.0.1:{self.port}/json/list", timeout=1.0
                ) as resp:
                    targets = json.loads(resp.read().decode("utf-8"))
                page_targets = [t for t in targets if t.get("type") == "page"]
                if page_targets and page_targets[0].get("webSocketDebuggerUrl"):
                    ws_url = page_targets[0]["webSocketDebuggerUrl"]
                    break
            except Exception:
                await asyncio.sleep(0.2)

        if not ws_url:
            raise RuntimeError("Timed out waiting for headless browser CDP endpoint")

        self.ws = await websockets.connect(ws_url, max_size=32 * 1024 * 1024)
        await self.send("Page.enable")
        await self.send("Runtime.enable")
        await self.send(
            "Emulation.setDeviceMetricsOverride",
            {
                "width": self.width,
                "height": self.height,
                "deviceScaleFactor": 1,
                "mobile": False,
            },
        )
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb) -> None:
        if self.ws is not None:
            try:
                await self.ws.close()
            except Exception:
                pass
        if self.proc is not None:
            try:
                self.proc.terminate()
                self.proc.wait(timeout=4)
            except Exception:
                try:
                    self.proc.kill()
                except Exception:
                    pass
        shutil.rmtree(self.user_data_dir, ignore_errors=True)

    async def send(self, method: str, params: dict | None = None) -> dict:
        self._msg_id += 1
        cid = self._msg_id
        payload = {"id": cid, "method": method, "params": params or {}}
        await self.ws.send(json.dumps(payload))
        while True:
            raw = await self.ws.recv()
            msg = json.loads(raw)
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP error on {method}: {msg['error']}")
                return msg.get("result", {})

    async def evaluate(self, expr: str, await_promise: bool = False):
        res = await self.send(
            "Runtime.evaluate",
            {
                "expression": expr,
                "awaitPromise": await_promise,
                "returnByValue": True,
            },
        )
        if "exceptionDetails" in res:
            raise RuntimeError(f"JS exception: {res['exceptionDetails']}")
        return res.get("result", {}).get("value")

    async def navigate_and_wait_fonts(self, url: str) -> None:
        await self.send("Page.navigate", {"url": url})
        # Wait until DOM ready and custom @font-face fonts finish loading
        for _ in range(80):
            ready = await self.evaluate("document.readyState")
            if ready == "complete":
                break
            await asyncio.sleep(0.1)
        await self.evaluate("document.fonts.ready.then(() => true)", await_promise=True)
        await asyncio.sleep(0.15)

    async def screenshot_bytes(self, fmt: str = "jpeg", quality: int = 94) -> bytes:
        params: dict = {"format": fmt}
        if fmt == "jpeg":
            params["quality"] = quality
        res = await self.send("Page.captureScreenshot", params)
        return base64.b64decode(res["data"])


def _find_active_cue(cues: list[dict], t: float) -> tuple[int, str]:
    for idx, c in enumerate(cues):
        if float(c["start_sec"]) <= t <= float(c["end_sec"]):
            return idx, str(c.get("subtitle_text", ""))
    # If between cues or tail hold, keep last reached cue index for highlight state, blank subtitle
    last_idx = -1
    for idx, c in enumerate(cues):
        if t >= float(c["start_sec"]):
            last_idx = idx
    return last_idx, ""


async def _render_previews_async(
    storyboard: dict,
    out_dir: Path,
    base_url: str,
    browser_exe: str,
) -> list[Path]:
    previews_dir = out_dir / "previews"
    previews_dir.mkdir(parents=True, exist_ok=True)
    saved: list[Path] = []

    async with CDPBrowserTab(browser_exe) as tab:
        # 1. Render Cover PNG
        await tab.navigate_and_wait_fonts(f"{base_url}/cover.html")
        await tab.evaluate(f"window.initCover({json.dumps(storyboard, ensure_ascii=False)})")
        await asyncio.sleep(0.1)
        cover_path = out_dir / "cover.png"
        cover_path.write_bytes(await tab.screenshot_bytes(fmt="png"))
        print(f"[saved] {cover_path}")

        # 2. Render each scene preview at ~65% reveal
        await tab.navigate_and_wait_fonts(f"{base_url}/stage.html")
        await tab.evaluate(
            f"window.initStoryboard({json.dumps({'storyboard': storyboard, 'manifest': None}, ensure_ascii=False)})"
        )

        scenes = storyboard.get("scenes", [])
        for s_idx, scene in enumerate(scenes):
            dur = float(scene.get("min_duration", 14.0))
            sample_t = max(1.8, dur * 0.65)
            cues = scene.get("cues", [])
            cue_idx = min(len(cues) - 1, max(0, len(cues) // 2)) if cues else -1
            sub_txt = cues[cue_idx].get("subtitle_text", "") if cue_idx >= 0 else ""
            await tab.evaluate(
                f"window.renderSceneAt({s_idx}, {sample_t:.3f}, {cue_idx}, {json.dumps(sub_txt, ensure_ascii=False)})"
            )
            p_path = previews_dir / f"scene_{s_idx + 1:02d}.png"
            p_path.write_bytes(await tab.screenshot_bytes(fmt="png"))
            saved.append(p_path)
            print(f"[preview] {p_path}")

    return saved


def render_previews(storyboard_path: Path, browser_path: str | None = None) -> list[Path]:
    """Render cover.png and one preview PNG per scene."""
    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    out_dir = Path("output") / storyboard["slug"]
    assets_dir = out_dir / "assets"
    browser_exe = find_browser(browser_path)

    with LocalAssetServer(assets_dir=assets_dir) as srv:
        base_url = f"http://127.0.0.1:{srv.port}"
        return asyncio.run(_render_previews_async(storyboard, out_dir, base_url, browser_exe))


def render_cover(storyboard_path: Path, browser_path: str | None = None) -> Path:
    """Render only cover.png."""
    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    out_dir = Path("output") / storyboard["slug"]
    assets_dir = out_dir / "assets"
    browser_exe = find_browser(browser_path)

    async def _run() -> Path:
        async with CDPBrowserTab(browser_exe) as tab:
            await tab.navigate_and_wait_fonts(f"{base_url}/cover.html")
            await tab.evaluate(f"window.initCover({json.dumps(storyboard, ensure_ascii=False)})")
            await asyncio.sleep(0.1)
            cover_path = out_dir / "cover.png"
            cover_path.parent.mkdir(parents=True, exist_ok=True)
            cover_path.write_bytes(await tab.screenshot_bytes(fmt="png"))
            print(f"[saved] {cover_path}")
            return cover_path

    with LocalAssetServer(assets_dir=assets_dir) as srv:
        base_url = f"http://127.0.0.1:{srv.port}"
        return asyncio.run(_run())


async def _render_single_scene_async(
    storyboard: dict,
    manifest: dict,
    scene_idx: int,
    out_mp4: Path,
    base_url: str,
    browser_exe: str,
    fps: int,
    burn_subtitles: bool,
) -> Path:
    scene_m = manifest["scenes"][scene_idx]
    duration = float(scene_m["duration_sec"])
    cues = scene_m.get("cues", [])
    n_frames = max(1, int(round(duration * fps)))
    ffmpeg = get_ffmpeg()

    ff_cmd = [
        ffmpeg,
        "-y",
        "-f",
        "image2pipe",
        "-vcodec",
        "mjpeg",
        "-framerate",
        str(fps),
        "-i",
        "-",
        "-c:v",
        "libx264",
        "-crf",
        "17",
        "-preset",
        "medium",
        "-pix_fmt",
        "yuv420p",
        "-r",
        str(fps),
        str(out_mp4),
    ]
    ff_proc = subprocess.Popen(
        ff_cmd,
        stdin=subprocess.PIPE,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )

    try:
        async with CDPBrowserTab(browser_exe) as tab:
            await tab.navigate_and_wait_fonts(f"{base_url}/stage.html")
            init_payload = json.dumps({"storyboard": storyboard, "manifest": manifest}, ensure_ascii=False)
            await tab.evaluate(f"window.initStoryboard({init_payload})")

            for f_idx in range(n_frames):
                t = f_idx / fps
                cue_idx, sub_txt = _find_active_cue(cues, t)
                if not burn_subtitles:
                    sub_txt = ""
                await tab.evaluate(
                    f"window.renderSceneAt({scene_idx}, {t:.5f}, {cue_idx}, {json.dumps(sub_txt, ensure_ascii=False)})"
                )
                jpg_bytes = await tab.screenshot_bytes(fmt="jpeg", quality=94)
                assert ff_proc.stdin is not None
                ff_proc.stdin.write(jpg_bytes)

        if ff_proc.stdin:
            ff_proc.stdin.close()
        stderr_out = ff_proc.stderr.read().decode("utf-8", errors="replace") if ff_proc.stderr else ""
        ret = ff_proc.wait()
        if ret != 0:
            raise RuntimeError(f"ffmpeg failed on scene {scene_idx + 1} ({ret}):\n{stderr_out}")
    except Exception:
        if ff_proc.poll() is None:
            ff_proc.kill()
        raise

    print(f"[rendered] Scene {scene_idx + 1}/{len(manifest['scenes'])}: {out_mp4.name} ({n_frames} frames)")
    return out_mp4


def _render_scene_worker(
    storyboard: dict,
    manifest: dict,
    scene_idx: int,
    out_mp4: Path,
    base_url: str,
    browser_exe: str,
    fps: int,
    burn_subtitles: bool,
) -> Path:
    return asyncio.run(
        _render_single_scene_async(
            storyboard=storyboard,
            manifest=manifest,
            scene_idx=scene_idx,
            out_mp4=out_mp4,
            base_url=base_url,
            browser_exe=browser_exe,
            fps=fps,
            burn_subtitles=burn_subtitles,
        )
    )


def render_all_scenes(
    storyboard_path: Path,
    manifest_path: Path,
    bgm_wav: Path,
    fps: int = 24,
    workers: int = 3,
    burn_subtitles: bool = True,
    browser_path: str | None = None,
) -> Path:
    """Render all scenes in parallel via Headless CDP and mux with voiceover + BGM."""
    storyboard = json.loads(storyboard_path.read_text(encoding="utf-8"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    slug = storyboard["slug"]
    out_dir = Path("output") / slug
    work_dir = out_dir / "_work"
    video_dir = work_dir / "video"
    video_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = out_dir / "assets"
    browser_exe = find_browser(browser_path)

    n_scenes = len(manifest["scenes"])
    scene_mp4s = [video_dir / f"scene_{i + 1:02d}.mp4" for i in range(n_scenes)]

    with LocalAssetServer(assets_dir=assets_dir) as srv:
        base_url = f"http://127.0.0.1:{srv.port}"
        with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
            futures = [
                pool.submit(
                    _render_scene_worker,
                    storyboard,
                    manifest,
                    i,
                    scene_mp4s[i],
                    base_url,
                    browser_exe,
                    fps,
                    burn_subtitles,
                )
                for i in range(n_scenes)
            ]
            for fut in futures:
                fut.result()

    # Concat all scene clips frame-accurately
    concat_txt = video_dir / "concat_video.txt"
    concat_txt.write_text(
        "\n".join(f"file '{p.resolve().as_posix()}'" for p in scene_mp4s),
        encoding="utf-8",
    )
    joined_video = work_dir / "joined_video.mp4"
    ffmpeg = get_ffmpeg()

    def _run_ff(cmd_args: list[str]) -> None:
        proc = subprocess.run(
            [ffmpeg, "-y", *cmd_args],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if proc.returncode != 0:
            raise RuntimeError(f"ffmpeg failed ({proc.returncode}):\n{proc.stderr}")

    _run_ff(["-f", "concat", "-safe", "0", "-i", str(concat_txt), "-c", "copy", str(joined_video)])

    full_voice = Path(manifest["full_voice_wav"])
    final_mp4 = out_dir / "final.mp4"
    _run_ff(
        [
            "-i",
            str(joined_video),
            "-i",
            str(full_voice),
            "-i",
            str(bgm_wav),
            "-filter_complex",
            (
                "[1:a]aresample=48000,asplit=2[voice][voice_sc];"
                "[2:a]aresample=48000,volume=0.34[bgm_pre];"
                "[bgm_pre][voice_sc]sidechaincompress=threshold=0.02:ratio=4.5:attack=45:release=350[bgm_ducked];"
                "[voice][bgm_ducked]amix=inputs=2:duration=first:dropout_transition=2:normalize=0,"
                "alimiter=limit=0.95[aout]"
            ),
            "-map",
            "0:v",
            "-map",
            "[aout]",
            "-c:v",
            "copy",
            "-c:a",
            "aac",
            "-ar",
            "48000",
            "-ac",
            "2",
            "-b:a",
            "192k",
            "-movflags",
            "+faststart",
            str(final_mp4),
        ]
    )
    print(f"[saved] {final_mp4}")
    return final_mp4


def main() -> None:
    parser = argparse.ArgumentParser(description="Render explainer video via Headless Chrome CDP")
    parser.add_argument("--storyboard", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, default=None)
    parser.add_argument("--bgm", type=Path, default=None)
    parser.add_argument("--preview-only", action="store_true")
    parser.add_argument("--fps", type=int, default=24)
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--no-burn-subtitles", action="store_true")
    parser.add_argument("--browser", type=str, default=None)
    args = parser.parse_args()

    if args.preview_only:
        render_previews(args.storyboard, browser_path=args.browser)
        return

    if not args.manifest or not args.bgm:
        raise ValueError("--manifest and --bgm are required when not using --preview-only")

    render_cover(args.storyboard, browser_path=args.browser)
    render_all_scenes(
        args.storyboard,
        args.manifest,
        args.bgm,
        fps=args.fps,
        workers=args.workers,
        burn_subtitles=not args.no_burn_subtitles,
        browser_path=args.browser,
    )


if __name__ == "__main__":
    main()
