"""文件路径组织：按「站点 / 作者 / 作品」分类与规范化命名.

默认模板:
  目录: {download_dir}/{site}/{author}/{work_id} {title}/
  文件: {index:02d}_{filename}
可在设置页自定义。
"""
from __future__ import annotations

import re
from pathlib import Path

from .config import AppConfig

# Windows 非法字符
_ILLEGAL = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MULTI_SPACE = re.compile(r"\s+")


def sanitize(name: str, max_len: int = 80) -> str:
    """净化单个路径组件：去非法字符、去首尾空白与点、限长."""
    name = _ILLEGAL.sub("_", name or "")
    name = _MULTI_SPACE.sub(" ", name).strip()
    name = name.rstrip(". ")
    if len(name) > max_len:
        name = name[:max_len].rstrip(". ")
    return name or "untitled"


def sanitize_filename(name: str, max_len: int = 150) -> str:
    """净化文件名：保留扩展名."""
    p = Path(name)
    stem, suffix = p.stem, p.suffix
    stem = sanitize(stem, max_len=max_len - len(suffix))
    suffix = _ILLEGAL.sub("", suffix)[:16]
    return f"{stem}{suffix}"


def build_work_dir(cfg: AppConfig, site: str, author: str, work_id: str, title: str) -> Path:
    """生成作品保存目录（相对 download_dir 的模板可含子目录）."""
    mapping = {
        "site": sanitize(site, 30),
        "author": sanitize(author or "unknown", 60),
        "work_id": sanitize(str(work_id), 40),
        "title": sanitize(title or "", 80),
    }
    template = cfg.folder_template or "{site}/{author}/{work_id} {title}"
    try:
        relative = template.format(**mapping)
    except (KeyError, IndexError, ValueError):
        relative = f"{mapping['site']}/{mapping['author']}/{mapping['work_id']}"
    # 模板中的 / 与 \ 均视为目录分隔符；逐段净化
    parts = [sanitize(p) for p in re.split(r"[/\\]+", relative) if p.strip(". ")]
    if not parts:
        parts = [mapping["site"], mapping["author"], mapping["work_id"]]
    return Path(cfg.download_dir).joinpath(*parts)


def build_filename(cfg: AppConfig, index: int, original: str) -> str:
    """按模板生成文件名；{index:02d} 从 1 开始."""
    original = sanitize_filename(original or "file")
    template = cfg.filename_template or "{index:02d}_{filename}"
    mapping = {"index": index + 1, "filename": Path(original).stem, "ext": Path(original).suffix.lstrip(".")}
    try:
        name = template.format(**mapping)
    except (KeyError, IndexError, ValueError):
        name = f"{index + 1:02d}_{Path(original).stem}"
    name = sanitize_filename(name.strip(), 180)
    if "." not in name and Path(original).suffix:
        name += Path(original).suffix
    return name


def unique_path(path: Path) -> Path:
    """若已存在同名文件，追加 (2) (3) ... 后缀."""
    if not path.exists():
        return path
    stem, suffix, parent = path.stem, path.suffix, path.parent
    for i in range(2, 1000):
        candidate = parent / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
    return path


def preview_template(cfg: AppConfig) -> str:
    """设置页的模板预览（目录 + 文件名示例）."""
    d = build_work_dir(cfg, "pixiv", "示例作者", "12345678", "示例作品标题")
    f = build_filename(cfg, 0, "sample_image.jpg")
    return str(d / f)
