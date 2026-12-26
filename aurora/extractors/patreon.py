"""Patreon 提取器（gallery-dl 引擎嵌入）.

实现思路:
- Patreon 内部 API 复杂且多变（Cloudflare + 多版本 cursor 分页），
  采用久经考验的 gallery-dl 库完成解析与下载：
    * 单个帖子: /posts/...-{id} 或 /c/{user}/posts/{id}
    * 创作者全部作品: /c/{user}（自动分页抓取收藏集与全部帖子）
- 通过 DownloadJob.hooks 回调桥接文件级进度；取消/暂停通过从 hook
  抛出 BaseException 子类实现（已验证可穿透 gallery-dl 的异常处理）。
- 下载目录模板由本应用设置翻译为 gallery-dl 模板（site/author/work_id/title）。
- 前置条件: 会员内容必须在「设置 → 登录凭证」配置 session_id Cookie。
"""
from __future__ import annotations

import collections
import re
import threading

from ..config import ConfigStore
from ..logbus import get_logger
from ..models import ENGINE_GALLERYDL, SITE_LABELS, Site, WorkItem
from .. import cookies as cookie_store
from . import registry
from .base import BaseExtractor, ExtractError

log = get_logger("aurora.extractor.patreon")

_init_lock = threading.Lock()


class PatreonExtractor(BaseExtractor):
    site = Site.PATREON
    label = SITE_LABELS[Site.PATREON]
    patterns = [
        re.compile(r"patreon\.com/(?:c/|(?:cw/)?)(?P<user>[^/?#]+)(?:/posts)?(?:/|$|\?)"),
        re.compile(r"patreon\.com/(?:[^/?#]+/)?posts/(?:(?P<slug>[^/?#]*?)-)?(?P<pid>\d+)"),
        re.compile(r"patreon\.com/collection/(?P<cid>\d+)"),
        re.compile(r"patreon\.com/"),
    ]

    def domain_hint(self) -> str:
        return "www.patreon.com"

    # ------------------------------------------------------------------
    def resolve(self, url: str) -> list[WorkItem]:
        url = url.strip()
        # 单帖: /posts/slug-12345 或 /user/posts/12345
        m = re.search(r"/posts/(?:([^/?#]*?)-)?(\d+)(?:[/?#]|$)", url)
        if m:
            slug = (m.group(1) or "").replace("-", " ").strip()
            pid = m.group(2)
            return [WorkItem(
                site=self.site, work_id=pid,
                page_url=f"https://www.patreon.com/posts/{pid}",
                title=slug or f"Patreon 帖子 {pid}",
                author=self._user_from_url(url), engine=ENGINE_GALLERYDL,
                kind="mixed", extra={"url": url},
            )]

        # 创作者主页
        user = self._user_from_url(url)
        if not user:
            raise ExtractError("无法识别该 Patreon 链接（支持创作者主页 /c/{user} 或帖子 /posts/{id}）")
        return [WorkItem(
            site=self.site, work_id=f"creator_{user}",
            page_url=url,
            title=f"Patreon 创作者：{user}",
            author=user, engine=ENGINE_GALLERYDL, kind="mixed", extra={"url": url},
        )]

    @staticmethod
    def _user_from_url(url: str) -> str:
        m = re.search(r"patreon\.com/(?:c/|cw/)([^/?#]+)", url)
        if m:
            return m.group(1)
        m = re.search(r"patreon\.com/([^/?#]+)(?:/posts)?", url)
        if m and m.group(1) not in ("posts", "collection", "home"):
            return m.group(1)
        return ""

    def files(self, work: WorkItem) -> None:
        # gallery-dl 引擎自行处理文件列表
        work.files = []


# ----------------------------------------------------------------------
# 下载入口（由 scheduler 在 ENGINE_GALLERYDL 任务中调用）
# ----------------------------------------------------------------------

