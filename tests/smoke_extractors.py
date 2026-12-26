"""提取器冒烟测试：对真实站点执行解析（不下载），验证解析链路.

用法:  .venv\\Scripts\\python.exe tests\\smoke_extractors.py [site ...]
不传参数时测试全部站点；部分站点（pixiv/fa）会自动先抓首页发现有效作品。
"""
from __future__ import annotations

import sys
import traceback
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

# 控制台可能是 GBK，统一按 UTF-8 输出避免崩溃
try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except Exception:
    pass

from aurora.logbus import setup_logging  # noqa: E402
from aurora.extractors import registry  # noqa: E402

setup_logging()

RESULTS: list[tuple[str, bool, str]] = []


def check(name: str, fn) -> None:
    print(f"\n--- {name} ---")
    try:
        detail = fn()
        RESULTS.append((name, True, str(detail)))
        print("OK:", detail)
    except Exception as exc:  # noqa: BLE001
        RESULTS.append((name, False, f"{exc.__class__.__name__}: {exc}"))
        print("FAIL:", exc.__class__.__name__, exc)
        traceback.print_exc(limit=2)


def test_routing() -> str:
    cases = {
        "https://www.pixiv.net/artworks/123456": "pixiv",
        "https://www.pixiv.net/users/12345": "pixiv",
        "https://www.fanbox.cc/@creator/posts/123": "fanbox",
        "https://creator.fanbox.cc/": "fanbox",
        "https://www.furaffinity.net/view/12345678/": "furaffinity",
        "https://www.furaffinity.net/gallery/someuser/": "furaffinity",
        "https://www.patreon.com/c/someuser": "patreon",
        "https://www.patreon.com/posts/title-12345": "patreon",
        "https://pawchive.pw/fanbox/user/123/post/456": "pawchive",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ": "youtube",
        "https://youtu.be/dQw4w9WgXcQ": "youtube",
    }
    bad = []
    for url, expected in cases.items():
        got = registry.detect_site(url)
        got = got.value if got else None
        if got != expected:
            bad.append(f"{url} → {got} (期望 {expected})")
    if bad:
        raise AssertionError("; ".join(bad))
    return f"{len(cases)} 个 URL 路由全部正确"


def test_pawchive() -> str:
    ex = registry.all_extractors()["pawchive"]
    works = ex.resolve("https://pawchive.pw/fanbox/user/6570768/post/12602034")
    w = works[0]
    ex.files(w)
    return (f"单帖 OK: 《{w.title[:30]}》 author={w.author} files={len(w.files)} "
            f"首个={w.files[0].url[:90]}")


def test_pawchive_creator() -> str:
    ex = registry.all_extractors()["pawchive"]
    works = ex.resolve("https://pawchive.pw/fanbox/user/6570768")
    w0 = works[0]
    ex.files(w0)
    return f"批量 OK: {len(works)} 个作品; 首个《{w0.title[:30]}》 files={len(w0.files)}"


def test_pixiv() -> str:
    # 先通过排行榜发现一个有效作品 ID
    ex = registry.all_extractors()["pixiv"]
    ranking = ex.get_json("https://www.pixiv.net/ranking.php",
                          {"Referer": "https://www.pixiv.net/"},
                          params={"mode": "daily", "format": "json", "p": 1})
    illust_id = str(ranking["contents"][0]["illust_id"])
    works = ex.resolve(f"https://www.pixiv.net/artworks/{illust_id}")
    w = works[0]
    ex.files(w)
    return f"单作品 OK: id={illust_id} 《{w.title[:30]}》 author={w.author} pages={len(w.files)} 首个={w.files[0].filename}"


def test_furaffinity() -> str:
    ex = registry.all_extractors()["furaffinity"]
    # 从前端首页发现一个有效作品
    html = ex.get_html("https://www.furaffinity.net/", {"Referer": "https://www.furaffinity.net/"})
    import re
    ids = re.findall(r"/view/(\d+)/", html)
    if not ids:
        raise AssertionError("首页未发现 /view/ 链接（可能被反爬或需要登录）")
    works = ex.resolve(f"https://www.furaffinity.net/view/{ids[0]}/")
    w = works[0]
    ex.files(w)
    return f"单作品 OK: id={ids[0]} 《{w.title[:30]}》 author={w.author} file={w.files[0].url[:80]}"


def test_fanbox() -> str:
    ex = registry.all_extractors()["fanbox"]
    works = ex.resolve("https://www.fanbox.cc/@jiyu12")
    w = works[0]
    ex.files(w)
    return (f"创作者 OK: {len(works)} 帖; 首个《{w.title[:30]}》 author={w.author} "
            f"files={len(w.files)} 首个={w.files[0].filename[:60]}")


def test_youtube() -> str:
    ex = registry.all_extractors()["youtube"]
    works = ex.resolve("https://www.youtube.com/watch?v=jNQXAC9IVRw")
    w = works[0]
    return f"单视频 OK: 《{w.title[:40]}》 author={w.author} id={w.work_id}"


def test_youtube_playlist() -> str:
    ex = registry.all_extractors()["youtube"]
    works = ex.resolve("https://www.youtube.com/playlist?list=PLbpi6ZahtOH6Blw3RGYpWkSByi_T7Rygb")
    return f"播放列表 OK: {len(works)} 个视频; 首个《{works[0].title[:40]}》"


def test_patreon() -> str:
    ex = registry.all_extractors()["patreon"]
    works = ex.resolve("https://www.patreon.com/c/PatroLogo")
    return f"resolve OK: {works[0].title} engine={works[0].engine}"


TESTS = {
    "routing": test_routing,
    "pawchive": test_pawchive,
    "pawchive_creator": test_pawchive_creator,
    "pixiv": test_pixiv,
    "furaffinity": test_furaffinity,
    "fanbox": test_fanbox,
    "youtube": test_youtube,
    "youtube_playlist": test_youtube_playlist,
    "patreon": test_patreon,
}


def main() -> int:
    names = sys.argv[1:] or list(TESTS.keys())
    for name in names:
        if name in TESTS:
            check(name, TESTS[name])
    print("\n========== 汇总 ==========")
    failed = 0
    for name, ok, detail in RESULTS:
        mark = "PASS" if ok else "FAIL"
        if not ok:
            failed += 1
        print(f"[{mark}] {name}: {detail[:150]}")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
