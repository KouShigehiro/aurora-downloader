"""FurAffinity 提取器（HTML 解析）.

实现思路:
- 单作品 /view/{id}: 解析页面中的原图地址，优先级:
  "Download" 链接 (d.furaffinity.net 原始文件) > img#submissionImg[data-fullview-src] > og:image。
- 作者批量: /gallery/{user}、/scraps/{user}、/favorites/{user} 列表页分页抓取 /view/{id}。
- 注意: 浏览免登录，但 mature 内容需要登录 Cookie (a/b)，且站点有速率限制，
  请求之间按配置间隔限速。
"""
from __future__ import annotations

import re
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

from bs4 import BeautifulSoup

from ..logbus import get_logger
from ..models import ENGINE_HTTP, SITE_LABELS, Site, WorkItem
from . import registry
from .base import BaseExtractor, ExtractError, guess_extension, throttle

log = get_logger("aurora.extractor.furaffinity")

_BASE = "https://www.furaffinity.net"


class FurAffinityExtractor(BaseExtractor):
    site = Site.FURAFFINITY
    label = SITE_LABELS[Site.FURAFFINITY]
    patterns = [
        re.compile(r"furaffinity\.net/view/(?P<id>\d+)"),
        re.compile(r"furaffinity\.net/(?:gallery|scraps|favorites)/(?P<user>[^/?#]+)(?:/(?P<folder>\d+))?/?(?:[?#].*)?$"),
        re.compile(r"furaffinity\.net/user/(?P<user2>[^/?#]+)/?(?:[?#].*)?$"),
    ]

    def domain_hint(self) -> str:
        return "www.furaffinity.net"

    def _interval(self) -> float:
        from ..config import ConfigStore
        return max(0.0, float(ConfigStore.get().fa_request_interval))

    # ------------------------------------------------------------------
    def resolve(self, url: str) -> list[WorkItem]:
        m = self.patterns[0].search(url)
        if m:
            return [self._resolve_single(m.group("id"))]
        m = self.patterns[1].search(url)
        if m:
            return self._resolve_listing(url, m.group("user"))
        m = self.patterns[2].search(url)
        if m:
            return self._resolve_listing(f"{_BASE}/gallery/{m.group('user2')}/", m.group("user2"))
        raise ExtractError("无法识别的 FurAffinity 链接")

    # ------------------------------------------------------------------
    def _resolve_single(self, submission_id: str) -> WorkItem:
        html = self.get_html(f"{_BASE}/view/{submission_id}/",
                             {"Referer": f"{_BASE}/"})
        soup = BeautifulSoup(html, "html.parser")
        title, author, thumb = self._parse_meta(soup)
        return WorkItem(
            site=self.site, work_id=submission_id,
            page_url=f"{_BASE}/view/{submission_id}/",
            title=title or f"Submission {submission_id}",
            author=author, thumbnail_url=thumb,
            engine=ENGINE_HTTP, kind="image",
        )

    def _parse_meta(self, soup: BeautifulSoup) -> tuple[str, str, str]:
        title = ""
        og_title = soup.find("meta", attrs={"property": "og:title"})
        if og_title and og_title.get("content"):
            title = str(og_title["content"]).strip()
        if not title:
            tag = soup.find("title")
            if tag and tag.string:
                title = tag.string.split(" -- ")[0].split(" by ")[0].strip()
        author = ""
        user_link = soup.select_one("a.username") or soup.select_one("a[href^='/user/']")
        if user_link and user_link.get("href"):
            author = unquote(str(user_link["href"]).strip("/").split("/")[-1])
        thumb = ""
        og_image = soup.find("meta", attrs={"property": "og:image"})
        if og_image and og_image.get("content"):
            thumb = urljoin(_BASE, str(og_image["content"]))
        return title, author, thumb

    # ------------------------------------------------------------------
    def _resolve_listing(self, url: str, user: str) -> list[WorkItem]:
        from ..config import ConfigStore
        limit = max(1, int(ConfigStore.get().batch_limit))
        interval = self._interval()

        works: list[WorkItem] = []
        seen: set[str] = set()
        base_url = url.split("?")[0]
        page = 1
        while len(works) < limit and page <= 200:
            page_url = base_url if page == 1 else f"{base_url}?page={page}"
            if page > 1:
                throttle(interval)
            try:
                html = self.get_html(page_url, {"Referer": f"{_BASE}/"})
            except ExtractError:
                if page == 1:
                    raise
                break
            soup = BeautifulSoup(html, "html.parser")

            found_new = False
            for fig in soup.select("figure, .submission-list figure, a[href*='/view/']"):
                link = fig if fig.name == "a" else fig.find("a", href=re.compile(r"/view/\d+"))
                if not link or not link.get("href"):
                    continue
                m = re.search(r"/view/(\d+)", str(link["href"]))
                if not m:
                    continue
                sid = m.group(1)
                if sid in seen:
                    continue
                seen.add(sid)
                found_new = True
                thumb = ""
                img = fig.find("img") if fig.name != "img" else fig
                if img and img.get("src"):
                    thumb = urljoin(_BASE, str(img["src"]))
                works.append(WorkItem(
                    site=self.site, work_id=sid, page_url=f"{_BASE}/view/{sid}/",
                    title=f"Submission {sid}", author=user, thumbnail_url=thumb,
                    engine=ENGINE_HTTP, kind="image",
                ))
                if len(works) >= limit:
                    break

            if not found_new:
                break
            page += 1

        if len(works) >= limit:
            log.info("FurAffinity: 已达批量上限 %d 个作品", limit)
        return works

    # ------------------------------------------------------------------
    def files(self, work: WorkItem) -> None:
        html = self.get_html(work.page_url, {"Referer": f"{_BASE}/"})
        soup = BeautifulSoup(html, "html.parser")

        if work.title.startswith("Submission "):
            title, author, thumb = self._parse_meta(soup)
            work.title = title or work.title
            work.thumbnail_url = work.thumbnail_url or thumb
        if not work.author:
            _, author, _ = self._parse_meta(soup)
            work.author = author

        original = ""

        # 1) Download 链接（原始文件）
        for anchor in soup.find_all("a", href=True):
            href = str(anchor["href"])
            text = (anchor.get_text() or "").strip().lower()
            if "download" in text and ("d.furaffinity.net" in href or "/art/" in href):
                original = urljoin(_BASE, href)
                break

        # 2) 全尺寸图片
        if not original:
            img = soup.find("img", id="submissionImg")
            if img and img.get("data-fullview-src"):
                original = urljoin(_BASE, str(img["data-fullview-src"]))

        # 3) og:image 兜底
        if not original:
            og_image = soup.find("meta", attrs={"property": "og:image"})
            if og_image and og_image.get("content"):
                candidate = urljoin(_BASE, str(og_image["content"]))
                if not any(x in candidate for x in ("logo", "banner", "avatar")):
                    original = candidate

        if not original:
            raise ExtractError("未在该页面找到可下载的图片（可能是文字/音乐作品或需要登录查看）")

        path = urlparse(original).path
        filename = unquote(Path(path).name) or f"{work.work_id}.{guess_extension(original)}"
        work.files = [self.make_file(original, filename, {"Referer": work.page_url})]


registry.register(FurAffinityExtractor())