def _translate_directory(template: str) -> list[str]:
    """把本应用的目录模板翻译为 gallery-dl 模板."""
    t = template or "{site}/{author}/{work_id} {title}"
    t = t.replace("{site}", "patreon")
    t = t.replace("{author}", "{creator[full_name]}")
    t = t.replace("{work_id}", "{id}")
    # {title} 同名保留
    parts = [p for p in re.split(r"[/\\]+", t) if p.strip()]
    return parts or ["patreon", "{creator[full_name]}", "{id} {title}"]


def download_work(task, progress_hook) -> None:
    import gallery_dl.config as gcfg
    from gallery_dl import exception as gexc
    from gallery_dl.job import DownloadJob

    from ..engine.downloader import DownloadCancelled, DownloadError, DownloadPaused

    cfg = ConfigStore.get()
    url = task.work.extra.get("url") or task.work.page_url

    with _init_lock:
        gcfg.clear()
        gcfg.set((), "base-directory", cfg.download_dir)
        if cfg.proxy.strip():
            gcfg.set(("downloader",), "proxy", cfg.proxy.strip())
        gcfg.set(("downloader", "http"), "part", True)   # 断点续传 .part
        cookiefile = cookie_store.netscape_path_for_engines("patreon")
        if cookiefile:
            gcfg.set(("extractor",), "cookies", cookiefile)
        gcfg.set(("extractor", "patreon"), "directory", _translate_directory(cfg.folder_template))

        try:
            job = DownloadJob(url)
        except gexc.NoExtractorError as exc:
            raise DownloadError(f"Patreon: gallery-dl 无法识别该链接: {exc}") from exc

        counters = {"files_done": 0, "files_failed": 0, "posts": 0}
        job.hooks = collections.defaultdict(list)

        def _check_control() -> None:
            if task.cancel_event.is_set():
                raise DownloadCancelled()
            if task.pause_event.is_set():
                raise DownloadPaused()

        def on_post(pathfmt) -> None:
            _check_control()
            counters["posts"] += 1
            kwdict = getattr(pathfmt, "kwdict", None) or {}
            creator = kwdict.get("creator") or {}
            if isinstance(creator, dict) and creator.get("full_name"):
                task.work.author = creator["full_name"]
            progress_hook(0, 0, 0, 0, 0, -1)

        def on_file_ok(pathfmt) -> None:
            _check_control()
            counters["files_done"] += 1
            progress_hook(counters["files_done"], 0, 0, 0, 0, -1)

        def on_error(pathfmt) -> None:
            counters["files_failed"] += 1

        job.hooks["post"].append(on_post)
        job.hooks["after"].append(on_file_ok)
        job.hooks["skip"].append(on_file_ok)
        job.hooks["error"].append(on_error)

        status = 1
        try:
            status = job.run()
        except (DownloadCancelled, DownloadPaused):
            raise
        except gexc.GalleryDLException as exc:
            raise DownloadError(f"Patreon: {exc.__class__.__name__}: {exc}") from exc
        except OSError as exc:
            raise DownloadError(f"Patreon: 文件系统错误: {exc}") from exc

    if task.cancel_event.is_set():
        raise DownloadCancelled()
    if task.pause_event.is_set():
        raise DownloadPaused()

    if counters["files_done"] == 0:
        if counters["files_failed"] and not cookiefile:
            raise DownloadError(
                "Patreon: 未能下载任何文件。会员内容需要在「设置 → 登录凭证」配置 session_id Cookie")
        raise DownloadError(
            "Patreon: 未获取到可下载内容（可能为空、需要登录，或链接类型不受支持；详见运行日志）")

    task.set_total(counters["files_done"] + counters["files_failed"], 0)
    task.set_progress(counters["files_done"], 0, 0.0, 0.0)
    if counters["files_failed"]:
        log.warning("Patreon: 有 %d 个文件下载失败（可点击重试），成功 %d 个",
                    counters["files_failed"], counters["files_done"])
    if status != 0 and counters["files_failed"] == 0:
        log.info("Patreon 任务结束（gallery-dl 状态码 %s）", status)


registry.register(PatreonExtractor())
