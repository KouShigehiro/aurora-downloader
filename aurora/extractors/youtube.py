"""YouTube 提取器（yt-dlp 引擎）.

实现思路:
- 解析: yt-dlp extract_info(download=False) 获取元数据；播放列表展开为
  多个独立任务（每个视频一个，享受统一队列/并发/重试展示）。
- 下载: 由 yt-dlp 执行（支持指定 format 选择画质/音轨、断点续传 continuedl）。
  高清画质按 IDM 方式分流：视频流与音频流分别下载，再由 ffmpeg 自动合并。
- 运行环境:
  - 求解 YouTube n 挑战需要 JavaScript 运行时（Node.js / Deno / QuickJS），
    搭配 yt-dlp-ejs 脚本包；此处自动探测并注入。
  - ffmpeg 优先使用打包内置（imageio-ffmpeg），回退系统 PATH。
- 前置条件: 公开视频免登录；会员/年龄限制视频需配置 Cookie。
"""
from __future__ import annotations

import os
import re
import shutil
import sys
from pathlib import Path

import yt_dlp

from ..config import ConfigStore
from ..logbus import get_logger
from ..models import ENGINE_YTDLP, SITE_LABELS, Site, WorkItem
from .. import cookies as cookie_store
from . import registry
from .base import BaseExtractor, ExtractError

log = get_logger("aurora.extractor.youtube")

_JS_RUNTIMES: dict | None = None       # None = 尚未探测（惰性缓存）
_FFMPEG_PATH: str | None = None
_FFMPEG_RESOLVED = False


def _js_runtimes() -> dict:
    """探测本机 JS 运行时（解 YouTube n 挑战用，优先 Deno > Node > QuickJS > Bun）.

    未探测到任何运行时时仅告警，不阻塞解析/下载流程。
    """
    global _JS_RUNTIMES
    if _JS_RUNTIMES is not None:
        return _JS_RUNTIMES

    node_paths = [
        Path(r"C:\Program Files\nodejs\node.exe"),
        Path(r"C:\Program Files (x86)\nodejs\node.exe"),
    ]
    local_appdata = os.environ.get("LOCALAPPDATA")
    if local_appdata:
        node_paths.append(Path(local_appdata) / "Programs" / "nodejs" / "node.exe")

    found: dict = {}
    for name, exe_names, extra_paths in (
        ("deno", ("deno",), (Path.home() / ".deno" / "bin" / "deno.exe",)),
        ("node", ("node",), tuple(node_paths)),
        ("quickjs", ("qjs",), ()),
        ("bun", ("bun",), ()),
    ):
        path = next((which for n in exe_names if (which := shutil.which(n))), None)
        if path is None:
            path = next((str(p) for p in extra_paths if p.is_file()), None)
        if path:
            found[name] = {"path": path}
    if not found:
        log.warning("未检测到 JavaScript 运行时（Node.js / Deno / QuickJS）："
                    "YouTube 下载可能失败，请安装 Node.js 或 Deno")
    _JS_RUNTIMES = found
    return found


def _ffmpeg_path() -> str | None:
    """ffmpeg 可执行文件：优先打包内置（imageio-ffmpeg），回退系统 PATH."""
    global _FFMPEG_PATH, _FFMPEG_RESOLVED
    if _FFMPEG_RESOLVED:
        return _FFMPEG_PATH
    _FFMPEG_RESOLVED = True
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if exe and Path(exe).is_file():
            _FFMPEG_PATH = exe
    except Exception:  # noqa: BLE001 未安装或资源缺失 → 回退系统 ffmpeg
        pass
    if not _FFMPEG_PATH and getattr(sys, "frozen", False):
        meipass = getattr(sys, "_MEIPASS", "")
        if meipass:  # 冻结环境兜底：直接扫描解包目录
            for cand in sorted(Path(meipass).glob("imageio_ffmpeg/binaries/ffmpeg*.exe")):
                _FFMPEG_PATH = str(cand)
                break
    if not _FFMPEG_PATH:
        _FFMPEG_PATH = shutil.which("ffmpeg")
    return _FFMPEG_PATH


def _ffmpeg_available() -> bool:
    return _ffmpeg_path() is not None


