"""提取器注册与 URL 路由."""
from __future__ import annotations

from ..logbus import get_logger
from ..models import WorkItem
from .base import BaseExtractor, ExtractError

log = get_logger("aurora.registry")

_extractors: dict[str, BaseExtractor] = {}
_loaded = False


def _load_all() -> None:
    """惰性导入全部提取器（yt-dlp/gallery-dl 缺失时仅警告不阻塞）."""
    global _loaded
    if _loaded:
        return
    _loaded = True

    from . import fanbox, furaffinity, patreon, pawchive, pixiv  # noqa: F401
    try:
        from . import youtube  # noqa: F401
    except ImportError as exc:
        log.warning("yt-dlp 未安装，YouTube 支持不可用: %s", exc)
    # 各模块在导入时调用 register()


def register(extractor: BaseExtractor) -> None:
    _extractors[extractor.site] = extractor


def all_extractors() -> dict[str, BaseExtractor]:
    _load_all()
    return dict(_extractors)


def get_extractor(url: str) -> BaseExtractor | None:
    _load_all()
    for extractor in _extractors.values():
        if extractor.matches(url):
            return extractor
    return None


def get_extractor_for_site(site: str) -> BaseExtractor | None:
    _load_all()
    if site in _extractors:
        return _extractors[site]
    # gallery-dl / yt-dlp 引擎的站点在 patreon/youtube 模块中
    return None


def detect_site(url: str) -> str | None:
    extractor = get_extractor(url)
    return extractor.site if extractor else None


def resolve(url: str) -> list[WorkItem]:
    """解析 URL → 作品列表（供添加页预览）."""
    extractor = get_extractor(url)
    if extractor is None:
        raise ExtractError("无法识别的链接。支持: Pixiv / FanBox / FurAffinity / Patreon / Pawchive / YouTube")
    log.info("解析 %s: %s", extractor.label, url)
    works = extractor.resolve(url.strip())
    if not works:
        raise ExtractError(f"{extractor.label}: 未找到任何作品")
    return works
