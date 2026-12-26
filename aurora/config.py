"""应用配置：数据结构、默认值与持久化.

配置保存在 %APPDATA%/AuroraDL/config.json，首次运行自动生成默认配置。
"""
from __future__ import annotations

import json
import os
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path

APP_DIR_NAME = "AuroraDL"


def app_data_dir() -> Path:
    """配置 / Cookie / 日志 / 缓存的根目录."""
    base = os.environ.get("APPDATA") or str(Path.home())
    path = Path(base) / APP_DIR_NAME
    path.mkdir(parents=True, exist_ok=True)
    return path


def cookies_dir() -> Path:
    path = app_data_dir() / "cookies"
    path.mkdir(parents=True, exist_ok=True)
    return path


def logs_dir() -> Path:
    path = app_data_dir() / "logs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def cache_dir() -> Path:
    path = app_data_dir() / "cache"
    path.mkdir(parents=True, exist_ok=True)
    return path


def thumbs_cache_dir() -> Path:
    path = cache_dir() / "thumbs"
    path.mkdir(parents=True, exist_ok=True)
    return path


def default_download_dir() -> str:
    downloads = Path.home() / "Downloads"
    if not downloads.is_dir():
        downloads = Path.home()
    return str(downloads / "AuroraDL")


@dataclass
class AppConfig:
    """可持久化的应用设置."""

    download_dir: str = field(default_factory=default_download_dir)
    max_concurrency: int = 3            # 全局并发任务数 (1-8)
    retries: int = 3                    # 单个文件失败重试次数
    retry_backoff: float = 1.5          # 重试退避基数 (秒)
    proxy: str = ""                     # http://host:port 或 socks5://host:port
    folder_template: str = "{site}/{author}/{work_id} {title}"
    filename_template: str = "{index:02d}_{filename}"
    batch_limit: int = 500              # 单次解析作品数量上限
    youtube_mode: str = "video"         # YouTube 默认模式: video(视频+音频) | audio(仅音频)
    youtube_height: int = 0             # 默认画质上限 (0=最佳, 否则 2160/1440/1080/720/480/360)
    youtube_container: str = "auto"     # 合并容器: auto | mp4 | mkv
    youtube_audio_abr: int = 0          # 音质上限 kbps (0=最佳, 否则 192/128)
    youtube_audio_fmt: str = "native"   # 音频输出: native(原始) | mp3 | m4a
    fa_request_interval: float = 1.0    # FurAffinity 请求间隔 (防限速)
    convert_ugoira: bool = False        # ugoira 动图转 mp4 (需要 ffmpeg)

    # ---------------- 持久化 ----------------

    @property
    def path(self) -> Path:
        return app_data_dir() / "config.json"

    def save(self) -> None:
        tmp = self.path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(self), ensure_ascii=False, indent=2), encoding="utf-8")
        tmp.replace(self.path)

    @classmethod
    def load(cls) -> "AppConfig":
        cfg = cls()
        try:
            if cfg.path.is_file():
                data = json.loads(cfg.path.read_text(encoding="utf-8"))
                known = {f for f in cls.__dataclass_fields__}
                for key, value in data.items():
                    if key in known and value is not None:
                        setattr(cfg, key, value)
                # 旧版字段迁移：仅下载音频 → 音频模式
                if data.get("youtube_audio_only") is True:
                    cfg.youtube_mode = "audio"
        except (OSError, ValueError):
            pass  # 配置损坏时回落默认值
        return cfg


class ConfigStore:
    """线程安全的全局配置单例."""

    _lock = threading.Lock()
    _config: AppConfig | None = None

    @classmethod
    def get(cls) -> AppConfig:
        with cls._lock:
            if cls._config is None:
                cls._config = AppConfig.load()
            return cls._config

    @classmethod
    def update(cls, changes: dict) -> AppConfig:
        """部分更新并立即持久化."""
        with cls._lock:
            cfg = cls.get()
            known = {f for f in AppConfig.__dataclass_fields__}
            for key, value in changes.items():
                if key in known and value is not None:
                    setattr(cfg, key, value)
            cfg.save()
            return cfg