def _runtime_opts() -> dict:
    """JS 运行时 + ffmpeg 位置（解析与下载共用）."""
    opts: dict = {}
    runtimes = _js_runtimes()
    if runtimes:
        opts["js_runtimes"] = runtimes
    ffmpeg = _ffmpeg_path()
    if ffmpeg:
        opts["ffmpeg_location"] = ffmpeg
    return opts


def _base_opts(cfg, flat: bool = False) -> dict:
    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "skip_download": True,
        "ignoreerrors": False,
    }
    if flat:
        opts["extract_flat"] = "in_playlist"
    if cfg.proxy.strip():
        opts["proxy"] = cfg.proxy.strip()
    cookiefile = cookie_store.netscape_path_for_engines("youtube")
    if cookiefile:
        opts["cookiefile"] = cookiefile
    opts.update(_runtime_opts())   # n 挑战求解 + ffmpeg 位置
    return opts


class YoutubeExtractor(BaseExtractor):
    site = Site.YOUTUBE
    label = SITE_LABELS[Site.YOUTUBE]
    patterns = [re.compile(r"(?:youtube\.com|youtu\.be)/")]

    def domain_hint(self) -> str:
        return "www.youtube.com"

    # ------------------------------------------------------------------
    def resolve(self, url: str) -> list[WorkItem]:
        cfg = ConfigStore.get()
        flat_opts = _base_opts(cfg, flat=True)
        url = url.strip()
        try:
            with yt_dlp.YoutubeDL(flat_opts) as ydl:
                info = ydl.extract_info(url, download=False)
        except yt_dlp.utils.DownloadError as exc:
            raise ExtractError(f"YouTube 解析失败: {_friendly_error(str(exc))}") from exc

        if info.get("_type") == "playlist":
            entries = [e for e in (info.get("entries") or []) if e and e.get("id")]
            if not entries:
                raise ExtractError("播放列表为空或无法访问")
            limit = max(1, int(cfg.batch_limit))
            works = []
            for entry in entries[:limit]:
                vid = entry["id"]
                works.append(WorkItem(
                    site=self.site, work_id=vid,
                    page_url=f"https://www.youtube.com/watch?v={vid}",
                    title=entry.get("title") or f"YouTube 视频 {vid}",
                    author=entry.get("uploader") or info.get("uploader") or info.get("title") or "",
                    thumbnail_url=self._thumb_of(entry),
                    engine=ENGINE_YTDLP, kind="video",
                    extra={"url": f"https://www.youtube.com/watch?v={vid}",
                           "playlist": info.get("title") or ""},
                ))
            if len(entries) > limit:
                log.info("YouTube: 播放列表 %d 个条目，按批量上限取前 %d 个", len(entries), limit)
            return works

        return [self._work_from_info(info)]

    def _work_from_info(self, info: dict) -> WorkItem:
        vid = info.get("id") or ""
        return WorkItem(
            site=self.site, work_id=vid,
            page_url=info.get("webpage_url") or f"https://www.youtube.com/watch?v={vid}",
            title=info.get("title") or f"YouTube 视频 {vid}",
            author=info.get("uploader") or info.get("channel") or "",
            author_id=info.get("channel_id") or "",
            thumbnail_url=self._thumb_of(info),
            engine=ENGINE_YTDLP, kind="video",
            extra={"url": info.get("webpage_url") or f"https://www.youtube.com/watch?v={vid}"},
        )

    @staticmethod
    def _thumb_of(info: dict) -> str:
        thumbs = info.get("thumbnails") or []
        if thumbs and isinstance(thumbs[-1], dict):
            return thumbs[-1].get("url") or ""
        return info.get("thumbnail") or ""


# ----------------------------------------------------------------------
# 结构化下载选项（「YouTube 专用面板」/ 设置页默认值 → yt-dlp 参数）
# ----------------------------------------------------------------------

_HEIGHTS = (0, 2160, 1440, 1080, 720, 480, 360)   # 0 = 最佳（不设上限）
_CONTAINERS = ("auto", "mp4", "mkv")
_AUDIO_ABRS = (0, 192, 128)                       # 0 = 最佳
_AUDIO_FORMATS = ("native", "mp3", "m4a")


