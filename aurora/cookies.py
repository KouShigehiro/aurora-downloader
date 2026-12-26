"""Cookie 管理：Netscape cookies.txt 解析 / 生成，每站点独立存取.

存储位置: %APPDATA%/AuroraDL/cookies/{site}.txt (统一保存为 Netscape 格式，
兼容 httpx 直接取键值对，也兼容 yt-dlp / gallery-dl 的 --cookies 参数)。
"""
from __future__ import annotations

import time
from pathlib import Path

from .config import cookies_dir

# 站点默认域名（手工粘贴 key=value 时用于生成 Netscape 记录）
SITE_DOMAINS: dict[str, str] = {
    "pixiv": ".pixiv.net",
    "fanbox": ".fanbox.cc",
    "furaffinity": ".furaffinity.net",
    "patreon": ".patreon.com",
    "pawchive": ".pawchive.pw",
    "youtube": ".youtube.com",
}


def cookie_file(site: str) -> Path:
    return cookies_dir() / f"{site}.txt"


def _parse_netscape_line(line: str):
    """解析一行 Netscape cookie 记录，返回 (domain, flag, path, secure, expire, name, value)."""
    parts = line.rstrip("\n").split("\t")
    if len(parts) != 7:
        return None
    domain, flag, path, secure, expire, name, value = parts
    return domain, flag, path, secure, expire, name, value


def read_netscape_lines(site: str) -> list[str]:
    """读取站点 cookie 文件的 Netscape 数据行（忽略注释/空行）."""
    path = cookie_file(site)
    if not path.is_file():
        return []
    lines = []
    try:
        for line in path.read_text(encoding="utf-8", errors="ignore").splitlines():
            if not line.strip() or line.lstrip().startswith("#"):
                continue
            if _parse_netscape_line(line):
                lines.append(line)
    except OSError:
        pass
    return lines


def get_cookie_dict(site: str) -> dict[str, str]:
    """返回 {name: value}，供 httpx 使用."""
    result: dict[str, str] = {}
    for line in read_netscape_lines(site):
        parsed = _parse_netscape_line(line)
        if parsed:
            result[parsed[5]] = parsed[6]
    return result


def get_cookie_header(site: str) -> str:
    """返回 'a=1; b=2' 形式的 Cookie 请求头."""
    pairs = get_cookie_dict(site)
    return "; ".join(f"{k}={v}" for k, v in pairs.items())


def parse_simple_pairs(text: str) -> dict[str, str]:
    """解析用户粘贴的简单格式: 每行 'name=value' 或一行 'a=1; b=2'."""
    pairs: dict[str, str] = {}
    for raw in text.replace(";", "\n").splitlines():
        line = raw.strip()
        if not line or "=" not in line:
            continue
        name, _, value = line.partition("=")
        name, value = name.strip(), value.strip()
        if name:
            pairs[name] = value
    return pairs


def save_simple_pairs(site: str, text: str) -> int:
    """把简单键值对转成 Netscape 格式保存，返回写入条数."""
    pairs = parse_simple_pairs(text)
    if not pairs:
        return 0
    domain = SITE_DOMAINS.get(site, f".{site}.com")
    expire = int(time.time()) + 3600 * 24 * 365
    lines = ["# Netscape HTTP Cookie File", f"# site: {site}", ""]
    for name, value in pairs.items():
        lines.append(f"{domain}\tTRUE\t/\tTRUE\t{expire}\t{name}\t{value}")
    cookie_file(site).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return len(pairs)


def import_netscape_file(site: str, src: str | Path) -> int:
    """导入外部 cookies.txt（Netscape 格式），返回有效 cookie 条数."""
    try:
        content = Path(src).read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return 0
    valid = []
    for line in content.splitlines():
        if _parse_netscape_line(line):
            valid.append(line)
    if not valid:
        # 也许浏览器复制出来的不是标准格式，尝试当作简单键值对
        count = save_simple_pairs(site, content)
        return count
    header = ["# Netscape HTTP Cookie File", f"# site: {site}", ""]
    cookie_file(site).write_text("\n".join(header + valid) + "\n", encoding="utf-8")
    return len(valid)


def load_raw(site: str) -> str:
    """读取站点 cookie 文件的原始文本（设置页展示）."""
    path = cookie_file(site)
    if not path.is_file():
        return ""
    try:
        return path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return ""


def count(site: str) -> int:
    return len(read_netscape_lines(site))


def netscape_path_for_engines(site: str) -> str | None:
    """供给 yt-dlp / gallery-dl 使用的 Netscape 文件路径（无 cookie 时返回 None）."""
    return str(cookie_file(site)) if read_netscape_lines(site) else None