def normalize_options(opts: dict | None) -> dict:
    """UI 选项 → 内部规范字典（非法值回落到安全默认）."""
    opts = opts or {}
    try:
        height = int(opts.get("height") or 0)
        audio_abr = int(opts.get("audio_abr") or 0)
    except (TypeError, ValueError):
        height, audio_abr = 0, 0
    mode = str(opts.get("mode") or "video")
    container = str(opts.get("container") or "auto")
    audio_fmt = str(opts.get("audio_fmt") or "native")
    return {
        "mode": mode if mode in ("video", "audio") else "video",
        "height": height if height in _HEIGHTS else 0,
        "container": container if container in _CONTAINERS else "auto",
        "audio_abr": audio_abr if audio_abr in _AUDIO_ABRS else 0,
        "audio_fmt": audio_fmt if audio_fmt in _AUDIO_FORMATS else "native",
    }


def _format_plan(yto: dict) -> dict:
    """由结构化选项生成 yt-dlp 参数（format / merge / postprocessors）.

    视频模式按 IDM 方式选择 bestvideo+bestaudio 两条流分别下载后合并；
    未检测到 ffmpeg 时自动回落单文件格式（YouTube 通常最高 720p）。
    """
    plan: dict = {}
    ffmpeg_ok = _ffmpeg_available()

    if yto["mode"] == "audio":
        abr = yto["audio_abr"]
        plan["format"] = f"bestaudio[abr<={abr}]/bestaudio/best" if abr else "bestaudio/best"
        audio_fmt = yto["audio_fmt"]
        if audio_fmt != "native" and ffmpeg_ok:
            plan["postprocessors"] = [{
                "key": "FFmpegExtractAudio",
                "preferredcodec": audio_fmt,
                "preferredquality": str(abr) if abr else "0",  # 0 = 最佳 VBR
            }]
        return plan

    height = yto["height"]
    hsuf = f"[height<={height}]" if height else ""
    if not ffmpeg_ok:
        plan["format"] = f"best{hsuf}/best[height<=720]/best"
        return plan
    if yto["container"] == "mp4":
        plan["format"] = (f"bestvideo{hsuf}[ext=mp4]+bestaudio[ext=m4a]/"
                          f"bestvideo{hsuf}+bestaudio/best{hsuf}/best")
        plan["merge_output_format"] = "mp4"
    elif yto["container"] == "mkv":
        plan["format"] = f"bestvideo{hsuf}+bestaudio/best{hsuf}/best"
        plan["merge_output_format"] = "mkv"
    else:
        plan["format"] = f"bestvideo{hsuf}+bestaudio/best{hsuf}/best"
    return plan


# ----------------------------------------------------------------------
# 下载入口（由 scheduler 在 ENGINE_YTDLP 任务中调用）
# ----------------------------------------------------------------------

def download_work(task, progress_hook) -> None:
    cfg = ConfigStore.get()
    work = task.work
    url = work.extra.get("url") or work.page_url
    work_dir = Path(task.save_dir)
    work_dir.mkdir(parents=True, exist_ok=True)

    # 选项优先级：任务级（添加页专用面板）> 全局默认（设置页）
    yto = normalize_options(work.extra.get("yt_opts") or {
        "mode": cfg.youtube_mode,
        "height": cfg.youtube_height,
        "container": cfg.youtube_container,
        "audio_abr": cfg.youtube_audio_abr,
        "audio_fmt": cfg.youtube_audio_fmt,
    })
    plan = _format_plan(yto)
    if yto["mode"] == "video" and not _ffmpeg_available():
        log.warning("未检测到 ffmpeg：无法合并高清音视频流，已回退到单文件格式")

    # 进度：合并下载时按「轨道」累计（视频轨 → 音频轨），保证 0→100% 连续。
    # 注意：yt-dlp 合并场景下 info_dict["format_id"] 常为复合值（如 "137+140"），
    # 无法与 requested_formats 的单轨 id 精确匹配，因此按事件顺序（finished 后
    # 再次出现 downloading 即视为进入下一轨）识别轨道切换，不依赖 format_id。
    streams: dict = {"ids": [], "sizes": []}
    state: dict = {"stage": 0, "done_acc": 0, "prev_finished": False}

    def _track_streams(info: dict) -> None:
        if streams["ids"]:
            return
        requested = info.get("requested_formats") or []
        if requested:
            streams["ids"] = [str(f.get("format_id") or i) for i, f in enumerate(requested)]
            streams["sizes"] = [int(f.get("filesize") or f.get("filesize_approx") or 0)
                                for f in requested]

    def hook(data: dict) -> None:
        info = data.get("info_dict") or {}
        _track_streams(info)
        status = data.get("status")
        done = int(data.get("downloaded_bytes") or 0)
        sub_total = int(data.get("total_bytes") or data.get("total_bytes_estimate") or 0)
        speed = float(data.get("speed") or 0)
        eta = data.get("eta")
        ids: list[str] = streams["ids"]

        if status == "downloading":
            if state["prev_finished"]:
                state["stage"] += 1
                state["prev_finished"] = False
            current = state["done_acc"] + done
            files_done = state["stage"]
        elif status == "finished":
            if state["prev_finished"]:
                return  # 合并场景下偶发的重复 finished 回调
            state["prev_finished"] = True
            current = state["done_acc"] + (sub_total or done)
            state["done_acc"] = current
            files_done = state["stage"] + 1
        else:
            return  # error / 其他状态交由下载异常流程处理

        sizes_known = bool(ids) and all(streams["sizes"])
        if sizes_known:
            total = sum(streams["sizes"])
        elif status == "downloading":
            total = state["done_acc"] + max(sub_total, done)
        else:
            total = current
        total = max(total, current, 1)
        if eta is None and speed > 0 and total > current:
            eta = (total - current) / speed
        files_total = max(len(ids) if ids else 0, state["stage"] + 1)
        progress_hook(files_done, files_total, current, total,
                      speed, eta if eta is not None else -1)

    opts: dict = {
        "quiet": True,
        "no_warnings": True,
        "noprogress": True,
        "windowsfilenames": True,
        "continuedl": True,
        "noplaylist": True,          # 每个任务只下载单个视频
        "format": plan["format"],
        "outtmpl": {"default": os.path.join(str(work_dir), "%(title).120B [%(id)s].%(ext)s")},
        "retries": max(1, int(cfg.retries)),
        "fragment_retries": max(1, int(cfg.retries)),
        "progress_hooks": [hook],
        "overwrites": False,
        **_runtime_opts(),
    }
    if plan.get("merge_output_format"):
        opts["merge_output_format"] = plan["merge_output_format"]
    if plan.get("postprocessors"):
        opts["postprocessors"] = plan["postprocessors"]
    if cfg.proxy.strip():
        opts["proxy"] = cfg.proxy.strip()
    cookiefile = cookie_store.netscape_path_for_engines("youtube")
    if cookiefile:
        opts["cookiefile"] = cookiefile

    from ..engine.downloader import DownloadCancelled, DownloadError, DownloadPaused

    try:
        with yt_dlp.YoutubeDL(opts) as ydl:
            ydl.download([url])
    except (DownloadCancelled, DownloadPaused):
        raise
    except yt_dlp.utils.DownloadError as exc:
        raise DownloadError(f"YouTube: {_friendly_error(str(exc))}") from exc


def _friendly_error(message: str) -> str:
    msg = message.replace("ERROR: ", "").strip()
    lower = msg.lower()
    if "members on level" in lower or "join this channel" in lower:
        return f"{msg}（需要更高等级的频道会员：请确认 Cookie 账号已开通对应等级）"
    if "available in your country" in lower:
        return f"{msg}（地区限制：该视频在当前网络/地区不可用）"
    if "private video" in lower:
        return f"{msg}（视频已被作者设为私享，仅作者本人账号可访问）"
    if "video is unavailable" in lower or "video unavailable" in lower:
        return f"{msg}（视频已被删除或不可用）"
    if "members-only" in lower or "sign in" in lower or "login" in lower or "private" in lower:
        return f"{msg}（可能需要登录：请在设置中配置 YouTube Cookie）"
    if "ffmpeg" in lower:
        return f"{msg}（请安装 ffmpeg 或改用较低画质格式）"
    if ("page needs to be reloaded" in lower or "n challenge" in lower
            or "javascript runtime" in lower):
        return f"{msg}（需要 JavaScript 运行时求解 YouTube 挑战：请安装 Node.js 或 Deno 后重试）"
    return msg


registry.register(YoutubeExtractor())
