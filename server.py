#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L-VIDEO — 本地媒体库，带手动删除、GPU 硬件解码 / HLS 转码。

一个尽量简单、无第三方 Python 依赖的应用：
  * 自动监听媒体目录，文件写入完成后识别视频、图片与 NFO，不改动源文件；
  * 只有详情页手动确认删除会删除本地视频文件和因此变空的上级文件夹；
  * 自动识别同目录 / 上级目录 / NFO / 内嵌海报；
  * 浏览器直连 H.264/AAC 等原生格式，其余格式使用 FFmpeg 转成 HLS；
  * 转码时优先调用 NVIDIA NVDEC+NVENC，失败时回退 VAAPI。

运行环境要求：Python 3.10+、ffmpeg、ffprobe（用于识别和转码）。
"""

from __future__ import annotations

import argparse
import base64
import ctypes
import ctypes.util
import errno
import hashlib
import html
import http.cookiejar
import io
import json
import mimetypes
import os
import queue
import re
import secrets
import select
import shutil
import signal
import socket
import stat as stat_module
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
import zlib
from dataclasses import dataclass, field
from email.utils import formatdate
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path, PurePosixPath
from typing import Any, Callable, Iterable, Optional

APP_NAME = "L-VIDEO"
APP_VERSION = "0.19.12"
APP_DIR = Path(__file__).resolve().parent
STATIC_DIR = APP_DIR / "static"

VIDEO_EXTS = {
    ".mp4", ".m4v", ".mkv", ".avi", ".mov", ".wmv", ".flv", ".webm",
    ".ts", ".m2ts", ".mts", ".mpg", ".mpeg", ".vob", ".rmvb", ".rm",
    ".3gp", ".3g2", ".ogv", ".f4v", ".divx", ".asf", ".mxf", ".iso",
}

IMAGE_EXTS = {".jpg", ".jpeg", ".png", ".webp", ".avif", ".bmp", ".gif"}
IMAGE_PRIORITY = {".jpg": 0, ".jpeg": 1, ".png": 2, ".webp": 3, ".avif": 4, ".bmp": 5, ".gif": 6}

# 媒体一级分类。视频库里位于第一级目录「动漫」下的条目归为动漫，其余归为影视；
# 「漫画」目录由独立的 MangaLibrary 处理，不参与视频扫描。
ANIME_DIR_NAME = "动漫"
MANGA_DIR_NAME = "漫画"
ANIME_ROOT_NAME = "cartoon"
MANGA_ROOT_NAME = "comics"
VIDEO_CATEGORY_ANIME = "动漫"
VIDEO_CATEGORY_VIDEO = "影视"
ANIME_SERIES_FALLBACK_TITLE = "未分类"

# 入库整理使用的来源 / 目标目录名。
SOURCE_DOWNLOAD_DIR_NAME = "download"
ANIME_SOURCE_NAME = "成人动漫"
MANGA_SOURCE_NAME = "成人漫画"
MANGA_ARCHIVE_DIR_NAME = "_archives"
MANGA_ARCHIVE_EXTS = {".zip", ".cbz"}
PDF_EXT = ".pdf"

SUBTITLE_EXTS = {".srt", ".ass", ".ssa", ".vtt"}
SUBTITLE_DIR_NAMES = {"subs", "subtitles", "sub", "字幕"}

# 动漫入库与视频扫描共用的忽略规则：预览 / 测试 / 废案等不应进入媒体库。
# 英文按完整单词匹配（latest 里的 test 不算），避免误伤正常片名。
ANIME_IGNORE_NAME_KEYWORDS = (
    "预览", "测试", "废案", "无主题", "其他", "已废", "预告", "临时",
)
ANIME_IGNORE_ENGLISH_TOKENS = frozenset({
    "preview", "sample", "test", "trailer", "debug",
})
_ANIME_IGNORE_ENGLISH_RE = re.compile(r"[a-z]+")

TEXT_SUBTITLE_CODECS = {
    "subrip", "srt", "ass", "ssa", "webvtt", "mov_text", "text",
    "microdvd", "sami", "subviewer", "subviewer1", "jacosub",
    "realtext", "mpl2", "pjs", "stl", "vplayer",
}
SUBTITLE_LANGUAGE_ALIASES = {
    "chs": ("简体中文", "zh-Hans"), "zhcn": ("简体中文", "zh-Hans"),
    "hans": ("简体中文", "zh-Hans"), "sc": ("简体中文", "zh-Hans"),
    "cht": ("繁体中文", "zh-Hant"), "zhtw": ("繁体中文", "zh-Hant"),
    "hant": ("繁体中文", "zh-Hant"), "tc": ("繁体中文", "zh-Hant"),
    "zh": ("中文", "zh"), "zho": ("中文", "zh"), "chi": ("中文", "zh"),
    "cn": ("中文", "zh"), "chinese": ("中文", "zh"), "c": ("中文字幕", "zh"),
    "en": ("English", "en"), "eng": ("English", "en"), "english": ("English", "en"),
    "ja": ("日本語", "ja"), "jp": ("日本語", "ja"), "jpn": ("日本語", "ja"),
    "japanese": ("日本語", "ja"),
    "ko": ("한국어", "ko"), "kor": ("한국어", "ko"), "korean": ("한국어", "ko"),
    "es": ("Español", "es"), "spa": ("Español", "es"),
    "fr": ("Français", "fr"), "fre": ("Français", "fr"), "fra": ("Français", "fr"),
    "de": ("Deutsch", "de"), "ger": ("Deutsch", "de"), "deu": ("Deutsch", "de"),
    "it": ("Italiano", "it"), "ita": ("Italiano", "it"),
    "pt": ("Português", "pt"), "por": ("Português", "pt"),
    "ru": ("Русский", "ru"), "rus": ("Русский", "ru"),
    "th": ("ไทย", "th"), "tha": ("ไทย", "th"),
    "vi": ("Tiếng Việt", "vi"), "vie": ("Tiếng Việt", "vi"),
    "ar": ("العربية", "ar"), "ara": ("العربية", "ar"),
    "hi": ("हिन्दी", "hi"), "hin": ("हिन्दी", "hi"),
}

EXCLUDED_DIRS = {
    "@eaDir", "#recycle", "$RECYCLE.BIN", "System Volume Information",
    "node_modules", "__pycache__", "lost+found", ".Trashes",
}

# 文件系统事件触发后的静默等待时间：把硬链接工具的批量操作合并成一次读取。
SCAN_QUIET_SECONDS = 1.5
# 用于兜底：没有看到 close_write、但看起来已经写入完成的文件，至少安静这么久才读取。
NEW_FILE_GRACE_SECONDS = 2.0
# 追踪没有 close_write 的文件时做一次延迟复查。
PENDING_RETRY_SECONDS = 2.0
# inotify 不可用时的备用轮询间隔。
FALLBACK_POLL_SECONDS = 30.0
# 漫画库列表/详情按需扫描的最小间隔；页请求直接使用已扫描缓存。
MANGA_SCAN_INTERVAL = 15.0
# 漫画封面缩略图：宽度、JPEG 质量与同时运行的 ffmpeg 数量上限。
MANGA_COVER_WIDTH = 420
MANGA_COVER_QUALITY = "5"
MANGA_COVER_CONCURRENCY = 2

# 标题翻译接口（仅使用 Google 免费接口，不需要也不接受 API Key）。
TRANSLATE_ENDPOINT = "https://translate.googleapis.com/translate_a/single"
TRANSLATE_MAX_TEXTS = 80
TRANSLATE_MAX_CHARS = 6000
TRANSLATE_BATCH_TEXTS = 20
TRANSLATE_BATCH_CHARS = 2000
TRANSLATE_TIMEOUT = 10.0
TRANSLATE_ATTEMPTS = 3
TRANSLATE_BACKOFF = 0.4
TRANSLATE_USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)
# 仅当文本含有日文假名（平假名 / 片假名）时才翻译；纯中文或英文标题保持原样。
JAPANESE_KANA_RE = re.compile(
    r"[\u3040-\u309f\u30a0-\u30ff\u31f0-\u31ff\uff66-\uff9f]"
)

WATCH_FILE_EXTS = VIDEO_EXTS | IMAGE_EXTS | SUBTITLE_EXTS | {".nfo"}

# inotify constants（Linux）。
IN_CLOSE_WRITE = 0x00000008
IN_MOVED_FROM = 0x00000040
IN_MOVED_TO = 0x00000080
IN_CREATE = 0x00000100
IN_DELETE = 0x00000200
IN_DELETE_SELF = 0x00000400
IN_MOVE_SELF = 0x00000800
IN_Q_OVERFLOW = 0x00004000
IN_IGNORED = 0x00008000
IN_ONLYDIR = 0x01000000
IN_ISDIR = 0x40000000
IN_NONBLOCK = 0x00000800
IN_CLOEXEC = 0x00080000
INOTIFY_MASK = (
    IN_CREATE | IN_DELETE | IN_MOVED_TO | IN_MOVED_FROM
    | IN_CLOSE_WRITE | IN_DELETE_SELF | IN_MOVE_SELF | IN_ONLYDIR
)

GENERIC_TITLES = {
    "movie", "video", "film", "main", "index", "title", "playlist",
    "stream", "bdmv", "m2ts", "clip",
}

GENERIC_POSTER_KEYS = [
    "poster", "folder", "cover", "front", "default", "movie", "show",
    "tvshow", "box", "artwork", "card", "thumb",
    "海报", "海报图", "影片海报", "封面", "封面图",
]
GENERIC_BACKDROP_KEYS = [
    "fanart", "backdrop", "background", "landscape", "banner", "still",
    "剧照", "背景图", "横版海报",
]

CODEC_LABELS = {
    "h264": "H.264", "hevc": "HEVC", "h265": "HEVC", "av1": "AV1",
    "vp9": "VP9", "vp8": "VP8", "mpeg4": "MPEG-4", "mpeg2video": "MPEG-2",
    "vc1": "VC-1", "wmv3": "WMV3", "theora": "Theora", "flv1": "FLV1",
    "rv40": "RealVideo 4", "mjpeg": "MJPEG", "prores": "ProRes",
    "dnxhd": "DNxHD", "msmpeg4v3": "MS MPEG-4", "svq3": "Sorenson 3",
}
AUDIO_CODEC_LABELS = {
    "aac": "AAC", "ac3": "AC-3", "eac3": "E-AC-3", "dts": "DTS",
    "truehd": "Dolby TrueHD", "flac": "FLAC", "mp3": "MP3", "opus": "Opus",
    "vorbis": "Vorbis", "pcm_s16le": "PCM", "pcm_s24le": "PCM",
    "pcm_s32le": "PCM", "alac": "ALAC", "wmav2": "WMA", "aac_latm": "AAC",
}

VIDEO_MIME = {
    ".mp4": "video/mp4", ".m4v": "video/mp4", ".mkv": "video/x-matroska",
    ".webm": "video/webm", ".mov": "video/quicktime", ".avi": "video/x-msvideo",
    ".ts": "video/mp2t", ".m2ts": "video/mp2t", ".mts": "video/mp2t",
    ".mpg": "video/mpeg", ".mpeg": "video/mpeg", ".flv": "video/x-flv",
    ".wmv": "video/x-ms-wmv", ".ogv": "video/ogg",
}

IMAGE_MIME = {
    ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png",
    ".webp": "image/webp", ".avif": "image/avif", ".bmp": "image/bmp",
    ".gif": "image/gif", ".svg": "image/svg+xml",
}

YEAR_RE = re.compile(r"(?<!\d)(19\d{2}|20\d{2})(?!\d)")
TV_SXXEXX_RE = re.compile(r"(?i)(?<![A-Za-z0-9])S(\d{1,2})\s?E(\d{1,3})(?![A-Za-z0-9])")
TV_X_RE = re.compile(r"(?i)(?<!\d)(\d{1,2})x(\d{2,3})(?!\d)")
CN_SEASON_RE = re.compile(r"第\s*(\d{1,2})\s*季")
CN_EPISODE_RE = re.compile(r"第\s*(\d{1,3})\s*集")

# 文件名里的发行信息。命中第一个这样的 token 后，后面的内容一般就不再是片名。
STRONG_RELEASE_RE = re.compile(
    r"(?i)(?<![A-Za-z0-9])("
    r"2160p|1080p|1080i|720p|576p|480p|4k|uhd|"
    r"bluray|blu-ray|bdrip|brrip|bdremux|remux|"
    r"webrip|web-dl|webdl|hdtv|dvdrip|dvdscr|hdrip|"
    r"x264|x265|h 264|h 265|h264|h265|hevc|avc|av1|vp9|vp8|"
    r"10bit|8bit|hdr10\+?|hdr|hlg|dolbyvision|dolby vision|"
    r"atmos|truehd|dts(?: hd)?(?: ma)?|dts|aac\d?|ac3|eac3|ddp?\d?|"
    r"flac|opus|mp3|proper|repack|extended|unrated|imax|multi|dual|"
    r"chs|cht|subs?|internal|nf|amzn|dsnp|hmax|atvp"
    r")(?![A-Za-z0-9])"
)

SEASON_DIR_RE = re.compile(
    r"(?i)(?:^|[^a-z])(season|saison|specials|series)(?:[^a-z]|$)"
    r"|第\s*(?:\d+|[一二三四五六七八九十]+)\s*季"
    r"|(?:^|[^a-z0-9])s\d{1,2}(?:[^a-z0-9]|$)"
)

ITEM_ID_RE = re.compile(r"^[0-9a-f]{8,32}$")
HLS_FILE_RE = re.compile(r"^(?:index\.m3u8|seg_\d{5}\.ts)$")


class MediaProbeError(RuntimeError):
    pass


class PlaybackError(RuntimeError):
    pass


class ApiError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class Config:
    roots: list[Path]
    cache_dir: Path
    host: str = "0.0.0.0"
    port: int = 18888
    ffmpeg: Optional[str] = None
    ffprobe: Optional[str] = None
    update_token: Optional[str] = None
    github_token: Optional[str] = None
    update_repo: str = "Ay-cc-coder/L-VIDEO"
    update_ref: str = "main"
    update_api: str = "https://api.github.com"
    delete_source: bool = False
    transmission_url: str = ""
    transmission_username: str = ""
    transmission_password: str = ""
    qbittorrent_url: str = ""
    qbittorrent_username: str = ""
    qbittorrent_password: str = ""
    mdc_url: str = ""
    mdc_username: str = ""
    mdc_password: str = ""
    source_mount: str = "/source"
    anime_root: Optional[str] = None
    manga_root: Optional[str] = None


@dataclass
class RuntimeSettings:
    delete_source: bool = False
    transmission_url: str = ""
    transmission_username: str = ""
    transmission_password: str = ""
    qbittorrent_url: str = ""
    qbittorrent_username: str = ""
    qbittorrent_password: str = ""
    mdc_url: str = ""
    mdc_username: str = ""
    mdc_password: str = ""


@dataclass(frozen=True)
class TranscodeMethod:
    id: str
    label: str
    short: str
    decoder: str
    device: Optional[str] = None
    # 额外的 ffmpeg 进程环境变量。VAAPI 在 Intel 上显式指定 iHD/i965
    # 时使用；检测成功后，实际转码必须沿用同一个驱动。
    env: tuple[tuple[str, str], ...] = ()

    def public(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "label": self.label,
            "short": self.short,
            "decoder": self.decoder,
        }


CPU_METHOD = TranscodeMethod(
    id="cpu",
    label="软件转码（libx264）",
    short="CPU",
    decoder="软件转码 → H.264",
)

# 显卡 Fallback：部分 NVDEC 输入（尤其是带 B 帧的 H.264）会触发硬件帧/音频
# 输出异常。先尝试 NVDEC 解码到系统内存，再尝试 NVIDIA NVENC 编码；后者仍使用
# NVIDIA 编码器，但降低对 NVDEC 输入路径的依赖。
CUDA_SW_METHOD = TranscodeMethod(
    id="cuda_sw",
    label="NVIDIA NVDEC（系统内存解码）",
    short="NVDEC 软输出",
    decoder="NVIDIA NVDEC → CPU 缩放 → H.264",
    device="0",
)
CUDA_METHOD = TranscodeMethod(
    id="cuda",
    label="NVIDIA NVDEC + NVENC",
    short="NVIDIA NVDEC",
    decoder="NVIDIA NVDEC → H.264",
    device="0",
)
NVENC_METHOD = TranscodeMethod(
    id="nvenc",
    label="NVIDIA NVENC（CPU 解码）",
    short="NVENC",
    decoder="CPU 解码 → NVIDIA NVENC",
)
NVIDIA_METHOD_IDS = frozenset({"cuda", "cuda_sw", "nvenc"})


def _log(message: str) -> None:
    stamp = time.strftime("%H:%M:%S")
    print(f"[{stamp}] {message}", flush=True)


def _now() -> float:
    return time.time()


def _clean_ws(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).replace("\x00", "")).strip()


def _clean_multiline(value: Any) -> str:
    if value is None:
        return ""
    text = str(value).replace("\r\n", "\n").replace("\r", "\n").replace("\x00", "")
    text = "\n".join(line.strip() for line in text.split("\n"))
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _safe_int(value: Any) -> Optional[int]:
    try:
        if value is None or value == "":
            return None
        return int(float(str(value).strip()))
    except (TypeError, ValueError):
        return None


def _safe_float(value: Any) -> Optional[float]:
    try:
        if value is None or value == "":
            return None
        result = float(str(value).strip())
        if result != result:  # NaN
            return None
        return result
    except (TypeError, ValueError):
        return None


def _env_bool(name: str) -> bool:
    value = (os.environ.get(name) or "").strip().lower()
    return value in ("1", "true", "yes", "on")


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1] if "}" in tag else tag


def _is_within(path: Path, root: Path) -> bool:
    try:
        path.relative_to(root)
        return True
    except ValueError:
        return False


def _natural_key(value: str) -> tuple:
    """文件名 / 目录名的自然排序键：page_2 排在 page_10 前面。"""
    parts = re.split(r"(\d+)", str(value or "").casefold())
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part)
        for part in parts
        if part != ""
    )


def _natural_path_key(value: str) -> tuple:
    text = str(value or "").replace("\\", "/")
    return tuple(_natural_key(part) for part in PurePosixPath(text).parts)


_ANIME_EPISODE_RE = re.compile(r"^\s*(\d+)(?:\.(\d+))?")


def anime_episode_sort_key(value: str) -> tuple:
    """动漫剧集排序：1.5、1.10 等小数集数排在 1 之后、2 之前。"""
    stem = PurePosixPath(str(value or "").replace("\\", "/")).stem
    match = _ANIME_EPISODE_RE.match(stem)
    if not match:
        return (1, 0, 0.0, _natural_key(stem))
    major = int(match.group(1))
    minor_text = match.group(2) or ""
    minor = int(minor_text) / (10 ** len(minor_text)) if minor_text else 0.0
    return (0, major, minor, _natural_key(stem))


def anime_relative_path(relative_path: str, root_path: Optional[str] = None) -> Optional[str]:
    """返回视频在动漫根内的相对路径；不是动漫条目时返回 None。

    旧版 /library/动漫 路径会去掉开头的「动漫」目录。
    """
    text = str(relative_path or "").replace("\\", "/").strip("/")
    parts = [part for part in text.split("/") if part]
    if root_path:
        root_name = Path(str(root_path)).name.lower()
        if root_name in (ANIME_ROOT_NAME, "anime"):
            return "/".join(parts)
    if parts and parts[0] == ANIME_DIR_NAME:
        return "/".join(parts[1:])
    return None


def video_category(relative_path: str, root_path: Optional[str] = None) -> str:
    """判断视频分类：独立动漫根目录或旧版 library/动漫 归为动漫。"""
    if anime_relative_path(relative_path, root_path) is not None:
        return VIDEO_CATEGORY_ANIME
    return VIDEO_CATEGORY_VIDEO


def is_ignored_media_name(name: str) -> bool:
    """判断单个文件 / 目录名是否属于预览、测试、废案等忽略内容。"""
    text = str(name or "").casefold()
    if any(keyword in text for keyword in ANIME_IGNORE_NAME_KEYWORDS):
        return True
    return any(
        token in ANIME_IGNORE_ENGLISH_TOKENS
        for token in _ANIME_IGNORE_ENGLISH_RE.findall(text)
    )


def is_ignored_anime_path(relative_path: str) -> bool:
    """动漫路径中任意一级目录或文件名命中忽略规则即忽略。"""
    text = str(relative_path or "").replace("\\", "/")
    return any(
        is_ignored_media_name(part)
        for part in text.split("/")
        if part not in ("", ".")
    )


def apply_anime_series_metadata(items: list[dict[str, Any]]) -> None:
    """按动漫根下的直接父目录为视频标注系列信息。"""
    grouped: dict[tuple[str, str], list[tuple[str, dict[str, Any]]]] = {}
    for item in items:
        if item.get("category") != VIDEO_CATEGORY_ANIME:
            continue
        relative = anime_relative_path(item.get("relative_path") or "", item.get("root"))
        if relative is None:
            relative = str(item.get("relative_path") or "").replace("\\", "/").strip("/")
        parts = [part for part in relative.split("/") if part not in ("", ".")]
        series_path = "/".join(parts[:-1])
        root_text = str(item.get("root") or "")
        series_key = hashlib.sha1(
            f"{root_text}\0{series_path}".encode("utf-8", "surrogateescape")
        ).hexdigest()[:16]
        grouped.setdefault((series_key, series_path), []).append((relative, item))
    for (series_key, series_path), entries in grouped.items():
        entries.sort(
            key=lambda entry: (
                anime_episode_sort_key(entry[0]),
                _natural_path_key(entry[0]),
            )
        )
        series_count = len(entries)
        series_title = (
            PurePosixPath(series_path).name if series_path else ANIME_SERIES_FALLBACK_TITLE
        ) or ANIME_SERIES_FALLBACK_TITLE
        for index, (_relative, item) in enumerate(entries, start=1):
            item["anime_series_key"] = series_key
            item["anime_series_title"] = series_title
            item["anime_series_index"] = index
            item["anime_series_count"] = series_count
            item["anime_series_path"] = series_path


def _safe_filename_part(value: str, fallback: str = "page", limit: int = 80) -> str:
    text = re.sub(r'[\x00-\x1f\x7f/\\:*?"<>|]+', "_", str(value or ""))
    text = text.strip(" .")
    if not text:
        text = fallback
    return text[:limit]


def _safe_target_path(root: Path, relative: str) -> Path:
    """把相对路径安全地拼到 root 下，阻止 ../ 与经符号链接逃逸出 root。"""
    parts = PurePosixPath(str(relative).replace("\\", "/")).parts
    if not parts or any(part in ("", ".", "..") for part in parts):
        raise OSError(errno.EINVAL, "无效的目标相对路径")
    try:
        root_resolved = root.resolve()
    except OSError:
        root_resolved = root
    candidate = root.joinpath(*parts)
    try:
        resolved = candidate.resolve(strict=False)
    except (OSError, RuntimeError) as exc:
        raise OSError(errno.EPERM, "无法解析目标路径") from exc
    if not _is_within(resolved, root_resolved):
        raise OSError(errno.EPERM, "目标路径越出媒体库目录")
    current = root
    for part in parts:
        current = current / part
        try:
            exists = current.exists() or current.is_symlink()
        except OSError:
            exists = False
        if not exists:
            break
        try:
            resolved_current = current.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise OSError(errno.EPERM, "无法解析目标路径") from exc
        if not _is_within(resolved_current, root_resolved):
            raise OSError(errno.EPERM, "目标路径越出媒体库目录")
    return candidate


def _ensure_target_parent(root: Path, target: Path) -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    try:
        parent_resolved = target.parent.resolve(strict=True)
        root_resolved = root.resolve()
    except (OSError, RuntimeError) as exc:
        raise OSError(errno.EIO, "无法校验目标目录") from exc
    if not _is_within(parent_resolved, root_resolved):
        raise OSError(errno.EPERM, "目标路径越出媒体库目录")


def _pdf_page_count(pdfinfo: Optional[str], path: Path) -> int:
    if not pdfinfo:
        return 0
    code, stdout, _stderr = _run_command([pdfinfo, str(path)], timeout=15.0)
    if code != 0:
        return 0
    match = re.search(r"^Pages:\s*(\d+)\s*$", stdout, re.MULTILINE)
    return int(match.group(1)) if match else 0


def _process_tail(stderr: str, fallback: str = "进程启动失败") -> str:
    lines = []
    for raw in (stderr or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^\[[^\]]+\]\s*", "", line)
        lines.append(line)
    for line in reversed(lines):
        lowered = line.lower()
        if any(token in lowered for token in (
            "error", "failed", "not found", "no such", "invalid", "cannot",
            "permission denied", "device", "unsupported", "unable",
        )):
            return line[:260]
    if lines:
        return lines[-1][:260]
    return fallback


def _probe_error(stderr: str, fallback: str = "硬件检测失败") -> str:
    """返回检测日志中最有信息量的一行，优先根因而不是末尾的通用报错。"""
    lines = []
    for raw in (stderr or "").splitlines():
        line = raw.strip()
        if not line:
            continue
        line = re.sub(r"^\[[^\]]+\]\s*", "", line)
        lines.append(line)
    generic = (
        "error parsing global options",
        "error while processing the decoded data for stream",
        "conversion failed",
    )
    tokens = (
        "error", "failed", "not found", "no such", "invalid", "cannot",
        "permission denied", "device", "unsupported", "unable",
    )
    for line in lines:
        lowered = line.lower()
        if any(item in lowered for item in generic):
            continue
        if any(token in lowered for token in tokens):
            return line[:300]
    if lines:
        return lines[-1][:300]
    return fallback


def _command_env(extra: Optional[dict[str, str]] = None) -> Optional[dict[str, str]]:
    if not extra:
        return None
    env = os.environ.copy()
    env.update(extra)
    return env


def _run_command(
    cmd: list[str],
    timeout: float = 20.0,
    env: Optional[dict[str, str]] = None,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
            env=env,
        )
    except FileNotFoundError as exc:
        return 127, "", str(exc)
    except subprocess.TimeoutExpired:
        return 124, "", f"命令执行超时（{int(timeout)} 秒）"
    except OSError as exc:
        return 126, "", str(exc)
    return (
        int(proc.returncode),
        proc.stdout.decode("utf-8", "replace"),
        proc.stderr.decode("utf-8", "replace"),
    )


# ---------------------------------------------------------------------------
# 文件名识别
# ---------------------------------------------------------------------------

def _normalize_name(value: str) -> str:
    text = value.strip()
    text = re.sub(r"[\[\]{}【】]", " ", text)
    text = text.replace("_", " ").replace(".", " ")
    text = text.replace("·", " ")
    return re.sub(r"\s+", " ", text).strip(" -")


def _clean_title(value: str) -> str:
    text = re.sub(r"\s+", " ", value or "").strip(" -~")
    text = re.sub(r"[\(\[]\s*$", "", text).strip(" -~")
    return re.sub(r"\s+", " ", text).strip()


def _cut_release(text: str) -> str:
    match = STRONG_RELEASE_RE.search(text)
    if match:
        return text[:match.start()]
    return text


def _parse_title_and_year(text: str) -> tuple[str, Optional[int]]:
    title_text = text
    year: Optional[int] = None
    max_year = time.localtime().tm_year + 1
    for match in reversed(list(YEAR_RE.finditer(text))):
        candidate = int(match.group(1))
        if candidate > max_year:
            continue
        before = _clean_title(text[:match.start()])
        if before:
            year = candidate
            title_text = before
            break
    if year is None:
        title_text = _clean_title(_cut_release(text))
    return (title_text or _clean_title(text)), year


def parse_video_name(stem: str) -> dict[str, Any]:
    """从文件名识别片名、年份和剧集信息。识别结果优先被 NFO 覆盖。"""
    text = _normalize_name(stem)
    original = text
    season: Optional[int] = None
    episode: Optional[int] = None
    show_part = text
    episode_part = ""
    is_tv = False

    match = TV_SXXEXX_RE.search(text) or TV_X_RE.search(text)
    if match:
        is_tv = True
        season = int(match.group(1))
        episode = int(match.group(2))
        show_part = text[:match.start()].strip(" -")
        episode_part = text[match.end():].strip(" -")
    else:
        season_match = CN_SEASON_RE.search(text)
        episode_match = CN_EPISODE_RE.search(text)
        if episode_match:
            is_tv = True
            season = int(season_match.group(1)) if season_match else None
            episode = int(episode_match.group(1))
            cut = season_match.start() if season_match else episode_match.start()
            show_part = text[:cut].strip(" -")
            episode_part = text[episode_match.end():].strip(" -")

    if is_tv:
        show_title, year = _parse_title_and_year(show_part)
        episode_title = _clean_title(_cut_release(episode_part)) or None
        title = episode_title or show_title or original
        return {
            "title": title,
            "year": year,
            "season": season,
            "episode": episode,
            "show_title": show_title or None,
            "episode_title": episode_title,
            "is_tv": True,
        }

    title, year = _parse_title_and_year(text)
    return {
        "title": title or original,
        "year": year,
        "season": None,
        "episode": None,
        "show_title": None,
        "episode_title": None,
        "is_tv": False,
    }


def make_episode_code(season: Optional[int], episode: Optional[int]) -> Optional[str]:
    if episode is None:
        return None
    if season is None:
        return f"E{episode:02d}"
    return f"S{season:02d}E{episode:02d}"


# ---------------------------------------------------------------------------
# NFO 与图片辅助
# ---------------------------------------------------------------------------

class NfoReader:
    """带 mtime/size 校验的 NFO 解析缓存。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._cache: dict[str, tuple[tuple[int, int], Optional[dict[str, Any]]]] = {}

    def get(self, path: str) -> Optional[dict[str, Any]]:
        try:
            stat = os.stat(path)
        except OSError:
            return None
        stamp = (stat.st_mtime_ns, stat.st_size)
        with self._lock:
            hit = self._cache.get(path)
            if hit and hit[0] == stamp:
                return hit[1]
        data = self._parse(path)
        with self._lock:
            self._cache[path] = (stamp, data)
        return data

    @staticmethod
    def _direct_text(root: ET.Element, names: Iterable[str]) -> str:
        wanted = set(names)
        for child in list(root):
            if _local_name(child.tag) in wanted:
                text = _clean_ws(child.text)
                if text:
                    return text
        return ""

    @staticmethod
    def _direct_raw_text(root: ET.Element, names: Iterable[str]) -> str:
        wanted = set(names)
        for child in list(root):
            if _local_name(child.tag) in wanted:
                text = (child.text or "").replace("\x00", "")
                if text.strip():
                    return text
        return ""

    @classmethod
    def _parse(cls, path: str) -> Optional[dict[str, Any]]:
        try:
            raw = Path(path).read_bytes()
        except OSError:
            return None
        if len(raw) > 2 * 1024 * 1024:
            return None
        raw = re.sub(rb"[\x00-\x08\x0b\x0c\x0e-\x1f]", b"", raw)
        try:
            root = ET.fromstring(raw)
        except ET.ParseError:
            try:
                text = raw.decode("utf-8", "replace")
                text = text[text.find("<"):] if "<" in text else text
                root = ET.fromstring(text)
            except Exception:
                return None
        if root is None:
            return None

        root_type = _local_name(root.tag)
        title = cls._direct_text(root, ("title",))
        original_title = cls._direct_text(root, ("originaltitle", "original_title"))
        show_title = cls._direct_text(root, ("showtitle", "show_title"))
        season = _safe_int(cls._direct_text(root, ("season", "seasonnumber")))
        episode = _safe_int(cls._direct_text(root, ("episode", "episodenumber")))
        year = _safe_int(cls._direct_text(root, ("year",)))
        if not year:
            for tag in ("premiered", "aired", "releasedate"):
                candidate = cls._direct_text(root, (tag,))
                match = re.match(r"(\d{4})", candidate)
                if match:
                    year = int(match.group(1))
                    break
        overview = _clean_multiline(cls._direct_raw_text(root, ("plot", "outline", "overview")))

        rating: Optional[float] = None
        rating_text = cls._direct_text(root, ("rating",))
        if rating_text:
            match = re.search(r"\d+(?:\.\d+)?", rating_text)
            if match:
                rating = _safe_float(match.group(0))
        if rating is None:
            for elem in root.iter():
                if _local_name(elem.tag) == "ratings":
                    for sub in elem.iter():
                        if _local_name(sub.tag) == "value" and _clean_ws(sub.text):
                            match = re.search(r"\d+(?:\.\d+)?", sub.text or "")
                            if match:
                                rating = _safe_float(match.group(0))
                                break
                    if rating is not None:
                        break

        genres: list[str] = []
        for elem in root.iter():
            if _local_name(elem.tag) == "genre":
                text = _clean_ws(elem.text)
                if text and text not in genres:
                    genres.append(text)
        genres = genres[:8]

        parents = {child: parent for parent in root.iter() for child in parent}
        poster_values: list[str] = []
        backdrop_values: list[str] = []

        def add_value(bucket: list[str], value: str) -> None:
            value = _clean_ws(value)
            if value and value not in bucket:
                bucket.append(value)

        ignored_ancestors = {"actor", "cast", "crew", "director", "artist", "set"}
        for elem in root.iter():
            tag = _local_name(elem.tag)
            if tag not in ("poster", "thumb", "fanart"):
                continue
            value = _clean_ws(elem.text)
            if not value:
                continue
            ancestors: set[str] = set()
            parent = parents.get(elem)
            while parent is not None:
                ancestors.add(_local_name(parent.tag))
                parent = parents.get(parent)
            if ancestors & ignored_ancestors:
                continue
            if tag == "poster":
                add_value(poster_values, value)
                continue
            if tag == "fanart":
                # <fanart><thumb>...</thumb></fanart> 主要由下面的 thumb 分支处理；
                # 某些 NFO 直接把图片地址写在 <fanart> 里。
                if "\n" not in value:
                    add_value(backdrop_values, value)
                continue
            aspect = (elem.get("aspect") or "").strip().lower()
            if "fanart" in ancestors or aspect in (
                "backdrop", "fanart", "landscape", "banner", "background",
            ):
                add_value(backdrop_values, value)
            else:
                add_value(poster_values, value)

        return {
            "root_type": root_type,
            "title": title,
            "original_title": original_title,
            "show_title": show_title,
            "season": season,
            "episode": episode,
            "year": year,
            "overview": overview,
            "genres": genres,
            "rating": rating,
            "poster_values": poster_values,
            "backdrop_values": backdrop_values,
        }


def _resolve_nfo_image(value: str, base_dir: str, roots: list[Path]) -> Optional[Path]:
    if not value:
        return None
    raw = value.strip()
    if re.match(r"(?i)^(?:https?:|ftp:|data:|//)", raw):
        return None
    if raw.lower().startswith("file://"):
        parsed = urllib.parse.urlparse(raw)
        raw = urllib.parse.unquote(parsed.path)
    raw = raw.replace("\\", "/")
    base = Path(base_dir)
    candidates: list[Path] = []
    if os.path.isabs(raw):
        candidates.append(Path(raw))
    else:
        candidates.append(base / raw)
        candidates.append(base / urllib.parse.unquote(raw))
    candidates.append(base / os.path.basename(raw))

    seen: set[str] = set()
    for candidate in candidates:
        try:
            resolved = candidate.resolve(strict=True)
        except (OSError, RuntimeError):
            continue
        key = str(resolved)
        if key in seen:
            continue
        seen.add(key)
        if resolved.suffix.lower() not in IMAGE_EXTS:
            continue
        if not any(_is_within(resolved, root) for root in roots):
            continue
        if resolved.is_file():
            return resolved
    return None


def _image_map(images: Iterable[str]) -> dict[str, str]:
    result: dict[str, str] = {}
    ordered = sorted(
        images,
        key=lambda p: (
            IMAGE_PRIORITY.get(Path(p).suffix.lower(), 99),
            Path(p).stem.lower(),
            Path(p).name.lower(),
        ),
    )
    for path in ordered:
        key = Path(path).stem.lower()
        result.setdefault(key, path)
    return result


def _lookup_image(image_map: dict[str, str], keys: Iterable[str]) -> Optional[str]:
    for key in keys:
        found = image_map.get(key.lower())
        if found:
            return found
    return None


_VIDEO_CODE_RE = re.compile(r"(?i)\b([a-z]{2,10})[-_ ]?(\d{2,6})\b")
_NUMERIC_CODE_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")
_SUBTITLE_TIME_RE = re.compile(r"(?:(\d{1,3}):)?(\d{1,2}):(\d{2})[.,](\d{3})")


def _normalize_media_code(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.casefold())


def _video_code_hints(stem: str) -> set[str]:
    hints: set[str] = set()
    for match in _VIDEO_CODE_RE.finditer(stem):
        hints.add(_normalize_media_code(match.group(0)))
    for match in _NUMERIC_CODE_RE.finditer(stem):
        hints.add(match.group(1))
    return hints


def _subtitle_language_info(stem: str) -> tuple[Optional[str], Optional[str]]:
    tokens = [token for token in re.split(r"[^a-z0-9]+", stem.casefold()) if token]
    for token in reversed(tokens):
        info = SUBTITLE_LANGUAGE_ALIASES.get(token)
        if info:
            return info
    return None, None


def _subtitle_language_from_tag(tag: Optional[str]) -> tuple[Optional[str], Optional[str]]:
    if not tag:
        return None, None
    return _subtitle_language_info(str(tag))


def _subtitle_matches_video(video_stem: str, subtitle_stem: str, video_codes: set[str]) -> bool:
    video_lower = video_stem.casefold()
    subtitle_lower = subtitle_stem.casefold()
    if subtitle_lower == video_lower:
        return True
    for separator in (".", "-", "_", " ", "[", "("):
        if subtitle_lower.startswith(video_lower + separator):
            return True
    if video_codes and video_codes & _video_code_hints(subtitle_stem):
        return True
    return False


def _external_subtitle_entries(
    item_id: str,
    video_path: str,
    root: Path,
    listing: dict[str, Any],
) -> list[dict[str, Any]]:
    video_stem = Path(video_path).stem
    candidates = listing.get("subtitles") or []
    if not candidates:
        return []
    videos = listing.get("videos") or []
    single_video = len(videos) == 1
    video_codes = _video_code_hints(video_stem)
    matched = []
    for subtitle_path in candidates:
        if single_video or _subtitle_matches_video(video_stem, Path(subtitle_path).stem, video_codes):
            matched.append(subtitle_path)
    entries: list[dict[str, Any]] = []
    for index, subtitle_path in enumerate(matched):
        subtitle_stem = Path(subtitle_path).stem
        label, language = _subtitle_language_info(subtitle_stem)
        if not label:
            label = f"字幕 {index + 1}"
        relative = os.path.relpath(subtitle_path, str(root))
        track_id = "ext-" + hashlib.sha1(
            f"{item_id}:{relative}".encode("utf-8", "surrogateescape")
        ).hexdigest()[:12]
        extension = Path(subtitle_path).suffix.lower().lstrip(".")
        entries.append({
            "id": track_id,
            "label": label,
            "language": language,
            "format": extension,
            "source": "external",
            "default": False,
            "forced": False,
            "filename": os.path.basename(subtitle_path),
            "url": f"/api/subtitle/{item_id}/{track_id}",
            "_path": subtitle_path,
        })
    return entries


def _embedded_subtitle_tracks(item_id: str, media: dict[str, Any]) -> list[dict[str, Any]]:
    tracks: list[dict[str, Any]] = []
    for index, stream in enumerate(media.get("subtitles") or []):
        stream_index = _safe_int(stream.get("index"))
        codec = str(stream.get("codec") or "").lower()
        if stream_index is None or codec not in TEXT_SUBTITLE_CODECS:
            continue
        language_label, language = _subtitle_language_from_tag(stream.get("language"))
        title = str(stream.get("title") or "").strip()
        if title and language_label and title.casefold() != language_label.casefold():
            label = f"{language_label} · {title}"
        else:
            label = title or language_label or f"内嵌字幕 {index + 1}"
        label = f"{label}（内嵌）"
        track_id = f"emb-{stream_index}"
        tracks.append({
            "id": track_id,
            "label": label,
            "language": language,
            "format": codec,
            "source": "embedded",
            "default": bool(stream.get("default")),
            "forced": bool(stream.get("forced")),
            "url": f"/api/subtitle/{item_id}/{track_id}",
        })
    return tracks


def _build_subtitle_tracks(
    item_id: str,
    video_path: str,
    root: Path,
    listing: dict[str, Any],
    media: dict[str, Any],
) -> list[dict[str, Any]]:
    external = []
    for entry in _external_subtitle_entries(item_id, video_path, root, listing):
        public = {key: value for key, value in entry.items() if key != "_path"}
        external.append(public)
    embedded = _embedded_subtitle_tracks(item_id, media)
    return external + embedded


def _read_subtitle_text(path: str) -> str:
    data = Path(path).read_bytes()
    if data.startswith((b"\xff\xfe", b"\xfe\xff")):
        return data.decode("utf-16", "replace")
    for encoding in ("utf-8-sig", "utf-8", "gb18030", "big5", "cp1252", "latin-1"):
        try:
            return data.decode(encoding)
        except UnicodeDecodeError:
            continue
    return data.decode("utf-8", "replace")


def _clean_subtitle_text(value: str) -> str:
    text = value.replace("\\N", "\n").replace("\\n", "\n")
    text = re.sub(r"\{\\[^}]*\}", "", text)
    text = re.sub(r"(?i)<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    return html.unescape(text).strip()


def _subtitle_time_seconds(value: str) -> Optional[float]:
    match = _SUBTITLE_TIME_RE.search(value)
    if not match:
        return None
    hours = int(match.group(1) or 0)
    minutes = int(match.group(2))
    seconds = int(match.group(3))
    milliseconds = int(match.group(4))
    return hours * 3600 + minutes * 60 + seconds + milliseconds / 1000.0


def _seconds_to_vtt(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours, remainder = divmod(total_ms, 3_600_000)
    minutes, remainder = divmod(remainder, 60_000)
    secs, millis = divmod(remainder, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{millis:03d}"


def _srt_to_webvtt(text: str) -> str:
    normalized = text.replace("\r\n", "\n").replace("\r", "\n").lstrip("\ufeff")
    if normalized.lstrip().startswith("WEBVTT"):
        return normalized
    lines = normalized.split("\n")
    output = ["WEBVTT", ""]
    index = 0
    while index < len(lines):
        line = lines[index].strip()
        if not line:
            index += 1
            continue
        if line.isdigit() and index + 1 < len(lines) and "-->" in lines[index + 1]:
            index += 1
            line = lines[index].strip()
        if "-->" not in line:
            index += 1
            continue
        start_text, end_text = line.split("-->", 1)
        start = _subtitle_time_seconds(start_text)
        end = _subtitle_time_seconds(end_text)
        index += 1
        cue_lines: list[str] = []
        while index < len(lines) and lines[index].strip():
            cleaned = _clean_subtitle_text(lines[index])
            if cleaned:
                cue_lines.append(cleaned)
            index += 1
        if start is not None and end is not None and end > start and cue_lines:
            output.append(f"{_seconds_to_vtt(start)} --> {_seconds_to_vtt(end)}")
            output.extend(cue_lines)
            output.append("")
    return "\n".join(output).rstrip() + "\n"


def _subtitle_text_to_webvtt(text: str) -> str:
    stripped = text.lstrip("\ufeff")
    if stripped.lstrip().startswith("WEBVTT"):
        return stripped
    return _srt_to_webvtt(text)


def _poster_stem_keys(stem: str) -> list[str]:
    keys: list[str] = []
    for suffix in ("poster", "cover", "folder", "thumb", "poster-art", "cover-art"):
        for separator in ("-", ".", "_"):
            keys.append(f"{stem}{separator}{suffix}")
    keys.append(stem)
    return keys


def _backdrop_stem_keys(stem: str) -> list[str]:
    keys: list[str] = []
    for suffix in ("fanart", "backdrop", "background", "landscape", "banner", "still"):
        for separator in ("-", ".", "_"):
            keys.append(f"{stem}{separator}{suffix}")
    return keys


def _parent_poster_keys(season: Optional[int]) -> list[str]:
    keys: list[str] = []
    if season is not None:
        for core in (
            f"season{season:02d}", f"season{season}", f"season {season}",
            f"s{season:02d}", f"第{season}季",
        ):
            for separator in ("-", ".", "_"):
                keys.append(f"{core}{separator}poster")
            keys.append(core)
    keys.extend(["tvshow-poster", "show-poster", "series-poster"])
    keys.extend(GENERIC_POSTER_KEYS)
    return keys


def _parent_backdrop_keys(season: Optional[int]) -> list[str]:
    keys: list[str] = []
    if season is not None:
        for core in (f"season{season:02d}", f"season{season}", f"season {season}"):
            for separator in ("-", ".", "_"):
                keys.append(f"{core}{separator}fanart")
                keys.append(f"{core}{separator}backdrop")
    keys.extend(["tvshow-fanart", "show-fanart", "tvshow-backdrop", "show-backdrop"])
    keys.extend(GENERIC_BACKDROP_KEYS)
    return keys


def _nfo_image_value(
    entries: Iterable[tuple[str, dict[str, Any]]],
    field_name: str,
    roots: list[Path],
) -> Optional[Path]:
    for nfo_path, info in entries:
        for value in info.get(field_name, []):
            resolved = _resolve_nfo_image(value, os.path.dirname(nfo_path), roots)
            if resolved:
                return resolved
    return None


# ---------------------------------------------------------------------------
# FFprobe 识别
# ---------------------------------------------------------------------------

def _codec_label(name: Optional[str]) -> str:
    if not name:
        return "未知"
    return CODEC_LABELS.get(name.lower(), name.upper())


def _audio_codec_label(name: Optional[str]) -> str:
    if not name:
        return "未知"
    return AUDIO_CODEC_LABELS.get(name.lower(), name.upper())


def _stream_bit_depth(stream: dict[str, Any]) -> int:
    raw = _safe_int(stream.get("bits_per_raw_sample"))
    if raw and raw > 0:
        return raw
    pix_fmt = (stream.get("pix_fmt") or "").lower()
    if any(token in pix_fmt for token in ("p010", "p016", "p210", "10le", "10be", "12le", "12be", "p10", "p12")):
        return 10 if ("10" in pix_fmt or "p010" in pix_fmt or "p210" in pix_fmt) else 12
    profile = (stream.get("profile") or "").lower()
    for bits in (12, 10):
        if f"{bits}-bit" in profile or f"{bits} bit" in profile or f"{bits}bit" in profile:
            return bits
    return 8


def _hdr_label(stream: dict[str, Any]) -> Optional[str]:
    transfer = (stream.get("color_transfer") or "").lower()
    side_data = stream.get("side_data_list") or []
    side_types = " ".join(str(item.get("side_data_type", "")).lower() for item in side_data if isinstance(item, dict))
    codec_tag = (stream.get("codec_tag_string") or "").lower()
    if "dovi" in side_types or "dolby vision" in side_types or codec_tag in ("dvh1", "dvhe"):
        return "Dolby Vision"
    if "hdr10+" in side_types or "hdr10 plus" in side_types:
        return "HDR10+"
    if "smpte2084" in transfer or "hdr10" in side_types:
        return "HDR10"
    if "arib-std-b67" in transfer or transfer == "hlg":
        return "HLG"
    return None


def _parse_fps(value: Any) -> Optional[float]:
    try:
        text = str(value or "").strip()
        if not text or text in ("0/0", "N/A"):
            return None
        if "/" in text:
            numerator, denominator = text.split("/", 1)
            fps = float(numerator) / float(denominator)
        else:
            fps = float(text)
        if 0 < fps < 1000:
            return round(fps, 3)
    except (ValueError, ZeroDivisionError):
        pass
    return None


def _normalize_rotation(value: Any) -> int:
    try:
        degrees = float(value)
    except (TypeError, ValueError):
        return 0
    return int(round(degrees / 90.0) * 90) % 360


def _stream_rotation(stream: dict[str, Any]) -> int:
    """读取显示矩阵 / rotate 标签，返回 0/90/180/270 的旋转角。"""
    for item in stream.get("side_data_list") or []:
        if not isinstance(item, dict):
            continue
        kind = str(item.get("side_data_type") or "").lower()
        if "display matrix" in kind or "displaymatrix" in kind:
            rotation = _normalize_rotation(item.get("rotation"))
            if rotation:
                return rotation
    tags = stream.get("tags") or {}
    for key in ("rotate", "rotation"):
        rotation = _normalize_rotation(tags.get(key))
        if rotation:
            return rotation
    return 0


def _channel_label(channels: Optional[int], layout: Optional[str]) -> str:
    if channels == 1:
        return "1.0"
    if channels == 2:
        return "2.0"
    if channels == 6:
        return "5.1"
    if channels == 8:
        return "7.1"
    if channels:
        return f"{channels} 声道"
    return layout or ""


def _is_iso(path: str) -> bool:
    return Path(path).suffix.lower() == ".iso"


def _media_input_url(path: str) -> str:
    """FFmpeg/libbluray 读取 Blu-ray ISO 时需要 bluray: 协议前缀。"""
    return "bluray:" + path if _is_iso(path) else path


def probe_media(path: str, ffprobe: str, container_hint: str, fallback_size: int) -> dict[str, Any]:
    cmd = [
        ffprobe, "-v", "error", "-print_format", "json",
        "-show_format", "-show_streams", _media_input_url(path),
    ]
    code, stdout, stderr = _run_command(cmd, timeout=60)
    if code != 0:
        message = _process_tail(stderr, f"ffprobe 退出码 {code}")
        if _is_iso(path):
            message = "Blu-ray ISO 读取失败（需要未加密、含主播放列表的 Blu-ray ISO，且 FFmpeg 支持 libbluray）：" + message
        raise MediaProbeError(message)
    try:
        data = json.loads(stdout or "{}")
    except json.JSONDecodeError as exc:
        raise MediaProbeError(f"ffprobe 输出无法解析：{exc}") from exc

    streams = data.get("streams") or []
    fmt = data.get("format") or {}

    def is_attached_pic(stream: dict[str, Any]) -> bool:
        disposition = stream.get("disposition") or {}
        return bool(disposition.get("attached_pic"))

    video_streams = [
        stream for stream in streams
        if stream.get("codec_type") == "video" and not is_attached_pic(stream)
    ]
    if not video_streams:
        raise MediaProbeError("文件中没有可播放的视频流")
    video_stream = video_streams[0]
    audio_streams = [stream for stream in streams if stream.get("codec_type") == "audio"]
    audio_stream = next(
        (stream for stream in audio_streams if (stream.get("disposition") or {}).get("default")),
        audio_streams[0] if audio_streams else None,
    )

    embedded: list[dict[str, Any]] = []
    for stream in streams:
        tags = stream.get("tags") or {}
        if stream.get("codec_type") == "video" and is_attached_pic(stream):
            embedded.append({
                "kind": "attached_pic",
                "index": _safe_int(stream.get("index")),
                "codec": stream.get("codec_name"),
                "filename": tags.get("filename") or tags.get("title") or "cover",
            })
        elif stream.get("codec_type") == "attachment":
            filename = tags.get("filename") or ""
            if Path(filename).suffix.lower() in IMAGE_EXTS:
                embedded.append({
                    "kind": "attachment",
                    "index": _safe_int(stream.get("index")),
                    "codec": stream.get("codec_name"),
                    "filename": filename or "cover",
                })
    embedded.sort(key=lambda image: (
        0 if image["kind"] == "attached_pic" else 1,
        0 if any(word in str(image.get("filename", "")).lower() for word in ("poster", "cover", "folder")) else 1,
        image.get("index") or 0,
    ))

    width = _safe_int(video_stream.get("width")) or 0
    height = _safe_int(video_stream.get("height")) or 0
    rotation = _stream_rotation(video_stream)
    display_width, display_height = width, height
    if rotation in (90, 270):
        display_width, display_height = height, width
    fps = _parse_fps(video_stream.get("avg_frame_rate")) or _parse_fps(video_stream.get("r_frame_rate"))
    bit_depth = _stream_bit_depth(video_stream)
    duration = _safe_float(fmt.get("duration"))
    if duration is None:
        duration = _safe_float(video_stream.get("duration"))

    video = {
        "codec": video_stream.get("codec_name"),
        "codec_long": video_stream.get("codec_long_name"),
        "profile": video_stream.get("profile"),
        "width": width,
        "height": height,
        # 部分手机视频以横向分辨率编码，再通过显示矩阵旋转。UI 与转码应以
        # 旋转后的显示尺寸为准，width/height 仍保留编码尺寸。
        "display_width": display_width,
        "display_height": display_height,
        "rotation": rotation,
        "pix_fmt": video_stream.get("pix_fmt"),
        "bit_depth": bit_depth,
        "fps": fps,
        "bit_rate": _safe_int(video_stream.get("bit_rate")),
        "hdr": _hdr_label(video_stream),
        "index": _safe_int(video_stream.get("index")),
    }
    subtitle_streams: list[dict[str, Any]] = []
    for stream in streams:
        if stream.get("codec_type") != "subtitle":
            continue
        tags = stream.get("tags") or {}
        disposition = stream.get("disposition") or {}
        subtitle_streams.append({
            "index": _safe_int(stream.get("index")),
            "codec": stream.get("codec_name"),
            "language": tags.get("language"),
            "title": tags.get("title"),
            "forced": bool(disposition.get("forced")),
            "default": bool(disposition.get("default")),
        })

    audio = None
    if audio_stream is not None:
        tags = audio_stream.get("tags") or {}
        audio = {
            "codec": audio_stream.get("codec_name"),
            "codec_long": audio_stream.get("codec_long_name"),
            "channels": _safe_int(audio_stream.get("channels")),
            "channel_layout": audio_stream.get("channel_layout"),
            "bit_rate": _safe_int(audio_stream.get("bit_rate")),
            "language": tags.get("language"),
            "title": tags.get("title"),
            "index": _safe_int(audio_stream.get("index")),
        }

    return {
        "container": container_hint.upper().lstrip("."),
        "format_name": fmt.get("format_name"),
        "duration": duration,
        "bit_rate": _safe_int(fmt.get("bit_rate")),
        "size": fallback_size if _is_iso(path) else (_safe_int(fmt.get("size")) or fallback_size),
        "unreadable": False,
        "error": None,
        "video": video,
        "audio": audio,
        "subtitle_count": len(subtitle_streams),
        "subtitles": subtitle_streams,
        "embedded": embedded,
    }


def _unreadable_media(container_hint: str, size: int, error: str) -> dict[str, Any]:
    return {
        "container": container_hint.upper().lstrip("."),
        "format_name": None,
        "duration": None,
        "bit_rate": None,
        "size": size,
        "unreadable": True,
        "error": error,
        "video": None,
        "audio": None,
        "subtitle_count": 0,
        "subtitles": [],
        "embedded": [],
    }


def _direct_playable(extension: str, media: dict[str, Any]) -> bool:
    if media.get("unreadable") or not media.get("video"):
        return False
    video = media["video"]
    audio = media.get("audio")
    extension = extension.lower()
    video_codec = (video.get("codec") or "").lower()
    audio_codec = ((audio or {}).get("codec") or "").lower()
    bit_depth = _safe_int(video.get("bit_depth")) or 8
    if bit_depth > 8:
        return False
    if extension in (".mp4", ".m4v", ".mov"):
        return video_codec in ("h264", "avc1") and (not audio or audio_codec in ("aac", "mp2", "mp3"))
    if extension == ".webm":
        return video_codec in ("vp8", "vp9", "av1") and (not audio or audio_codec in ("opus", "vorbis"))
    if extension == ".ogv":
        return video_codec in ("theora", "vp8", "vp9") and (not audio or audio_codec in ("vorbis", "opus"))
    return False


def _file_version(path: str, stat: os.stat_result, salt: str = "") -> str:
    raw = f"{path}|{stat.st_mtime_ns}|{stat.st_size}|{salt}".encode("utf-8", "surrogateescape")
    return hashlib.sha1(raw).hexdigest()[:12]


def _file_asset(path: str, source: str, label: str) -> dict[str, Any]:
    stat = os.stat(path)
    return {
        "kind": "file",
        "path": path,
        "source": source,
        "label": label,
        "version": _file_version(path, stat),
        "mime": IMAGE_MIME.get(Path(path).suffix.lower(), "application/octet-stream"),
    }


def _video_asset(
    video_path: str,
    video_stat: os.stat_result,
    source: str,
    label: str,
    *,
    embedded: Optional[dict[str, Any]] = None,
    video_index: Optional[int] = None,
    duration: Optional[float] = None,
) -> dict[str, Any]:
    salt = f"{source}"
    if embedded:
        salt += f"|{embedded.get('kind')}|{embedded.get('index')}"
    asset: dict[str, Any] = {
        "kind": "embedded" if embedded else "frame",
        "path": video_path,
        "source": source,
        "label": label,
        "version": _file_version(video_path, video_stat, salt),
    }
    if embedded:
        asset["embedded"] = embedded
    else:
        asset["video_index"] = video_index
        asset["duration"] = duration
    return asset


def inspect_directory(path: str) -> dict[str, Any]:
    videos: list[dict[str, Any]] = []
    images: list[str] = []
    nfos: dict[str, str] = {}
    subtitles: list[str] = []
    try:
        with os.scandir(path) as iterator:
            entries = list(iterator)
    except OSError:
        entries = []
    for entry in entries:
        name = entry.name
        if name.startswith("."):
            continue
        try:
            if entry.is_dir(follow_symlinks=False):
                if name.casefold() in SUBTITLE_DIR_NAMES:
                    try:
                        with os.scandir(entry.path) as nested:
                            for subentry in nested:
                                if subentry.name.startswith("."):
                                    continue
                                if not subentry.is_file(follow_symlinks=False):
                                    continue
                                if Path(subentry.name).suffix.lower() in SUBTITLE_EXTS:
                                    subtitles.append(subentry.path)
                    except OSError:
                        pass
                continue
            if not entry.is_file(follow_symlinks=False):
                continue
            stat = entry.stat(follow_symlinks=False)
        except OSError:
            continue
        extension = Path(name).suffix.lower()
        if extension in VIDEO_EXTS:
            videos.append({"name": name, "path": entry.path, "stat": stat})
        elif extension in IMAGE_EXTS:
            images.append(entry.path)
        elif extension in SUBTITLE_EXTS:
            subtitles.append(entry.path)
        elif extension == ".nfo":
            nfos[name.lower()] = entry.path
    videos.sort(key=lambda item: item["name"].lower())
    images.sort(key=lambda item: (
        IMAGE_PRIORITY.get(Path(item).suffix.lower(), 99),
        os.path.basename(item).lower(),
    ))
    subtitles.sort(key=lambda item: os.path.basename(item).lower())
    return {
        "videos": videos,
        "images": images,
        "image_map": _image_map(images),
        "nfos": nfos,
        "subtitles": subtitles,
    }


# ---------------------------------------------------------------------------
# 硬件检测
# ---------------------------------------------------------------------------

class HardwareDetector:
    def __init__(self, ffmpeg: Optional[str], cache_dir: Path):
        self.ffmpeg = ffmpeg
        self.cache_dir = cache_dir
        self.methods: list[TranscodeMethod] = []
        self.candidates: list[dict[str, Any]] = []
        self.diagnostics: list[dict[str, Any]] = []
        self.ffmpeg_version: Optional[str] = None

    @property
    def available(self) -> bool:
        return bool(self.methods)

    def public(self) -> dict[str, Any]:
        primary = self.methods[0] if self.methods else None
        return {
            "available": self.available,
            "label": primary.label if primary else "未检测到可用 GPU",
            "short": primary.short if primary else "无可用 GPU",
            "primary": primary.public() if primary else None,
            "methods": [method.public() for method in self.methods],
            "candidates": self.candidates,
            "diagnostics": self.diagnostics,
        }

    def detect(self) -> "HardwareDetector":
        if not self.ffmpeg:
            self.candidates.append({
                "id": "ffmpeg", "label": "FFmpeg",
                "ok": False, "error": "未找到 ffmpeg，无法检测或转码",
            })
            return self
        code, stdout, _ = _run_command([self.ffmpeg, "-version"], timeout=10)
        if code == 0 and stdout:
            first = stdout.splitlines()[0]
            match = re.search(r"ffmpeg version\s+(\S+)", first)
            self.ffmpeg_version = match.group(1) if match else first[:80]

        probe = self._ensure_probe_clip()
        if not probe:
            return self

        # 优先 NVIDIA（参考声册的 CUDA 镜像 + gpus: all 接入方式），
        # 没有 NVIDIA 或 NVENC 不可用时仍保留 VAAPI 核显作为回退。
        # 检测顺序决定默认硬件路径；QSV 不参与。
        self._detect_nvidia(probe)
        self._detect_vaapi(probe)
        return self

    def _ensure_probe_clip(self) -> Optional[Path]:
        probe_dir = self.cache_dir / "probe"
        try:
            probe_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            _log(f"无法创建硬件检测目录：{exc}")
            return None
        clip = probe_dir / "h264-320x240.mp4"
        if clip.is_file() and clip.stat().st_size > 0:
            return clip
        cmd = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=0.6",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-an", str(clip),
        ]
        code, _, stderr = _run_command(cmd, timeout=20)
        if code != 0 or not clip.is_file() or clip.stat().st_size <= 0:
            message = _process_tail(stderr, "无法生成硬件检测用测试视频")
            self.candidates.append({
                "id": "ffmpeg", "label": "FFmpeg 检测样本",
                "ok": False, "error": message,
            })
            _log(f"硬件检测样本生成失败：{message}")
            return None
        return clip

    def _record(self, candidate_id: str, label: str, ok: bool, error: Optional[str], method: Optional[TranscodeMethod] = None) -> None:
        self.candidates.append({
            "id": candidate_id, "label": label, "ok": ok, "error": error,
        })
        if ok and method is not None:
            self.methods.append(method)
        if ok:
            _log(f"硬件解码可用：{method.label if method else label}")
        else:
            _log(f"硬件解码不可用：{label} — {error}")

    def _run_probe(
        self,
        probe_id: str,
        label: str,
        cmd: list[str],
        env: Optional[dict[str, str]] = None,
    ) -> tuple[int, str]:
        code, _stdout, stderr = _run_command(cmd, timeout=20, env=_command_env(env))
        self.diagnostics.append({
            "id": probe_id,
            "label": label,
            "ok": code == 0,
            "returncode": code,
            "error": _probe_error(stderr, "检测失败") if code != 0 else "",
            "env": env or {},
            "stderr": (stderr or "").strip()[-1500:],
        })
        return code, stderr

    def _detect_nvidia(self, probe: Path) -> None:
        label = "NVIDIA NVDEC / NVENC (CUDA)"
        if not Path("/dev/nvidia0").exists():
            self._record("nvidia", label, False, "未发现 NVIDIA 设备（/dev/nvidia0）；请用 NVIDIA 运行时重建容器，FNOS 可改用手动 N 卡模式")
            return
        for device in ("/dev/nvidiactl", "/dev/nvidia0"):
            if not os.access(device, os.R_OK | os.W_OK):
                self._record("nvidia", label, False, f"无法访问 {device}（需要 NVIDIA 设备权限）")
                return
        cap1 = "/dev/nvidia-caps/nvidia-cap1"
        if Path(cap1).exists() and not os.access(cap1, os.R_OK):
            self._record("nvidia", label, False, "无法访问 /dev/nvidia-caps（NVIDIA 容器/驱动权限不足）")
            return
        cuda_cmd = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-hwaccel", "cuda", "-hwaccel_device", "0", "-hwaccel_output_format", "cuda",
            "-i", str(probe),
            "-vf", "scale_cuda=w=320:h=240:format=nv12",
            "-c:v", "h264_nvenc", "-frames:v", "3", "-an", "-f", "null", "-",
        ]
        cuda_sw_cmd = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-hwaccel", "cuda", "-hwaccel_device", "0",
            "-i", str(probe),
            "-vf", "scale=320:240:flags=bicubic,format=yuv420p",
            "-c:v", "h264_nvenc", "-frames:v", "3", "-an", "-f", "null", "-",
        ]
        nvenc_cmd = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", str(probe),
            "-vf", "scale=320:240:flags=bicubic,format=yuv420p",
            "-c:v", "h264_nvenc", "-frames:v", "3", "-an", "-f", "null", "-",
        ]
        # 单条 “NVDEC + scale_cuda + NVENC” 探测失败并不代表整块 NVIDIA 卡不可用：
        # 先单独验证 NVDEC 软输出，再验证只用 NVENC 编码，任一可用都注册为 GPU 路径。
        probes = (
            ("nvidia:cuda", CUDA_METHOD, cuda_cmd),
            ("nvidia:cuda_sw", CUDA_SW_METHOD, cuda_sw_cmd),
            ("nvidia:nvenc", NVENC_METHOD, nvenc_cmd),
        )
        found: list[TranscodeMethod] = []
        failures: list[str] = []
        for probe_id, method, cmd in probes:
            code, stderr = self._run_probe(probe_id, method.label, cmd)
            if code == 0:
                found.append(method)
            else:
                failures.append(f"{method.label}: {_probe_error(stderr, '检测失败')}")
        if found:
            # CUDA 探测成功时只登记主路径，运行时由 _retry_methods 自动尝试
            # cuda_sw / nvenc；CUDA 探测失败时，登记单独验证通过的替代路径。
            if found[0].id == "cuda":
                self.methods.append(found[0])
            else:
                self.methods.extend(found)
            self._record("nvidia", found[0].label, True, None)
        else:
            self._record("nvidia", label, False, "；".join(failures))

    @staticmethod
    def _render_nodes() -> list[str]:
        try:
            return sorted(str(path) for path in Path("/dev/dri").glob("renderD*"))
        except OSError:
            return []

    @staticmethod
    def _dri_vendor(node: str) -> str:
        name = Path(node).name
        base = Path("/sys/class/drm") / name / "device"
        try:
            return (base / "vendor").read_text().strip().lower()
        except OSError:
            return ""

    @staticmethod
    def _dri_label(node: str) -> str:
        name = Path(node).name
        base = Path("/sys/class/drm") / name / "device"
        driver = ""
        try:
            for line in (base / "uevent").read_text(errors="replace").splitlines():
                if line.startswith("DRIVER="):
                    driver = line.split("=", 1)[1]
                    break
        except OSError:
            pass
        vendor_id = HardwareDetector._dri_vendor(node)
        vendor = {"0x8086": "Intel", "0x1002": "AMD", "0x10de": "NVIDIA"}.get(vendor_id, "")
        pieces = [piece for piece in (vendor, driver.upper() if driver else "", name) if piece]
        return " / ".join(pieces) if pieces else name

    def _detect_vaapi(self, probe: Path) -> None:
        label = "VAAPI 硬解（Intel / AMD）"
        render_nodes = self._render_nodes()
        if not render_nodes:
            self._record("vaapi", label, False, "未发现 /dev/dri/renderD* 设备")
            return
        # NVIDIA 新驱动也会在 /dev/dri 暴露 DRM render 节点，但 NVIDIA 不支持
        # VAAPI；必须跳过，否则会把 NVIDIA 节点误当成最后一个可用候选。
        nodes = [
            node for node in render_nodes
            if self._dri_vendor(node) != "0x10de"
        ]
        if not nodes:
            self._record(
                "vaapi", label, False,
                "只发现 NVIDIA 的 DRM 节点；VAAPI 仅支持 Intel / AMD，NVIDIA 请使用 CUDA 路径",
            )
            return
        errors = []
        for node in nodes:
            if not os.access(node, os.R_OK | os.W_OK):
                errors.append(f"{node} 权限不足（需要 video/render 组权限）")
                continue
            vendor = self._dri_vendor(node)
            drivers: list[Optional[str]] = ["iHD", "i965", None] if vendor == "0x8086" else [None]
            label_detail = self._dri_label(node)
            for driver in drivers:
                cmd = [
                    self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-vaapi_device", node,
                    "-hwaccel", "vaapi", "-hwaccel_output_format", "vaapi",
                    "-i", str(probe),
                    "-vf", "scale_vaapi=w=320:h=240:format=nv12",
                    "-c:v", "h264_vaapi", "-frames:v", "3", "-an", "-f", "null", "-",
                ]
                env = {"LIBVA_DRIVER_NAME": driver} if driver else None
                probe_label = f"VAAPI（{label_detail}）" + (f" / {driver}" if driver else "")
                code, stderr = self._run_probe(
                    f"vaapi:{Path(node).name}:{driver or 'auto'}",
                    probe_label,
                    cmd,
                    env,
                )
                if code == 0:
                    if driver:
                        label_detail = f"{label_detail} / {driver}"
                    self._record(
                        "vaapi", f"VAAPI（{label_detail}）", True, None,
                        TranscodeMethod(
                            id="vaapi", label=f"VAAPI 硬解（{label_detail}）",
                            short="VAAPI 硬解", decoder="VAAPI 硬解 → H.264",
                            device=node,
                            env=(("LIBVA_DRIVER_NAME", driver),) if driver else (),
                        ),
                    )
                    return
                errors.append(
                    f"{node} [{driver or 'auto'}]: {_probe_error(stderr, 'VAAPI 检测失败')}"
                )
        self._record("vaapi", label, False, "；".join(errors) if errors else "VAAPI 不可用")

    def _detect_qsv(self, probe: Path) -> None:
        label = "Intel Quick Sync（QSV）"
        nodes = self._render_nodes()
        if not nodes:
            self._record("qsv", label, False, "未发现 /dev/dri/renderD* 设备")
            return
        errors = []
        for node in nodes:
            if not os.access(node, os.R_OK | os.W_OK):
                errors.append(f"{node} 权限不足")
                continue
            cmd = [
                self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                "-qsv_device", node,
                "-hwaccel", "qsv", "-hwaccel_output_format", "qsv",
                "-i", str(probe),
                "-vf", "scale_qsv=w=320:h=240:format=nv12",
                "-c:v", "h264_qsv", "-frames:v", "3", "-an", "-f", "null", "-",
            ]
            code, _, stderr = _run_command(cmd, timeout=20)
            if code == 0:
                self._record(
                    "qsv", f"Intel QSV（{Path(node).name}）", True, None,
                    TranscodeMethod(
                        id="qsv", label="Intel Quick Sync（QSV）",
                        short="Intel QSV", decoder="Intel QSV 硬解 → H.264",
                        device=node,
                    ),
                )
                return
            errors.append(f"{node}: {_process_tail(stderr, 'QSV 检测失败')}")
        self._record("qsv", label, False, errors[-1] if errors else "QSV 不可用")


# ---------------------------------------------------------------------------
# 转码播放会话
# ---------------------------------------------------------------------------

@dataclass
class Session:
    token: str
    item_id: str
    method: TranscodeMethod
    directory: Path
    process: subprocess.Popen
    log_path: Path
    started_at: float
    last_access: float
    quality: str
    start: float
    dimensions: str
    width: int
    height: int


class PlaybackManager:
    def __init__(
        self,
        ffmpeg: Optional[str],
        cache_dir: Path,
        hardware: HardwareDetector,
        ffprobe: Optional[str] = None,
    ):
        self.ffmpeg = ffmpeg
        self.ffprobe = ffprobe or shutil.which("ffprobe")
        self.cache_dir = cache_dir
        self.hardware = hardware
        self.sessions: dict[str, Session] = {}
        self._lock = threading.RLock()
        self._hls_root = cache_dir / "hls"
        self._poster_root = cache_dir / "posters"
        self._shutdown_event = threading.Event()
        self._cleanup_thread = threading.Thread(target=self._cleanup_loop, name="fnplayer-cleanup", daemon=True)
        self._cleanup_thread.start()
        self._clean_hls_root()

    def _clean_hls_root(self) -> None:
        try:
            self._hls_root.mkdir(parents=True, exist_ok=True)
            self._poster_root.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            _log(f"无法创建缓存目录：{exc}")
            return
        for child in self._hls_root.iterdir():
            try:
                if child.is_dir():
                    shutil.rmtree(child, ignore_errors=True)
                else:
                    child.unlink(missing_ok=True)
            except OSError:
                pass

    def shutdown(self) -> None:
        self._shutdown_event.set()
        with self._lock:
            sessions = list(self.sessions.values())
            self.sessions.clear()
        for session in sessions:
            self._stop_session(session)

    def _cleanup_loop(self) -> None:
        while not self._shutdown_event.wait(25):
            now = time.monotonic()
            stale: list[Session] = []
            with self._lock:
                for token, session in list(self.sessions.items()):
                    if now - session.last_access > 1800:
                        stale.append(self.sessions.pop(token))
            for session in stale:
                _log(f"清理超时播放会话 {session.token[:8]}")
                self._stop_session(session)

    @staticmethod
    def _stop_session(session: Session) -> None:
        proc = session.process
        try:
            if proc.poll() is None:
                try:
                    os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
                except (ProcessLookupError, PermissionError, OSError):
                    try:
                        proc.terminate()
                    except OSError:
                        pass
                try:
                    proc.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    try:
                        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
                    except (ProcessLookupError, PermissionError, OSError):
                        try:
                            proc.kill()
                        except OSError:
                            pass
                    try:
                        proc.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        pass
        finally:
            shutil.rmtree(session.directory, ignore_errors=True)

    def stop(self, token: str) -> None:
        with self._lock:
            session = self.sessions.pop(token, None)
        if session:
            self._stop_session(session)

    def _tail_log(self, path: Path) -> str:
        try:
            return path.read_text(errors="replace")[-2000:]
        except OSError:
            return ""

    @staticmethod
    def _target_dimensions(video: dict[str, Any], quality: str) -> tuple[int, int]:
        source_width = _safe_int(video.get("display_width")) or _safe_int(video.get("width")) or 0
        source_height = _safe_int(video.get("display_height")) or _safe_int(video.get("height")) or 0
        if source_width <= 0 or source_height <= 0:
            raise PlaybackError("无法读取视频分辨率")
        caps = {"auto": 1080, "original": None, "1080": 1080, "720": 720, "480": 480}
        cap = caps.get(quality, 1080)
        if cap and source_height > cap:
            target_height = cap
            target_width = round(source_width * cap / source_height)
        else:
            target_width, target_height = source_width, source_height
        target_width = max(2, int(target_width) - (int(target_width) % 2))
        target_height = max(2, int(target_height) - (int(target_height) % 2))
        return target_width, target_height

    def _build_command(
        self,
        item: dict[str, Any],
        method: TranscodeMethod,
        quality: str,
        session_dir: Path,
        start: float = 0.0,
        vod: bool = False,
        window: Optional[float] = None,
        progressive: bool = False,
    ) -> tuple[list[str], int, int, int, int]:
        media = item.get("media") or {}
        video = media.get("video")
        if not video:
            raise PlaybackError("无法读取视频流信息")
        audio = media.get("audio")
        width, height = self._target_dimensions(video, quality)
        video_index = _safe_int(video.get("index"))
        if video_index is None:
            raise PlaybackError("无法定位视频流")

        cmd: list[str] = [
            self.ffmpeg or "ffmpeg",
            "-hide_banner", "-nostdin", "-loglevel", "warning", "-nostats", "-y",
        ]
        if method.id in ("cuda", "cuda_sw"):
            cmd += ["-hwaccel", "cuda", "-hwaccel_device", method.device or "0"]
            if method.id == "cuda":
                cmd += ["-hwaccel_output_format", "cuda"]
        elif method.id == "vaapi":
            cmd += [
                "-vaapi_device", method.device or "",
                "-hwaccel", "vaapi", "-hwaccel_output_format", "vaapi",
            ]
        elif method.id == "qsv":
            cmd += [
                "-qsv_device", method.device or "",
                "-hwaccel", "qsv", "-hwaccel_output_format", "qsv",
            ]
        if start > 0.001:
            cmd += ["-ss", f"{start:.3f}"]
        cmd += ["-i", _media_input_url(item["path"])]
        if window and window > 0:
            cmd += ["-t", f"{window:.3f}"]
        cmd += ["-map", f"0:{video_index}"]
        if audio and _safe_int(audio.get("index")) is not None:
            cmd += ["-map", f"0:{_safe_int(audio.get('index'))}"]

        if method.id == "cuda":
            filter_expr = f"scale_cuda=w={width}:h={height}:format=nv12"
        elif method.id == "vaapi":
            filter_expr = f"scale_vaapi=w={width}:h={height}:format=nv12"
        elif method.id == "qsv":
            filter_expr = f"scale_qsv=w={width}:h={height}:format=nv12"
        else:
            filter_expr = f"scale={width}:{height}:flags=bicubic,format=yuv420p"
        cmd += ["-vf", filter_expr]

        fps = _safe_float(video.get("fps")) or 24.0
        gop = max(24, int(round(fps * 3)))
        if height >= 2000:
            bitrate, maxrate, bufsize = 24_000_000, 30_000_000, 48_000_000
        elif height >= 1000:
            bitrate, maxrate, bufsize = 8_000_000, 12_000_000, 16_000_000
        elif height >= 700:
            bitrate, maxrate, bufsize = 4_500_000, 6_500_000, 9_000_000
        else:
            bitrate, maxrate, bufsize = 2_400_000, 3_500_000, 5_000_000

        if method.id in ("cuda", "cuda_sw", "nvenc"):
            cmd += [
                "-c:v", "h264_nvenc", "-preset", "p4", "-tune", "hq",
                "-b:v", str(bitrate), "-maxrate", str(maxrate), "-bufsize", str(bufsize),
                "-g", str(gop),
            ]
        elif method.id == "vaapi":
            cmd += [
                "-c:v", "h264_vaapi",
                "-b:v", str(bitrate), "-maxrate", str(maxrate), "-bufsize", str(bufsize),
                "-g", str(gop),
            ]
        elif method.id == "qsv":
            cmd += [
                "-c:v", "h264_qsv", "-preset", "medium",
                "-b:v", str(bitrate), "-maxrate", str(maxrate), "-bufsize", str(bufsize),
                "-g", str(gop),
            ]
        else:
            cmd += [
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                "-maxrate", str(maxrate), "-bufsize", str(bufsize),
                "-pix_fmt", "yuv420p", "-g", str(gop),
            ]

        if audio and _safe_int(audio.get("index")) is not None:
            cmd += ["-c:a", "aac", "-b:a", "160k", "-ac", "2"]
        else:
            cmd += ["-an"]
        cmd += [
            "-sn", "-dn", "-map_metadata", "-1",
            "-max_muxing_queue_size", "4096",
            "-muxdelay", "0",
            "-muxpreload", "0",
            "-f", "hls",
            "-hls_time", "3",
            "-hls_list_size", "0",
            "-hls_playlist_type", "vod" if vod and not progressive else "event",
            "-hls_segment_type", "mpegts",
            "-hls_flags", "independent_segments",
            "-hls_segment_filename", str(session_dir / "seg_%05d.ts"),
            str(session_dir / "index.m3u8"),
        ]
        return cmd, width, height, video_index, (_safe_int(audio.get("index")) if audio else -1) or -1

    @staticmethod
    def _hls_ready(directory: Path) -> bool:
        playlist = directory / "index.m3u8"
        if not playlist.is_file():
            return False
        try:
            text = playlist.read_text(errors="replace")
        except OSError:
            return False
        if "#EXTINF" not in text:
            return False
        return any(segment.stat().st_size > 0 for segment in directory.glob("seg_*.ts"))

    def _hls_health_error(self, directory: Path, expect_audio: bool) -> Optional[str]:
        """检查第一个分片是否可正常播放：时间戳异常或音频丢失时返回原因。

        NVDEC + 某些 H.264/B 帧输入在 FFmpeg 5.1 上可能输出从 100 多秒开始、
        且完全没有音频的 TS。这样的会话虽然生成了分片，Web 端会报
        bufferAppendError，iOS 会一直卡在准备阶段；必须在服务端主动拒绝。
        """
        if not self.ffprobe:
            return None
        segments = sorted(directory.glob("seg_*.ts"))
        if not segments:
            return "没有生成 TS 分片"
        cmd = [
            self.ffprobe, "-v", "error", "-print_format", "json",
            "-show_entries", "format=start_time:stream=codec_type,channels,sample_rate",
            str(segments[0]),
        ]
        code, stdout, stderr = _run_command(cmd, timeout=8)
        if code != 0:
            return _process_tail(stderr, "ffprobe 无法读取首分片") or "ffprobe 无法读取首分片"
        try:
            data = json.loads(stdout or "{}")
        except (TypeError, ValueError):
            return "ffprobe 返回内容无法解析"
        start = _safe_float(((data.get("format") or {}).get("start_time")))
        if start is not None and start > 30.0:
            return f"首分片时间戳异常（{start:.1f}s）"
        if expect_audio:
            has_audio = any(
                str(stream.get("codec_type") or "") == "audio"
                and (_safe_int(stream.get("channels")) or 0) > 0
                and (_safe_int(stream.get("sample_rate")) or 0) > 0
                for stream in (data.get("streams") or [])
                if isinstance(stream, dict)
            )
            if not has_audio:
                return "首分片没有音频"
        return None

    @staticmethod
    def _hls_vod_ready(directory: Path) -> bool:
        playlist = directory / "index.m3u8"
        if not playlist.is_file():
            return False
        try:
            text = playlist.read_text(errors="replace")
        except OSError:
            return False
        return "#EXT-X-ENDLIST" in text and "#EXTINF" in text

    def _start_hls(
        self,
        item: dict[str, Any],
        method: TranscodeMethod,
        quality: str,
        quality_label: str,
        start: float = 0.0,
        vod: bool = False,
        window: Optional[float] = None,
        progressive: bool = False,
    ) -> Session:
        if not self.ffmpeg:
            raise PlaybackError("未找到 ffmpeg，无法转码")
        token = secrets.token_urlsafe(18)
        session_dir = self._hls_root / token
        session_dir.mkdir(parents=True, exist_ok=False)
        cmd, width, height, _, _ = self._build_command(
            item, method, quality, session_dir, start, vod=vod, window=window,
            progressive=progressive,
        )
        log_path = session_dir / "ffmpeg.log"
        try:
            log_handle = open(log_path, "wb")
        except OSError as exc:
            shutil.rmtree(session_dir, ignore_errors=True)
            raise PlaybackError(f"无法创建转码日志：{exc}") from exc
        try:
            proc_env = _command_env(dict(method.env)) if method.env else None
            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=log_handle,
                stderr=subprocess.STDOUT,
                start_new_session=True,
                close_fds=True,
                env=proc_env,
            )
        except OSError as exc:
            log_handle.close()
            shutil.rmtree(session_dir, ignore_errors=True)
            raise PlaybackError(f"无法启动 ffmpeg：{exc}") from exc
        finally:
            # Popen 已经复制了文件描述符；父进程可以关闭自己的句柄。
            try:
                log_handle.close()
            except Exception:
                pass

        if vod and not progressive:
            # 旧客户端仍等待完整 VOD 窗口和 ENDLIST。
            timeout = 900.0
        else:
            # 渐进式 EVENT 窗口只要首个分片可播放就立即返回；编码会在后台继续。
            timeout = 25.0 if method.id != "cpu" else 180.0
        deadline = time.monotonic() + timeout
        ready = False
        while time.monotonic() < deadline:
            if self._hls_vod_ready(session_dir) if (vod and not progressive) else self._hls_ready(session_dir):
                ready = True
                break
            if proc.poll() is not None:
                break
            time.sleep(0.12)
        if not ready:
            log_text = self._tail_log(log_path)
            self._terminate_process(proc)
            shutil.rmtree(session_dir, ignore_errors=True)
            reason = _process_tail(log_text, "未生成 HLS 分片")
            if proc.poll() is None:
                reason = "生成完整 HLS 分片超时"
            raise PlaybackError(f"{method.label} 启动失败：{reason}")

        if method.id != "cpu":
            audio = (item.get("media") or {}).get("audio")
            expect_audio = bool(audio and _safe_int(audio.get("index")) is not None)
            health_error = self._hls_health_error(session_dir, expect_audio)
            if health_error:
                self._terminate_process(proc)
                shutil.rmtree(session_dir, ignore_errors=True)
                raise PlaybackError(f"{method.label} 输出校验失败：{health_error}")

        now = time.monotonic()
        session = Session(
            token=token,
            item_id=item["id"],
            method=method,
            directory=session_dir,
            process=proc,
            log_path=log_path,
            started_at=now,
            last_access=now,
            quality=quality_label,
            start=start,
            dimensions=f"{width}x{height}",
            width=width,
            height=height,
        )
        with self._lock:
            self.sessions[token] = session
        return session

    @staticmethod
    def _terminate_process(proc: subprocess.Popen) -> None:
        if proc.poll() is not None:
            return
        try:
            os.killpg(os.getpgid(proc.pid), signal.SIGTERM)
        except (ProcessLookupError, PermissionError, OSError):
            try:
                proc.terminate()
            except OSError:
                return
        try:
            proc.wait(timeout=3)
        except subprocess.TimeoutExpired:
            try:
                os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
            except (ProcessLookupError, PermissionError, OSError):
                try:
                    proc.kill()
                except OSError:
                    pass
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                pass

    @staticmethod
    def _vod_window_end(item: dict[str, Any], start: float, window: Optional[float]) -> Optional[float]:
        duration = _safe_float(((item.get("media") or {}).get("duration")))
        if duration and duration > 0:
            if not window:
                return duration
            return min(duration, max(start, 0.0) + window)
        if window:
            return max(start, 0.0) + window
        return None

    @staticmethod
    def _retry_methods(methods: list[TranscodeMethod]) -> list[TranscodeMethod]:
        """NVDEC 异常时优先寻找其他 NVIDIA 路径，再进行其他显卡 / 软件回退。"""
        expanded: list[TranscodeMethod] = []
        seen: set[str] = set()

        def add(method: TranscodeMethod, allow_repeat: bool = False) -> None:
            if not allow_repeat and method.id in seen:
                return
            expanded.append(method)
            seen.add(method.id)

        for method in methods:
            if method.id == "cuda":
                add(method)
                add(CUDA_SW_METHOD)
                add(NVENC_METHOD)
                add(method, allow_repeat=True)
            else:
                add(method)
        return expanded

    def _vod_response(
        self,
        session: Session,
        method: TranscodeMethod,
        failures: list[str],
        item: dict[str, Any],
        window: Optional[float],
    ) -> dict[str, Any]:
        response = {
            "kind": "hls",
            "url": f"/hls/{session.token}/index.m3u8",
            "session": session.token,
            "method": method.id,
            "decoder": method.decoder,
            "hardware": method.id in NVIDIA_METHOD_IDS or method.id in ("vaapi", "qsv"),
            "quality": session.dimensions,
            "start": session.start,
            "fallback": bool(failures),
            "note": None,
            "vod": True,
            "window_end": self._vod_window_end(item, session.start, window),
        }
        if failures:
            if method.id == "cpu":
                response["note"] = "GPU 硬解启动失败，已回退为软件转码。"
            elif method.id not in NVIDIA_METHOD_IDS:
                response["note"] = "核显硬解启动失败，已尝试其他路径。"
        return response

    def _play_vod(
        self,
        item: dict[str, Any],
        mode: str,
        quality: str,
        start: float,
        requested_window: Optional[float] = None,
        progressive: bool = False,
    ) -> dict[str, Any]:
        video_info = (item.get("media") or {}).get("video") or {}
        rotation = _safe_int(video_info.get("rotation")) or 0
        hardware_methods = [] if rotation else list(self.hardware.methods)
        if mode == "gpu" and not hardware_methods:
            raise ApiError(400, "未检测到可用 GPU，无法强制 GPU 硬解")
        if mode == "gpu":
            candidates = self._retry_methods(hardware_methods)
        elif mode == "software":
            candidates = [CPU_METHOD]
        else:
            candidates = self._retry_methods(hardware_methods)
            # 硬解不可用或全部硬解路径启动失败时，最终回退 CPU，
            # 保证强制转码仍然可以播放；显式 mode=gpu 仍不会回退。
            if CPU_METHOD not in candidates:
                candidates.append(CPU_METHOD)

        failures: list[str] = []
        # 原生端始终使用有限 VOD 窗口。整段直通复用会一次性读取并写出整个大文件，
        # 在 NAS 磁盘上可能非常慢且无法中途取消；窗口化转码让首屏和每次续段都有明确上限。
        # 原生端在窗口末尾自动请求下一段，AVPlayer 始终看到带 ENDLIST 的可拖动节目单。
        for method in candidates:
            if requested_window and requested_window > 0:
                window = min(600.0, max(20.0, float(requested_window)))
            else:
                window = 300.0 if method.id != "cpu" else 120.0
            try:
                start_kwargs: dict[str, Any] = {"vod": True, "window": window}
                if progressive:
                    start_kwargs["progressive"] = True
                session = self._start_hls(
                    item, method, quality, quality, start, **start_kwargs
                )
            except PlaybackError as exc:
                failures.append(str(exc))
                _log(f"VOD 转码尝试失败（{method.id}）：{exc}")
                continue
            response = self._vod_response(session, method, failures, item, window)
            if failures and method.id != "cpu":
                response["note"] = "首选播放路径失败，已尝试硬件转码。"
            return response

        if failures:
            raise PlaybackError("无法开始播放：" + failures[-1])
        raise PlaybackError("没有可用的播放方式")

    def play(
        self,
        item: dict[str, Any],
        mode: str = "auto",
        quality: str = "auto",
        start: float = 0.0,
        vod: bool = False,
        window: Optional[float] = None,
        progressive: bool = False,
    ) -> dict[str, Any]:
        if mode not in ("auto", "direct", "transcode", "gpu", "software"):
            raise ApiError(400, f"不支持的播放模式：{mode}")
        if quality not in ("auto", "original", "1080", "720", "480"):
            quality = "auto"
        if item.get("iso") and mode == "direct":
            raise ApiError(400, "ISO 原盘不能原画直连，请使用转码播放")
        duration = _safe_float(((item.get("media") or {}).get("duration")))
        try:
            start = max(0.0, float(start or 0.0))
        except (TypeError, ValueError):
            start = 0.0
        if duration and duration > 0:
            start = min(start, max(0.0, duration - 0.5))
        direct_ok = bool(item.get("direct_playable"))
        if mode == "direct":
            # 原画直连是用户的明确选择：即使服务端判断浏览器通常不支持这个封装，
            # 也把原始文件交给浏览器尝试；失败后页面会提供“改为转码播放”。
            return self._direct_response(item, start)

        if vod:
            return self._play_vod(
                item, mode, quality, start,
                requested_window=window, progressive=progressive,
            )

        video_info = (item.get("media") or {}).get("video") or {}
        rotation = _safe_int(video_info.get("rotation")) or 0
        # FFmpeg 的硬件帧不会自动应用显示矩阵（手机竖拍常见）。为保证转码
        # 后方向正确，带旋转元数据的文件使用软件转码；原画直连仍由浏览器旋转。
        hardware_methods = [] if rotation else list(self.hardware.methods)
        if rotation and self.hardware.methods:
            _log(f"视频带旋转元数据，转码使用 CPU 以保持方向：{item.get('title')}")
        attempts: list[tuple[str, Optional[TranscodeMethod]]] = []
        if mode == "software":
            attempts.append(("hls", CPU_METHOD))
        elif mode == "gpu":
            if not hardware_methods:
                if rotation:
                    raise ApiError(400, "带旋转元数据的视频暂不支持 GPU 硬解，请使用原画或普通转码")
                raise ApiError(400, "未检测到可用 GPU，无法强制 GPU 硬解")
            attempts.extend(("hls", method) for method in self._retry_methods(hardware_methods))
        elif mode == "transcode":
            attempts.extend(("hls", method) for method in self._retry_methods(hardware_methods))
            attempts.append(("hls", CPU_METHOD))
        else:
            if hardware_methods:
                attempts.extend(("hls", method) for method in self._retry_methods(hardware_methods))
            if direct_ok:
                attempts.append(("direct", None))
            attempts.append(("hls", CPU_METHOD))

        failures: list[str] = []
        for kind, method in attempts:
            if kind == "direct":
                response = self._direct_response(item, start)
                if failures:
                    response["fallback"] = True
                    response["note"] = "GPU 硬解启动失败，已回退为浏览器直连。"
                return response
            assert method is not None
            try:
                session = self._start_hls(item, method, quality, quality, start)
            except PlaybackError as exc:
                failures.append(str(exc))
                _log(f"转码尝试失败（{method.id}）：{exc}")
                continue
            response = {
                "kind": "hls",
                "url": f"/hls/{session.token}/index.m3u8",
                "session": session.token,
                "method": method.id,
                "decoder": method.decoder,
                "hardware": method.id != "cpu",
                "quality": session.dimensions,
                "start": session.start,
                "fallback": bool(failures),
                "note": None,
            }
            if failures:
                response["fallback"] = True
                if method.id == "cpu":
                    response["note"] = "GPU 硬解启动失败，已回退为软件转码。"
                elif method.id not in NVIDIA_METHOD_IDS:
                    response["note"] = "核显硬解启动失败，已尝试其他路径。"
            return response
        if failures:
            raise PlaybackError("无法开始播放：" + failures[-1])
        raise PlaybackError("没有可用的播放方式")

    @staticmethod
    def _direct_response(item: dict[str, Any], start: float = 0.0) -> dict[str, Any]:
        video = ((item.get("media") or {}).get("video") or {})
        codec = _codec_label(video.get("codec"))
        return {
            "kind": "direct",
            "url": f"/api/stream/{item['id']}",
            "session": None,
            "method": "browser",
            "decoder": f"浏览器直连（{codec}）",
            "hardware": False,
            "quality": "original",
            "start": start,
            "fallback": False,
            "note": None,
        }

    def hls_file(self, token: str, filename: str) -> Optional[tuple[Path, str, int]]:
        if not HLS_FILE_RE.match(filename):
            return None
        with self._lock:
            session = self.sessions.get(token)
        if not session:
            return None
        path = session.directory / filename
        if not path.is_file():
            return None
        with self._lock:
            if token in self.sessions:
                self.sessions[token].last_access = time.monotonic()
        if filename.endswith(".m3u8"):
            return path, "application/vnd.apple.mpegurl", 0
        return path, "video/mp2t", 0


# ---------------------------------------------------------------------------
# 媒体库扫描
# ---------------------------------------------------------------------------


class EventBroker:
    """给浏览器 SSE 连接广播事件；没有订阅者时不做任何序列化。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._subscribers: set[queue.Queue[Optional[bytes]]] = set()

    def subscribe(self) -> queue.Queue[Optional[bytes]]:
        channel: queue.Queue[Optional[bytes]] = queue.Queue()
        with self._lock:
            self._subscribers.add(channel)
        return channel

    def unsubscribe(self, channel: queue.Queue[Optional[bytes]]) -> None:
        with self._lock:
            self._subscribers.discard(channel)

    def publish(self, event: str, payload: Any) -> None:
        with self._lock:
            if not self._subscribers:
                return
            subscribers = list(self._subscribers)
        data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
        message = b"event: " + event.encode("ascii") + b"\ndata: " + data + b"\n\n"
        for channel in subscribers:
            channel.put(message)

    def close(self) -> None:
        with self._lock:
            subscribers = list(self._subscribers)
            self._subscribers.clear()
        for channel in subscribers:
            channel.put(None)


def sse_message(event: str, payload: Any) -> bytes:
    data = json.dumps(payload, ensure_ascii=False, separators=(",", ":")).encode("utf-8", "replace")
    return b"event: " + event.encode("ascii") + b"\ndata: " + data + b"\n\n"


class InotifyWatcher:
    """递归监听目录，用 inotify 告诉 Library 哪里发生了变化。

    关键的完成判定：
      * copy 过程中的文件会产生 IN_CREATE，但只有在 close_write 后才进入 completed；
      * 目录内 link / 硬链接没有 close_write，会在 IN_CREATE 时检查 nlink > 1；
      * 重命名 / 从别处移入使用 IN_MOVED_TO，天然是完整文件；
      * 新目录会补上递归 watch，目录创建本身也会触发一次静默后的读取。
    """

    def __init__(
        self,
        roots: list[Path],
        cache_dir: Path,
        on_activity: Callable[[], None],
        on_degraded: Callable[[str], None],
    ) -> None:
        self.roots = [Path(root).resolve() for root in roots if Path(root).is_dir()]
        self._root_strings = {str(root) for root in self.roots}
        self._cache_dir = str(Path(cache_dir).resolve())
        self._on_activity = on_activity
        self._on_degraded = on_degraded
        self._lock = threading.RLock()
        self._completed: set[str] = set()
        self._incomplete: set[str] = set()
        self._wd_paths: dict[int, str] = {}
        self._wakeup = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._need_rebuild = False
        self._libc: Optional[ctypes.CDLL] = None
        self._fd = -1
        self._wake_r = -1
        self._wake_w = -1
        self.healthy = False
        self.error: Optional[str] = None
        self._degraded_notified = False

    # ---- 生命周期 ----
    def start(self) -> None:
        try:
            self._setup_fd()
            self._setup_wakeup_pipe()
            self._add_initial_roots()
            self.healthy = True
        except OSError as exc:
            self.healthy = False
            self.error = f"无法使用 inotify 实时监听：{exc}"
            self._notify_degraded(self.error)
            self._cleanup_fds()
            return
        self._thread = threading.Thread(target=self._run, name="fnplayer-watcher", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wakeup.set()
        self._signal_wake()
        if self._thread:
            self._thread.join(timeout=2)
        self._thread = None
        self._cleanup_fds()

    def _cleanup_fds(self) -> None:
        for name in ("_fd", "_wake_r", "_wake_w"):
            fd = getattr(self, name)
            if fd >= 0:
                try:
                    os.close(fd)
                except OSError:
                    pass
                setattr(self, name, -1)

    def _signal_wake(self) -> None:
        if self._wake_w >= 0:
            try:
                os.write(self._wake_w, b"w")
            except OSError:
                pass

    # ---- 事件读取 ----
    def consume_scan_state(self) -> tuple[set[str], set[str]]:
        """取走本轮扫描开始前已完成的路径，并返回当前正在写入的路径快照。"""
        with self._lock:
            completed = self._completed
            self._completed = set()
            incomplete = set(self._incomplete)
        return completed, incomplete

    def incomplete_count(self) -> int:
        with self._lock:
            return len(self._incomplete)

    def _setup_libc(self) -> None:
        if self._libc is not None:
            return
        library_name = ctypes.util.find_library("c") or "libc.so.6"
        libc = ctypes.CDLL(library_name, use_errno=True)
        libc.inotify_init1.argtypes = [ctypes.c_int]
        libc.inotify_init1.restype = ctypes.c_int
        libc.inotify_add_watch.argtypes = [ctypes.c_int, ctypes.c_char_p, ctypes.c_uint32]
        libc.inotify_add_watch.restype = ctypes.c_int
        libc.inotify_rm_watch.argtypes = [ctypes.c_int, ctypes.c_int]
        libc.inotify_rm_watch.restype = ctypes.c_int
        self._libc = libc

    def _setup_fd(self) -> None:
        self._setup_libc()
        assert self._libc is not None
        fd = self._libc.inotify_init1(IN_NONBLOCK | IN_CLOEXEC)
        if fd < 0:
            errno = ctypes.get_errno()
            raise OSError(errno, os.strerror(errno))
        self._fd = int(fd)

    def _setup_wakeup_pipe(self) -> None:
        read_fd, write_fd = os.pipe2(os.O_NONBLOCK | os.O_CLOEXEC)
        self._wake_r = read_fd
        self._wake_w = write_fd

    def _add_initial_roots(self) -> None:
        for root in self.roots:
            try:
                self._add_watch_tree(str(root), is_root=True)
            except FileNotFoundError:
                continue
            except PermissionError:
                continue

    def _add_watch(self, path: str) -> int:
        assert self._libc is not None
        wd = self._libc.inotify_add_watch(self._fd, os.fsencode(path), INOTIFY_MASK)
        if wd < 0:
            errno = ctypes.get_errno()
            raise OSError(errno, os.strerror(errno), path)
        return int(wd)

    def _should_watch_dir(self, path: str, is_root: bool = False) -> bool:
        try:
            if os.path.islink(path) or not os.path.isdir(path):
                return False
            if os.path.realpath(path) == self._cache_dir:
                return False
            if not is_root:
                name = os.path.basename(path)
                if name.startswith(".") or name in EXCLUDED_DIRS:
                    return False
            return True
        except OSError:
            return False

    def _add_watch_tree(self, root: str, is_root: bool = False) -> None:
        stack = [(root, is_root)]
        while stack:
            path, root_flag = stack.pop()
            if not self._should_watch_dir(path, root_flag):
                continue
            try:
                wd = self._add_watch(path)
            except (FileNotFoundError, NotADirectoryError, PermissionError):
                # 目录在遍历期间消失，或当前用户无权访问；其余目录继续监听。
                continue
            self._wd_paths[wd] = path
            try:
                with os.scandir(path) as iterator:
                    for entry in iterator:
                        if entry.name.startswith(".") or entry.name in EXCLUDED_DIRS:
                            continue
                        try:
                            if not entry.is_dir(follow_symlinks=False):
                                continue
                        except OSError:
                            continue
                        if entry.is_symlink():
                            continue
                        stack.append((entry.path, False))
            except OSError:
                continue

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                ready, _, _ = select.select([self._fd, self._wake_r], [], [])
            except InterruptedError:
                continue
            except OSError as exc:
                if not self._stop.is_set():
                    self._degrade(f"inotify 监听线程异常：{exc}")
                break
            if self._stop.is_set():
                break
            if self._wake_r in ready:
                self._drain_wake_pipe()
            if self._stop.is_set():
                break
            if self._fd in ready:
                self._drain_events()
                if self._stop.is_set():
                    break
                if self._need_rebuild:
                    self._need_rebuild = False
                    self._reset_watches()

    def _drain_wake_pipe(self) -> None:
        while True:
            try:
                os.read(self._wake_r, 1024)
            except BlockingIOError:
                break
            except OSError:
                break

    def _drain_events(self) -> None:
        while True:
            try:
                buffer = os.read(self._fd, 1024 * 64)
            except BlockingIOError:
                break
            except OSError as exc:
                if not self._stop.is_set():
                    self._degrade(f"读取 inotify 事件失败：{exc}")
                return
            if not buffer:
                break
            offset = 0
            while offset + 16 <= len(buffer):
                wd, mask, _cookie, name_length = struct.unpack_from("iIII", buffer, offset)
                name_bytes = buffer[offset + 16: offset + 16 + name_length].split(b"\x00", 1)[0]
                name = name_bytes.decode("utf-8", "surrogateescape")
                offset += 16 + name_length
                self._process_event(wd, mask, name)

    def _degrade(self, message: str) -> None:
        with self._lock:
            self.healthy = False
            self.error = message
        self._notify_degraded(message)

    def _notify_degraded(self, message: str) -> None:
        if self._degraded_notified:
            return
        self._degraded_notified = True
        try:
            self._on_degraded(message)
        except Exception:
            pass

    def _trigger(self) -> None:
        try:
            self._on_activity()
        except Exception:
            pass

    def _mark_complete(self, path: str) -> None:
        with self._lock:
            self._incomplete.discard(path)
            self._completed.add(path)

    def _mark_incomplete(self, path: str) -> None:
        with self._lock:
            self._completed.discard(path)
            self._incomplete.add(path)

    def _forget(self, path: str) -> None:
        with self._lock:
            self._completed.discard(path)
            self._incomplete.discard(path)

    def _process_event(self, wd: int, mask: int, name: str) -> None:
        if mask & IN_Q_OVERFLOW:
            self._trigger()
            self._need_rebuild = True
            return
        if mask & IN_IGNORED:
            self._wd_paths.pop(wd, None)
            return
        base = self._wd_paths.get(wd)
        if base is None:
            return
        if mask & (IN_DELETE_SELF | IN_MOVE_SELF):
            self._wd_paths.pop(wd, None)
            self._need_rebuild = True
            self._trigger()
            return
        if not name or name.startswith("."):
            return
        if name in EXCLUDED_DIRS:
            return
        path = os.path.join(base, name)
        is_dir = bool(mask & IN_ISDIR)

        if is_dir:
            if mask & IN_CREATE:
                try:
                    self._add_watch_tree(path)
                except OSError as exc:
                    self._degrade(f"无法监听新目录 {path}：{exc}")
                    return
                self._trigger()
            elif mask & IN_MOVED_TO:
                try:
                    self._add_watch_tree(path)
                except OSError as exc:
                    self._degrade(f"无法监听新目录 {path}：{exc}")
                    return
                # 目录在监听树内被改名 / 移动时，旧 watch 的路径映射会过期。
                self._need_rebuild = True
                self._trigger()
            elif mask & (IN_MOVED_FROM | IN_DELETE):
                if mask & IN_MOVED_FROM:
                    self._need_rebuild = True
                self._trigger()
            return

        extension = os.path.splitext(name)[1].lower()
        if extension not in WATCH_FILE_EXTS:
            return
        if mask & IN_CLOSE_WRITE:
            self._mark_complete(path)
            self._trigger()
        elif mask & IN_MOVED_TO:
            self._mark_complete(path)
            self._trigger()
        elif mask & (IN_MOVED_FROM | IN_DELETE):
            self._forget(path)
            self._trigger()
        elif mask & IN_CREATE:
            try:
                stat = os.stat(path, follow_symlinks=False)
            except OSError:
                return
            if stat.st_nlink > 1:
                # link / ln 创建硬链接不会有 close_write。
                self._mark_complete(path)
                self._trigger()
            else:
                self._mark_incomplete(path)

    def _reset_watches(self) -> None:
        if self._stop.is_set():
            return
        try:
            old_fd = self._fd
            self._setup_fd()
            if old_fd >= 0:
                try:
                    os.close(old_fd)
                except OSError:
                    pass
            self._wd_paths = {}
            with self._lock:
                self._completed.clear()
                self._incomplete.clear()
            self._add_initial_roots()
        except OSError as exc:
            self._degrade(f"重建 inotify watch 失败：{exc}")
            return
        self._trigger()


class Library:
    def __init__(
        self,
        roots: list[Path],
        cache_dir: Path,
        nfo_reader: NfoReader,
        ffprobe: Optional[str],
        broker: Optional[EventBroker] = None,
    ) -> None:
        self.roots = roots
        self.cache_dir = cache_dir
        self.reader = nfo_reader
        self.ffprobe = ffprobe
        self._broker = broker
        self._instance_id = secrets.token_hex(8)
        self._lock = threading.RLock()
        self._cond = threading.Condition(self._lock)
        self._items: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self._assets: dict[str, dict[str, Optional[dict[str, Any]]]] = {}
        self._probe_cache: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}
        self._revision = 0
        self._signature = ""
        self._scanning = False
        self._last_scan = 0.0
        self._scan_error: Optional[str] = None
        self._pending_new = 0
        self._force_scan = False
        self._scan_completed_count = 0
        self._followup_deadline: Optional[float] = None
        self._fallback_deadline: Optional[float] = None
        self._wakeup = threading.Event()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._watcher: Optional[InotifyWatcher] = None
        self._watcher_error: Optional[str] = None

    # ---- 生命周期 ----
    def start(self) -> None:
        if self._thread is not None:
            return
        self._watcher = InotifyWatcher(
            roots=self.roots,
            cache_dir=self.cache_dir,
            on_activity=self._on_watch_activity,
            on_degraded=self._on_watcher_degraded,
        )
        self._watcher.start()
        if self._watcher.healthy:
            self._watcher_error = None
        else:
            self._watcher_error = self._watcher.error
            _log(self._watcher_error or "inotify 实时监听不可用，使用备用轮询")
        self._thread = threading.Thread(target=self._run, name="fnplayer-scanner", daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        self._wakeup.set()
        if self._watcher:
            self._watcher.stop()
        if self._thread:
            self._thread.join(timeout=3)

    def _on_watch_activity(self) -> None:
        self._wakeup.set()

    def _on_watcher_degraded(self, message: str) -> None:
        self._watcher_error = message
        _log(message)
        self._wakeup.set()

    def _watcher_active(self) -> bool:
        return bool(self._watcher and self._watcher.healthy)

    def watch_mode(self) -> str:
        return "inotify" if self._watcher_active() else "polling"

    def scan_state(self) -> dict[str, Any]:
        with self._lock:
            return {
                "scanning": self._scanning,
                "last_scan": self._last_scan,
                "scan_error": self._scan_error,
                "watch_mode": self.watch_mode(),
                "watch_error": self._watcher_error,
                "settle_seconds": SCAN_QUIET_SECONDS,
                "pending_new": self._pending_new,
                "writing": self._writing_count(),
            }

    def _writing_count(self) -> int:
        if self._watcher and self._watcher.healthy:
            return self._watcher.incomplete_count()
        return 0

    def _publish_scan(self) -> None:
        if self._broker:
            self._broker.publish("scan", self.scan_state())

    def _publish_after_scan(self, changed: bool) -> None:
        if not self._broker:
            return
        if changed:
            self._broker.publish("library", self.snapshot())
        else:
            self._publish_scan()

    def _wait_for_quiet(self) -> bool:
        """等待事件静默；如果期间收到强制刷新则 True 表示立即结束。"""
        while not self._stop.is_set():
            with self._cond:
                if self._force_scan:
                    return True
            if self._wakeup.wait(SCAN_QUIET_SECONDS):
                self._wakeup.clear()
                continue
            return False
        return False

    def _run(self) -> None:
        # 首次启动：立刻读取已有媒体，然后进入事件驱动模式。
        self._scan_cycle(followup=False)
        while not self._stop.is_set():
            with self._cond:
                now = time.monotonic()
                deadlines = [
                    deadline for deadline in (self._followup_deadline, self._fallback_deadline)
                    if deadline is not None
                ]
                timeout = max(0.05, min(deadlines) - now) if deadlines else None
            triggered = self._wakeup.wait(timeout)
            if self._stop.is_set():
                break
            is_followup = False
            if triggered:
                self._wakeup.clear()
                with self._cond:
                    forced = self._force_scan
                if not forced:
                    # 合并一批新增/移动/关闭事件，安静下来再读取。
                    self._wait_for_quiet()
                    if self._stop.is_set():
                        break
            else:
                with self._cond:
                    now = time.monotonic()
                    followup_due = self._followup_deadline is not None and self._followup_deadline <= now
                    fallback_due = self._fallback_deadline is not None and self._fallback_deadline <= now
                    if not followup_due and not fallback_due:
                        continue
                    is_followup = followup_due
            with self._cond:
                if not self._force_scan and self._has_pending_writes():
                    # 有文件正在写入：先不读取，等 close_write 事件再继续。
                    self._followup_deadline = None
                    if self._watcher_active():
                        self._fallback_deadline = None
                    continue
                self._force_scan = False
            self._scan_cycle(followup=is_followup)

    def _has_pending_writes(self) -> bool:
        return bool(self._watcher and self._watcher.healthy and self._watcher.incomplete_count() > 0)

    def _scan_cycle(self, followup: bool) -> None:
        with self._cond:
            self._scanning = True
        self._publish_scan()
        result: Optional[dict[str, Any]] = None
        try:
            result = self._scan()
        except Exception:
            _log("媒体库读取出现未预期错误：\n" + traceback.format_exc())
            with self._lock:
                self._scan_error = "媒体库读取出现内部错误，请查看服务日志"
                self._pending_new = 0
        with self._cond:
            self._scanning = False
            now = time.monotonic()
            pending_unknown = int((result or {}).get("pending_unknown") or 0)
            if pending_unknown > 0 and not followup:
                self._followup_deadline = now + NEW_FILE_GRACE_SECONDS
            else:
                self._followup_deadline = None
            if self._watcher_active():
                self._fallback_deadline = None
            else:
                self._fallback_deadline = now + FALLBACK_POLL_SECONDS
            self._scan_completed_count += 1
            self._cond.notify_all()
        self._publish_after_scan(bool(result and result.get("changed")))

    def request_scan(self, timeout: float = 300.0) -> dict[str, Any]:
        if self._thread is None:
            raise RuntimeError("媒体库监听线程尚未启动")
        with self._cond:
            target = self._scan_completed_count + (2 if self._scanning else 1)
            self._force_scan = True
            self._wakeup.set()
            completed = self._cond.wait_for(
                lambda: self._scan_completed_count >= target or self._stop.is_set(),
                timeout,
            )
        if not completed and not self._stop.is_set():
            raise TimeoutError("等待媒体库刷新超时")
        return self.snapshot()

    def request_refresh(self) -> None:
        """非阻塞地请求一次扫描（入库整理新增硬链接后使用）。"""
        with self._cond:
            self._force_scan = True
            self._wakeup.set()

    def roots_public(self) -> list[dict[str, Any]]:
        payload = []
        for root in self.roots:
            exists = root.is_dir()
            writable = False
            if exists:
                try:
                    mount_flags = os.statvfs(root).f_flag
                    writable = os.access(root, os.W_OK) and not (
                        mount_flags & getattr(os, "ST_RDONLY", 0)
                    )
                except OSError:
                    writable = os.access(root, os.W_OK)
            payload.append({
                "path": str(root),
                "label": root.name or str(root),
                "exists": exists,
                "writable": writable,
            })
        return payload

    def snapshot(self) -> dict[str, Any]:
        with self._lock:
            items = self._items
            return {
                "instance_id": self._instance_id,
                "items": items,
                "count": len(items),
                "revision": self._revision,
                "scanning": self._scanning,
                "last_scan": self._last_scan,
                "scan_error": self._scan_error,
                "watch_mode": self.watch_mode(),
                "watch_error": self._watcher_error,
                "settle_seconds": SCAN_QUIET_SECONDS,
                "pending_new": self._pending_new,
                "writing": self._writing_count(),
                "roots": self.roots_public(),
            }

    def get_item(self, item_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            return self._by_id.get(item_id)

    def get_assets(self, item_id: str) -> tuple[Optional[dict[str, Any]], Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        with self._lock:
            item = self._by_id.get(item_id)
            bundle = self._assets.get(item_id) or {}
            return item, bundle.get("poster"), bundle.get("backdrop")

    def delete_item(self, item_id: str) -> dict[str, Any]:
        """删除媒体目录中的视频文件，并向上清理因此变空的文件夹。

        只接受当前扫描结果中的 item id，不接受客户端传入路径。删除前会重新
        校验路径仍位于配置的媒体目录内，且目标是普通文件而不是符号链接。
        """
        with self._lock:
            item = self._by_id.get(item_id)
            if not item:
                raise ApiError(404, "媒体项不存在")
            item = dict(item)
            roots = [root.resolve() for root in self.roots]
            raw_root = item.get("root") or ""
            raw_path = item.get("path") or ""
            if not raw_root or not raw_path:
                raise ApiError(400, "无法删除：媒体路径无效")
            try:
                root = Path(str(raw_root)).resolve()
            except (OSError, RuntimeError):
                raise ApiError(400, "无法删除：媒体目录无效")
            if root not in roots:
                raise ApiError(400, "无法删除：路径不在媒体目录内")
            target = Path(str(raw_path))
            if not target.name or target.name in {".", ".."}:
                raise ApiError(400, "无法删除：文件路径无效")
            try:
                parent = target.parent.resolve(strict=True)
            except (OSError, RuntimeError):
                raise ApiError(404, "无法删除：视频所在目录已不存在")
            if parent != root and root not in parent.parents:
                raise ApiError(400, "无法删除：路径不在媒体目录内")
            safe_target = parent / target.name

        deleted = False
        try:
            target_stat = safe_target.lstat()
        except FileNotFoundError:
            target_stat = None
        except OSError as exc:
            raise ApiError(500, f"无法检查视频文件：{exc.strerror or exc}")
        if target_stat is not None:
            if stat_module.S_ISLNK(target_stat.st_mode):
                raise ApiError(400, "无法删除符号链接")
            if not stat_module.S_ISREG(target_stat.st_mode):
                raise ApiError(400, "无法删除：目标不是普通文件")
            try:
                safe_target.unlink()
            except FileNotFoundError:
                pass
            except OSError as exc:
                if exc.errno == errno.EROFS:
                    raise ApiError(
                        409,
                        "无法删除：媒体目录是只读挂载。请去掉 /library 挂载的 :ro 并重建容器。",
                    )
                if exc.errno in (errno.EACCES, errno.EPERM):
                    raise ApiError(403, "无法删除：程序用户没有该目录的删除权限。")
                raise ApiError(500, f"删除文件失败：{exc.strerror or exc}")
            else:
                deleted = True

        removed_folders: list[str] = []
        cleanup_errors: list[str] = []
        current = parent
        while current != root and root in current.parents:
            try:
                current.rmdir()
            except OSError as exc:
                if exc.errno not in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT):
                    cleanup_errors.append(str(current.relative_to(root)))
                break
            removed_folders.append(str(current.relative_to(root)))
            current = current.parent

        return {
            "id": item.get("id") or item_id,
            "title": item.get("title") or item.get("filename") or "",
            "filename": item.get("filename") or "",
            "deleted": deleted,
            "removed_folders": removed_folders,
            "cleanup_errors": cleanup_errors,
        }

    # ---- 扫描实现 ----
    def _probe(self, path: str, stat: os.stat_result, cache: dict[str, tuple[tuple[int, int], dict[str, Any]]]) -> dict[str, Any]:
        extension = Path(path).suffix.lower()
        stamp = (stat.st_mtime_ns, stat.st_size)
        hit = cache.get(path)
        if hit and hit[0] == stamp:
            return hit[1]
        if not self.ffprobe:
            media = _unreadable_media(extension, stat.st_size, "未找到 ffprobe，无法识别视频格式")
        else:
            try:
                media = probe_media(path, self.ffprobe, extension, stat.st_size)
            except MediaProbeError as exc:
                media = _unreadable_media(extension, stat.st_size, str(exc) or "ffprobe 无法识别该文件")
            except Exception as exc:
                media = _unreadable_media(extension, stat.st_size, f"识别失败：{exc}")
        cache[path] = (stamp, media)
        return media

    def _scan(self) -> dict[str, Any]:
        started = time.monotonic()
        started_wall = time.time()
        with self._lock:
            previous_paths = {item.get("path") for item in self._items}
        if self._watcher:
            completed_now, incomplete_now = self._watcher.consume_scan_state()
        else:
            completed_now, incomplete_now = set(), set()
        watcher_active = self._watcher_active()
        if not watcher_active:
            completed_now, incomplete_now = set(), set()
        pending_unknown = 0
        errors: list[str] = []
        items: list[dict[str, Any]] = []
        assets_by_id: dict[str, dict[str, Optional[dict[str, Any]]]] = {}
        seen_video_paths: set[str] = set()
        dir_cache: dict[str, dict[str, Any]] = {}
        new_probe_cache: dict[str, tuple[tuple[int, int], dict[str, Any]]] = {}

        def dir_info(dirpath: str) -> dict[str, Any]:
            cached = dir_cache.get(dirpath)
            if cached is not None:
                return cached
            info = inspect_directory(dirpath)
            dir_cache[dirpath] = info
            return info

        # 第一级「漫画」目录由 MangaLibrary 单独扫描，视频扫描器直接跳过。
        manga_dirs = { (Path(root) / MANGA_DIR_NAME).resolve() for root in self.roots }
        try:
            for root in self.roots:
                if not root.is_dir():
                    errors.append(f"媒体目录不存在或无法访问：{root}")
                    continue
                root_resolved = root.resolve()
                onerror = lambda exc: errors.append(f"无法读取目录：{getattr(exc, 'filename', root_resolved)}")

                def ignored_anime_dir(dirpath: str) -> bool:
                    relative = os.path.relpath(dirpath, str(root_resolved)).replace(os.sep, "/")
                    return (
                        video_category(relative, str(root_resolved)) == VIDEO_CATEGORY_ANIME
                        and is_ignored_anime_path(relative)
                    )

                for current, dirnames, _filenames in os.walk(root_resolved, topdown=True, followlinks=False, onerror=onerror):
                    dirnames[:] = sorted(
                        name for name in dirnames
                        if not name.startswith(".")
                        and name not in EXCLUDED_DIRS
                        and not os.path.islink(os.path.join(current, name))
                        and Path(current, name).resolve() != self.cache_dir.resolve()
                        and Path(current, name).resolve() not in manga_dirs
                        and not ignored_anime_dir(os.path.join(current, name))
                    )
                    listing = dir_info(current)
                    videos = listing["videos"]
                    if not videos:
                        continue
                    for entry in videos:
                        video_path = entry["path"]
                        relative_path = os.path.relpath(video_path, str(root_resolved)).replace(os.sep, "/")
                        if (
                            video_category(relative_path, str(root_resolved)) == VIDEO_CATEGORY_ANIME
                            and is_ignored_anime_path(relative_path)
                        ):
                            continue
                        if video_path in seen_video_paths:
                            continue
                        seen_video_paths.add(video_path)
                        stat = entry["stat"]
                        extension = Path(entry["name"]).suffix.lower()
                        if video_path not in previous_paths:
                            # 新文件必须确认已经完整写入：
                            #   - 监听到 close_write / moved_to，或
                            #   - 是硬链接（nlink > 1，创建即完整），或
                            #   - 没有看到 close_write，但已经足够长时间没有变化（兜底）。
                            if watcher_active and video_path in completed_now:
                                ready = True
                            elif watcher_active and video_path in incomplete_now:
                                ready = False
                            elif stat.st_nlink > 1 or (started_wall - stat.st_ctime) > NEW_FILE_GRACE_SECONDS:
                                ready = True
                            else:
                                ready = False
                            if not ready:
                                if not (watcher_active and video_path in incomplete_now):
                                    pending_unknown += 1
                                continue
                        try:
                            media = self._probe(video_path, stat, self._probe_cache)
                            new_probe_cache[video_path] = ((stat.st_mtime_ns, stat.st_size), media)
                            item, poster_asset, backdrop_asset = self._build_item(
                                video_path=video_path,
                                root=root_resolved,
                                current=current,
                                listing=listing,
                                media=media,
                                stat=stat,
                                dir_info=dir_info,
                            )
                        except Exception:
                            _log(f"识别视频失败：{video_path}\n{traceback.format_exc()}")
                            parsed = parse_video_name(Path(video_path).stem)
                            media = _unreadable_media(extension, stat.st_size, "媒体信息解析出现内部错误")
                            item = self._fallback_item(video_path, root_resolved, entry["name"], stat, parsed, media)
                            poster_asset, backdrop_asset = None, None
                        items.append(item)
                        assets_by_id[item["id"]] = {"poster": poster_asset, "backdrop": backdrop_asset}
        except Exception:
            errors.append("扫描过程中出现内部错误")
            _log("扫描失败：\n" + traceback.format_exc())

        apply_anime_series_metadata(items)
        items.sort(key=lambda item: (-(item.get("added_at") or 0.0), (item.get("title") or "").lower(), item["id"]))
        signature = hashlib.sha256(
            json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8", "replace")
        ).hexdigest()
        changed = signature != self._signature
        error_text = "; ".join(errors) if errors else None
        with self._lock:
            previous_error = self._scan_error
            self._items = items
            self._by_id = {item["id"]: item for item in items}
            self._assets = assets_by_id
            self._probe_cache = new_probe_cache
            if changed:
                self._revision += 1
                self._signature = signature
            self._last_scan = _now()
            self._scan_error = error_text
            self._pending_new = pending_unknown
        elapsed = time.monotonic() - started
        # 只有目录内容或错误状态变化时才写日志，避免刷屏。
        if changed or error_text != previous_error:
            _log(
                f"媒体库已更新，共 {len(items)} 个视频（{elapsed:.1f}s）"
                + (f"；{len(errors)} 个目录异常" if errors else "")
            )
        return {
            "changed": changed,
            "count": len(items),
            "elapsed": elapsed,
            "pending_unknown": pending_unknown,
        }

    def _fallback_item(
        self,
        video_path: str,
        root: Path,
        filename: str,
        stat: os.stat_result,
        parsed: dict[str, Any],
        media: dict[str, Any],
    ) -> dict[str, Any]:
        item_id = hashlib.sha1(video_path.encode("utf-8", "surrogateescape")).hexdigest()[:16]
        return {
            "id": item_id,
            "filename": filename,
            "path": video_path,
            "relative_path": os.path.relpath(video_path, str(root)),
            "category": video_category(os.path.relpath(video_path, str(root)), str(root)),
            "root": str(root),
            "title": parsed.get("title") or Path(filename).stem,
            "original_title": None,
            "series_title": parsed.get("show_title"),
            "season": parsed.get("season"),
            "episode": parsed.get("episode"),
            "episode_code": make_episode_code(parsed.get("season"), parsed.get("episode")),
            "year": parsed.get("year"),
            "overview": "",
            "genres": [],
            "rating": None,
            "poster_url": None,
            "poster_source": None,
            "poster_label": None,
            "backdrop_url": None,
            "nfo_files": [],
            "metadata_source": "filename",
            "hardlinked": stat.st_nlink > 1,
            "link_count": stat.st_nlink,
            "added_at": stat.st_ctime,
            "modified_at": stat.st_mtime,
            "iso": _is_iso(video_path),
            "direct_playable": False,
            "playable": False,
            "media": media,
        }

    def _build_item(
        self,
        video_path: str,
        root: Path,
        current: str,
        listing: dict[str, Any],
        media: dict[str, Any],
        stat: os.stat_result,
        dir_info: Callable[[str], dict[str, Any]],
    ) -> tuple[dict[str, Any], Optional[dict[str, Any]], Optional[dict[str, Any]]]:
        filename = os.path.basename(video_path)
        extension = Path(filename).suffix.lower()
        stem = Path(filename).stem
        parsed = parse_video_name(stem)
        item_id = hashlib.sha1(video_path.encode("utf-8", "surrogateescape")).hexdigest()[:16]
        nfos = listing["nfos"]
        nfo_entries: list[tuple[str, dict[str, Any]]] = []
        nfo_names: list[str] = []
        metadata_nfo_used = False

        nfo_path: Optional[str] = None
        nfo: Optional[dict[str, Any]] = None
        stem_nfo = nfos.get(stem.lower() + ".nfo")
        if stem_nfo:
            parsed_nfo = self.reader.get(stem_nfo)
            if parsed_nfo:
                nfo_path, nfo = stem_nfo, parsed_nfo
        if nfo is None and not parsed["is_tv"] and len(listing["videos"]) == 1:
            movie_nfo = nfos.get("movie.nfo")
            if movie_nfo:
                parsed_nfo = self.reader.get(movie_nfo)
                if parsed_nfo:
                    nfo_path, nfo = movie_nfo, parsed_nfo
        if nfo:
            nfo_entries.append((nfo_path, nfo))  # type: ignore[arg-type]
            nfo_names.append(Path(nfo_path).name)  # type: ignore[arg-type]

        is_tv = bool(parsed["is_tv"])
        if nfo:
            if nfo.get("root_type") == "episodedetails" or nfo.get("season") is not None or nfo.get("episode") is not None:
                is_tv = True

        # 剧集海报 / 剧集 NFO 通常位于上一级（Show Name/Season 01/...）。
        parent_dir = os.path.dirname(current)
        parent_listing: Optional[dict[str, Any]] = None
        parent_allowed = False
        show_entries: list[tuple[str, dict[str, Any]]] = []
        if is_tv:
            for candidate in (nfos.get("tvshow.nfo"),):
                if candidate:
                    info = self.reader.get(candidate)
                    if info:
                        show_entries.append((candidate, info))
                        nfo_names.append(Path(candidate).name)
                        metadata_nfo_used = True
            parent_is_inside = parent_dir != current and _is_within(Path(parent_dir).resolve(), root)
            if parent_is_inside:
                parent_listing = dir_info(parent_dir)
                parent_nfo = parent_listing["nfos"].get("tvshow.nfo")
                if parent_nfo:
                    info = self.reader.get(parent_nfo)
                    if info:
                        show_entries.append((parent_nfo, info))
                        nfo_names.append(Path(parent_nfo).name)
                        metadata_nfo_used = True
                        parent_allowed = True
                season_dir = bool(SEASON_DIR_RE.search(os.path.basename(current)))
                if season_dir:
                    parent_allowed = True

        if nfo and any(nfo.get(key) for key in ("title", "year", "overview", "genres", "episode", "season", "show_title")):
            metadata_nfo_used = True
        show_info = show_entries[0][1] if show_entries else None

        # 标题、年份、简介等元数据：NFO 优先，文件名兜底。
        title = (nfo or {}).get("title") or ""
        if not title and parsed["is_tv"]:
            title = parsed.get("episode_title") or ""
        if not title:
            title = parsed.get("title") or stem
        series_title: Optional[str] = None
        season = parsed.get("season")
        episode = parsed.get("episode")
        if is_tv:
            series_title = (
                (nfo or {}).get("show_title")
                or (show_info or {}).get("title")
                or parsed.get("show_title")
                or None
            )
            if nfo:
                if nfo.get("season") is not None:
                    season = nfo.get("season")
                if nfo.get("episode") is not None:
                    episode = nfo.get("episode")
            if not title:
                title = parsed.get("episode_title") or series_title or parsed.get("title") or stem
        year = (nfo or {}).get("year") or parsed.get("year") or (show_info or {}).get("year")
        original_title = (nfo or {}).get("original_title") or (show_info or {}).get("original_title") or None
        overview = (nfo or {}).get("overview") or (show_info or {}).get("overview") or ""
        genres: list[str] = []
        for source in (nfo, show_info):
            if source and source.get("genres"):
                genres = list(source.get("genres") or [])
                break
        rating = None
        if nfo and nfo.get("rating") is not None:
            rating = nfo.get("rating")
        elif show_info and show_info.get("rating") is not None:
            rating = show_info.get("rating")
        episode_code = make_episode_code(season, episode) if is_tv else None
        if not title:
            title = stem

        # 海报候选：同名图片 > NFO 引用 > 目录海报 > 剧集上级目录 > 背景图 > 内嵌封面 > 视频截帧。
        poster_path: Optional[str] = None
        poster_source: Optional[str] = None
        poster_label: Optional[str] = None
        backdrop_path: Optional[str] = None
        backdrop_source: Optional[str] = None
        backdrop_label: Optional[str] = None

        image_map = listing["image_map"]
        found = _lookup_image(image_map, _poster_stem_keys(stem))
        if found:
            poster_path, poster_source, poster_label = found, "sidecar", "同名海报"

        # 剧集海报既可能写在单集 NFO 里，也可能写在 tvshow.nfo 里。
        nfo_image_entries = nfo_entries + show_entries
        if not poster_path and nfo_image_entries:
            found_path = _nfo_image_value(nfo_image_entries, "poster_values", self.roots)
            if found_path:
                poster_path, poster_source, poster_label = str(found_path), "nfo", "NFO 海报"

        if not poster_path:
            found = _lookup_image(image_map, GENERIC_POSTER_KEYS)
            if found:
                poster_path, poster_source, poster_label = found, "folder", "目录海报"

        if not poster_path and is_tv and parent_allowed and parent_listing is not None:
            found = _lookup_image(parent_listing["image_map"], _parent_poster_keys(season))
            if found:
                poster_path, poster_source, poster_label = found, "parent", "剧集海报"

        if not poster_path:
            found = _lookup_image(image_map, _backdrop_stem_keys(stem) + GENERIC_BACKDROP_KEYS)
            if found:
                poster_path, poster_source, poster_label = found, "backdrop", "背景图"

        # 目录里只有一张图片、又没有符合常见命名的海报时，把它当作目录图片。
        # 这对用户手动丢进来的 poster / 封面图片很友好。
        if not poster_path and len(listing["images"]) == 1:
            only_image = listing["images"][0]
            only_stem = Path(only_image).stem.lower()
            if not any(word in only_stem for word in ("logo", "clearart", "clearlogo", "disc", "cdart", "banner")):
                poster_path, poster_source, poster_label = only_image, "folder", "目录图片"

        embedded = (media.get("embedded") or [None])[0] if not media.get("unreadable") else None
        video_index = _safe_int(((media.get("video") or {}).get("index")))
        embedded_asset: Optional[dict[str, Any]] = None
        if not poster_path and embedded:
            embedded_asset = _video_asset(
                video_path, stat, "embedded", "内嵌封面", embedded=embedded,
            )
        elif not poster_path and video_index is not None and not media.get("unreadable"):
            embedded_asset = _video_asset(
                video_path, stat, "frame", "视频截帧",
                video_index=video_index, duration=media.get("duration"),
            )

        # 背景图候选（详情页氛围背景）；没有独立背景时直接复用海报。
        found = _lookup_image(image_map, _backdrop_stem_keys(stem))
        if found:
            backdrop_path, backdrop_source, backdrop_label = found, "sidecar", "同名背景"
        if not backdrop_path and nfo_image_entries:
            found_path = _nfo_image_value(nfo_image_entries, "backdrop_values", self.roots)
            if found_path:
                backdrop_path, backdrop_source, backdrop_label = str(found_path), "nfo", "NFO 背景"
        if not backdrop_path:
            found = _lookup_image(image_map, GENERIC_BACKDROP_KEYS)
            if found:
                backdrop_path, backdrop_source, backdrop_label = found, "folder", "目录背景"
        if not backdrop_path and is_tv and parent_allowed and parent_listing is not None:
            found = _lookup_image(parent_listing["image_map"], _parent_backdrop_keys(season))
            if found:
                backdrop_path, backdrop_source, backdrop_label = found, "parent", "剧集背景"

        if show_entries:
            for _, info in show_entries:
                if info.get("title") or info.get("overview") or info.get("genres") or info.get("poster_values"):
                    metadata_nfo_used = True
                    break

        poster_asset: Optional[dict[str, Any]] = None
        if poster_path:
            poster_asset = _file_asset(poster_path, poster_source or "sidecar", poster_label or "海报")
        elif embedded_asset:
            poster_asset = embedded_asset

        backdrop_asset: Optional[dict[str, Any]] = None
        if backdrop_path:
            backdrop_asset = _file_asset(backdrop_path, backdrop_source or "sidecar", backdrop_label or "背景图")
        if poster_asset is None and backdrop_asset is not None:
            poster_asset = backdrop_asset
            backdrop_asset = None

        poster_url = f"/api/poster/{item_id}?v={poster_asset['version']}" if poster_asset else None
        if poster_asset is None:
            backdrop_url = None
        elif backdrop_asset is not None:
            backdrop_url = f"/api/backdrop/{item_id}?v={backdrop_asset['version']}"
        else:
            backdrop_url = poster_url
            backdrop_asset = None

        direct_playable = _direct_playable(extension, media)
        playable = bool(not media.get("unreadable") and media.get("video"))
        subtitle_tracks = _build_subtitle_tracks(item_id, video_path, root, listing, media)
        unique_nfo_names: list[str] = []
        for name in nfo_names:
            if name not in unique_nfo_names:
                unique_nfo_names.append(name)
        item = {
            "id": item_id,
            "filename": filename,
            "path": video_path,
            "relative_path": os.path.relpath(video_path, str(root)),
            "category": video_category(os.path.relpath(video_path, str(root)), str(root)),
            "root": str(root),
            "title": title,
            "original_title": original_title,
            "series_title": series_title,
            "season": season,
            "episode": episode,
            "episode_code": episode_code,
            "year": year,
            "overview": overview,
            "genres": genres,
            "rating": rating,
            "poster_url": poster_url,
            "poster_source": poster_asset.get("source") if poster_asset else None,
            "poster_label": poster_asset.get("label") if poster_asset else None,
            "backdrop_url": backdrop_url,
            "nfo_files": unique_nfo_names,
            "metadata_source": "nfo" if metadata_nfo_used else "filename",
            "hardlinked": stat.st_nlink > 1,
            "link_count": stat.st_nlink,
            "added_at": stat.st_ctime,
            "modified_at": stat.st_mtime,
            "iso": extension == ".iso",
            "direct_playable": direct_playable,
            "playable": playable,
            "subtitles": subtitle_tracks,
            "media": media,
        }
        return item, poster_asset, backdrop_asset


# ---------------------------------------------------------------------------
# 漫画库与入库整理
# ---------------------------------------------------------------------------

def _hardlink_status(source: Path, target: Path) -> str:
    """new / exists（已经是同一 inode）/ conflict（存在不同内容或其他类型）。"""
    if not os.path.lexists(str(target)):
        return "new"
    try:
        target_lstat = target.lstat()
        source_stat = source.stat()
        target_stat = target.stat()
    except OSError:
        return "conflict"
    if stat_module.S_ISLNK(target_lstat.st_mode) or not stat_module.S_ISREG(target_lstat.st_mode):
        return "conflict"
    if not stat_module.S_ISREG(source_stat.st_mode):
        return "conflict"
    if source_stat.st_dev == target_stat.st_dev and source_stat.st_ino == target_stat.st_ino:
        return "exists"
    return "conflict"


def _ensure_target_directory(root: Path, directory: Path) -> None:
    try:
        if directory.exists() or directory.is_symlink():
            directory_stat = directory.lstat()
            if stat_module.S_ISLNK(directory_stat.st_mode) or not stat_module.S_ISDIR(directory_stat.st_mode):
                raise OSError(errno.ENOTDIR, "目标路径不是目录")
        else:
            directory.mkdir(parents=True, exist_ok=True)
        resolved = directory.resolve(strict=True)
        root_resolved = root.resolve()
    except (OSError, RuntimeError) as exc:
        if isinstance(exc, OSError) and exc.errno == errno.ENOTDIR:
            raise
        raise OSError(errno.EIO, "无法创建目标目录") from exc
    if not _is_within(resolved, root_resolved):
        raise OSError(errno.EPERM, "目标路径越出媒体库目录")


class MangaLibrary:
    """扫描 /media/comics：直接包含图片的目录（图片章节）与 PDF 文件。"""

    def __init__(
        self,
        root: Path,
        cache_dir: Path,
        pdfinfo: Optional[str] = None,
        pdftoppm: Optional[str] = None,
        ffmpeg: Optional[str] = None,
    ) -> None:
        self.root = Path(root)
        self.cache_dir = Path(cache_dir)
        self.pdfinfo = pdfinfo if pdfinfo is not None else shutil.which("pdfinfo")
        self.pdftoppm = pdftoppm if pdftoppm is not None else shutil.which("pdftoppm")
        self.ffmpeg = ffmpeg if ffmpeg is not None else shutil.which("ffmpeg")
        self._lock = threading.RLock()
        self._scan_lock = threading.Lock()
        self._items: list[dict[str, Any]] = []
        self._by_id: dict[str, dict[str, Any]] = {}
        self._page_paths: dict[str, list[str]] = {}
        self._signature = ""
        self._revision = 0
        self._last_scan = 0.0
        self._scanned = False
        self._root_stamp: Optional[int] = None
        self._pdf_counts: dict[str, tuple[tuple[int, int], int]] = {}
        self._render_locks: dict[str, threading.Lock] = {}
        self._render_locks_guard = threading.Lock()
        self._cover_semaphore = threading.BoundedSemaphore(max(1, MANGA_COVER_CONCURRENCY))

    # ---- 生命周期 ----
    def invalidate(self) -> None:
        with self._lock:
            self._scanned = False

    def _root_mtime(self) -> Optional[int]:
        try:
            return self.root.stat().st_mtime_ns
        except OSError:
            return None

    def _is_stale(self) -> bool:
        with self._lock:
            if not self._scanned:
                return True
            if _now() - self._last_scan >= MANGA_SCAN_INTERVAL:
                return True
            stamp = self._root_stamp
        return self._root_mtime() != stamp

    def refresh(self) -> None:
        if self._is_stale():
            self.scan()

    # ---- 扫描 ----
    def _pdf_count_for(
        self,
        path: Path,
        new_cache: dict[str, tuple[tuple[int, int], int]],
    ) -> int:
        if not self.pdfinfo:
            return 0
        try:
            path_stat = path.stat()
        except OSError:
            return 0
        stamp = (path_stat.st_mtime_ns, path_stat.st_size)
        key = str(path)
        for cache in (new_cache, self._pdf_counts):
            hit = cache.get(key)
            if hit and hit[0] == stamp:
                new_cache[key] = hit
                return hit[1]
        count = _pdf_page_count(self.pdfinfo, path)
        new_cache[key] = (stamp, count)
        return count

    def _collect(self) -> tuple[list[dict[str, Any]], dict[str, list[str]], str, dict[str, tuple[tuple[int, int], int]]]:
        items: list[dict[str, Any]] = []
        page_paths: dict[str, list[str]] = {}
        new_pdf_counts: dict[str, tuple[tuple[int, int], int]] = {}
        if not self.root.is_dir():
            return [], {}, "", {}
        try:
            cache_resolved = self.cache_dir.resolve()
        except OSError:
            cache_resolved = self.cache_dir
        try:
            walk_root = str(self.root.resolve())
        except OSError:
            walk_root = str(self.root)
        root_path = Path(walk_root)
        for current, dirnames, filenames in os.walk(walk_root, topdown=True, followlinks=False):
            filtered: list[str] = []
            for name in dirnames:
                if name.startswith(".") or name.startswith("_"):
                    continue
                candidate = os.path.join(current, name)
                if os.path.islink(candidate):
                    continue
                try:
                    if Path(candidate).resolve() == cache_resolved:
                        continue
                except OSError:
                    pass
                filtered.append(name)
            dirnames[:] = sorted(filtered, key=_natural_key)
            current_path = Path(current)
            image_entries: list[tuple[str, os.stat_result]] = []
            pdf_entries: list[str] = []
            for name in sorted(filenames, key=_natural_key):
                if name.startswith("."):
                    continue
                file_path = os.path.join(current, name)
                try:
                    file_stat = os.lstat(file_path)
                except OSError:
                    continue
                if not stat_module.S_ISREG(file_stat.st_mode):
                    continue
                extension = Path(name).suffix.lower()
                if extension in IMAGE_EXTS:
                    image_entries.append((file_path, file_stat))
                elif extension == PDF_EXT:
                    pdf_entries.append(file_path)
            if image_entries:
                try:
                    relative = current_path.relative_to(root_path)
                    parts = relative.parts
                except ValueError:
                    parts = ()
                item_id = hashlib.sha1(
                    str(current_path).encode("utf-8", "surrogateescape")
                ).hexdigest()[:16]
                added_at = max(entry_stat.st_ctime for _, entry_stat in image_entries)
                page_count = len(image_entries)
                title = current_path.name or self.root.name
                series = parts[0] if parts else ""
                items.append({
                    "id": item_id,
                    "title": title,
                    "series": series,
                    "path": str(current_path),
                    "page_count": page_count,
                    "type": "images",
                    "cover_url": f"/api/manga/{item_id}/cover",
                    "added_at": added_at,
                })
                page_paths[item_id] = [image_path for image_path, _ in image_entries]
            for pdf_path_text in sorted(pdf_entries, key=_natural_path_key):
                pdf_path = Path(pdf_path_text)
                try:
                    relative = pdf_path.relative_to(root_path)
                    parts = relative.parts
                except ValueError:
                    parts = ()
                try:
                    pdf_stat = pdf_path.lstat()
                except OSError:
                    continue
                item_id = hashlib.sha1(
                    str(pdf_path).encode("utf-8", "surrogateescape")
                ).hexdigest()[:16]
                page_count = self._pdf_count_for(pdf_path, new_pdf_counts)
                items.append({
                    "id": item_id,
                    "title": pdf_path.stem,
                    "series": parts[0] if len(parts) > 1 else "",
                    "path": str(pdf_path),
                    "page_count": page_count,
                    "type": "pdf",
                    "cover_url": f"/api/manga/{item_id}/cover",
                    "added_at": pdf_stat.st_ctime,
                })
        items.sort(key=lambda item: (
            -(item.get("added_at") or 0.0),
            _natural_key(item.get("title") or ""),
            item["id"],
        ))
        signature = hashlib.sha256(
            json.dumps(items, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8", "replace")
        ).hexdigest()
        return items, page_paths, signature, new_pdf_counts

    def scan(self) -> None:
        with self._scan_lock:
            items, page_paths, signature, pdf_counts = self._collect()
            with self._lock:
                if signature != self._signature:
                    self._revision += 1
                    self._signature = signature
                self._items = items
                self._by_id = {item["id"]: item for item in items}
                self._page_paths = page_paths
                self._pdf_counts = pdf_counts
                self._last_scan = _now()
                self._scanned = True
                self._root_stamp = self._root_mtime()

    # ---- 查询 ----
    def snapshot(self) -> dict[str, Any]:
        # 列表接口允许重新扫描（扫描很轻，PDF 页数按 mtime 缓存）；
        # 详情页与页面请求则只读取缓存，不会反复遍历漫画目录。
        self.scan()
        with self._lock:
            items = [dict(item) for item in self._items]
            return {"items": items, "count": len(items), "revision": self._revision}

    def get_item(self, item_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            item = self._by_id.get(item_id)
        if item is not None:
            return item
        self.refresh()
        with self._lock:
            return self._by_id.get(item_id)

    def detail(self, item_id: str) -> dict[str, Any]:
        item = self.get_item(item_id)
        if not item:
            raise ApiError(404, "漫画不存在")
        page_count = int(item.get("page_count") or 0)
        pages = [
            {"index": index, "url": f"/api/manga/{item['id']}/page/{index}"}
            for index in range(page_count)
        ]
        return {
            "id": item["id"],
            "title": item["title"],
            "series": item["series"],
            "type": item["type"],
            "page_count": page_count,
            "pages": pages,
            "added_at": item["added_at"],
        }

    def _resolve_page_path(self, path: Path) -> Path:
        try:
            root_resolved = self.root.resolve()
            resolved = path.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            raise ApiError(404, "漫画页面不存在") from exc
        if not _is_within(resolved, root_resolved) or not resolved.is_file():
            raise ApiError(404, "漫画页面不存在")
        return resolved

    def _render_lock(self, key: str) -> threading.Lock:
        with self._render_locks_guard:
            lock = self._render_locks.get(key)
            if lock is None:
                lock = threading.Lock()
                self._render_locks[key] = lock
            return lock

    def _pdf_cache_path(self, item: dict[str, Any], index: int) -> Path:
        return self.cache_dir / "manga-pages" / item["id"] / f"page-{index + 1}.jpg"

    def _render_pdf_page(self, item: dict[str, Any], index: int, pdf_path: Path) -> Path:
        cache_path = self._pdf_cache_path(item, index)
        try:
            pdf_stat = pdf_path.stat()
            cache_stat = cache_path.stat()
            if cache_stat.st_size > 0 and cache_stat.st_mtime_ns >= pdf_stat.st_mtime_ns:
                return cache_path
        except OSError:
            pass
        if not self.pdftoppm:
            raise ApiError(503, "未安装 poppler-utils（pdftoppm），无法渲染 PDF 页面")
        lock = self._render_lock(f"{item['id']}:{index}")
        with lock:
            try:
                pdf_stat = pdf_path.stat()
                cache_stat = cache_path.stat()
                if cache_stat.st_size > 0 and cache_stat.st_mtime_ns >= pdf_stat.st_mtime_ns:
                    return cache_path
            except OSError:
                pass
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError as exc:
                raise ApiError(500, f"无法创建漫画缓存目录：{exc.strerror or exc}") from exc
            prefix = cache_path.parent / f".render-{os.getpid()}-{threading.get_ident()}-{index}"
            output = Path(str(prefix) + ".jpg")
            try:
                code, _stdout, stderr = _run_command(
                    [
                        self.pdftoppm,
                        "-f", str(index + 1),
                        "-l", str(index + 1),
                        "-jpeg",
                        "-r", "200",
                        "-singlefile",
                        str(pdf_path),
                        str(prefix),
                    ],
                    timeout=120.0,
                )
                if code != 0 or not output.is_file():
                    raise ApiError(500, "PDF 页面渲染失败：" + _process_tail(stderr, "pdftoppm 执行失败"))
                os.replace(output, cache_path)
            except OSError as exc:
                raise ApiError(500, f"PDF 页面渲染失败：{exc.strerror or exc}") from exc
            finally:
                try:
                    output.unlink()
                except OSError:
                    pass
            return cache_path

    def page_file(self, item_id: str, index: int) -> tuple[Path, str]:
        if index < 0:
            raise ApiError(404, "漫画页面不存在")
        item = self.get_item(item_id)
        if not item:
            raise ApiError(404, "漫画不存在")
        page_count = int(item.get("page_count") or 0)
        if index >= page_count:
            raise ApiError(404, "漫画页面不存在")
        if item.get("type") == "images":
            with self._lock:
                paths = list(self._page_paths.get(item_id) or [])
            if index >= len(paths):
                raise ApiError(404, "漫画页面不存在")
            path = self._resolve_page_path(Path(paths[index]))
            content_type = IMAGE_MIME.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or "image/jpeg"
            return path, content_type
        if item.get("type") == "pdf":
            pdf_path = self._resolve_page_path(Path(item["path"]))
            return self._render_pdf_page(item, index, pdf_path), "image/jpeg"
        raise ApiError(404, "漫画页面不存在")

    def _cover_cache_path(self, item: dict[str, Any]) -> Path:
        # item["id"] 来自扫描器生成的十六进制摘要，不会包含路径分隔符。
        return self.cache_dir / "manga-covers" / f"{item['id']}.jpg"

    @staticmethod
    def _cover_cache_valid(cache_path: Path, source_stat: os.stat_result) -> bool:
        try:
            cache_stat = cache_path.stat()
        except OSError:
            return False
        return (
            cache_stat.st_size > 0
            and cache_stat.st_mtime_ns >= source_stat.st_mtime_ns
        )

    def _generate_cover(self, source_path: Path, target_path: Path) -> bool:
        if not self.ffmpeg:
            return False
        temp_path = target_path.parent / (
            f".cover-{os.getpid()}-{threading.get_ident()}-{secrets.token_hex(6)}.jpg"
        )
        try:
            with self._cover_semaphore:
                code, _stdout, stderr = _run_command(
                    [
                        self.ffmpeg,
                        "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                        "-i", str(source_path),
                        "-frames:v", "1",
                        "-vf", f"scale='min({MANGA_COVER_WIDTH},iw)':-2",
                        "-q:v", MANGA_COVER_QUALITY,
                        "-f", "image2", str(temp_path),
                    ],
                    timeout=60.0,
                )
            if code != 0 or not temp_path.is_file() or temp_path.stat().st_size <= 0:
                _log(
                    "生成漫画封面失败："
                    + str(source_path)
                    + " — "
                    + _process_tail(stderr, "ffmpeg 未能生成缩略图")
                )
                return False
            os.replace(temp_path, target_path)
            return True
        except OSError:
            return False
        finally:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    def cover_file(self, item_id: str) -> tuple[Path, str]:
        """返回漫画首图的缩略图；无法生成时回退到完整的第一页。"""
        item = self.get_item(item_id)
        if not item:
            raise ApiError(404, "漫画不存在")
        source_path, source_type = self.page_file(item_id, 0)
        cache_path = self._cover_cache_path(item)
        try:
            source_stat = source_path.stat()
        except OSError as exc:
            raise ApiError(404, "漫画页面不存在") from exc
        if self._cover_cache_valid(cache_path, source_stat):
            return cache_path, "image/jpeg"
        if not self.ffmpeg:
            return source_path, source_type
        # 同一漫画只允许一个线程生成封面；全局信号量限制并发 ffmpeg 数量。
        lock = self._render_lock(f"cover:{item_id}")
        with lock:
            try:
                source_stat = source_path.stat()
            except OSError:
                return source_path, source_type
            if self._cover_cache_valid(cache_path, source_stat):
                return cache_path, "image/jpeg"
            try:
                cache_path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                return source_path, source_type
            if self._generate_cover(source_path, cache_path):
                return cache_path, "image/jpeg"
        return source_path, source_type


class TranslationError(RuntimeError):
    pass


class TitleTranslator:
    """按需把日文标题翻译成中文，使用 Google 免费接口并缓存结果。"""

    def __init__(self, cache_dir: Path) -> None:
        self.cache_dir = Path(cache_dir)
        self._cache_path = self.cache_dir / "title_translations.json"
        self._lock = threading.RLock()
        self._fetch_lock = threading.Lock()
        self._cache: dict[str, str] = {}
        self._loaded = False

    @staticmethod
    def needs_translation(text: str) -> bool:
        return bool(JAPANESE_KANA_RE.search(text))

    def _load_cache(self) -> None:
        with self._lock:
            if self._loaded:
                return
            self._loaded = True
            try:
                raw = self._cache_path.read_text(encoding="utf-8")
            except OSError:
                return
            try:
                data = json.loads(raw)
            except (json.JSONDecodeError, ValueError):
                return
            if isinstance(data, dict):
                self._cache = {
                    key: value
                    for key, value in data.items()
                    if isinstance(key, str) and isinstance(value, str) and value
                }

    def _save_cache_locked(self) -> None:
        # 调用方必须已持有 self._lock。
        try:
            self.cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError:
            return
        temp_path = self.cache_dir / (
            f".{self._cache_path.name}.{os.getpid()}-"
            f"{threading.get_ident()}-{secrets.token_hex(4)}.tmp"
        )
        try:
            temp_path.write_text(
                json.dumps(self._cache, ensure_ascii=False, sort_keys=True),
                encoding="utf-8",
            )
            os.replace(temp_path, self._cache_path)
        except OSError:
            pass
        finally:
            try:
                temp_path.unlink(missing_ok=True)
            except OSError:
                pass

    @staticmethod
    def _parse_translation(data: Any) -> str:
        if not isinstance(data, list) or not data:
            return ""
        segments = data[0]
        if not isinstance(segments, list):
            return ""
        parts: list[str] = []
        for segment in segments:
            if isinstance(segment, list) and segment and isinstance(segment[0], str):
                parts.append(segment[0])
        return "".join(parts)

    def _request_google(self, text: str) -> str:
        query = urllib.parse.urlencode({
            "client": "gtx",
            "sl": "auto",
            "tl": "zh-CN",
            "dt": "t",
        })
        url = f"{TRANSLATE_ENDPOINT}?{query}"
        body = urllib.parse.urlencode({"q": text}).encode("utf-8")
        headers = {
            "User-Agent": TRANSLATE_USER_AGENT,
            "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            "Accept": "application/json,text/plain,*/*",
            "Accept-Language": "zh-CN,zh;q=0.9,ja;q=0.8,en;q=0.7",
        }
        last_error = "Google 翻译暂时不可用"
        for attempt in range(TRANSLATE_ATTEMPTS):
            try:
                request = urllib.request.Request(
                    url, data=body, headers=headers, method="POST"
                )
                with urllib.request.urlopen(request, timeout=TRANSLATE_TIMEOUT) as response:
                    raw = response.read()
                data = json.loads(raw.decode("utf-8"))
                translated = self._parse_translation(data)
                if translated.strip():
                    return translated
                last_error = "Google 翻译返回内容为空"
            except urllib.error.HTTPError as exc:
                last_error = f"Google 翻译请求失败（HTTP {exc.code}）"
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                reason = getattr(exc, "reason", None) or exc
                last_error = f"Google 翻译请求失败：{reason}"
            except (UnicodeDecodeError, json.JSONDecodeError, ValueError):
                last_error = "Google 翻译返回内容无法解析"
            if attempt + 1 < TRANSLATE_ATTEMPTS:
                time.sleep(TRANSLATE_BACKOFF * (attempt + 1))
        raise TranslationError(last_error)

    @staticmethod
    def _batches(texts: list[str]) -> list[list[str]]:
        batches: list[list[str]] = []
        current: list[str] = []
        current_chars = 0
        for text in texts:
            extra = len(text) + (1 if current else 0)
            if current and (
                len(current) >= TRANSLATE_BATCH_TEXTS
                or current_chars + extra > TRANSLATE_BATCH_CHARS
            ):
                batches.append(current)
                current = []
                current_chars = 0
                extra = len(text)
            current.append(text)
            current_chars += extra
        if current:
            batches.append(current)
        return batches

    def _translate_batch(self, texts: list[str]) -> tuple[dict[str, str], Optional[str]]:
        expected_lines = sum(len(text.split("\n")) for text in texts)
        try:
            translated = self._request_google("\n".join(texts))
        except TranslationError as exc:
            return {}, str(exc) or "Google 翻译暂时不可用"
        lines = translated.split("\n")
        if len(lines) == expected_lines:
            mapped: dict[str, str] = {}
            offset = 0
            for text in texts:
                count = len(text.split("\n"))
                value = "\n".join(lines[offset:offset + count])
                offset += count
                if value.strip():
                    mapped[text] = value
            return mapped, None
        # 返回行数与发送时不一致时，逐条重试，保证每条标题仍能对应自己的译文。
        mapped = {}
        failed = 0
        for text in texts:
            try:
                value = self._request_google(text)
            except TranslationError:
                failed += 1
                continue
            if value.strip():
                mapped[text] = value
        error = "Google 翻译按标题回退失败" if failed else None
        return mapped, error

    def translate(self, texts: list[str]) -> dict[str, Any]:
        unique: list[str] = []
        seen: set[str] = set()
        for value in texts:
            if not isinstance(value, str) or value in seen:
                continue
            seen.add(value)
            if self.needs_translation(value):
                unique.append(value)
        self._load_cache()
        with self._fetch_lock:
            with self._lock:
                missing = [text for text in unique if text not in self._cache]
                translations = {
                    text: self._cache[text]
                    for text in unique
                    if text in self._cache
                }
            error = ""
            if missing:
                fetched: dict[str, str] = {}
                for batch in self._batches(missing):
                    mapped, batch_error = self._translate_batch(batch)
                    if batch_error and not error:
                        error = batch_error
                    fetched.update(mapped)
                if fetched:
                    with self._lock:
                        self._cache.update(fetched)
                        self._save_cache_locked()
                    translations.update(fetched)
            result: dict[str, Any] = {"translations": translations}
            if error:
                result["error"] = error
            return result


class AnimeOrganizer:
    """把 /media/download/成人动漫 硬链接到 /media/cartoon，保留相对目录树。"""

    def __init__(self, source: Path, target: Path) -> None:
        self.source = Path(source)
        self.target = Path(target)
        self._lock = threading.RLock()

    def _scan_files(self) -> list[tuple[str, Path, int]]:
        files: list[tuple[str, Path, int]] = []
        if not self.source.is_dir():
            return files
        for current, dirnames, filenames in os.walk(self.source, topdown=True, followlinks=False):
            dirnames[:] = sorted(
                (name for name in dirnames if not os.path.islink(os.path.join(current, name))),
                key=_natural_key,
            )
            for name in sorted(filenames, key=_natural_key):
                path = Path(current) / name
                try:
                    file_stat = path.lstat()
                except OSError:
                    continue
                if not stat_module.S_ISREG(file_stat.st_mode):
                    continue
                try:
                    relative = path.relative_to(self.source).as_posix()
                except ValueError:
                    continue
                files.append((relative, path, int(file_stat.st_size)))
        files.sort(key=lambda entry: _natural_path_key(entry[0]))
        return files

    @staticmethod
    def _included(relative: str) -> bool:
        """只入库视频与字幕；预览 / 测试 / 图片等旧输出由清理流程移除。"""
        extension = Path(relative).suffix.lower()
        if extension not in VIDEO_EXTS and extension not in SUBTITLE_EXTS:
            return False
        return not is_ignored_anime_path(relative)

    def _prune_empty_target_dirs(self, directory: Path) -> None:
        """删除空的库内目录，止于目标根目录（保留目标根自身）。"""
        try:
            root_resolved = self.target.resolve()
        except OSError:
            return
        current = directory
        while True:
            try:
                current_resolved = current.resolve(strict=True)
            except OSError:
                return
            if current_resolved == root_resolved or not _is_within(current_resolved, root_resolved):
                return
            try:
                current.rmdir()
            except OSError:
                return
            current = current.parent

    def _target_available(self) -> bool:
        if self.target.exists() or self.target.is_symlink():
            try:
                return self.target.is_dir() and not self.target.is_symlink() and os.access(self.target, os.W_OK)
            except OSError:
                return False
        return self.target.parent.is_dir() and os.access(self.target.parent, os.W_OK)

    def available(self) -> bool:
        return self.source.is_dir() and self._target_available()

    def plan(self) -> dict[str, Any]:
        with self._lock:
            files = self._scan_files()
            grouped: dict[str, list[dict[str, Any]]] = {}
            summary = {
                "files": 0, "new": 0, "exists": 0, "conflicts": 0,
                "bytes": 0, "video_count": 0, "ignored": 0, "removed": 0,
            }
            for relative, source_path, size in files:
                if not self._included(relative):
                    summary["ignored"] += 1
                    try:
                        target_path = _safe_target_path(self.target, relative)
                    except OSError:
                        continue
                    if (
                        target_path != source_path
                        and _hardlink_status(source_path, target_path) == "exists"
                    ):
                        summary["removed"] += 1
                    continue
                try:
                    target_path = _safe_target_path(self.target, relative)
                    status = _hardlink_status(source_path, target_path)
                except OSError:
                    target_path = self.target.joinpath(*PurePosixPath(relative).parts)
                    status = "conflict"
                parts = PurePosixPath(relative).parts
                series = parts[0] if len(parts) > 1 else ""
                extension = Path(relative).suffix.lower()
                entry = {
                    "source": str(source_path),
                    "target": str(target_path),
                    "size": size,
                    "status": status,
                }
                grouped.setdefault(series, []).append(entry)
                summary["files"] += 1
                summary["conflicts" if status == "conflict" else status] += 1
                summary["bytes"] += size
                if extension in VIDEO_EXTS:
                    summary["video_count"] += 1
            groups: list[dict[str, Any]] = []
            for series in sorted(grouped, key=_natural_key):
                entries = grouped[series]
                entries.sort(key=lambda entry: _natural_path_key(entry["target"]))
                groups.append({
                    "series": series,
                    "files": entries,
                    "video_count": sum(
                        1 for entry in entries
                        if Path(entry["source"]).suffix.lower() in VIDEO_EXTS
                    ),
                    "total_bytes": sum(int(entry.get("size") or 0) for entry in entries),
                })
            return {
                "kind": "anime",
                "source": str(self.source),
                "target": str(self.target),
                "available": self.available(),
                "groups": groups,
                "summary": summary,
            }

    def execute(self) -> dict[str, Any]:
        with self._lock:
            if not self.source.is_dir():
                raise ApiError(409, f"动漫下载目录不可用：{self.source}")
            if not self._target_available():
                raise ApiError(409, f"动漫媒体库目录不可用：{self.target}")
            files = self._scan_files()
            linked = 0
            skipped = 0
            removed = 0
            conflicts: list[str] = []
            errors: list[str] = []
            for relative, source_path, _size in files:
                try:
                    target_path = _safe_target_path(self.target, relative)
                except OSError as exc:
                    errors.append(f"{self.target / relative}：{exc.strerror or exc}")
                    continue
                if not self._included(relative):
                    # 只移除仍与源文件同 inode 的旧硬链接；不同文件绝不删除。
                    if (
                        target_path != source_path
                        and _hardlink_status(source_path, target_path) == "exists"
                    ):
                        try:
                            target_path.unlink()
                        except OSError as exc:
                            errors.append(f"{target_path}：{exc.strerror or exc}")
                        else:
                            removed += 1
                            self._prune_empty_target_dirs(target_path.parent)
                    continue
                status = _hardlink_status(source_path, target_path)
                if status == "exists":
                    skipped += 1
                    continue
                if status == "conflict":
                    conflicts.append(str(target_path))
                    continue
                try:
                    _ensure_target_parent(self.target, target_path)
                    os.link(source_path, target_path)
                except FileExistsError:
                    if _hardlink_status(source_path, target_path) == "exists":
                        skipped += 1
                    else:
                        conflicts.append(str(target_path))
                except OSError as exc:
                    errors.append(f"{target_path}：{exc.strerror or exc}")
                else:
                    linked += 1
            return {
                "ok": True,
                "kind": "anime",
                "linked": linked,
                "skipped": skipped,
                "removed": removed,
                "conflicts": conflicts,
                "errors": errors,
            }


class MangaOrganizer:
    """把 /media/download/成人漫画 整理到 /media/comics。"""

    def __init__(self, source: Path, target: Path) -> None:
        self.source = Path(source)
        self.target = Path(target)
        self._lock = threading.RLock()
        self.pdfinfo = shutil.which("pdfinfo")
        self._crc_cache: dict[tuple[str, int, int], int] = {}

    def _target_available(self) -> bool:
        if self.target.exists() or self.target.is_symlink():
            try:
                return self.target.is_dir() and not self.target.is_symlink() and os.access(self.target, os.W_OK)
            except OSError:
                return False
        return self.target.parent.is_dir() and os.access(self.target.parent, os.W_OK)

    def available(self) -> bool:
        return self.source.is_dir() and self._target_available()

    def _scan_source(self) -> list[dict[str, Any]]:
        entries: list[dict[str, Any]] = []
        if not self.source.is_dir():
            return entries
        for current, dirnames, filenames in os.walk(self.source, topdown=True, followlinks=False):
            dirnames[:] = sorted(
                (name for name in dirnames if not os.path.islink(os.path.join(current, name))),
                key=_natural_key,
            )
            for name in sorted(filenames, key=_natural_key):
                path = Path(current) / name
                try:
                    file_stat = path.lstat()
                except OSError:
                    continue
                if not stat_module.S_ISREG(file_stat.st_mode):
                    continue
                extension = path.suffix.lower()
                if extension in MANGA_ARCHIVE_EXTS:
                    kind = "zip"
                elif extension == PDF_EXT:
                    kind = "pdf"
                elif extension in IMAGE_EXTS:
                    kind = "images"
                else:
                    continue
                try:
                    relative = path.relative_to(self.source).as_posix()
                except ValueError:
                    continue
                entries.append({
                    "relative": relative,
                    "path": path,
                    "size": int(file_stat.st_size),
                    "mtime_ns": int(file_stat.st_mtime_ns),
                    "kind": kind,
                })
        entries.sort(key=lambda entry: _natural_path_key(entry["relative"]))
        return entries

    def source_entries(self) -> list[dict[str, Any]]:
        return self._scan_source()

    def _zip_target_paths(self, relative: str) -> tuple[Optional[Path], Optional[Path], Path]:
        relative_path = PurePosixPath(relative)
        parent_text = relative_path.parent.as_posix()
        stem = relative_path.stem or relative_path.name
        chapter_relative = f"{parent_text}/{stem}" if parent_text not in ("", ".") else stem
        fallback = self.target / chapter_relative
        try:
            return (
                _safe_target_path(self.target, f"{MANGA_ARCHIVE_DIR_NAME}/{relative}"),
                _safe_target_path(self.target, chapter_relative),
                fallback,
            )
        except OSError:
            return None, None, fallback

    def _pending_source_items(self, source_items: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """只挑出目标库中尚未完成的源文件，避免自动整理反复扫描已有漫画。"""
        pending: list[dict[str, Any]] = []
        for source_item in source_items:
            relative = source_item["relative"]
            source_path = source_item["path"]
            kind = source_item["kind"]
            try:
                current_stat = source_path.stat()
            except OSError:
                # 稳定快照之后文件被移走，等下一轮重新扫描。
                continue
            if (
                int(current_stat.st_size) != int(source_item.get("size") or 0)
                or (
                    source_item.get("mtime_ns") is not None
                    and int(current_stat.st_mtime_ns) != int(source_item["mtime_ns"])
                )
            ):
                # 文件仍在写入，先不处理；文件签名变化会让下一轮重新等待稳定。
                continue
            if kind in ("images", "pdf"):
                try:
                    target_path = _safe_target_path(self.target, relative)
                    status = _hardlink_status(source_path, target_path)
                except OSError:
                    pending.append(source_item)
                    continue
                if status != "exists":
                    pending.append(source_item)
                continue
            archive_target, chapter_target, _fallback = self._zip_target_paths(relative)
            if archive_target is None or chapter_target is None:
                pending.append(source_item)
                continue
            try:
                archive_status = _hardlink_status(source_path, archive_target)
                chapter_ready = chapter_target.is_dir() and not chapter_target.is_symlink()
            except OSError:
                pending.append(source_item)
                continue
            if archive_status != "exists" or not chapter_ready:
                pending.append(source_item)
        return pending

    @staticmethod
    def _zip_entries(
        path: Path,
    ) -> tuple[list[zipfile.ZipInfo], list[zipfile.ZipInfo], Optional[str]]:
        images: list[zipfile.ZipInfo] = []
        pdfs: list[zipfile.ZipInfo] = []
        error: Optional[str] = None
        try:
            with zipfile.ZipFile(path) as archive:
                for info in archive.infolist():
                    name = info.filename.replace("\\", "/")
                    if not name or name.endswith("/") or info.is_dir():
                        continue
                    parts = PurePosixPath(name).parts
                    if any(part.startswith(".") or part == "__MACOSX" for part in parts):
                        continue
                    extension = PurePosixPath(name).suffix.lower()
                    if extension in IMAGE_EXTS:
                        images.append(info)
                    elif extension == PDF_EXT:
                        pdfs.append(info)
        except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
            error = str(exc) or "无法读取压缩包"
        images.sort(key=lambda info: _natural_path_key(info.filename))
        pdfs.sort(key=lambda info: _natural_path_key(info.filename))
        return images, pdfs, error

    @staticmethod
    def _zip_page_specs(
        images: list[zipfile.ZipInfo],
        pdfs: list[zipfile.ZipInfo],
    ) -> list[dict[str, Any]]:
        entries = images if images else pdfs
        specs: list[dict[str, Any]] = []
        for index, info in enumerate(entries, start=1):
            name = info.filename.replace("\\", "/")
            entry_path = PurePosixPath(name)
            extension = entry_path.suffix.lower()
            safe_stem = _safe_filename_part(entry_path.stem, "page")
            prefix = "page" if images else "document"
            specs.append({
                "name": f"{prefix}_{index:04d}_{safe_stem}{extension}",
                "entry": info,
                "size": int(info.file_size or 0),
                "crc": int(info.CRC or 0),
            })
        return specs

    def _file_crc32(self, path: Path, path_stat: os.stat_result) -> int:
        key = (str(path), int(path_stat.st_mtime_ns), int(path_stat.st_size))
        cached = self._crc_cache.get(key)
        if cached is not None:
            return cached
        value = -1
        try:
            crc = 0
            with open(path, "rb") as handle:
                while True:
                    chunk = handle.read(1024 * 1024)
                    if not chunk:
                        break
                    crc = zlib.crc32(chunk, crc)
            value = int(crc)
        except OSError:
            value = -1
        self._crc_cache[key] = value
        return value

    def _page_matches_spec(
        self,
        path: Path,
        path_stat: os.stat_result,
        spec: dict[str, Any],
        *,
        verify_crc: bool = True,
    ) -> bool:
        if path_stat.st_size != int(spec.get("size") or 0):
            return False
        if not verify_crc:
            return True
        return self._file_crc32(path, path_stat) == int(spec.get("crc") or 0)

    def _plan_items(
        self,
        source_items: Optional[list[dict[str, Any]]] = None,
    ) -> list[dict[str, Any]]:
        planned: list[dict[str, Any]] = []
        for source_item in (source_items if source_items is not None else self._scan_source()):
            relative = source_item["relative"]
            source_path = source_item["path"]
            kind = source_item["kind"]
            if kind in ("images", "pdf"):
                try:
                    target_path = _safe_target_path(self.target, relative)
                    status = _hardlink_status(source_path, target_path)
                except OSError:
                    target_path = self.target.joinpath(*PurePosixPath(relative).parts)
                    status = "conflict"
                pages = 1 if kind == "images" else _pdf_page_count(self.pdfinfo, source_path)
                planned.append({
                    "source": str(source_path),
                    "target": str(target_path),
                    "kind": kind,
                    "status": status,
                    "pages": pages,
                    "_src_path": source_path,
                    "_target_path": target_path,
                    "_conflict_targets": [str(target_path)] if status == "conflict" else [],
                })
                continue
            archive_target, chapter_target, chapter_fallback = self._zip_target_paths(relative)
            if archive_target is None or chapter_target is None:
                planned.append({
                    "source": str(source_path),
                    "target": str(chapter_fallback),
                    "kind": "zip",
                    "status": "conflict",
                    "pages": 0,
                    "_src_path": source_path,
                    "_archive_target": None,
                    "_chapter_target": None,
                    "_page_specs": [],
                    "_zip_error": "目标路径不可用",
                    "_conflict_targets": [str(chapter_fallback)],
                })
                continue
            images, pdfs, zip_error = self._zip_entries(source_path)
            page_specs = self._zip_page_specs(images, pdfs)
            conflicts: list[str] = []
            archive_status = _hardlink_status(source_path, archive_target)
            if archive_status == "conflict":
                conflicts.append(str(archive_target))
            # 目标包已经是源包的硬链接，说明页面此前由同一压缩包解出；
            # 只比大小、不再逐页读完整文件算 CRC。完整 CRC 会把几千本漫画的
            # 扫描拖到数分钟甚至超时，而硬链接本身已经能证明来源一致。
            trusted_pages = archive_status == "exists"
            page_targets_all_exist = True
            if page_specs:
                if chapter_target.exists() or chapter_target.is_symlink():
                    try:
                        chapter_stat = chapter_target.lstat()
                    except OSError:
                        chapter_stat = None
                    if (
                        chapter_stat is None
                        or stat_module.S_ISLNK(chapter_stat.st_mode)
                        or not stat_module.S_ISDIR(chapter_stat.st_mode)
                    ):
                        conflicts.append(str(chapter_target))
                for spec in page_specs:
                    page_target = chapter_target / spec["name"]
                    if not os.path.lexists(str(page_target)):
                        page_targets_all_exist = False
                        continue
                    try:
                        page_stat = page_target.lstat()
                    except OSError:
                        conflicts.append(str(page_target))
                        page_targets_all_exist = False
                        continue
                    if (
                        stat_module.S_ISLNK(page_stat.st_mode)
                        or not stat_module.S_ISREG(page_stat.st_mode)
                        or not self._page_matches_spec(
                            page_target,
                            page_stat,
                            spec,
                            verify_crc=not trusted_pages,
                        )
                    ):
                        conflicts.append(str(page_target))
                        page_targets_all_exist = False
            if conflicts:
                status = "conflict"
            elif archive_status == "exists" and page_targets_all_exist:
                status = "exists"
            else:
                status = "new"
            item = {
                "source": str(source_path),
                "target": str(chapter_target),
                "kind": "zip",
                "status": status,
                "pages": len(page_specs),
                "_src_path": source_path,
                "_archive_target": archive_target,
                "_chapter_target": chapter_target,
                "_zip_error": zip_error,
                "_conflict_targets": conflicts,
            }
            # 已存在或冲突的条目不会解压页面，及时释放数千个 ZipInfo，
            # 避免大库预览占用大量内存。
            if status == "new":
                item["_page_specs"] = page_specs
            planned.append(item)
        return planned

    @staticmethod
    def _public_item(item: dict[str, Any]) -> dict[str, Any]:
        return {
            "source": item["source"],
            "target": item["target"],
            "kind": item["kind"],
            "status": item["status"],
            "pages": int(item.get("pages") or 0),
        }

    def plan(self) -> dict[str, Any]:
        with self._lock:
            items = self._plan_items()
            summary = {
                "items": len(items),
                "new": sum(1 for item in items if item["status"] == "new"),
                "exists": sum(1 for item in items if item["status"] == "exists"),
                "conflicts": sum(1 for item in items if item["status"] == "conflict"),
                "pages": sum(int(item.get("pages") or 0) for item in items),
            }
            return {
                "kind": "manga",
                "source": str(self.source),
                "target": str(self.target),
                "available": self.available(),
                "items": [self._public_item(item) for item in items],
                "summary": summary,
            }

    @staticmethod
    def _write_new_file(target: Path, source_handle: Any) -> None:
        temp_path = target.parent / (
            f".lvideo-extract-{os.getpid()}-{threading.get_ident()}-{secrets.token_hex(6)}"
        )
        try:
            with open(temp_path, "xb") as output:
                shutil.copyfileobj(source_handle, output, length=1024 * 1024)
                output.flush()
                try:
                    os.fsync(output.fileno())
                except OSError:
                    pass
            os.link(temp_path, target)
        finally:
            try:
                temp_path.unlink()
            except OSError:
                pass

    def execute(
        self,
        *,
        auto: bool = False,
        source_entries: Optional[list[dict[str, Any]]] = None,
    ) -> dict[str, Any]:
        with self._lock:
            if not self.source.is_dir():
                raise ApiError(409, f"漫画下载目录不可用：{self.source}")
            if not self._target_available():
                raise ApiError(409, f"漫画媒体库目录不可用：{self.target}")
            if auto:
                entries = source_entries if source_entries is not None else self._scan_source()
                pending = self._pending_source_items(entries)
                items = self._plan_items(pending) if pending else []
            else:
                items = self._plan_items()
            linked = 0
            extracted = 0
            skipped = 0
            conflicts: list[str] = []
            errors: list[str] = []
            for item in items:
                status = item.get("status")
                if status == "exists":
                    if item.get("_zip_error"):
                        errors.append(f"{item['source']}：{item['_zip_error']}")
                    skipped += 1
                    continue
                if status == "conflict":
                    conflicts.extend(item.get("_conflict_targets") or [item["target"]])
                    continue
                source_path = item["_src_path"]
                kind = item["kind"]
                if kind in ("images", "pdf"):
                    target_path = item["_target_path"]
                    current = _hardlink_status(source_path, target_path)
                    if current == "exists":
                        continue
                    if current == "conflict":
                        conflicts.append(str(target_path))
                        continue
                    try:
                        _ensure_target_parent(self.target, target_path)
                        os.link(source_path, target_path)
                    except FileExistsError:
                        if _hardlink_status(source_path, target_path) == "exists":
                            continue
                        conflicts.append(str(target_path))
                    except OSError as exc:
                        errors.append(f"{target_path}：{exc.strerror or exc}")
                    else:
                        linked += 1
                    continue
                archive_target = item.get("_archive_target")
                chapter_target = item.get("_chapter_target")
                if archive_target is not None:
                    archive_status = _hardlink_status(source_path, archive_target)
                    if archive_status == "conflict":
                        conflicts.append(str(archive_target))
                    elif archive_status == "new":
                        try:
                            _ensure_target_parent(self.target, archive_target)
                            os.link(source_path, archive_target)
                        except FileExistsError:
                            if _hardlink_status(source_path, archive_target) != "exists":
                                conflicts.append(str(archive_target))
                        except OSError as exc:
                            errors.append(f"{archive_target}：{exc.strerror or exc}")
                        else:
                            linked += 1
                if item.get("_zip_error"):
                    errors.append(f"{source_path}：{item['_zip_error']}")
                    continue
                page_specs = item.get("_page_specs") or []
                if not page_specs or chapter_target is None:
                    continue
                try:
                    _ensure_target_directory(self.target, chapter_target)
                except OSError as exc:
                    errors.append(f"{chapter_target}：{exc.strerror or exc}")
                    continue
                try:
                    with zipfile.ZipFile(source_path) as archive:
                        for spec in page_specs:
                            page_target = chapter_target / spec["name"]
                            if os.path.lexists(str(page_target)):
                                try:
                                    page_stat = page_target.lstat()
                                except OSError:
                                    conflicts.append(str(page_target))
                                    continue
                                if (
                                    stat_module.S_ISLNK(page_stat.st_mode)
                                    or not stat_module.S_ISREG(page_stat.st_mode)
                                    or not self._page_matches_spec(page_target, page_stat, spec)
                                ):
                                    conflicts.append(str(page_target))
                                continue
                            try:
                                with archive.open(spec["entry"], "r") as source_handle:
                                    self._write_new_file(page_target, source_handle)
                            except FileExistsError:
                                conflicts.append(str(page_target))
                            except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                                errors.append(
                                    f"{page_target}：{getattr(exc, 'strerror', None) or exc}"
                                )
                            else:
                                extracted += 1
                except (OSError, zipfile.BadZipFile, RuntimeError) as exc:
                    errors.append(f"{source_path}：{getattr(exc, 'strerror', None) or exc}")
            return {
                "ok": True,
                "kind": "manga",
                "linked": linked,
                "extracted": extracted,
                "skipped": skipped,
                "conflicts": conflicts,
                "errors": errors,
            }


class MangaAutoIngest:
    """监听漫画下载目录，写入稳定后自动执行硬链接和解压。"""

    def __init__(
        self,
        organizer: MangaOrganizer,
        import_callback: Callable[[list[dict[str, Any]]], Optional[dict[str, Any]]],
        *,
        interval: float = 15.0,
        stable_seconds: float = 20.0,
        retry_seconds: float = 60.0,
    ) -> None:
        self.organizer = organizer
        self.import_callback = import_callback
        self.interval = max(0.5, float(interval))
        self.stable_seconds = max(0.0, float(stable_seconds))
        self.retry_seconds = max(0.5, float(retry_seconds))
        self._state_lock = threading.Lock()
        self._run_lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._signature = ""
        self._signature_since: Optional[float] = None
        self._processed_signature = ""
        self._next_attempt_at = 0.0
        self._last_check: Optional[float] = None
        self._last_run: Optional[float] = None
        self._last_import: Optional[float] = None
        self._last_result: Optional[dict[str, Any]] = None
        self._last_error: Optional[str] = None

    def _scan(self) -> tuple[list[dict[str, Any]], str]:
        entries = self.organizer.source_entries()
        digest = hashlib.sha256()
        for entry in entries:
            digest.update((
                f"{entry['relative']}\0{entry['kind']}\0{entry['size']}\0"
                f"{entry.get('mtime_ns', 0)}\n"
            ).encode("utf-8", "surrogateescape"))
        return entries, digest.hexdigest()

    @staticmethod
    def _summary(result: dict[str, Any]) -> dict[str, Any]:
        errors = [str(item) for item in (result.get("errors") or [])]
        conflicts = [str(item) for item in (result.get("conflicts") or [])]
        return {
            "ok": bool(result.get("ok")),
            "linked": int(result.get("linked") or 0),
            "extracted": int(result.get("extracted") or 0),
            "skipped": int(result.get("skipped") or 0),
            "conflicts": len(conflicts),
            "errors": len(errors),
            "conflict_samples": conflicts[:3],
            "error_samples": errors[:3],
        }

    def run_once(self, now: Optional[float] = None) -> Optional[dict[str, Any]]:
        if not self._run_lock.acquire(blocking=False):
            return None
        try:
            current = time.monotonic() if now is None else float(now)
            epoch = _now()
            if not self.organizer.source.is_dir():
                with self._state_lock:
                    self._signature = ""
                    self._signature_since = None
                    self._last_check = epoch
                return None
            entries, signature = self._scan()
            with self._state_lock:
                self._last_check = epoch
                if signature != self._signature:
                    self._signature = signature
                    self._signature_since = current
                    return None
                if signature == self._processed_signature:
                    return None
                if self._signature_since is None:
                    self._signature_since = current
                    return None
                if current - self._signature_since < self.stable_seconds:
                    return None
                if current < self._next_attempt_at:
                    return None
                if not self.organizer.available():
                    self._last_error = "漫画下载目录或漫画库目录不可用"
                    self._next_attempt_at = current + self.retry_seconds
                    return None
            try:
                result = self.import_callback(entries)
            except Exception as exc:
                with self._state_lock:
                    self._last_error = str(exc) or exc.__class__.__name__
                    self._next_attempt_at = current + self.retry_seconds
                _log("漫画自动入库失败：\n" + traceback.format_exc())
                return None
            if result is None:
                # 手动整理正在占用任务锁，稍后重试，不把这一批标记为已处理。
                with self._state_lock:
                    self._next_attempt_at = current + self.interval
                return None
            summary = self._summary(result)
            with self._state_lock:
                self._processed_signature = signature
                self._last_run = epoch
                if summary["linked"] or summary["extracted"]:
                    self._last_import = epoch
                self._last_result = summary
                self._last_error = None
                self._next_attempt_at = current + self.interval
            if any((
                summary["linked"],
                summary["extracted"],
                summary["conflicts"],
                summary["errors"],
            )):
                _log(
                    "漫画自动入库：新增硬链接 {linked}，解压 {extracted} 页，"
                    "跳过 {skipped}，冲突 {conflicts}，错误 {errors}".format(**summary)
                )
            return result
        finally:
            self._run_lock.release()

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                self.run_once()
            except Exception:
                _log("漫画自动入库检查异常：\n" + traceback.format_exc())
            if self._stop.wait(self.interval):
                break

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop.clear()
        self._thread = threading.Thread(
            target=self._loop,
            name="lvideo-manga-auto",
            daemon=True,
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        thread = self._thread
        if thread is not None:
            thread.join(timeout=5.0)
            self._thread = None

    def status(self) -> dict[str, Any]:
        with self._state_lock:
            return {
                "enabled": True,
                "running": bool(self._thread and self._thread.is_alive()),
                "source": str(self.organizer.source),
                "target": str(self.organizer.target),
                "available": self.organizer.available(),
                "interval": self.interval,
                "stable_seconds": self.stable_seconds,
                "last_check": self._last_check,
                "last_run": self._last_run,
                "last_import": self._last_import,
                "last_result": dict(self._last_result) if self._last_result else None,
                "last_error": self._last_error,
            }


# ---------------------------------------------------------------------------
# 应用与 HTTP 服务
# ---------------------------------------------------------------------------

class UpdateError(Exception):
    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


@dataclass
class UpdateResult:
    updated: bool
    up_to_date: bool
    revision: str
    changed: list[str] = field(default_factory=list)
    message: str = ""

    def public(self) -> dict[str, Any]:
        return {
            "updated": self.updated,
            "up_to_date": self.up_to_date,
            "revision": self.revision,
            "changed": list(self.changed),
            "message": self.message,
        }


class CodeUpdater:
    """从 GitHub 拉取代码并替换运行中的 server.py / static。

    只更新代码文件；Dockerfile、镜像内的系统依赖和 ffmpeg 仍需通过
    `docker compose up -d --build` 重建。
    """

    MAX_ARCHIVE_BYTES = 50 * 1024 * 1024
    MAX_UNCOMPRESSED_BYTES = 100 * 1024 * 1024

    def __init__(
        self,
        app_dir: Path,
        repo: str,
        ref: str,
        github_token: Optional[str],
        api_base: str,
    ) -> None:
        self.app_dir = Path(app_dir).resolve()
        self.repo = (repo or "").strip().strip("/")
        self.ref = (ref or "main").strip() or "main"
        self.github_token = (github_token or "").strip()
        self.api_base = (api_base or "https://api.github.com").rstrip("/")
        self._lock = threading.Lock()

    def public(self, enabled: bool) -> dict[str, Any]:
        return {
            "enabled": bool(enabled),
            "repo": self.repo,
            "ref": self.ref,
            "writable": os.access(self.app_dir, os.W_OK),
            "github_token_configured": bool(self.github_token),
        }

    def update(self) -> UpdateResult:
        if not self._lock.acquire(blocking=False):
            raise UpdateError(409, "正在更新，请稍候")
        try:
            revision, archive_url = self._latest_commit()
            archive = self._request(archive_url, self.MAX_ARCHIVE_BYTES)
            return self._apply_archive(archive, revision)
        finally:
            self._lock.release()

    def _request(self, url: str, limit: int) -> bytes:
        headers = {
            "Accept": "application/vnd.github+json",
            "User-Agent": f"L-VIDEO/{APP_VERSION}",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if self.github_token:
            headers["Authorization"] = f"Bearer {self.github_token}"
        request = urllib.request.Request(url, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=45) as response:
                declared = _safe_int(response.headers.get("Content-Length")) or 0
                if declared > limit:
                    raise UpdateError(413, "更新数据过大")
                chunks: list[bytes] = []
                total = 0
                while True:
                    chunk = response.read(64 * 1024)
                    if not chunk:
                        break
                    total += len(chunk)
                    if total > limit:
                        raise UpdateError(413, "更新数据过大")
                    chunks.append(chunk)
                return b"".join(chunks)
        except UpdateError:
            raise
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read(4096).decode("utf-8", "replace")
                parsed = json.loads(detail)
                if isinstance(parsed, dict):
                    detail = str(parsed.get("message") or detail)
            except Exception:
                pass
            message = f"GitHub 返回 HTTP {exc.code}"
            if detail:
                message += f"：{detail[:180]}"
            if exc.code in (401, 403):
                message += "（请检查 LVIDEO_GITHUB_TOKEN 权限）"
            elif exc.code == 404:
                message += "（请确认仓库/分支名；私有仓库还需只读 token）"
            elif exc.code == 429:
                message += "（请求过于频繁，请稍后再试）"
            raise UpdateError(502, message) from exc
        except urllib.error.URLError as exc:
            raise UpdateError(502, f"无法连接 GitHub：{exc.reason}") from exc
        except (TimeoutError, OSError) as exc:
            raise UpdateError(502, f"无法连接 GitHub：{exc}") from exc
        except Exception as exc:
            raise UpdateError(502, f"下载更新失败：{exc}") from exc

    def _latest_commit(self) -> tuple[str, str]:
        repo = urllib.parse.quote(self.repo, safe="/")
        ref = urllib.parse.quote(self.ref, safe="")
        url = f"{self.api_base}/repos/{repo}/commits/{ref}"
        raw = self._request(url, 4 * 1024 * 1024)
        try:
            payload = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise UpdateError(502, "GitHub 返回的版本信息无法解析") from exc
        if not isinstance(payload, dict):
            raise UpdateError(502, "GitHub 返回的版本信息无法解析")
        revision = str(payload.get("sha") or "").strip()
        if not revision:
            raise UpdateError(502, "GitHub 未返回提交版本")
        archive_url = str(payload.get("zipball_url") or "").strip()
        if not archive_url:
            archive_url = (
                f"{self.api_base}/repos/{repo}/zipball/"
                f"{urllib.parse.quote(revision, safe='')}"
            )
        if not archive_url.startswith(("http://", "https://")):
            raise UpdateError(502, "GitHub 返回的下载地址无效")
        return revision, archive_url

    @staticmethod
    def _is_managed(rel: str) -> bool:
        if not rel or rel.startswith("/") or "\\" in rel:
            return False
        pure = PurePosixPath(rel)
        parts = pure.parts
        if not parts:
            return False
        if any(
            part in ("", ".", "..", "__pycache__") or part.startswith(".lvideo-update")
            for part in parts
        ):
            return False
        if parts[0] in ("tests", "docs", ".git", ".github"):
            return False
        if parts[0] == "static":
            return True
        return pure.suffix == ".py" and not any(part.startswith(".") for part in parts)

    @staticmethod
    def _collect_managed(root: Path) -> dict[str, Path]:
        files: dict[str, Path] = {}
        if not root.is_dir():
            return files
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            rel = path.relative_to(root).as_posix()
            if not CodeUpdater._is_managed(rel):
                continue
            files[rel] = path
        return files

    @staticmethod
    def _file_digest(path: Path) -> str:
        digest = hashlib.sha256()
        with open(path, "rb") as handle:
            while True:
                chunk = handle.read(128 * 1024)
                if not chunk:
                    break
                digest.update(chunk)
        return digest.hexdigest()

    @classmethod
    def _same_file(cls, left: Path, right: Path) -> bool:
        try:
            if left.stat().st_size != right.stat().st_size:
                return False
            return cls._file_digest(left) == cls._file_digest(right)
        except OSError:
            return False

    def _extract_archive(self, archive: bytes, staging: Path) -> None:
        try:
            zipped = zipfile.ZipFile(io.BytesIO(archive))
        except (zipfile.BadZipFile, OSError) as exc:
            raise UpdateError(502, "更新包无法解析") from exc
        with zipped:
            files = [info for info in zipped.infolist() if not info.is_dir()]
            if not files:
                raise UpdateError(502, "更新包为空")
            roots = set()
            for info in files:
                name = info.filename
                if "\\" in name or "/" not in name:
                    raise UpdateError(502, "更新包路径结构异常")
                roots.add(name.split("/", 1)[0])
            if len(roots) != 1:
                raise UpdateError(502, "更新包目录结构异常")
            prefix = next(iter(roots)) + "/"
            total = 0
            for info in files:
                name = info.filename
                if not name.startswith(prefix):
                    continue
                rel = name[len(prefix):]
                if not self._is_managed(rel):
                    continue
                pure = PurePosixPath(rel)
                target = staging.joinpath(*pure.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                try:
                    with zipped.open(info) as reader, open(target, "wb") as writer:
                        while True:
                            chunk = reader.read(64 * 1024)
                            if not chunk:
                                break
                            total += len(chunk)
                            if total > self.MAX_UNCOMPRESSED_BYTES:
                                raise UpdateError(413, "更新包解压后过大")
                            writer.write(chunk)
                except UpdateError:
                    raise
                except (OSError, RuntimeError, EOFError, NotImplementedError, zipfile.BadZipFile) as exc:
                    raise UpdateError(502, "更新包解压失败") from exc

    def _validate_candidate(self, candidate: dict[str, Path]) -> None:
        required = ("server.py", "static/index.html", "static/app.js", "static/style.css")
        missing = [name for name in required if name not in candidate]
        if missing:
            raise UpdateError(502, "更新包缺少运行文件：" + ", ".join(missing))
        for rel, path in candidate.items():
            if not rel.endswith(".py"):
                continue
            try:
                source = path.read_text(encoding="utf-8")
                compile(source, rel, "exec")
            except (OSError, UnicodeDecodeError, SyntaxError) as exc:
                raise UpdateError(502, f"更新包中的 {rel} 校验失败：{exc}") from exc

    @staticmethod
    def _atomic_write(target: Path, source: Path) -> None:
        temp = target.with_name(target.name + f".lvideo-update-{secrets.token_hex(4)}")
        try:
            with open(source, "rb") as reader, open(temp, "wb") as writer:
                shutil.copyfileobj(reader, writer)
            os.chmod(temp, 0o644)
            os.replace(temp, target)
        finally:
            try:
                temp.unlink()
            except OSError:
                pass

    def _apply_archive(self, archive: bytes, revision: str) -> UpdateResult:
        try:
            staging = Path(tempfile.mkdtemp(prefix=".lvideo-update-", dir=str(self.app_dir)))
        except OSError as exc:
            raise UpdateError(500, f"应用目录不可写：{exc}") from exc
        try:
            self._extract_archive(archive, staging)
            candidate = self._collect_managed(staging)
            self._validate_candidate(candidate)
            current = self._collect_managed(self.app_dir)

            py_candidates = {
                rel: path
                for rel, path in candidate.items()
                if rel.endswith(".py") and not rel.startswith("static/")
            }
            py_changed = [
                rel
                for rel, path in py_candidates.items()
                if rel not in current or not self._same_file(current[rel], path)
            ]
            current_static = {
                rel: path for rel, path in current.items() if rel.startswith("static/")
            }
            candidate_static = {
                rel: path for rel, path in candidate.items() if rel.startswith("static/")
            }
            static_changed = False
            if set(current_static) != set(candidate_static):
                static_changed = True
            else:
                static_changed = any(
                    not self._same_file(current_static[rel], candidate_static[rel])
                    for rel in candidate_static
                )

            if not py_changed and not static_changed:
                return UpdateResult(
                    updated=False,
                    up_to_date=True,
                    revision=revision,
                    changed=[],
                    message="已是最新代码",
                )

            backup = Path(tempfile.mkdtemp(prefix=".lvideo-update-backup-", dir=str(self.app_dir)))
            current_static_dir = self.app_dir / "static"
            replaced_py: list[str] = []
            try:
                if static_changed:
                    if current_static_dir.exists():
                        shutil.move(str(current_static_dir), str(backup / "static"))
                    shutil.move(str(staging / "static"), str(current_static_dir))
                for rel in py_changed:
                    target = self.app_dir / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    backup_path = backup / "py" / rel
                    if target.exists():
                        backup_path.parent.mkdir(parents=True, exist_ok=True)
                        shutil.copy2(target, backup_path)
                    self._atomic_write(target, candidate[rel])
                    replaced_py.append(rel)
            except Exception as exc:
                for rel in reversed(replaced_py):
                    target = self.app_dir / rel
                    backup_path = backup / "py" / rel
                    try:
                        if backup_path.exists():
                            os.replace(backup_path, target)
                        else:
                            target.unlink(missing_ok=True)
                    except OSError:
                        pass
                if static_changed:
                    try:
                        if current_static_dir.exists():
                            if current_static_dir.is_dir() and not current_static_dir.is_symlink():
                                shutil.rmtree(current_static_dir)
                            else:
                                current_static_dir.unlink()
                    except OSError:
                        pass
                    backup_static = backup / "static"
                    if backup_static.exists():
                        try:
                            shutil.move(str(backup_static), str(current_static_dir))
                        except OSError:
                            pass
                shutil.rmtree(backup, ignore_errors=True)
                if isinstance(exc, UpdateError):
                    raise
                raise UpdateError(500, f"写入更新失败：{exc}") from exc
            else:
                shutil.rmtree(backup, ignore_errors=True)
                changed = sorted(py_changed)
                if static_changed:
                    changed.append("static")
                return UpdateResult(
                    updated=True,
                    up_to_date=False,
                    revision=revision,
                    changed=changed,
                    message="已更新，正在重启",
                )
        except UpdateError:
            raise
        except OSError as exc:
            raise UpdateError(500, f"更新代码失败：{exc}") from exc
        finally:
            shutil.rmtree(staging, ignore_errors=True)


class SettingsStore:
    """将 WebUI 中保存的运行期设置写入 /config/settings.json（0600）。

    环境变量只作为首次启动的默认值；一旦 WebUI 保存了设置文件，就以文件为准。
    """

    _STRING_FIELDS = (
        "transmission_url", "transmission_username", "transmission_password",
        "qbittorrent_url", "qbittorrent_username", "qbittorrent_password",
        "mdc_url", "mdc_username", "mdc_password",
    )

    def __init__(self, path: Path, defaults: RuntimeSettings) -> None:
        self.path = Path(path)
        self.defaults = defaults
        self._lock = threading.Lock()
        self._settings = self._load()

    def _load(self) -> RuntimeSettings:
        settings = RuntimeSettings(**{
            "delete_source": bool(self.defaults.delete_source),
            **{name: str(getattr(self.defaults, name) or "") for name in self._STRING_FIELDS},
        })
        try:
            raw = self.path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return settings
        except OSError as exc:
            _log(f"读取设置文件失败，使用环境变量默认值：{exc}")
            return settings
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            _log(f"设置文件不是有效 JSON，使用环境变量默认值：{self.path}")
            return settings
        if not isinstance(data, dict):
            _log(f"设置文件内容格式错误，使用环境变量默认值：{self.path}")
            return settings
        if isinstance(data.get("delete_source"), bool):
            settings.delete_source = data["delete_source"]
        for name in self._STRING_FIELDS:
            value = data.get(name)
            if isinstance(value, str):
                setattr(settings, name, value)
        return settings

    def snapshot(self) -> RuntimeSettings:
        with self._lock:
            return RuntimeSettings(**{
                "delete_source": bool(self._settings.delete_source),
                **{name: str(getattr(self._settings, name) or "") for name in self._STRING_FIELDS},
            })

    def save(self, settings: RuntimeSettings) -> None:
        payload = {
            "version": 1,
            "delete_source": bool(settings.delete_source),
            **{name: str(getattr(settings, name) or "") for name in self._STRING_FIELDS},
        }
        with self._lock:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
                temp_path = self.path.with_name(f".{self.path.name}.{secrets.token_hex(4)}.tmp")
                with open(temp_path, "w", encoding="utf-8") as handle:
                    json.dump(payload, handle, ensure_ascii=False, indent=2)
                    handle.write("\n")
                    handle.flush()
                    os.fsync(handle.fileno())
                os.chmod(temp_path, 0o600)
                os.replace(temp_path, self.path)
            except OSError as exc:
                try:
                    temp_path.unlink(missing_ok=True)
                except (UnboundLocalError, OSError):
                    pass
                raise ApiError(500, f"保存设置失败：{exc.strerror or exc}") from exc
            self._settings = settings


class PlaybackProgressStore:
    """持久化跨客户端共享的播放位置。"""

    def __init__(self, cache_dir: Path) -> None:
        self._path = Path(cache_dir) / "playback.json"
        self._lock = threading.Lock()
        self._items: dict[str, dict[str, Any]] = {}
        self._load()

    def _load(self) -> None:
        try:
            raw = json.loads(self._path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (OSError, ValueError, json.JSONDecodeError) as exc:
            _log(f"播放记录读取失败，将重新开始：{exc}")
            return
        items = raw.get("items") if isinstance(raw, dict) else None
        if not isinstance(items, dict):
            return
        loaded: dict[str, dict[str, Any]] = {}
        for item_id, record in items.items():
            if not isinstance(record, dict):
                continue
            position = _safe_float(record.get("position")) or 0.0
            duration = _safe_float(record.get("duration")) or 0.0
            updated_at = _safe_float(record.get("updated_at")) or 0.0
            loaded[str(item_id)] = {
                "position": max(0.0, position),
                "duration": max(0.0, duration),
                "updated_at": updated_at,
                "finished": bool(record.get("finished")),
            }
        with self._lock:
            self._items = loaded

    def _write_locked(self) -> None:
        payload = {"version": 1, "items": self._items}
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            temp = self._path.with_name(f".{self._path.name}.{secrets.token_hex(6)}.tmp")
            temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
            os.replace(temp, self._path)
        except OSError as exc:
            _log(f"播放记录写入失败：{exc}")

    def all(self) -> dict[str, dict[str, Any]]:
        with self._lock:
            return {key: dict(value) for key, value in self._items.items()}

    def get(self, item_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            record = self._items.get(item_id)
            return dict(record) if record else None

    def update(
        self,
        item_id: str,
        position: float,
        duration: float,
        finished: Optional[bool] = None,
    ) -> dict[str, Any]:
        position = max(0.0, float(position))
        duration = max(0.0, float(duration))
        with self._lock:
            previous = self._items.get(item_id)
            if duration <= 0 and previous:
                duration = float(previous.get("duration") or 0.0)
            if duration > 0:
                position = min(position, duration)
            if finished is None:
                finished = bool(
                    duration > 0
                    and (position / duration >= 0.95 or (duration > 10 and position >= duration - 5.0))
                )
            record = {
                "position": round(position, 3),
                "duration": round(duration, 3),
                "updated_at": round(_now(), 3),
                "finished": bool(finished),
            }
            self._items[item_id] = record
            self._write_locked()
            return dict(record)

    def remove(self, item_id: str) -> None:
        with self._lock:
            if self._items.pop(item_id, None) is not None:
                self._write_locked()

    def prune(self, valid_ids: set[str]) -> None:
        with self._lock:
            stale = [item_id for item_id in self._items if item_id not in valid_ids]
            if not stale:
                return
            for item_id in stale:
                self._items.pop(item_id, None)
            self._write_locked()


def _release_code(text: str) -> str:
    match = re.search(r"(?i)([a-z]{2,10}[-_ ]?\d{2,6})", text or "")
    if not match:
        return ""
    return re.sub(r"[^A-Z0-9]", "", match.group(1).upper())


def _match_transmission_torrents(
    torrents: list[dict[str, Any]],
    target_size: int,
    code: str = "",
) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """按文件字节数找出包含目标视频的 Transmission 种子。

    媒体库里的硬链接和源文件 inode 相同、大小完全一致；Transmission 的 files 字段
    提供每个文件的精确长度。大文件长度基本不会冲突；若多个种子/文件同时匹配，
    再用文件名里的番号做一次消歧，仍不唯一时由调用方中止，避免误删。
    """
    matches: list[tuple[dict[str, Any], list[dict[str, Any]]]] = []
    for torrent in torrents:
        files = [
            item for item in (torrent.get("files") or [])
            if _safe_int(item.get("length")) == target_size
        ]
        if files:
            matches.append((torrent, files))
    if code and len(matches) > 1:
        wanted = re.sub(r"[^A-Z0-9]", "", code.upper())
        narrowed = []
        for torrent, files in matches:
            haystack = " ".join([
                str(torrent.get("name") or ""),
                " ".join(str(item.get("name") or "") for item in files),
            ])
            if wanted in re.sub(r"[^A-Z0-9]", "", haystack.upper()):
                narrowed.append((torrent, files))
        if narrowed:
            matches = narrowed
    return matches


class TransmissionRpc:
    """极简 Transmission JSON-RPC 客户端（删除硬链接对应的种子任务）。"""

    def __init__(self, url: str, username: str, password: str, timeout: float = 20.0) -> None:
        self.url = url
        self.username = username
        self.password = password
        self.timeout = timeout
        self.session_id: Optional[str] = None

    def _post(self, method: str, arguments: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        payload = json.dumps({"method": method, "arguments": arguments or {}}).encode("utf-8")
        headers = {"Content-Type": "application/json", "Accept": "application/json"}
        if self.username or self.password:
            token = base64.b64encode(f"{self.username}:{self.password}".encode("utf-8")).decode("ascii")
            headers["Authorization"] = f"Basic {token}"
        for attempt in range(2):
            request_headers = dict(headers)
            if self.session_id:
                request_headers["X-Transmission-Session-Id"] = self.session_id
            request = urllib.request.Request(self.url, data=payload, headers=request_headers, method="POST")
            try:
                with urllib.request.urlopen(request, timeout=self.timeout) as response:
                    raw = response.read()
            except urllib.error.HTTPError as exc:
                if exc.code == 409 and attempt == 0:
                    session = (exc.headers.get("X-Transmission-Session-Id") or "").strip()
                    if session:
                        self.session_id = session
                        continue
                if exc.code in (401, 403):
                    raise ApiError(502, "Transmission RPC 认证失败，请检查 LVIDEO_TRANSMISSION_USERNAME / PASSWORD") from exc
                raise ApiError(502, f"Transmission RPC 返回 HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise ApiError(502, f"无法连接 Transmission RPC：{exc}") from exc
            try:
                data = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ApiError(502, "Transmission RPC 返回内容无法解析") from exc
            if not isinstance(data, dict) or data.get("result") != "success":
                message = data.get("result") if isinstance(data, dict) else "未知错误"
                raise ApiError(502, f"Transmission RPC 操作失败：{message}")
            return data
        raise ApiError(502, "Transmission RPC 会话初始化失败")

    def list_torrents(self) -> list[dict[str, Any]]:
        data = self._post("torrent-get", {"fields": ["id", "name", "files", "downloadDir", "hashString"]})
        torrents = ((data.get("arguments") or {}).get("torrents") or [])
        return torrents if isinstance(torrents, list) else []

    def remove(self, ids: list[int], delete_data: bool = True) -> None:
        self._post("torrent-remove", {"ids": ids, "delete-local-data": bool(delete_data)})


class QBittorrentRpc:
    """极简 qBittorrent WebAPI 客户端。

    qB 的 IP 白名单/本地免认证通常允许来自局域网和 Docker 网段的请求；只有收到
    401/403 时才尝试用配置的账号密码登录。删除种子时使用 deleteFiles=true。
    """

    def __init__(self, url: str, username: str, password: str, timeout: float = 20.0) -> None:
        base = (url or "").strip().rstrip("/")
        if base.endswith("/api/v2"):
            base = base[:-len("/api/v2")].rstrip("/")
        self.base = base
        self.username = username
        self.password = password
        self.timeout = timeout
        self._logged_in = False
        self._cookie_jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._cookie_jar)
        )

    def _request_headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "Referer": self.base + "/",
            "Origin": self.base,
        }

    def _login(self) -> None:
        if self._logged_in:
            return
        if not self.username or not self.password:
            raise ApiError(
                502,
                "qBittorrent 需要登录，请设置 LVIDEO_QBITTORRENT_USERNAME / LVIDEO_QBITTORRENT_PASSWORD",
            )
        payload = urllib.parse.urlencode({
            "username": self.username,
            "password": self.password,
        }).encode("utf-8")
        headers = self._request_headers()
        headers["Content-Type"] = "application/x-www-form-urlencoded"
        request = urllib.request.Request(
            self.base + "/api/v2/auth/login",
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                text = response.read().decode("utf-8", "replace")
        except urllib.error.HTTPError as exc:
            raise ApiError(502, f"qBittorrent 登录失败：HTTP {exc.code}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(502, f"无法连接 qBittorrent：{exc}") from exc
        if text.strip() != "Ok.":
            raise ApiError(502, "qBittorrent 认证失败，请检查 LVIDEO_QBITTORRENT_USERNAME / PASSWORD")
        self._logged_in = True

    def _request(
        self,
        path: str,
        params: Optional[dict[str, str]] = None,
        data: Optional[bytes] = None,
        method: str = "GET",
    ) -> bytes:
        url = self.base + path
        if params:
            url += "?" + urllib.parse.urlencode(params)
        for attempt in range(2):
            headers = self._request_headers()
            if data is not None:
                headers["Content-Type"] = "application/x-www-form-urlencoded"
            request = urllib.request.Request(url, data=data, headers=headers, method=method)
            try:
                with self._opener.open(request, timeout=self.timeout) as response:
                    return response.read()
            except urllib.error.HTTPError as exc:
                if exc.code in (401, 403) and attempt == 0:
                    self._login()
                    continue
                if exc.code in (401, 403):
                    raise ApiError(
                        502,
                        "qBittorrent 认证失败，请检查 LVIDEO_QBITTORRENT_USERNAME / PASSWORD",
                    ) from exc
                raise ApiError(502, f"qBittorrent API 返回 HTTP {exc.code}") from exc
            except (urllib.error.URLError, TimeoutError, OSError) as exc:
                raise ApiError(502, f"无法连接 qBittorrent：{exc}") from exc
        raise ApiError(502, "qBittorrent API 认证失败")

    def list_torrents(self) -> list[dict[str, Any]]:
        raw = self._request("/api/v2/torrents/info")
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(502, "qBittorrent API 返回内容无法解析") from exc
        return data if isinstance(data, list) else []

    def list_files(self, torrent_hash: str) -> list[dict[str, Any]]:
        raw = self._request("/api/v2/torrents/files", {"hash": torrent_hash})
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(502, "qBittorrent 文件列表无法解析") from exc
        return data if isinstance(data, list) else []

    def remove(self, hashes: list[str], delete_data: bool = True) -> None:
        if not hashes:
            return
        payload = urllib.parse.urlencode({
            "hashes": "|".join(hashes),
            "deleteFiles": "true" if delete_data else "false",
        }).encode("utf-8")
        self._request("/api/v2/torrents/delete", data=payload, method="POST")


class MDCClient:
    """MDC-NG 登录测试客户端；只验证账号密码，不修改 MDC 配置。"""

    def __init__(self, url: str, username: str, password: str, timeout: float = 15.0) -> None:
        self.base = (url or "").strip().rstrip("/")
        self.username = username
        self.password = password
        self.timeout = timeout
        self._cookie_jar = http.cookiejar.CookieJar()
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(self._cookie_jar)
        )

    def _headers(self) -> dict[str, str]:
        return {
            "Accept": "application/json",
            "Referer": self.base + "/",
            "Origin": self.base,
        }

    def _error_message(self, exc: urllib.error.HTTPError) -> str:
        try:
            data = json.loads(exc.read().decode("utf-8", "replace"))
            if isinstance(data, dict) and data.get("error"):
                return str(data["error"])
        except Exception:
            pass
        return f"HTTP {exc.code}"

    def _session(self) -> dict[str, Any]:
        request = urllib.request.Request(
            self.base + "/api/auth/session",
            headers=self._headers(),
            method="GET",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            raise ApiError(502, f"MDC 登录状态接口失败：{self._error_message(exc)}") from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(502, f"无法连接 MDC：{exc}") from exc
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ApiError(502, "MDC 返回的登录状态无法解析") from exc
        if not isinstance(data, dict):
            raise ApiError(502, "MDC 返回的登录状态格式错误")
        return data

    def test_login(self) -> dict[str, Any]:
        if not self.base:
            raise ApiError(400, "请先填写 MDC 地址")
        session = self._session()
        if session.get("noAuth") is True:
            return {
                "ok": True,
                "auth": "none",
                "message": "MDC 当前未启用登录鉴权",
            }
        if not self.username or not self.password:
            raise ApiError(400, "MDC 启用了登录鉴权，请填写用户名和密码")
        csrf = session.get("csrfToken")
        if not isinstance(csrf, str) or not csrf:
            raise ApiError(502, "MDC 未返回安全令牌")
        payload = json.dumps({
            "username": self.username,
            "password": self.password,
        }).encode("utf-8")
        headers = self._headers()
        headers["Content-Type"] = "application/json"
        headers["X-CSRF-Token"] = csrf
        request = urllib.request.Request(
            self.base + "/api/auth/login",
            data=payload,
            headers=headers,
            method="POST",
        )
        try:
            with self._opener.open(request, timeout=self.timeout) as response:
                raw = response.read()
        except urllib.error.HTTPError as exc:
            message = self._error_message(exc)
            raise ApiError(401, message) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            raise ApiError(502, f"无法连接 MDC：{exc}") from exc
        verify = self._session()
        if verify.get("authenticated") is not True and verify.get("noAuth") is not True:
            raise ApiError(401, "MDC 登录后仍未通过认证")
        user = None
        if isinstance(verify.get("user"), dict):
            candidate = verify["user"].get("username") or verify["user"].get("name")
            if isinstance(candidate, str):
                user = candidate
        return {
            "ok": True,
            "auth": "password",
            "message": "MDC 登录成功",
            "username": user,
        }


class App:
    def __init__(self, config: Config) -> None:
        self.config = config
        self.cache_dir = config.cache_dir
        self.ffmpeg = config.ffmpeg
        self.ffprobe = config.ffprobe
        self.reader = NfoReader()
        self.hardware = HardwareDetector(self.ffmpeg, self.cache_dir)
        self.hardware.detect()
        self.broker = EventBroker()
        self.source_root = Path(config.source_mount or "/source")
        self.library_root = Path(config.roots[0]) if config.roots else self.source_root
        self.anime_root = Path(config.anime_root or (self.source_root / ANIME_ROOT_NAME))
        self.manga_root = Path(config.manga_root or (self.source_root / MANGA_ROOT_NAME))
        library_roots = list(config.roots)
        if self.anime_root not in library_roots:
            library_roots.append(self.anime_root)
        self.library = Library(
            roots=library_roots,
            cache_dir=self.cache_dir,
            nfo_reader=self.reader,
            ffprobe=self.ffprobe,
            broker=self.broker,
        )
        self.playback = PlaybackManager(
            self.ffmpeg, self.cache_dir, self.hardware, ffprobe=self.ffprobe
        )
        self.playback_progress = PlaybackProgressStore(self.cache_dir)
        self.updater = CodeUpdater(
            app_dir=APP_DIR,
            repo=config.update_repo,
            ref=config.update_ref,
            github_token=config.github_token,
            api_base=config.update_api,
        )
        self.update_token = (config.update_token or "").strip()
        self._restart_lock = threading.Lock()
        self._restart_scheduled = False
        self.started_at = _now()
        self._poster_locks: dict[str, threading.Lock] = {}
        self._poster_locks_guard = threading.Lock()
        self._subtitle_cache_dir = self.cache_dir / "subtitles"
        self.manga = MangaLibrary(self.manga_root, self.cache_dir, ffmpeg=self.ffmpeg)
        self.title_translator = TitleTranslator(self.cache_dir)
        self.anime_organizer = AnimeOrganizer(
            self.source_root / SOURCE_DOWNLOAD_DIR_NAME / ANIME_SOURCE_NAME,
            self.anime_root,
        )
        self.manga_organizer = MangaOrganizer(
            self.source_root / SOURCE_DOWNLOAD_DIR_NAME / MANGA_SOURCE_NAME,
            self.manga_root,
        )
        self._organize_lock = threading.RLock()
        self._organize_jobs: dict[str, dict[str, Any]] = {}
        self._organize_jobs_lock = threading.Lock()
        self.manga_auto = MangaAutoIngest(
            self.manga_organizer,
            self.organize_manga_auto_execute,
        )
        self._settings_lock = threading.RLock()
        defaults = RuntimeSettings(
            delete_source=bool(config.delete_source),
            transmission_url=(config.transmission_url or "").strip(),
            transmission_username=(config.transmission_username or "").strip(),
            transmission_password=config.transmission_password or "",
            qbittorrent_url=(config.qbittorrent_url or "").strip(),
            qbittorrent_username=(config.qbittorrent_username or "").strip(),
            qbittorrent_password=config.qbittorrent_password or "",
            mdc_url=(config.mdc_url or "").strip(),
            mdc_username=(config.mdc_username or "").strip(),
            mdc_password=config.mdc_password or "",
        )
        self.settings_store = SettingsStore(self.cache_dir / "settings.json", defaults)
        self.runtime_settings = self.settings_store.snapshot()
        self._apply_runtime_settings(self.runtime_settings)
        self._link_sync_lock = threading.RLock()
        self.link_sync_lock = self._link_sync_lock
        self._link_sync_stop = threading.Event()
        self._link_sync_thread: Optional[threading.Thread] = None
        self._link_sync_path = self.cache_dir / "link_sync.json"
        self._link_sync_last_refresh = 0.0
        self._link_sync_last_revision: Optional[int] = None

    def _apply_runtime_settings(self, settings: RuntimeSettings) -> None:
        with self._settings_lock:
            self.runtime_settings = settings
            self.transmission_url = (settings.transmission_url or "").strip()
            self.transmission_username = (settings.transmission_username or "").strip()
            self.transmission_password = settings.transmission_password or ""
            self.qbittorrent_url = (settings.qbittorrent_url or "").strip()
            self.qbittorrent_username = (settings.qbittorrent_username or "").strip()
            self.qbittorrent_password = settings.qbittorrent_password or ""
            self.mdc_url = (settings.mdc_url or "").strip()
            self.mdc_username = (settings.mdc_username or "").strip()
            self.mdc_password = settings.mdc_password or ""
            self.transmission_ready = bool(
                self.transmission_url and self.transmission_username and self.transmission_password
            )
            self.qbittorrent_ready = bool(self.qbittorrent_url)
            self.delete_source_enabled = bool(
                settings.delete_source
                and self.source_root.is_dir()
                and (self.transmission_ready or self.qbittorrent_ready)
            )

    def settings_public(self) -> dict[str, Any]:
        with self._settings_lock:
            settings = self.runtime_settings
            return {
                "delete_source": bool(settings.delete_source),
                "transmission": {
                    "url": self.transmission_url,
                    "username": self.transmission_username,
                    "password_set": bool(self.transmission_password),
                },
                "qbittorrent": {
                    "url": self.qbittorrent_url,
                    "username": self.qbittorrent_username,
                    "password_set": bool(self.qbittorrent_password),
                },
                "mdc": {
                    "url": self.mdc_url,
                    "username": self.mdc_username,
                    "password_set": bool(self.mdc_password),
                },
                "source": {
                    "mount": str(self.source_root),
                    "available": self.source_root.is_dir(),
                },
                "ready": {
                    "transmission": self.transmission_ready,
                    "qbittorrent": self.qbittorrent_ready,
                    "delete_source": self.delete_source_enabled,
                },
            }

    @staticmethod
    def _validate_setting_url(label: str, value: str) -> None:
        if not value:
            return
        if any(ch.isspace() for ch in value):
            raise ApiError(400, f"{label} 不能包含空白字符")
        parsed = urllib.parse.urlparse(value)
        if parsed.scheme not in ("http", "https") or not parsed.netloc:
            raise ApiError(400, f"{label} 必须是 http:// 或 https:// 地址")

    def update_settings(self, payload: dict[str, Any]) -> dict[str, Any]:
        with self._link_sync_lock:
            return self._update_settings_locked(payload)

    def _update_settings_locked(self, payload: dict[str, Any]) -> dict[str, Any]:
        if not isinstance(payload, dict):
            raise ApiError(400, "设置内容格式错误")
        with self._settings_lock:
            current = self.runtime_settings
            updated = RuntimeSettings(**{
                "delete_source": bool(current.delete_source),
                "transmission_url": current.transmission_url,
                "transmission_username": current.transmission_username,
                "transmission_password": current.transmission_password,
                "qbittorrent_url": current.qbittorrent_url,
                "qbittorrent_username": current.qbittorrent_username,
                "qbittorrent_password": current.qbittorrent_password,
                "mdc_url": current.mdc_url,
                "mdc_username": current.mdc_username,
                "mdc_password": current.mdc_password,
            })
            if isinstance(payload.get("delete_source"), bool):
                updated.delete_source = payload["delete_source"]
            sections = (
                ("transmission", "transmission", "Transmission"),
                ("qbittorrent", "qbittorrent", "qBittorrent"),
                ("mdc", "mdc", "MDC"),
            )
            for section_name, prefix, label in sections:
                section = payload.get(section_name)
                if section is None:
                    continue
                if not isinstance(section, dict):
                    raise ApiError(400, f"{label} 设置格式错误")
                for field_name, attr_suffix, field_label in (
                    ("url", "url", "地址"),
                    ("username", "username", "用户名"),
                ):
                    if field_name not in section:
                        continue
                    value = section.get(field_name)
                    if not isinstance(value, str):
                        raise ApiError(400, f"{label} {field_label}必须是文本")
                    setattr(updated, f"{prefix}_{attr_suffix}", value.strip())
                password = section.get("password")
                if password is not None and not isinstance(password, str):
                    raise ApiError(400, f"{label} 密码格式错误")
                if section.get("clear_password") is True:
                    setattr(updated, f"{prefix}_password", "")
                elif isinstance(password, str) and password != "":
                    setattr(updated, f"{prefix}_password", password)
                self._validate_setting_url(f"{label} 地址", getattr(updated, f"{prefix}_url"))
            self.settings_store.save(updated)
            self._apply_runtime_settings(updated)
            self._link_reset_map_locked()
            self._link_publish_summary()
            return self.settings_public()

    def _source_candidate_path(self, base_dir: str, name: str) -> Optional[Path]:
        """把下载器容器内 /media/... 的文件路径映射到本容器的 /source/...。"""
        base_dir = str(base_dir or "").rstrip("/")
        name = str(name or "")
        if not name or name.startswith("/"):
            return None
        if base_dir == "/media":
            relative = ""
        elif base_dir.startswith("/media/"):
            relative = base_dir[len("/media/"):]
        else:
            return None
        try:
            root = self.source_root.resolve()
            candidate = self.source_root / relative / name
            resolved = candidate.resolve(strict=False)
        except (OSError, RuntimeError):
            return None
        if resolved != root and root not in resolved.parents:
            return None
        return candidate

    def _transmission_candidate_path(self, torrent: dict[str, Any], file_entry: dict[str, Any]) -> Optional[Path]:
        return self._source_candidate_path(
            str(torrent.get("downloadDir") or ""),
            str(file_entry.get("name") or ""),
        )

    def _qbittorrent_candidate_path(self, torrent: dict[str, Any], file_entry: dict[str, Any]) -> Optional[Path]:
        return self._source_candidate_path(
            str(torrent.get("save_path") or ""),
            str(file_entry.get("name") or ""),
        )

    def _library_hardlink_index(self) -> tuple[dict[int, list[tuple[dict[str, Any], os.stat_result]]], int]:
        by_size: dict[int, list[tuple[dict[str, Any], os.stat_result]]] = {}
        count = 0
        items = list((self.library.snapshot() or {}).get("items") or [])
        for item in items:
            if not item.get("hardlinked"):
                continue
            path = Path(str(item.get("path") or ""))
            try:
                file_stat = path.stat()
            except OSError:
                continue
            if not stat_module.S_ISREG(file_stat.st_mode):
                continue
            by_size.setdefault(file_stat.st_size, []).append((item, file_stat))
            count += 1
        return by_size, count

    def _mapping_rows_for_file(
        self,
        manager: str,
        torrent_id: Any,
        torrent_name: str,
        file_entry: dict[str, Any],
        base_dir: str,
        by_size: dict[int, list[tuple[dict[str, Any], os.stat_result]]],
        torrent_hash: str = "",
    ) -> list[dict[str, Any]]:
        size = _safe_int(file_entry.get("length") or file_entry.get("size")) or 0
        if size <= 0 or size not in by_size:
            return []
        candidate = self._source_candidate_path(base_dir, str(file_entry.get("name") or ""))
        if candidate is None:
            return []
        try:
            source_stat = candidate.stat()
        except OSError:
            return []
        if not stat_module.S_ISREG(source_stat.st_mode):
            return []
        rows = []
        for item, library_stat in by_size[size]:
            hardlinked = (
                source_stat.st_dev == library_stat.st_dev
                and source_stat.st_ino == library_stat.st_ino
            )
            rows.append({
                "manager": manager,
                "torrent_id": torrent_id,
                "torrent_hash": torrent_hash,
                "torrent_name": torrent_name,
                "file_name": str(file_entry.get("name") or ""),
                "source_path": str(candidate),
                "library_id": item.get("id"),
                "library_title": item.get("title") or item.get("filename") or "",
                "library_filename": item.get("filename") or "",
                "library_path": item.get("path") or "",
                "size": size,
                "hardlink": hardlinked,
                "source_inode": source_stat.st_ino,
                "library_inode": library_stat.st_ino,
                "source_dev": source_stat.st_dev,
                "library_dev": library_stat.st_dev,
                "source_links": source_stat.st_nlink,
                "library_links": library_stat.st_nlink,
            })
        return rows

    @staticmethod
    def _download_test_result(
        manager: str,
        torrent_count: int,
        file_count: int,
        library_hardlink_count: int,
        rows: list[dict[str, Any]],
        mapping_available: bool,
        mapping_error: Optional[str] = None,
    ) -> dict[str, Any]:
        hardlink_rows = [row for row in rows if row.get("hardlink")]
        size_only_rows = [row for row in rows if not row.get("hardlink")]
        matched_items = {row.get("library_id") for row in hardlink_rows}
        return {
            "manager": manager,
            "ok": True,
            "torrent_count": torrent_count,
            "file_count": file_count,
            "library_hardlink_count": library_hardlink_count,
            "matched_library_count": len(matched_items),
            "matched_hardlinks": len(hardlink_rows),
            "size_only_matches": len(size_only_rows),
            "mapping_available": mapping_available,
            "mapping_error": mapping_error,
            "links": rows,
        }

    @staticmethod
    def _url_hostname(url: str) -> str:
        try:
            return urllib.parse.urlsplit(url or "").hostname or ""
        except ValueError:
            return ""

    @staticmethod
    def _default_gateway_ips() -> list[str]:
        gateways: list[str] = []
        try:
            with open("/proc/net/route", "r", encoding="ascii") as handle:
                next(handle, None)
                for line in handle:
                    fields = line.split()
                    if len(fields) < 3 or fields[1] != "00000000" or fields[2] == "00000000":
                        continue
                    try:
                        address = socket.inet_ntoa(struct.pack("<L", int(fields[2], 16)))
                    except (ValueError, struct.error, OSError):
                        continue
                    if address not in gateways and not address.startswith("0."):
                        gateways.append(address)
        except OSError:
            pass
        return gateways

    @staticmethod
    def _probe_transmission_url(url: str) -> bool:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            url,
            data=b'{"method":"session-get"}',
            headers={"Content-Type": "application/json", "Accept": "application/json"},
            method="POST",
        )
        try:
            with opener.open(request, timeout=1.2) as response:
                server = str(response.headers.get("Server") or "").lower()
                body = response.read(256)
                return "transmission" in server or b'"result"' in body
        except urllib.error.HTTPError as exc:
            headers = {key.lower(): str(value).lower() for key, value in exc.headers.items()}
            if "transmission" in headers.get("server", ""):
                return True
            if "transmission" in headers.get("www-authenticate", ""):
                return True
            return exc.code == 409 and bool(headers.get("x-transmission-session-id"))
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

    @staticmethod
    def _probe_qbittorrent_url(base_url: str) -> bool:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            base_url.rstrip("/") + "/api/v2/app/version",
            headers={"Accept": "application/json"},
            method="GET",
        )
        try:
            with opener.open(request, timeout=1.2) as response:
                body = response.read(64).decode("utf-8", "replace").strip()
                return bool(re.match(r"^v?\d+(?:\.\d+)+", body, re.I))
        except urllib.error.HTTPError as exc:
            # qB WebUI 开启认证时，该 qB 专用路径会返回 401/403。
            return exc.code in (401, 403)
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

    @staticmethod
    def _probe_mdc_url(base_url: str) -> bool:
        opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        request = urllib.request.Request(
            base_url.rstrip("/") + "/api/auth/session",
            headers={"Accept": "application/json"},
            method="GET",
        )
        try:
            with opener.open(request, timeout=1.2) as response:
                raw = response.read(4096)
        except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, OSError):
            return False
        try:
            data = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return False
        return isinstance(data, dict) and any(
            key in data for key in ("authenticated", "noAuth", "csrfToken")
        )

    def _discovery_hosts(self, lan_host: str, manager: str) -> list[str]:
        hosts: list[str] = []

        def add(value: str) -> None:
            value = (value or "").strip().strip("[]")
            if not value:
                return
            if value not in hosts:
                hosts.append(value)

        add(lan_host)
        add(self._url_hostname(self.mdc_url))
        add(self._url_hostname(self.transmission_url))
        add(self._url_hostname(self.qbittorrent_url))
        add("host.docker.internal")
        for gateway in self._default_gateway_ips():
            add(gateway)
        add({"transmission": "transmission", "qbittorrent": "qbittorrent", "mdc": "mdc"}[manager])
        add("127.0.0.1")
        return hosts

    @staticmethod
    def _discovery_ports(manager: str, current_url: str) -> list[int]:
        ports: list[int] = []
        try:
            parsed = urllib.parse.urlsplit(current_url or "")
            if parsed.port:
                ports.append(int(parsed.port))
        except ValueError:
            pass
        for port in {
            "transmission": (1311, 9091),
            "qbittorrent": (8080, 8081),
            "mdc": (9208,),
        }[manager]:
            if port not in ports:
                ports.append(port)
        return ports

    @staticmethod
    def _discovery_paths(manager: str, current_url: str) -> list[str]:
        if manager != "transmission":
            return [""]
        paths: list[str] = []
        try:
            current_path = urllib.parse.urlsplit(current_url or "").path
        except ValueError:
            current_path = ""
        if current_path and current_path != "/":
            paths.append(current_path)
        if "/transmission/rpc" not in paths:
            paths.append("/transmission/rpc")
        return paths

    def discover_manager(self, manager: str, lan_host: str = "") -> dict[str, Any]:
        if manager not in ("transmission", "qbittorrent", "mdc"):
            raise ApiError(400, f"不支持的下载器：{manager}")
        labels = {"transmission": "Transmission", "qbittorrent": "qBittorrent", "mdc": "MDC"}
        label = labels[manager]
        with self._settings_lock:
            current_url = {
                "transmission": self.transmission_url,
                "qbittorrent": self.qbittorrent_url,
                "mdc": self.mdc_url,
            }[manager]
        try:
            scheme = urllib.parse.urlsplit(current_url or "").scheme
        except ValueError:
            scheme = ""
        schemes = [scheme] if scheme in ("http", "https") else []
        if "http" not in schemes:
            schemes.append("http")
        hosts = self._discovery_hosts(lan_host, manager)
        ports = self._discovery_ports(manager, current_url)
        paths = self._discovery_paths(manager, current_url)
        for host in hosts:
            netloc_host = f"[{host}]" if ":" in host and not host.startswith("[") else host
            for port in ports:
                for candidate_scheme in schemes:
                    base_url = f"{candidate_scheme}://{netloc_host}:{port}"
                    if manager == "transmission":
                        for path in paths:
                            candidate = base_url + path
                            if self._probe_transmission_url(candidate):
                                return {"manager": label, "found": True, "url": candidate}
                    elif manager == "qbittorrent":
                        if self._probe_qbittorrent_url(base_url):
                            return {"manager": label, "found": True, "url": base_url + "/"}
                    else:
                        if self._probe_mdc_url(base_url):
                            return {"manager": label, "found": True, "url": base_url + "/"}
        return {
            "manager": label,
            "found": False,
            "message": f"未自动识别到 {label}；请确认服务已启动、端口已发布，或手动填写地址",
        }

    @staticmethod
    def _link_task_identity(manager: str, torrent_id: Any, torrent_hash: Any) -> str:
        hash_value = str(torrent_hash or "").strip()
        if hash_value:
            return f"{manager}:{hash_value}"
        return f"{manager}:id:{torrent_id}"

    def _link_group_from_json(self, raw: Any) -> Optional[dict[str, Any]]:
        if not isinstance(raw, dict):
            return None
        try:
            source_dev = int(raw.get("source_dev"))
            source_inode = int(raw.get("source_inode"))
            size = int(raw.get("size") or 0)
        except (TypeError, ValueError):
            return None
        key = str(raw.get("key") or f"{source_dev}:{source_inode}")
        source_paths = {
            str(path) for path in (raw.get("source_paths") or [])
            if isinstance(path, str) and path
        }
        libraries: dict[str, str] = {}
        for entry in raw.get("libraries") or []:
            if not isinstance(entry, dict):
                continue
            path = str(entry.get("path") or "")
            if not path:
                continue
            libraries[str(entry.get("id") or path)] = path
        torrents: dict[str, dict[str, Any]] = {}
        for entry in raw.get("torrents") or []:
            if not isinstance(entry, dict):
                continue
            manager = str(entry.get("manager") or "")
            if manager not in ("Transmission", "qBittorrent"):
                continue
            identity = str(entry.get("identity") or self._link_task_identity(
                manager, entry.get("id"), entry.get("hash")
            ))
            torrents[identity] = {
                "manager": manager,
                "id": entry.get("id"),
                "hash": str(entry.get("hash") or ""),
                "name": str(entry.get("name") or ""),
                "identity": identity,
            }
        return {
            "key": key,
            "source_dev": source_dev,
            "source_inode": source_inode,
            "size": size,
            "source_paths": source_paths,
            "libraries": libraries,
            "torrents": torrents,
            "first_seen": float(raw.get("first_seen") or 0),
            "last_seen": float(raw.get("last_seen") or 0),
            "pending_since": (
                float(raw.get("pending_since"))
                if isinstance(raw.get("pending_since"), (int, float))
                else None
            ),
            "ignored_signature": str(raw.get("ignored_signature") or ""),
        }

    def _link_group_to_json(self, group: dict[str, Any]) -> dict[str, Any]:
        return {
            "key": group.get("key"),
            "source_dev": group.get("source_dev"),
            "source_inode": group.get("source_inode"),
            "size": group.get("size"),
            "source_paths": sorted(group.get("source_paths") or []),
            "libraries": [
                {"id": key, "path": path}
                for key, path in sorted((group.get("libraries") or {}).items())
            ],
            "torrents": sorted(
                (dict(value) for value in (group.get("torrents") or {}).values()),
                key=lambda item: str(item.get("identity") or ""),
            ),
            "first_seen": group.get("first_seen"),
            "last_seen": group.get("last_seen"),
            "pending_since": group.get("pending_since"),
            "ignored_signature": str(group.get("ignored_signature") or ""),
        }

    def _link_root_signature(self) -> list[dict[str, Any]]:
        roots: list[Path] = [self.source_root]
        roots.extend(list(getattr(self.library, "roots", []) or []))
        signature = []
        for root in roots:
            entry: dict[str, Any] = {"path": str(root)}
            try:
                root_stat = Path(root).stat()
            except OSError:
                entry["available"] = False
            else:
                entry["available"] = True
                entry["dev"] = root_stat.st_dev
                entry["ino"] = root_stat.st_ino
            signature.append(entry)
        return signature

    def _link_load_root_signature(self) -> Optional[list[dict[str, Any]]]:
        try:
            raw = self._link_sync_path.read_text(encoding="utf-8")
            data = json.loads(raw)
        except (OSError, json.JSONDecodeError):
            return None
        if not isinstance(data, dict) or not isinstance(data.get("roots"), list):
            return None
        return data["roots"]

    def _link_load_map(self) -> Optional[list[dict[str, Any]]]:
        try:
            raw = self._link_sync_path.read_text(encoding="utf-8")
        except FileNotFoundError:
            return None
        except OSError as exc:
            _log(f"读取三方监控映射失败，将重建基线：{exc}")
            return None
        try:
            data = json.loads(raw)
        except json.JSONDecodeError:
            _log("三方监控映射不是有效 JSON，将重建基线")
            return None
        if not isinstance(data, dict) or not isinstance(data.get("groups"), list):
            _log("三方监控映射格式错误，将重建基线")
            return None
        groups = []
        for entry in data["groups"]:
            group = self._link_group_from_json(entry)
            if group is not None:
                groups.append(group)
        return groups

    def _link_save_map(self, groups: list[dict[str, Any]]) -> None:
        payload = {
            "version": 1,
            "updated_at": _now(),
            "roots": self._link_root_signature(),
            "groups": [self._link_group_to_json(group) for group in groups],
        }
        try:
            self._link_sync_path.parent.mkdir(parents=True, exist_ok=True)
            temp_path = self._link_sync_path.with_name(
                f".{self._link_sync_path.name}.{secrets.token_hex(4)}.tmp"
            )
            with open(temp_path, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, ensure_ascii=False, indent=2)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.chmod(temp_path, 0o600)
            os.replace(temp_path, self._link_sync_path)
        except OSError as exc:
            try:
                temp_path.unlink(missing_ok=True)
            except (UnboundLocalError, OSError):
                pass
            _log(f"保存三方监控映射失败：{exc}")
            raise

    def _link_reset_map_locked(self) -> None:
        self._link_sync_last_refresh = 0.0
        self._link_sync_last_revision = None
        try:
            self._link_sync_path.unlink()
        except FileNotFoundError:
            return
        except OSError as exc:
            _log(f"清除三方监控基线失败：{exc}")

    def _link_sync_loop(self) -> None:
        if self._link_sync_stop.wait(2.0):
            return
        while not self._link_sync_stop.is_set():
            try:
                self._link_sync_cycle()
            except Exception:
                _log("三方监控出现未预期错误：\n" + traceback.format_exc())
            if self._link_sync_stop.wait(300.0):
                break

    def _link_manager_snapshot(self) -> tuple[dict[str, dict[str, dict[str, Any]]], list[str]]:
        snapshot: dict[str, dict[str, dict[str, Any]]] = {}
        errors: list[str] = []
        if self.transmission_ready:
            try:
                torrents = TransmissionRpc(
                    self.transmission_url,
                    self.transmission_username,
                    self.transmission_password,
                ).list_torrents()
            except ApiError as exc:
                errors.append(f"Transmission：{exc.message}")
            else:
                index: dict[str, dict[str, Any]] = {}
                for torrent in torrents:
                    identity = self._link_task_identity(
                        "Transmission", torrent.get("id"), torrent.get("hashString")
                    )
                    index[identity] = {
                        "manager": "Transmission",
                        "id": torrent.get("id"),
                        "hash": str(torrent.get("hashString") or ""),
                        "name": str(torrent.get("name") or ""),
                        "files": list(torrent.get("files") or []),
                    }
                snapshot["Transmission"] = index
        if self.qbittorrent_ready:
            try:
                torrents = QBittorrentRpc(
                    self.qbittorrent_url,
                    self.qbittorrent_username,
                    self.qbittorrent_password,
                ).list_torrents()
            except ApiError as exc:
                errors.append(f"qBittorrent：{exc.message}")
            else:
                index = {}
                for torrent in torrents:
                    torrent_hash = str(torrent.get("hash") or "")
                    if not torrent_hash:
                        continue
                    identity = self._link_task_identity("qBittorrent", torrent_hash, torrent_hash)
                    index[identity] = {
                        "manager": "qBittorrent",
                        "id": torrent_hash,
                        "hash": torrent_hash,
                        "name": str(torrent.get("name") or ""),
                        "files": [],
                    }
                snapshot["qBittorrent"] = index
        return snapshot, errors

    def _link_current_groups(self) -> tuple[dict[str, dict[str, Any]], list[str]]:
        groups: dict[str, dict[str, Any]] = {}
        errors: list[str] = []
        testers: list[tuple[str, Callable[[], dict[str, Any]]]] = []
        if self.transmission_ready:
            testers.append(("Transmission", self.test_transmission))
        if self.qbittorrent_ready:
            testers.append(("qBittorrent", self.test_qbittorrent))
        for label, tester in testers:
            try:
                result = tester()
            except ApiError as exc:
                errors.append(f"{label}：{exc.message}")
                continue
            if not result.get("mapping_available"):
                errors.append(f"{label}：{result.get('mapping_error') or '无法校验源文件'}")
                continue
            for row in result.get("links") or []:
                if not row.get("hardlink"):
                    continue
                try:
                    source_dev = int(row.get("source_dev"))
                    source_inode = int(row.get("source_inode"))
                    size = int(row.get("size") or 0)
                except (TypeError, ValueError):
                    continue
                key = f"{source_dev}:{source_inode}"
                group = groups.get(key)
                if group is None:
                    now = _now()
                    group = {
                        "key": key,
                        "source_dev": source_dev,
                        "source_inode": source_inode,
                        "size": size,
                        "source_paths": set(),
                        "libraries": {},
                        "torrents": {},
                        "first_seen": now,
                        "last_seen": now,
                        "pending_since": None,
                        "ignored_signature": "",
                    }
                    groups[key] = group
                source_path = str(row.get("source_path") or "")
                if source_path:
                    group["source_paths"].add(source_path)
                library_path = str(row.get("library_path") or "")
                library_id = str(row.get("library_id") or library_path)
                if library_path:
                    group["libraries"][library_id] = library_path
                manager = str(row.get("manager") or label)
                identity = self._link_task_identity(
                    manager, row.get("torrent_id"), row.get("torrent_hash")
                )
                group["torrents"][identity] = {
                    "manager": manager,
                    "id": row.get("torrent_id"),
                    "hash": str(row.get("torrent_hash") or ""),
                    "name": str(row.get("torrent_name") or ""),
                    "identity": identity,
                }
        return groups, errors

    @staticmethod
    def _link_path_state(path: str, source_dev: int, source_inode: int) -> str:
        try:
            file_stat = Path(path).lstat()
        except FileNotFoundError:
            return "missing"
        except OSError:
            return "changed"
        if not stat_module.S_ISREG(file_stat.st_mode):
            return "changed"
        if file_stat.st_dev != source_dev or file_stat.st_ino != source_inode:
            return "changed"
        return "ok"

    @staticmethod
    def _link_snapshot_hash_index(
        snapshot: dict[str, dict[str, dict[str, Any]]],
    ) -> dict[str, list[tuple[str, str, dict[str, Any]]]]:
        index: dict[str, list[tuple[str, str, dict[str, Any]]]] = {}
        for manager, tasks in snapshot.items():
            for identity, task in tasks.items():
                hash_value = str(task.get("hash") or "").strip().lower()
                if not hash_value:
                    continue
                index.setdefault(hash_value, []).append((manager, identity, task))
        return index

    def _link_reconcile_torrents(
        self,
        group: dict[str, Any],
        snapshot: dict[str, dict[str, dict[str, Any]]],
        hash_index: dict[str, list[tuple[str, str, dict[str, Any]]]],
    ) -> None:
        """同一 info hash 在另一个下载器出现时视为迁移，而不是种子被删除。"""
        updated: dict[str, dict[str, Any]] = {}
        for identity, task in (group.get("torrents") or {}).items():
            manager = str(task.get("manager") or "")
            if identity in (snapshot.get(manager) or {}):
                updated[identity] = task
                continue
            hash_value = str(task.get("hash") or "").strip().lower()
            replacements = [
                (other_manager, other_identity, current)
                for other_manager, other_identity, current in hash_index.get(hash_value, [])
                if other_identity != identity
            ]
            if not replacements:
                updated[identity] = task
                continue
            new_managers = sorted({
                other_manager for other_manager, _identity, _current in replacements
            })
            _log(
                "三方监控：种子任务迁移（{} → {}），保留文件：{}".format(
                    manager or "未知下载器",
                    "/".join(new_managers) or "其他下载器",
                    group.get("key"),
                )
            )
            for other_manager, other_identity, current in replacements:
                updated[other_identity] = {
                    "manager": other_manager,
                    "id": current.get("id"),
                    "hash": str(current.get("hash") or ""),
                    "name": str(current.get("name") or ""),
                    "identity": other_identity,
                }
        group["torrents"] = updated

    def _link_group_anomaly(
        self,
        group: dict[str, Any],
        current: Optional[dict[str, Any]],
        snapshot: dict[str, dict[str, dict[str, Any]]],
    ) -> dict[str, Any]:
        changed: list[str] = []
        missing = False
        source_missing = False
        library_missing = False
        missing_sources: list[str] = []
        missing_libraries: list[str] = []
        for path in group["source_paths"]:
            state = self._link_path_state(path, group["source_dev"], group["source_inode"])
            if state == "missing":
                source_missing = True
                missing_sources.append(path)
            elif state != "ok":
                changed.append(path)
        for path in group["libraries"].values():
            state = self._link_path_state(path, group["source_dev"], group["source_inode"])
            if state == "missing":
                library_missing = True
                missing_libraries.append(path)
            elif state != "ok":
                changed.append(path)
        # A library/source path may be renamed by MDC while the same inode is still
        # discoverable at another current path. Treat that as a move, not a deletion.
        if source_missing:
            if current and current.get("source_paths"):
                source_missing = False
                missing_sources = []
            else:
                missing = True
        if library_missing:
            if current and current.get("libraries"):
                library_missing = False
                missing_libraries = []
            else:
                missing = True
        path_missing = source_missing or library_missing
        torrent_known = False
        torrent_present = False
        for identity, task in group["torrents"].items():
            manager = str(task.get("manager") or "")
            if manager not in snapshot:
                continue
            torrent_known = True
            if identity in snapshot[manager]:
                torrent_present = True
        # 同一条目可能同时挂在 qB 和 TR 上；只要还有一个种子任务存在，
        # 就不把其中一个任务的消失当成整份资源被删除。迁移常见于保种切换。
        torrent_missing = torrent_known and not torrent_present
        if torrent_missing:
            missing = True
        signature = ""
        if missing:
            parts: list[str] = []
            parts.extend(f"source:{path}" for path in sorted(missing_sources))
            parts.extend(f"library:{path}" for path in sorted(missing_libraries))
            if torrent_missing:
                parts.append("torrents:none")
            signature = hashlib.sha256(
                "\n".join(parts).encode("utf-8", "surrogateescape")
            ).hexdigest()
        return {
            "missing": missing,
            "changed": changed,
            "path_missing": path_missing,
            "signature": signature,
        }

    def _link_merge_group(self, previous: dict[str, Any], current: dict[str, Any]) -> None:
        for path in list(previous["source_paths"]):
            if self._link_path_state(path, previous["source_dev"], previous["source_inode"]) == "missing":
                previous["source_paths"].discard(path)
        for library_id, path in list(previous["libraries"].items()):
            if self._link_path_state(path, previous["source_dev"], previous["source_inode"]) == "missing":
                previous["libraries"].pop(library_id, None)
        previous["source_paths"].update(current.get("source_paths") or set())
        previous["libraries"].update(current.get("libraries") or {})
        previous["torrents"].update(current.get("torrents") or {})
        previous["size"] = current.get("size") or previous.get("size") or 0
        previous["last_seen"] = _now()
        previous["pending_since"] = None

    def _link_cleanup_parents(self, path: Path, roots: list[Path]) -> None:
        try:
            current = path.parent.resolve()
        except (OSError, RuntimeError):
            return
        resolved_roots = []
        for root in roots:
            try:
                resolved_roots.append(root.resolve())
            except (OSError, RuntimeError):
                continue
        boundary: Optional[Path] = None
        for root in resolved_roots:
            if current == root or root in current.parents:
                boundary = root
                break
        if boundary is None:
            return
        while current != boundary and boundary in current.parents:
            try:
                current.rmdir()
            except OSError:
                break
            current = current.parent

    def _link_task_file_entries(
        self,
        manager: str,
        task: dict[str, Any],
    ) -> Optional[list[dict[str, Any]]]:
        if manager == "Transmission":
            return list(task.get("files") or [])
        if manager == "qBittorrent":
            try:
                return QBittorrentRpc(
                    self.qbittorrent_url,
                    self.qbittorrent_username,
                    self.qbittorrent_password,
                ).list_files(str(task.get("hash") or ""))
            except ApiError:
                return None
        return []

    def _link_delete_group(
        self,
        group: dict[str, Any],
        current: Optional[dict[str, Any]],
        snapshot: dict[str, dict[str, dict[str, Any]]],
    ) -> bool:
        tasks: dict[str, dict[str, Any]] = dict(group["torrents"])
        if current:
            tasks.update(current.get("torrents") or {})
        present: list[tuple[str, dict[str, Any], dict[str, Any]]] = []
        for identity, task in tasks.items():
            manager = str(task.get("manager") or "")
            manager_snapshot = snapshot.get(manager) or {}
            current_task = manager_snapshot.get(identity)
            if current_task is not None:
                present.append((identity, task, current_task))
        # Safety guard: never wipe a multi-large-video pack automatically.
        target_size = int(group.get("size") or 0)
        for _, task, current_task in present:
            files = self._link_task_file_entries(str(task.get("manager") or ""), current_task)
            if files is None:
                _log("三方监控：读取 qBittorrent 文件列表失败，跳过删除")
                return False
            large = [
                entry for entry in files
                if (_safe_int(entry.get("length") or entry.get("size")) or 0) >= 50 * 1024 * 1024
                and Path(str(entry.get("name") or "")).suffix.lower() in VIDEO_EXTS
            ]
            if (target_size >= 50 * 1024 * 1024 and len(large) > 1) or (
                target_size < 50 * 1024 * 1024 and large
            ):
                _log("三方监控：对应种子包含其他较大视频，跳过删除")
                return False
        transmission_ids: list[int] = []
        qbittorrent_hashes: list[str] = []
        for _, task, current_task in present:
            manager = str(task.get("manager") or "")
            if manager == "Transmission":
                torrent_id = _safe_int(current_task.get("id"))
                if torrent_id is not None:
                    transmission_ids.append(torrent_id)
            elif manager == "qBittorrent":
                torrent_hash = str(current_task.get("hash") or task.get("hash") or "")
                if torrent_hash:
                    qbittorrent_hashes.append(torrent_hash)
        try:
            if transmission_ids:
                TransmissionRpc(
                    self.transmission_url,
                    self.transmission_username,
                    self.transmission_password,
                ).remove(transmission_ids, delete_data=True)
            if qbittorrent_hashes:
                QBittorrentRpc(
                    self.qbittorrent_url,
                    self.qbittorrent_username,
                    self.qbittorrent_password,
                ).remove(qbittorrent_hashes, delete_data=True)
        except ApiError as exc:
            _log(f"三方监控：删除种子任务失败：{exc.message}")
            return False
        source_paths = set(group["source_paths"])
        libraries = dict(group["libraries"])
        if current:
            source_paths.update(current.get("source_paths") or set())
            libraries.update(current.get("libraries") or {})
        failed = False
        for path in source_paths | set(libraries.values()):
            state = self._link_path_state(path, group["source_dev"], group["source_inode"])
            if state != "ok":
                if state == "changed":
                    _log(f"三方监控：路径 inode 已变化，跳过文件：{path}")
                continue
            try:
                Path(path).unlink()
            except OSError as exc:
                failed = True
                _log(f"三方监控：删除文件失败 {path}：{exc}")
        if failed:
            return False
        for path in source_paths:
            self._link_cleanup_parents(Path(path), [self.source_root])
        for path in libraries.values():
            self._link_cleanup_parents(Path(path), list(getattr(self.library, "roots", [])))
        _log(f"三方监控：已删除 {len(source_paths)} 个源路径、{len(libraries)} 个库内硬链接和 {len(present)} 个种子任务")
        return True

    def _link_library_revision(self) -> Optional[int]:
        try:
            snapshot = self.library.snapshot()
        except Exception:
            return None
        value = snapshot.get("revision") if isinstance(snapshot, dict) else None
        return int(value) if isinstance(value, (int, float)) else None

    def _link_absorb_groups(self, previous: dict[str, dict[str, Any]], current_groups: dict[str, dict[str, Any]]) -> None:
        for key, current in current_groups.items():
            group = previous.get(key)
            if group is None:
                current["first_seen"] = _now()
                current["last_seen"] = _now()
                current["pending_since"] = None
                previous[key] = current
            else:
                self._link_merge_group(group, current)

    def _link_prepare_baseline(self, current_groups: dict[str, dict[str, Any]]) -> None:
        for group in current_groups.values():
            now = _now()
            if not group.get("first_seen"):
                group["first_seen"] = now
            group["last_seen"] = now
            group["pending_since"] = None
            group["ignored_signature"] = ""

    def _link_sync_cycle(self, *, force_refresh: bool = False) -> None:
        with self._link_sync_lock:
            if not self.delete_source_enabled or not self.source_root.is_dir():
                return
            snapshot, task_errors = self._link_manager_snapshot()
            if task_errors:
                _log("三方监控：读取种子任务失败，跳过本轮：" + "；".join(task_errors))
                return
            hash_index = self._link_snapshot_hash_index(snapshot)
            previous_list = self._link_load_map()
            if previous_list is None:
                current_groups, mapping_errors = self._link_current_groups()
                if mapping_errors:
                    _log("三方监控：读取下载器映射失败，跳过本轮：" + "；".join(mapping_errors))
                    return
                self._link_prepare_baseline(current_groups)
                self._link_save_map(list(current_groups.values()))
                self._link_sync_last_refresh = _now()
                self._link_sync_last_revision = self._link_library_revision()
                _log(f"三方监控已建立基线：{len(current_groups)} 组硬链接")
                self._link_publish_summary()
                return
            saved_roots = self._link_load_root_signature()
            if saved_roots != self._link_root_signature():
                self._link_reset_map_locked()
                _log("三方监控：源目录或软件库挂载点发生变化，下一轮重建基线")
                self._link_publish_summary()
                return
            previous = {group["key"]: group for group in previous_list}
            current_groups: dict[str, dict[str, Any]] = {}
            refreshed = False
            revision = self._link_library_revision()
            now = _now()
            if (
                force_refresh
                or self._link_sync_last_refresh <= 0.0
                or now - float(self._link_sync_last_refresh) >= 1800.0
                or self._link_sync_last_revision != revision
            ):
                current_groups, mapping_errors = self._link_current_groups()
                if mapping_errors:
                    _log("三方监控：读取下载器映射失败，跳过本轮：" + "；".join(mapping_errors))
                    return
                self._link_absorb_groups(previous, current_groups)
                refreshed = True
            for key, group in list(previous.items()):
                self._link_reconcile_torrents(group, snapshot, hash_index)
                current = current_groups.get(key)
                anomaly = self._link_group_anomaly(group, current, snapshot)
                if anomaly["changed"]:
                    _log(f"三方监控：记录路径 inode 已变化，跳过该组：{group.get('key')}")
                    continue
                if (
                    anomaly["missing"]
                    and not refreshed
                    and group.get("pending_since") is None
                    and not group.get("ignored_signature")
                ):
                    # 首次发现缺失时先用完整映射排除 MDC 重命名、qB/TR 迁移或
                    # 种子重建；确认后只等待用户决定，不再自动删除。
                    current_groups, mapping_errors = self._link_current_groups()
                    if mapping_errors:
                        _log("三方监控：读取下载器映射失败，跳过本轮：" + "；".join(mapping_errors))
                        return
                    self._link_absorb_groups(previous, current_groups)
                    refreshed = True
                    self._link_reconcile_torrents(group, snapshot, hash_index)
                    current = current_groups.get(key)
                    anomaly = self._link_group_anomaly(group, current, snapshot)
                    if anomaly["changed"]:
                        _log(f"三方监控：记录路径 inode 已变化，跳过该组：{group.get('key')}")
                        continue
                if anomaly["missing"]:
                    signature = str(anomaly.get("signature") or "")
                    if group.get("ignored_signature") and group["ignored_signature"] == signature:
                        group["pending_since"] = None
                        continue
                    if group.get("pending_since") is None:
                        group["pending_since"] = _now()
                        _log(f"三方监控：发现文件或种子缺失，等待用户在 WebUI/App 确认：{group.get('key')}")
                    group["ignored_signature"] = ""
                    continue
                group["pending_since"] = None
                group["ignored_signature"] = ""
            for key, current in current_groups.items():
                if key in previous:
                    continue
                self._link_prepare_baseline({key: current})
                previous[key] = current
            if refreshed:
                self._link_sync_last_refresh = now
                self._link_sync_last_revision = revision
            self._link_save_map(list(previous.values()))
            self._link_publish_summary()

    def _link_publish_summary(self) -> None:
        broker = getattr(self, "broker", None)
        if broker is None:
            return
        try:
            summary = self.link_sync_summary()
        except Exception:
            return
        broker.publish("link-sync", summary)

    def link_sync_summary(self) -> dict[str, Any]:
        with self._link_sync_lock:
            previous_list = self._link_load_map() or []
            pending = sum(
                1 for group in previous_list
                if group.get("pending_since") is not None
            )
            ignored = sum(
                1 for group in previous_list
                if group.get("ignored_signature")
            )
            return {
                "ok": True,
                "pending": pending,
                "ignored": ignored,
                "updated_at": _now(),
            }

    def _link_pending_item(
        self,
        group: dict[str, Any],
        snapshot: dict[str, dict[str, dict[str, Any]]],
    ) -> dict[str, Any]:
        source_dev = _safe_int(group.get("source_dev")) or 0
        source_inode = _safe_int(group.get("source_inode")) or 0
        source_items = []
        for path in sorted(group.get("source_paths") or []):
            source_items.append({
                "path": path,
                "name": Path(path).name,
                "status": self._link_path_state(path, source_dev, source_inode),
            })
        library_items = []
        for library_id, path in sorted((group.get("libraries") or {}).items()):
            library_items.append({
                "id": library_id,
                "path": path,
                "name": Path(path).name,
                "status": self._link_path_state(path, source_dev, source_inode),
            })
        torrent_items = []
        for identity, task in sorted((group.get("torrents") or {}).items()):
            manager = str(task.get("manager") or "")
            manager_snapshot = snapshot.get(manager)
            if manager_snapshot is None:
                status = "unknown"
            elif identity in manager_snapshot:
                status = "present"
            else:
                status = "missing"
            torrent_items.append({
                "identity": identity,
                "manager": manager,
                "id": task.get("id"),
                "hash": str(task.get("hash") or ""),
                "name": str(task.get("name") or ""),
                "status": status,
            })
        title = ""
        if library_items:
            title = library_items[0]["name"]
        elif source_items:
            title = source_items[0]["name"]
        elif torrent_items:
            title = torrent_items[0]["name"] or torrent_items[0]["identity"]
        return {
            "key": group.get("key"),
            "title": title or str(group.get("key") or "未命名"),
            "size": int(group.get("size") or 0),
            "first_seen": group.get("first_seen"),
            "last_seen": group.get("last_seen"),
            "pending_since": group.get("pending_since"),
            "source_paths": source_items,
            "libraries": library_items,
            "torrents": torrent_items,
            "missing_sources": [
                item["path"] for item in source_items if item["status"] == "missing"
            ],
            "missing_libraries": [
                item["path"] for item in library_items if item["status"] == "missing"
            ],
            "missing_torrents": [
                item["identity"] for item in torrent_items if item["status"] == "missing"
            ],
            "changed_paths": [
                item["path"]
                for item in [*source_items, *library_items]
                if item["status"] == "changed"
            ],
        }

    def link_sync_pending(self) -> dict[str, Any]:
        if getattr(self, "delete_source_enabled", False):
            # 打开待处理列表时强制做一次完整映射，避免展示已被迁移/重命名解决的旧提醒。
            self._link_sync_cycle(force_refresh=True)
        with self._link_sync_lock:
            previous_list = self._link_load_map() or []
            snapshot, task_errors = self._link_manager_snapshot()
            pending_groups = [
                group for group in previous_list
                if group.get("pending_since") is not None
            ]
            items = [
                self._link_pending_item(group, snapshot)
                for group in pending_groups
            ]
            ignored = sum(
                1 for group in previous_list
                if group.get("ignored_signature")
            )
            return {
                "ok": True,
                "pending": len(items),
                "ignored": ignored,
                "items": items,
                "task_errors": task_errors,
                "updated_at": _now(),
            }

    def _link_recheck_pending_locked(
        self,
        group: dict[str, Any],
    ) -> tuple[Optional[dict[str, Any]], dict[str, Any], dict[str, dict[str, dict[str, Any]]]]:
        current_groups, mapping_errors = self._link_current_groups()
        if mapping_errors:
            raise ApiError(502, "读取下载器映射失败，请稍后重试：" + "；".join(mapping_errors))
        snapshot, task_errors = self._link_manager_snapshot()
        if task_errors:
            raise ApiError(502, "读取种子任务失败，请稍后重试：" + "；".join(task_errors))
        hash_index = self._link_snapshot_hash_index(snapshot)
        current = current_groups.get(str(group.get("key") or ""))
        if current is not None:
            self._link_merge_group(group, current)
        self._link_reconcile_torrents(group, snapshot, hash_index)
        anomaly = self._link_group_anomaly(group, current, snapshot)
        return current, anomaly, snapshot

    def link_sync_ignore(self, key: str) -> dict[str, Any]:
        key = str(key or "").strip()
        if not key:
            raise ApiError(400, "缺少待处理记录标识")
        with self._link_sync_lock:
            previous = self._link_load_map()
            if previous is None:
                raise ApiError(404, "待处理记录不存在")
            group = next((item for item in previous if item.get("key") == key), None)
            if group is None:
                raise ApiError(404, "待处理记录不存在")
            _current, anomaly, _snapshot = self._link_recheck_pending_locked(group)
            if anomaly["missing"]:
                group["pending_since"] = None
                group["ignored_signature"] = str(anomaly.get("signature") or "")
                ignored = True
                resolved = False
                message = "已保留文件，并忽略本次缺失提醒"
            else:
                group["pending_since"] = None
                group["ignored_signature"] = ""
                ignored = False
                resolved = True
                message = "文件已恢复，无需删除"
            self._link_save_map(previous)
        self._link_publish_summary()
        _log(f"三方监控：用户选择保留文件（{key}）")
        return {
            "ok": True,
            "key": key,
            "ignored": ignored,
            "resolved": resolved,
            "message": message,
        }

    def link_sync_delete(self, key: str) -> dict[str, Any]:
        key = str(key or "").strip()
        if not key:
            raise ApiError(400, "缺少待处理记录标识")
        with self._link_sync_lock:
            previous = self._link_load_map()
            if previous is None:
                raise ApiError(404, "待处理记录不存在")
            group = next((item for item in previous if item.get("key") == key), None)
            if group is None:
                raise ApiError(404, "待处理记录不存在")
            if group.get("pending_since") is None:
                raise ApiError(409, "该记录已不在待确认状态，请刷新列表")
            current, anomaly, snapshot = self._link_recheck_pending_locked(group)
            if anomaly["changed"]:
                raise ApiError(409, "文件状态已变化，请刷新待处理列表后再决定")
            if not anomaly["missing"]:
                group["pending_since"] = None
                group["ignored_signature"] = ""
                self._link_save_map(previous)
                self._link_publish_summary()
                return {
                    "ok": True,
                    "key": key,
                    "deleted": False,
                    "resolved": True,
                    "message": "缺失已恢复，未执行删除",
                }
            if not self._link_delete_group(group, current, snapshot):
                self._link_save_map(previous)
                self._link_publish_summary()
                raise ApiError(
                    409,
                    "删除未完成：该种子可能包含其他较大视频，或下载器操作失败；请到下载器手动处理",
                )
            self._link_save_map([item for item in previous if item.get("key") != key])
        self._link_publish_summary()
        _log(f"三方监控：用户确认删除（{key}）")
        request_refresh = getattr(self.library, "request_refresh", None)
        if callable(request_refresh):
            try:
                request_refresh()
            except Exception:
                pass
        return {
            "ok": True,
            "key": key,
            "deleted": True,
            "resolved": False,
            "message": "已删除剩余的源文件和库内硬链接，并移除对应种子任务",
        }

    def forget_link_library(self, item_id: str) -> None:
        with self._link_sync_lock:
            previous = self._link_load_map()
            if previous is None:
                return
            kept = [group for group in previous if str(item_id) not in group.get("libraries", {})]
            if len(kept) != len(previous):
                try:
                    self._link_save_map(kept)
                except OSError:
                    pass
                else:
                    self._link_publish_summary()

    def test_transmission(self) -> dict[str, Any]:
        with self._settings_lock:
            url = self.transmission_url
            username = self.transmission_username
            password = self.transmission_password
        if not url:
            raise ApiError(400, "请先在设置中填写 Transmission RPC 地址")
        rpc = TransmissionRpc(url, username, password)
        torrents = rpc.list_torrents()
        mapping_available = self.source_root.is_dir()
        mapping_error = None if mapping_available else "源目录只读挂载不可用，无法校验硬链接关系"
        rows: list[dict[str, Any]] = []
        file_count = 0
        by_size: dict[int, list[tuple[dict[str, Any], os.stat_result]]] = {}
        library_count = 0
        if mapping_available:
            by_size, library_count = self._library_hardlink_index()
        for torrent in torrents:
            torrent_id = torrent.get("id")
            torrent_name = str(torrent.get("name") or torrent_id)
            base_dir = str(torrent.get("downloadDir") or "")
            for file_entry in torrent.get("files") or []:
                file_count += 1
                if by_size:
                    rows.extend(self._mapping_rows_for_file(
                        "Transmission", torrent_id, torrent_name, file_entry, base_dir, by_size,
                        str(torrent.get("hashString") or ""),
                    ))
        return self._download_test_result(
            "Transmission", len(torrents), file_count, library_count, rows,
            mapping_available, mapping_error,
        )

    def test_qbittorrent(self) -> dict[str, Any]:
        with self._settings_lock:
            url = self.qbittorrent_url
            username = self.qbittorrent_username
            password = self.qbittorrent_password
        if not url:
            raise ApiError(400, "请先在设置中填写 qBittorrent WebUI 地址")
        qb = QBittorrentRpc(url, username, password)
        torrents = qb.list_torrents()
        mapping_available = self.source_root.is_dir()
        mapping_error = None if mapping_available else "源目录只读挂载不可用，无法校验硬链接关系"
        rows: list[dict[str, Any]] = []
        file_count = 0
        by_size: dict[int, list[tuple[dict[str, Any], os.stat_result]]] = {}
        library_count = 0
        if mapping_available:
            by_size, library_count = self._library_hardlink_index()
        for torrent in torrents:
            torrent_hash = str(torrent.get("hash") or "").strip()
            if not torrent_hash:
                continue
            torrent_name = str(torrent.get("name") or torrent_hash)
            files = qb.list_files(torrent_hash)
            base_dir = str(torrent.get("save_path") or "")
            for file_entry in files:
                file_count += 1
                if by_size:
                    rows.extend(self._mapping_rows_for_file(
                        "qBittorrent", torrent_hash, torrent_name, file_entry, base_dir, by_size,
                        torrent_hash,
                    ))
        return self._download_test_result(
            "qBittorrent", len(torrents), file_count, library_count, rows,
            mapping_available, mapping_error,
        )

    def test_downloader(self, manager: str) -> dict[str, Any]:
        if manager == "transmission":
            return self.test_transmission()
        if manager == "qbittorrent":
            return self.test_qbittorrent()
        raise ApiError(400, f"不支持的下载器：{manager}")

    def _verified_transmission_matches(
        self,
        torrents: list[dict[str, Any]],
        target: Path,
        target_size: int,
    ) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for torrent, files in _match_transmission_torrents(torrents, target_size):
            matched_files = []
            for file_entry in files:
                candidate = self._transmission_candidate_path(torrent, file_entry)
                if candidate is None:
                    continue
                try:
                    if os.path.samefile(target, candidate):
                        matched_files.append(file_entry)
                except OSError:
                    continue
            if not matched_files:
                continue
            torrent_id = _safe_int(torrent.get("id"))
            if torrent_id is None:
                raise ApiError(502, "Transmission 返回的种子缺少 id")
            matches.append({
                "manager": "Transmission",
                "id": torrent_id,
                "name": str(torrent.get("name") or torrent_id),
                "files": list(torrent.get("files") or []),
                "matched_files": matched_files,
            })
        return matches

    def _verified_qbittorrent_matches(
        self,
        qb: QBittorrentRpc,
        torrents: list[dict[str, Any]],
        target: Path,
        target_size: int,
    ) -> list[dict[str, Any]]:
        matches: list[dict[str, Any]] = []
        for torrent in torrents:
            torrent_hash = str(torrent.get("hash") or "").strip()
            if not torrent_hash:
                continue
            total = max(
                _safe_int(torrent.get("size")) or 0,
                _safe_int(torrent.get("total_size")) or 0,
            )
            if total and target_size > total:
                continue
            files = qb.list_files(torrent_hash)
            candidates = [
                entry for entry in files
                if _safe_int(entry.get("size")) == target_size
            ]
            if not candidates:
                continue
            matched_files = []
            for file_entry in candidates:
                candidate = self._qbittorrent_candidate_path(torrent, file_entry)
                if candidate is None:
                    continue
                try:
                    if os.path.samefile(target, candidate):
                        matched_files.append(file_entry)
                except OSError:
                    continue
            if not matched_files:
                continue
            matches.append({
                "manager": "qBittorrent",
                "id": torrent_hash,
                "name": str(torrent.get("name") or torrent_hash),
                "files": files,
                "matched_files": matched_files,
            })
        return matches

    def delete_source_for_item(self, item_id: str) -> dict[str, Any]:
        """只对硬链接媒体生效：在 Transmission / qBittorrent 找到同一 inode 的源种子并删除。

        两个下载器都配置时会同时检查；只要有一个下载器检查失败就中止，防止留下
        另一个仍在做种的种子。找到多个同 inode 种子时全部删除；种子包含其他大
        视频（剧集包、分段片）时会中止，避免误删整包。
        """
        if not self.delete_source_enabled:
            raise ApiError(400, "服务器没有启用源文件和下载器联动删除")
        item = self.library.get_item(item_id)
        if not item:
            raise ApiError(404, "媒体项不存在")
        if not item.get("hardlinked"):
            raise ApiError(400, "该视频不是硬链接媒体，不能联动删除源文件")
        target = Path(str(item.get("path") or ""))
        try:
            target_stat = target.stat()
        except OSError as exc:
            raise ApiError(404, f"无法读取媒体文件：{exc.strerror or exc}") from exc
        if target_stat.st_nlink <= 1:
            raise ApiError(409, "该文件当前不是硬链接，无法定位源文件")
        if target_stat.st_size <= 0:
            raise ApiError(400, "媒体文件大小无效")

        managers: list[str] = []
        if self.transmission_ready:
            managers.append("Transmission")
        if self.qbittorrent_ready:
            managers.append("qBittorrent")
        if not managers:
            raise ApiError(400, "服务器没有配置可用的下载器")
        manager_label = " / ".join(managers)

        matches: list[dict[str, Any]] = []
        errors: list[str] = []
        if self.transmission_ready:
            try:
                rpc = TransmissionRpc(
                    self.transmission_url,
                    self.transmission_username,
                    self.transmission_password,
                )
                torrents = rpc.list_torrents()
                matches.extend(self._verified_transmission_matches(torrents, target, target_stat.st_size))
            except ApiError as exc:
                errors.append(f"Transmission：{exc.message}")
        if self.qbittorrent_ready:
            try:
                qb = QBittorrentRpc(
                    self.qbittorrent_url,
                    self.qbittorrent_username,
                    self.qbittorrent_password,
                )
                torrents = qb.list_torrents()
                matches.extend(self._verified_qbittorrent_matches(qb, torrents, target, target_stat.st_size))
            except ApiError as exc:
                errors.append(f"qBittorrent：{exc.message}")
        if errors:
            raise ApiError(502, "检查下载器失败：" + "；".join(errors))
        if not matches:
            raise ApiError(
                409,
                f"没有在 {manager_label} 中找到这个视频对应的种子；请取消勾选“同时删除源文件和种子”后只删除库内硬链接",
            )

        for match in matches:
            matched_names = {
                str(entry.get("name") or "")
                for entry in match.get("matched_files") or []
            }
            other_large = []
            for entry in match.get("files") or []:
                name = str(entry.get("name") or "")
                if name in matched_names:
                    continue
                length = _safe_int(entry.get("length") or entry.get("size")) or 0
                if length >= 50 * 1024 * 1024 and Path(name).suffix.lower() in VIDEO_EXTS:
                    other_large.append(name)
            if other_large:
                raise ApiError(
                    409,
                    f"这个 {match['manager']} 种子还包含其他较大的视频文件，已中止“整包删除”以避免误删；可在下载器中手动确认",
                )

        transmission_ids = [
            int(match["id"]) for match in matches if match["manager"] == "Transmission"
        ]
        qbittorrent_hashes = [
            str(match["id"]) for match in matches if match["manager"] == "qBittorrent"
        ]
        try:
            if transmission_ids:
                rpc = TransmissionRpc(
                    self.transmission_url,
                    self.transmission_username,
                    self.transmission_password,
                )
                rpc.remove(transmission_ids, delete_data=True)
            if qbittorrent_hashes:
                qb = QBittorrentRpc(
                    self.qbittorrent_url,
                    self.qbittorrent_username,
                    self.qbittorrent_password,
                )
                qb.remove(qbittorrent_hashes, delete_data=True)
        except ApiError as exc:
            raise ApiError(502, f"删除下载器种子失败：{exc.message}") from exc

        names = [str(match.get("name") or match.get("id")) for match in matches]
        _log(f"联动删除源文件/种子：{', '.join(names)}")
        return {
            "source_deleted": True,
            "torrent_removed": names,
            "torrent_managers": sorted({str(match["manager"]) for match in matches}),
            "torrent_ids": transmission_ids,
            "qbittorrent_hashes": qbittorrent_hashes,
        }

    def test_mdc(self) -> dict[str, Any]:
        with self._settings_lock:
            url = self.mdc_url
            username = self.mdc_username
            password = self.mdc_password
        if not url:
            raise ApiError(400, "请先在设置中填写 MDC 地址")
        client = MDCClient(url, username, password)
        result = client.test_login()
        result["url"] = url
        return result

    def start(self) -> None:
        self.library.start()
        auto = getattr(self, "manga_auto", None)
        if auto is not None:
            auto.start()
        if self._link_sync_thread is None:
            self._link_sync_thread = threading.Thread(
                target=self._link_sync_loop,
                name="lvideo-link-sync",
                daemon=True,
            )
            self._link_sync_thread.start()

    def shutdown(self) -> None:
        auto = getattr(self, "manga_auto", None)
        if auto is not None:
            auto.stop()
        self._link_sync_stop.set()
        if self._link_sync_thread is not None:
            self._link_sync_thread.join(timeout=5)
            self._link_sync_thread = None
        self.library.stop()
        self.playback.shutdown()
        self.broker.close()

    def status(self) -> dict[str, Any]:
        snap = self.library.snapshot()
        auto = getattr(self, "manga_auto", None)
        return {
            "name": APP_NAME,
            "version": APP_VERSION,
            "roots": snap["roots"],
            "scan": self.library.scan_state(),
            "manga_auto": auto.status() if auto is not None else {"enabled": False},
            "gpu": self.hardware.public(),
            "ffmpeg": {
                "available": bool(self.ffmpeg),
                "path": self.ffmpeg,
                "version": self.hardware.ffmpeg_version,
            },
            "ffprobe": {
                "available": bool(self.ffprobe),
                "path": self.ffprobe,
            },
            "update": self.updater.public(bool(self.update_token)),
            "delete_source": self.delete_source_enabled,
            "started_at": self.started_at,
        }

    def request_restart(self) -> None:
        with self._restart_lock:
            if self._restart_scheduled:
                return
            self._restart_scheduled = True

        def restart_worker() -> None:
            time.sleep(1.0)
            try:
                self.shutdown()
            except Exception:
                _log("更新后停止旧实例失败：\n" + traceback.format_exc())
            try:
                os.execv(sys.executable, [sys.executable, *sys.argv])
            except Exception:
                _log("更新后重启失败：\n" + traceback.format_exc())
                os._exit(1)

        threading.Thread(target=restart_worker, name="lvideo-update-restart", daemon=True).start()

    def is_restarting(self) -> bool:
        with self._restart_lock:
            return self._restart_scheduled

    def library_payload(self) -> dict[str, Any]:
        payload = self.library.snapshot()
        items = payload.get("items") or []
        if items and not payload.get("scanning"):
            valid_ids = {item["id"] for item in items}
            self.playback_progress.prune(valid_ids)
        progress = self.playback_progress.all()
        copied_items = []
        for item in items:
            copied = dict(item)
            copied["progress"] = progress.get(item["id"])
            copied_items.append(copied)
        apply_anime_series_metadata(copied_items)
        payload["items"] = copied_items
        return payload

    # ---- 漫画库与入库整理 ----
    def manga_payload(self) -> dict[str, Any]:
        return self.manga.snapshot()

    def manga_detail(self, item_id: str) -> dict[str, Any]:
        return self.manga.detail(item_id)

    def manga_page(self, item_id: str, index: int) -> tuple[Path, str]:
        return self.manga.page_file(item_id, index)

    def manga_cover(self, item_id: str) -> tuple[Path, str]:
        return self.manga.cover_file(item_id)

    def translate_titles(self, texts: list[str]) -> dict[str, Any]:
        return self.title_translator.translate(texts)

    def organize_anime_preview(self) -> dict[str, Any]:
        return self.anime_organizer.plan()

    def organize_anime_execute(self) -> dict[str, Any]:
        with self._organize_lock:
            result = self.anime_organizer.execute()
        # 新硬链接写入后让视频扫描器尽快读取；不等待扫描完成，避免阻塞请求。
        try:
            self.library.request_refresh()
        except Exception:
            pass
        return result

    def organize_manga_preview(self) -> dict[str, Any]:
        return self.manga_organizer.plan()

    def organize_manga_execute(self) -> dict[str, Any]:
        with self._organize_lock:
            try:
                result = self.manga_organizer.execute()
            finally:
                self.manga.invalidate()
        return result

    def organize_manga_auto_execute(
        self,
        source_entries: list[dict[str, Any]],
    ) -> Optional[dict[str, Any]]:
        if not self._organize_lock.acquire(blocking=False):
            return None
        try:
            result = self.manga_organizer.execute(auto=True, source_entries=source_entries)
            changed = bool(result.get("linked") or result.get("extracted"))
            if changed:
                self.manga.invalidate()
        finally:
            self._organize_lock.release()
        if changed:
            broker = getattr(self, "broker", None)
            if broker is not None:
                broker.publish("manga", {
                    "auto": True,
                    "linked": int(result.get("linked") or 0),
                    "extracted": int(result.get("extracted") or 0),
                    "conflicts": len(result.get("conflicts") or []),
                    "errors": len(result.get("errors") or []),
                })
        return result

    def start_organize_job(self, kind: str) -> dict[str, Any]:
        if kind not in ("anime", "manga"):
            raise ApiError(400, "不支持的整理类型")
        with self._organize_jobs_lock:
            for existing in self._organize_jobs.values():
                if existing.get("running"):
                    raise ApiError(409, "已有入库整理任务进行中，请等待或关闭窗口后稍后再试")
            # 只保留最近的少量任务，避免长驻进程累积。
            if len(self._organize_jobs) >= 20:
                finished = sorted(
                    (job for job in self._organize_jobs.values() if not job.get("running")),
                    key=lambda job: float(job.get("started_at") or 0),
                )
                for job in finished[:max(0, len(self._organize_jobs) - 19)]:
                    self._organize_jobs.pop(str(job.get("id")), None)
            job_id = secrets.token_hex(8)
            job = {
                "id": job_id,
                "kind": kind,
                "running": True,
                "started_at": _now(),
                "finished_at": None,
                "result": None,
                "error": None,
            }
            self._organize_jobs[job_id] = job

        def worker() -> None:
            result: Optional[dict[str, Any]] = None
            error: Optional[dict[str, Any]] = None
            try:
                if kind == "anime":
                    result = self.organize_anime_execute()
                else:
                    result = self.organize_manga_execute()
            except ApiError as exc:
                error = {"status": int(exc.status), "message": exc.message}
            except Exception as exc:
                _log("入库整理后台任务异常：\n" + traceback.format_exc())
                error = {"status": 500, "message": str(exc) or "整理失败"}
            finally:
                with self._organize_jobs_lock:
                    job["running"] = False
                    job["finished_at"] = _now()
                    job["result"] = result
                    job["error"] = error

        threading.Thread(target=worker, name=f"lvideo-organize-{kind}", daemon=True).start()
        return {"ok": True, "kind": kind, "job_id": job_id, "running": True}

    def organize_job(self, job_id: str) -> dict[str, Any]:
        with self._organize_jobs_lock:
            job = self._organize_jobs.get(str(job_id))
            if not job:
                raise ApiError(404, "整理任务不存在")
            return {
                "id": job["id"],
                "kind": job["kind"],
                "running": bool(job["running"]),
                "started_at": job.get("started_at"),
                "finished_at": job.get("finished_at"),
                "result": job.get("result"),
                "error": job.get("error"),
            }

    def subtitle_vtt(self, item: dict[str, Any], track_id: str) -> str:
        tracks = item.get("subtitles") or []
        track = next((entry for entry in tracks if entry.get("id") == track_id), None)
        if not track:
            raise ApiError(404, "字幕不存在")
        source = track.get("source")
        if source == "external":
            listing = inspect_directory(os.path.dirname(item["path"]))
            entries = _external_subtitle_entries(
                item["id"], item["path"], Path(item["root"]), listing
            )
            entry = next((entry for entry in entries if entry.get("id") == track_id), None)
            if not entry or not entry.get("_path"):
                raise ApiError(404, "字幕源文件不存在")
            return self._subtitle_webvtt(item, track, str(entry["_path"]), None)
        if source == "embedded":
            index_text = track_id[4:] if track_id.startswith("emb-") else ""
            stream_index = _safe_int(index_text)
            if stream_index is None:
                raise ApiError(404, "内嵌字幕序号无效")
            return self._subtitle_webvtt(item, track, item["path"], stream_index)
        raise ApiError(404, "字幕来源无效")

    def _subtitle_webvtt(
        self,
        item: dict[str, Any],
        track: dict[str, Any],
        source_path: str,
        embedded_index: Optional[int],
    ) -> str:
        try:
            source_mtime = os.path.getmtime(source_path)
        except OSError as exc:
            raise ApiError(404, "字幕源文件不存在") from exc
        try:
            self._subtitle_cache_dir.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise ApiError(500, f"无法创建字幕缓存目录：{exc}") from exc
        cache_path = self._subtitle_cache_dir / f"{item['id']}-{track['id']}.vtt"
        try:
            if cache_path.is_file() and cache_path.stat().st_mtime >= source_mtime:
                return cache_path.read_text(encoding="utf-8")
        except OSError:
            pass

        extension = Path(source_path).suffix.lower()
        if embedded_index is None and extension in (".srt", ".vtt"):
            try:
                text = _read_subtitle_text(source_path)
            except OSError as exc:
                raise ApiError(404, "字幕源文件不存在") from exc
            vtt = _subtitle_text_to_webvtt(text)
            try:
                temp = cache_path.with_name(f".{cache_path.name}.{secrets.token_hex(4)}.tmp")
                temp.write_text(vtt, encoding="utf-8")
                os.replace(temp, cache_path)
            except OSError:
                pass
            return vtt

        if not self.ffmpeg:
            raise ApiError(415, "字幕转换需要 ffmpeg")
        temp = cache_path.with_name(f".{cache_path.name}.{secrets.token_hex(4)}.tmp")
        cmd = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-i", _media_input_url(source_path) if embedded_index is not None else source_path,
            "-map", f"0:{embedded_index}" if embedded_index is not None else "0:s:0",
            "-f", "webvtt", str(temp),
        ]
        code, _, stderr = _run_command(cmd, timeout=180)
        if code != 0 or not temp.is_file() or temp.stat().st_size <= 0:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            reason = _process_tail(stderr, "ffmpeg 未能生成 WebVTT")
            _log(f"字幕转换失败：{item.get('title')} / {track.get('label')} — {reason}")
            raise ApiError(422, f"字幕转换失败：{reason}")
        try:
            text = temp.read_text(encoding="utf-8", errors="replace")
            if not text.lstrip("\ufeff").lstrip().startswith("WEBVTT"):
                text = _subtitle_text_to_webvtt(text)
            temp.write_text(text, encoding="utf-8")
            os.replace(temp, cache_path)
        except OSError as exc:
            try:
                temp.unlink(missing_ok=True)
            except OSError:
                pass
            raise ApiError(500, f"无法保存字幕缓存：{exc}") from exc
        return text

    def poster_path_for(self, item: dict[str, Any], asset: dict[str, Any], variant: str) -> Optional[Path]:
        kind = asset.get("kind")
        if kind == "file":
            path = Path(asset["path"])
            return path if path.is_file() else None
        cache_name = f"{item['id']}-{variant}-{asset.get('version', '0')}.jpg"
        target = self.cache_dir / "posters" / cache_name
        if target.is_file() and target.stat().st_size > 0:
            return target
        lock_key = cache_name
        with self._poster_locks_guard:
            lock = self._poster_locks.setdefault(lock_key, threading.Lock())
        with lock:
            if target.is_file() and target.stat().st_size > 0:
                return target
            target.parent.mkdir(parents=True, exist_ok=True)
            temp = target.parent / f".tmp-{secrets.token_hex(8)}.jpg"
            try:
                generated = self._generate_image(item, asset, temp)
                if generated and temp.is_file() and temp.stat().st_size > 0:
                    os.replace(temp, target)
                    return target
            finally:
                try:
                    temp.unlink(missing_ok=True)
                except OSError:
                    pass
        return None

    def _generate_image(self, item: dict[str, Any], asset: dict[str, Any], target: Path) -> bool:
        if not self.ffmpeg:
            return False
        kind = asset.get("kind")
        base = [
            self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
        ]
        input_url = _media_input_url(str(asset.get("path") or ""))
        if kind == "embedded":
            embedded = asset.get("embedded") or {}
            index = _safe_int(embedded.get("index"))
            if index is None:
                return False
            if embedded.get("kind") == "attachment":
                cmd = base + [
                    "-i", input_url,
                    "-map", f"0:{index}",
                    "-frames:v", "1",
                    "-c:v", "mjpeg", "-q:v", "2",
                    "-f", "image2", str(target),
                ]
            else:
                cmd = base + [
                    "-i", input_url,
                    "-map", f"0:{index}",
                    "-frames:v", "1",
                    "-vf", "scale=1280:-2",
                    "-q:v", "2", "-f", "image2", str(target),
                ]
            code, _, stderr = _run_command(cmd, timeout=40)
            if code != 0:
                _log(f"提取内嵌海报失败：{item['path']} — {_process_tail(stderr)}")
                return False
            return True
        if kind == "frame":
            video_index = _safe_int(asset.get("video_index"))
            if video_index is None:
                return False
            duration = _safe_float(asset.get("duration")) or 0.0
            if duration > 2:
                timestamp = min(max(duration * 0.12, 1.0), 120.0)
            else:
                timestamp = 0.0
            attempts = [timestamp]
            if timestamp > 0:
                attempts.append(0.0)
            for seek in attempts:
                cmd = base + [
                    "-ss", f"{seek:.3f}",
                    "-i", input_url,
                    "-map", f"0:{video_index}",
                    "-frames:v", "1",
                    "-vf", "scale=1280:-2",
                    "-q:v", "3", "-f", "image2", str(target),
                ]
                code, _, stderr = _run_command(cmd, timeout=50)
                if code == 0 and target.is_file() and target.stat().st_size > 0:
                    return True
                try:
                    target.unlink(missing_ok=True)
                except OSError:
                    pass
            _log(f"视频截帧失败：{item['path']} — {_process_stderr_last(stderr)}")
            return False
        return False


def _process_stderr_last(stderr: str) -> str:
    return _process_tail(stderr, "截图失败")


def _range_header(value: Optional[str], size: int) -> Any:
    """返回 None（无 Range）、(start, end) 或字符串 'invalid'。"""
    if not value:
        return None
    text = value.strip()
    if not text.lower().startswith("bytes="):
        return None
    spec = text[6:].strip()
    if not spec or "," in spec:
        return None
    if "-" not in spec:
        return "invalid"
    start_text, end_text = spec.split("-", 1)
    try:
        if start_text == "":
            suffix_length = int(end_text)
            if suffix_length <= 0 or size <= 0:
                return "invalid"
            start = max(0, size - suffix_length)
            return start, size - 1
        start = int(start_text)
        end = int(end_text) if end_text else size - 1
    except ValueError:
        return "invalid"
    if start < 0 or start >= size or end < start:
        return "invalid"
    return start, min(end, size - 1)


class Handler(BaseHTTPRequestHandler):
    app: App
    server_version = f"L-VIDEO/{APP_VERSION}"
    sys_version = ""
    protocol_version = "HTTP/1.1"

    # ---- 基础响应 ----
    def log_message(self, fmt: str, *args: Any) -> None:
        # 对于每 4 秒轮询的媒体库请求保持安静；错误由调用方显式记录。
        return

    def _common_headers(self) -> None:
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")

    def _send_json(self, status: int, payload: Any) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self._common_headers()
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _send_error_json(self, status: int, message: str) -> None:
        self._send_json(status, {"error": message})

    def _send_bytes(
        self,
        status: int,
        body: bytes,
        content_type: str,
        cache_control: str = "no-cache",
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache_control)
        self._common_headers()
        self.end_headers()
        if self.command != "HEAD" and body:
            self.wfile.write(body)

    def _serve_file(
        self,
        path: Path,
        content_type: str,
        cache_control: str,
        *,
        support_ranges: bool = True,
        etag: bool = True,
    ) -> None:
        try:
            stat = path.stat()
        except OSError:
            self._send_error_json(404, "文件不存在")
            return
        if not path.is_file():
            self._send_error_json(404, "文件不存在")
            return
        size = stat.st_size
        etag_value = f'"{stat.st_mtime_ns:x}-{size:x}"'
        if etag:
            if_none_match = self.headers.get("If-None-Match") or ""
            tags = [part.strip() for part in if_none_match.split(",") if part.strip()]
            if "*" in tags or etag_value in tags:
                self.send_response(304)
                self.send_header("ETag", etag_value)
                self.send_header("Last-Modified", formatdate(stat.st_mtime, usegmt=True))
                self.send_header("Cache-Control", cache_control)
                self._common_headers()
                self.end_headers()
                return

        byte_range = _range_header(self.headers.get("Range"), size) if support_ranges else None
        if byte_range == "invalid":
            self.send_response(416)
            self.send_header("Content-Range", f"bytes */{size}")
            self.send_header("Content-Length", "0")
            self._common_headers()
            self.end_headers()
            return

        if byte_range is None:
            start, end = 0, max(0, size - 1)
            status = 200
            content_length = size
        else:
            start, end = byte_range
            status = 206
            content_length = end - start + 1

        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(content_length))
        self.send_header("Accept-Ranges", "bytes" if support_ranges else "none")
        self.send_header("Cache-Control", cache_control)
        self.send_header("Last-Modified", formatdate(stat.st_mtime, usegmt=True))
        if etag:
            self.send_header("ETag", etag_value)
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self._common_headers()
        self.end_headers()
        if self.command == "HEAD" or content_length <= 0:
            return
        try:
            with path.open("rb") as handle:
                handle.seek(start)
                remaining = content_length
                while remaining > 0:
                    chunk = handle.read(min(1024 * 1024, remaining))
                    if not chunk:
                        break
                    self.wfile.write(chunk)
                    remaining -= len(chunk)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _serve_static(self, relative: str) -> None:
        relative = urllib.parse.unquote(relative)
        if not relative or relative.startswith("/") or "\x00" in relative:
            self._send_error_json(404, "资源不存在")
            return
        static_root = STATIC_DIR.resolve()
        try:
            target = (static_root / relative).resolve()
        except OSError:
            self._send_error_json(404, "资源不存在")
            return
        if static_root not in target.parents or not target.is_file():
            self._send_error_json(404, "资源不存在")
            return
        suffix = target.suffix.lower()
        if suffix == ".html":
            content_type = "text/html; charset=utf-8"
        elif suffix == ".css":
            content_type = "text/css; charset=utf-8"
        elif suffix == ".js":
            content_type = "text/javascript; charset=utf-8"
        elif suffix == ".svg":
            content_type = "image/svg+xml; charset=utf-8"
        elif suffix == ".mobileconfig":
            content_type = "application/x-apple-aspen-config"
        elif suffix in IMAGE_MIME:
            content_type = IMAGE_MIME[suffix]
        else:
            content_type = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
        # 远程代码更新后浏览器需要立即拿到新的静态资源；统一使用 ETag 重新验证。
        cache_control = "no-cache"
        self._serve_file(target, content_type, cache_control, support_ranges=False, etag=True)

    # ---- 请求分发 ----
    def do_GET(self) -> None:
        self._handle("GET")

    def do_HEAD(self) -> None:
        self._handle("HEAD")

    def do_POST(self) -> None:
        self._handle("POST")

    def _handle(self, method: str) -> None:
        try:
            parsed = urllib.parse.urlsplit(self.path)
            path = urllib.parse.unquote(parsed.path)
            if method == "POST":
                self._handle_post(path)
                return
            self._handle_get(path)
        except ApiError as exc:
            self._safe_error(exc.status, exc.message)
        except (BrokenPipeError, ConnectionResetError):
            pass
        except Exception:
            _log("HTTP 请求处理异常：\n" + traceback.format_exc())
            self._safe_error(500, "服务器内部错误")

    def _safe_error(self, status: int, message: str) -> None:
        try:
            self._send_error_json(status, message)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass

    def _handle_get(self, path: str) -> None:
        app = self.app
        if path == "/":
            self._serve_static("index.html")
            return
        if path == "/favicon.ico":
            self._serve_static("favicon.svg")
            return
        if path.startswith("/static/"):
            self._serve_static(path[len("/static/"):])
            return
        if path == "/api/health":
            self._send_json(200, {"ok": True, "name": APP_NAME, "version": APP_VERSION})
            return
        if path == "/api/events":
            self._serve_events()
            return
        if path == "/api/status":
            self._send_json(200, app.status())
            return
        if path == "/api/link-sync/summary":
            self._send_json(200, app.link_sync_summary())
            return
        if path == "/api/link-sync/pending":
            self._send_json(200, app.link_sync_pending())
            return
        if path == "/api/settings":
            self._send_json(200, app.settings_public())
            return
        if path == "/api/library":
            self._send_json(200, app.library_payload())
            return
        if path == "/api/manga":
            self._send_json(200, app.manga_payload())
            return
        match = re.fullmatch(r"/api/manga/([0-9a-f]{8,32})/cover", path)
        if match:
            cover_path, content_type = app.manga_cover(match.group(1))
            self._serve_file(cover_path, content_type, "no-cache", support_ranges=False, etag=True)
            return
        match = re.fullmatch(r"/api/manga/([0-9a-f]{8,32})/page/(\d+)", path)
        if match:
            page_path, content_type = app.manga_page(match.group(1), int(match.group(2)))
            self._serve_file(page_path, content_type, "no-cache", support_ranges=False, etag=True)
            return
        match = re.fullmatch(r"/api/manga/([0-9a-f]{8,32})", path)
        if match:
            self._send_json(200, app.manga_detail(match.group(1)))
            return
        match = re.fullmatch(r"/api/organize/jobs/([0-9a-f]{8,32})", path)
        if match:
            self._send_json(200, app.organize_job(match.group(1)))
            return
        if path == "/api/organize/anime":
            self._send_json(200, app.organize_anime_preview())
            return
        if path == "/api/organize/manga":
            self._send_json(200, app.organize_manga_preview())
            return
        if path == "/api/progress":
            self._send_json(200, {"items": app.playback_progress.all()})
            return
        match = re.fullmatch(r"/api/progress/([0-9a-f]{8,32})", path)
        if match:
            item_id = match.group(1)
            if not app.library.get_item(item_id):
                raise ApiError(404, "媒体项不存在")
            self._send_json(200, {"item": app.playback_progress.get(item_id)})
            return
        match = re.fullmatch(r"/api/subtitle/([0-9a-f]{8,32})/([A-Za-z0-9_-]{1,40})", path)
        if match:
            item = app.library.get_item(match.group(1))
            if not item:
                raise ApiError(404, "媒体项不存在")
            body = app.subtitle_vtt(item, match.group(2)).encode("utf-8")
            self._send_bytes(200, body, "text/vtt; charset=utf-8", "no-cache")
            return
        match = re.fullmatch(r"/api/item/([0-9a-f]{8,32})", path)
        if match:
            item = app.library.get_item(match.group(1))
            if not item:
                raise ApiError(404, "媒体项不存在")
            self._send_json(200, item)
            return
        match = re.fullmatch(r"/api/(poster|backdrop)/([0-9a-f]{8,32})", path)
        if match:
            self._serve_poster(match.group(1), match.group(2))
            return
        match = re.fullmatch(r"/api/stream/([0-9a-f]{8,32})", path)
        if match:
            self._serve_stream(match.group(1))
            return
        match = re.fullmatch(r"/hls/([A-Za-z0-9_-]+)/([A-Za-z0-9_.-]+)", path)
        if match:
            session_file = app.playback.hls_file(match.group(1), match.group(2))
            if not session_file:
                raise ApiError(404, "播放会话不存在或已过期")
            file_path, content_type, _ = session_file
            cache_control = "no-store" if file_path.name.endswith(".m3u8") else "public, max-age=3600, immutable"
            self._serve_file(file_path, content_type, cache_control, support_ranges=True, etag=False)
            return
        if path.startswith("/api/"):
            raise ApiError(404, "接口不存在")
        raise ApiError(404, "页面不存在")

    def _read_body(self) -> bytes:
        length_text = self.headers.get("Content-Length")
        if not length_text:
            return b""
        try:
            length = int(length_text)
        except ValueError:
            raise ApiError(400, "无效的请求长度")
        if length < 0 or length > 1024 * 1024:
            raise ApiError(413, "请求体过大")
        if length == 0:
            return b""
        return self.rfile.read(length)

    def _request_hostname(self) -> str:
        host = (self.headers.get("Host") or "").strip()
        if not host:
            return ""
        try:
            return urllib.parse.urlsplit("//" + host).hostname or ""
        except ValueError:
            return ""

    def _require_update_token(self) -> None:
        expected = self.app.update_token
        if not expected:
            raise ApiError(404, "更新功能未启用")
        supplied = (self.headers.get("X-Update-Token") or "").strip()
        if not supplied or not secrets.compare_digest(supplied, expected):
            raise ApiError(403, "更新口令错误")

    def _handle_post(self, path: str) -> None:
        app = self.app
        body = self._read_body()
        if path == "/api/translate":
            if not body:
                raise ApiError(400, "翻译请求缺少内容")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "翻译请求不是有效的 JSON")
            if not isinstance(payload, dict):
                raise ApiError(400, "翻译请求格式错误")
            texts = payload.get("texts")
            if not isinstance(texts, list):
                raise ApiError(400, "翻译请求需要 texts 数组")
            if not texts:
                raise ApiError(400, "翻译请求缺少标题")
            if len(texts) > TRANSLATE_MAX_TEXTS:
                raise ApiError(400, f"一次最多翻译 {TRANSLATE_MAX_TEXTS} 条标题")
            if any(not isinstance(text, str) for text in texts):
                raise ApiError(400, "texts 只能包含字符串")
            if sum(len(text) for text in texts) > TRANSLATE_MAX_CHARS:
                raise ApiError(400, f"一次翻译的总字符数不能超过 {TRANSLATE_MAX_CHARS}")
            self._send_json(200, app.translate_titles(texts))
            return
        if path == "/api/settings":
            if not body:
                raise ApiError(400, "设置请求缺少内容")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "设置请求不是有效的 JSON")
            settings = app.update_settings(payload)
            self._send_json(200, {"ok": True, "settings": settings})
            return
        if path == "/api/settings/test":
            if not body:
                raise ApiError(400, "测试请求缺少内容")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "测试请求不是有效的 JSON")
            if not isinstance(payload, dict):
                raise ApiError(400, "测试请求格式错误")
            manager = str(payload.get("manager") or "").strip().lower()
            if manager == "mdc":
                result = app.test_mdc()
            else:
                result = app.test_downloader(manager)
            self._send_json(200, {"ok": True, "result": result})
            return
        if path == "/api/settings/discover":
            if not body:
                raise ApiError(400, "自动识别请求缺少内容")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "自动识别请求不是有效的 JSON")
            if not isinstance(payload, dict):
                raise ApiError(400, "自动识别请求格式错误")
            manager = str(payload.get("manager") or "").strip().lower()
            raw_host = payload.get("lan_host")
            if isinstance(raw_host, str) and raw_host.strip():
                try:
                    lan_host = urllib.parse.urlsplit("//" + raw_host.strip()).hostname or raw_host.strip()
                except ValueError:
                    lan_host = raw_host.strip()
            else:
                lan_host = self._request_hostname()
            result = app.discover_manager(manager, lan_host)
            self._send_json(200, {"ok": True, "result": result})
            return
        if path == "/api/scan":
            try:
                snapshot = app.library.request_scan()
            except TimeoutError as exc:
                raise ApiError(504, str(exc))
            except RuntimeError as exc:
                raise ApiError(503, str(exc))
            self._send_json(200, snapshot)
            return
        if path == "/api/organize/anime/start":
            self._send_json(200, app.start_organize_job("anime"))
            return
        if path == "/api/organize/manga/start":
            self._send_json(200, app.start_organize_job("manga"))
            return
        if path == "/api/organize/anime":
            self._send_json(200, app.organize_anime_execute())
            return
        if path == "/api/organize/manga":
            self._send_json(200, app.organize_manga_execute())
            return
        match = re.fullmatch(r"/api/progress/([0-9a-f]{8,32})", path)
        if match:
            item_id = match.group(1)
            item = app.library.get_item(item_id)
            if not item:
                raise ApiError(404, "媒体项不存在")
            if not body:
                raise ApiError(400, "播放记录请求缺少内容")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "播放记录不是有效的 JSON")
            if not isinstance(payload, dict):
                raise ApiError(400, "播放记录格式错误")
            position = _safe_float(payload.get("position"))
            if position is None:
                raise ApiError(400, "播放记录缺少 position")
            duration = _safe_float(payload.get("duration")) or _safe_float((item.get("media") or {}).get("duration")) or 0.0
            finished = payload.get("finished") if isinstance(payload.get("finished"), bool) else None
            record = app.playback_progress.update(item_id, position, duration, finished=finished)
            self._send_json(200, {"ok": True, "item": record})
            return
        match = re.fullmatch(r"/api/play/([0-9a-f]{8,32})", path)
        if match:
            item_id = match.group(1)
            if body:
                try:
                    payload = json.loads(body.decode("utf-8"))
                except (UnicodeDecodeError, json.JSONDecodeError):
                    raise ApiError(400, "请求内容不是有效的 JSON")
                if not isinstance(payload, dict):
                    raise ApiError(400, "请求内容格式错误")
            else:
                payload = {}
            mode = str(payload.get("mode") or "auto")
            quality = str(payload.get("quality") or "auto")
            start = _safe_float(payload.get("start")) or 0.0
            vod = bool(payload.get("vod"))
            progressive = bool(payload.get("progressive"))
            window = _safe_float(payload.get("window")) or None
            item = app.library.get_item(item_id)
            if not item:
                raise ApiError(404, "媒体项不存在")
            if not item.get("playable"):
                raise ApiError(400, "该文件无法读取视频流：" + str(((item.get("media") or {}).get("error")) or "未知错误"))
            try:
                result = app.playback.play(
                    item, mode, quality, start,
                    vod=vod, window=window, progressive=progressive,
                )
            except PlaybackError as exc:
                _log(f"播放创建失败：{item.get('title')} — {exc}")
                raise ApiError(500, str(exc))
            _log(f"开始播放：{item.get('title')} → {result.get('kind')} / {result.get('method')} / {result.get('quality')}")
            self._send_json(200, result)
            return
        match = re.fullmatch(r"/api/session/([A-Za-z0-9_-]+)/stop", path)
        if match:
            app.playback.stop(match.group(1))
            self._send_json(200, {"ok": True})
            return
        match = re.fullmatch(r"/api/item/([0-9a-f]{8,32})/delete", path)
        if match:
            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise ApiError(415, "删除请求需要 application/json")
            if not body:
                raise ApiError(400, "删除请求缺少确认信息")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "请求内容不是有效的 JSON")
            if not isinstance(payload, dict) or payload.get("confirm") is not True:
                raise ApiError(400, "删除请求需要确认")
            delete_source = payload.get("delete_source") is True
            source_result: dict[str, Any] = {}
            item_id = match.group(1)
            # 与三方监控共用锁：先完成本次删除并清掉映射，避免监控把“仅删库内硬链接”
            # 的明确操作误判为外部删除而反删源文件。
            with app.link_sync_lock:
                if delete_source:
                    # 必须在删除库内硬链接之前完成源文件和种子清理；失败时保留媒体项，
                    # 让用户可以在 Transmission 中处理后重试。
                    source_result = app.delete_source_for_item(item_id)
                result = app.library.delete_item(item_id)
                if source_result:
                    result.update(source_result)
                app.forget_link_library(item_id)
            app.playback_progress.remove(item_id)
            try:
                snapshot = app.library.request_scan()
            except TimeoutError:
                snapshot = app.library.snapshot()
            removed = result.get("removed_folders") or []
            _log(
                f"删除视频：{result.get('title') or result.get('filename')}"
                + ("（本地文件已删除）" if result.get("deleted") else "（本地文件原本不存在）")
                + (f"；清理空文件夹 {len(removed)} 个" if removed else "")
                + (f"；联动删除源文件/种子：{', '.join(source_result.get('torrent_removed') or [])}" if source_result else "")
            )
            if result.get("cleanup_errors"):
                _log(f"清理空文件夹失败：{result['cleanup_errors']}")
            self._send_json(200, {"ok": True, **result, "library": snapshot})
            return
        if path in ("/api/link-sync/delete", "/api/link-sync/ignore"):
            if not body:
                raise ApiError(400, "请求缺少内容")
            content_type = (self.headers.get("Content-Type") or "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                raise ApiError(415, "请求需要 application/json")
            try:
                payload = json.loads(body.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError):
                raise ApiError(400, "请求内容不是有效的 JSON")
            if not isinstance(payload, dict):
                raise ApiError(400, "请求内容格式错误")
            key = str(payload.get("key") or "").strip()
            if not key:
                raise ApiError(400, "缺少待处理记录标识")
            if path == "/api/link-sync/delete":
                if payload.get("confirm") is not True:
                    raise ApiError(400, "删除请求需要 confirm=true 明确确认")
                result = app.link_sync_delete(key)
            else:
                result = app.link_sync_ignore(key)
            self._send_json(200, result)
            return
        if path == "/api/update":
            self._require_update_token()
            if app.is_restarting():
                raise ApiError(409, "更新已提交，正在重启")
            try:
                result = app.updater.update()
            except UpdateError as exc:
                _log(f"更新失败：{exc.message}")
                raise ApiError(exc.status, exc.message) from exc
            payload = {"ok": True, **result.public()}
            _log(
                f"代码更新：{result.revision[:12]} — "
                + ("已更新，正在重启" if result.updated else "已是最新")
            )
            try:
                self._send_json(200, payload)
            finally:
                if result.updated:
                    app.request_restart()
            return
        raise ApiError(404, "接口不存在")

    def _serve_events(self) -> None:
        """SSE：只在媒体库变化时推送，不轮询。"""
        self.close_connection = True
        channel: Optional[queue.Queue[Optional[bytes]]] = None
        try:
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache, no-store, must-revalidate")
            self.send_header("X-Accel-Buffering", "no")
            self.send_header("Connection", "keep-alive")
            self._common_headers()
            self.end_headers()
            self.wfile.write(b"retry: 3000\n\n")
            channel = self.app.broker.subscribe()
            self.wfile.write(sse_message("library", self.app.library_payload()))
            self.wfile.flush()
            while True:
                try:
                    message = channel.get(timeout=15.0)
                except queue.Empty:
                    self.wfile.write(b": keep-alive\n\n")
                    self.wfile.flush()
                    continue
                if message is None:
                    break
                self.wfile.write(message)
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            if channel is not None:
                self.app.broker.unsubscribe(channel)

    def _serve_poster(self, variant: str, item_id: str) -> None:
        item, poster_asset, backdrop_asset = self.app.library.get_assets(item_id)
        if not item:
            raise ApiError(404, "媒体项不存在")
        asset = poster_asset if variant == "poster" else (backdrop_asset or poster_asset)
        if not asset:
            raise ApiError(404, "没有可用海报")
        path = self.app.poster_path_for(item, asset, variant)
        if not path or not path.is_file():
            raise ApiError(404, "海报生成失败")
        content_type = asset.get("mime") if asset.get("kind") == "file" else "image/jpeg"
        if not content_type:
            content_type = mimetypes.guess_type(str(path))[0] or "image/jpeg"
        # 版本已包含在 URL 中；仍带 ETag 做条件请求，保证海报替换后能刷新。
        self._serve_file(path, content_type, "no-cache", support_ranges=False, etag=True)

    def _serve_stream(self, item_id: str) -> None:
        item = self.app.library.get_item(item_id)
        if not item:
            raise ApiError(404, "媒体项不存在")
        path = Path(item["path"])
        if not path.is_file():
            raise ApiError(404, "视频文件不存在")
        if _is_iso(item.get("path") or ""):
            raise ApiError(400, "ISO 原盘不能直接从浏览器播放，请使用转码播放")
        content_type = VIDEO_MIME.get(path.suffix.lower()) or mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        self._serve_file(path, content_type, "no-store", support_ranges=True, etag=False)


class ThreadingServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    request_queue_size = 128


def _resolve_tool(name: Optional[str]) -> Optional[str]:
    if not name:
        return None
    if os.path.sep in name:
        return name if os.path.isfile(name) and os.access(name, os.X_OK) else None
    return shutil.which(name)


def _local_addresses() -> list[str]:
    addresses: set[str] = set()
    try:
        _, _, ips = socket.gethostbyname_ex(socket.gethostname())
        addresses.update(ip for ip in ips if not ip.startswith("127."))
    except OSError:
        pass
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        probe.settimeout(0.2)
        probe.connect(("8.8.8.8", 80))
        ip = probe.getsockname()[0]
        probe.close()
        if ip and not ip.startswith("127."):
            addresses.add(ip)
    except OSError:
        pass
    # 把常见局域网私有地址排在 Docker 网桥地址前面。
    return sorted(addresses, key=lambda ip: (
        0 if ip.startswith(("192.168.", "10.", "172.16.", "172.17.", "172.18.", "172.19.", "172.2", "172.3")) else 1,
        ip,
    ))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="L-VIDEO：本地媒体库，支持详情页删除、浏览器播放与 GPU 硬件解码。",
    )
    parser.add_argument(
        "--root", action="append", default=[],
        help="媒体目录，可重复指定。默认读取环境变量 FNPLAYER_ROOTS（冒号分隔），否则使用当前目录。",
    )
    parser.add_argument("--host", default=os.environ.get("FNPLAYER_HOST", "0.0.0.0"), help="监听地址，默认 0.0.0.0")
    parser.add_argument("--port", type=int, default=int(os.environ.get("FNPLAYER_PORT", "18888")), help="监听端口，默认 18888")
    parser.add_argument("--cache-dir", default=os.environ.get("FNPLAYER_CACHE_DIR"), help="缓存目录，默认 .fnplayer")
    parser.add_argument("--ffmpeg", default=os.environ.get("FNPLAYER_FFMPEG", "ffmpeg"), help="ffmpeg 可执行文件")
    parser.add_argument("--ffprobe", default=os.environ.get("FNPLAYER_FFPROBE", "ffprobe"), help="ffprobe 可执行文件")
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.root:
        root_values = args.root
    elif os.environ.get("FNPLAYER_ROOTS"):
        root_values = [part for part in os.environ["FNPLAYER_ROOTS"].split(os.pathsep) if part]
    else:
        root_values = [os.getcwd()]

    roots: list[Path] = []
    for value in root_values:
        path = Path(os.path.realpath(os.path.expanduser(value)))
        if path not in roots:
            roots.append(path)
    if not roots:
        roots = [Path(os.path.realpath(os.getcwd()))]

    cache_dir = Path(os.path.realpath(os.path.expanduser(args.cache_dir or os.path.join(os.getcwd(), ".fnplayer"))))
    try:
        cache_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        print(f"无法创建缓存目录 {cache_dir}：{exc}", file=sys.stderr)
        return 1

    ffmpeg = _resolve_tool(args.ffmpeg)
    ffprobe = _resolve_tool(args.ffprobe)
    update_token = (os.environ.get("LVIDEO_UPDATE_TOKEN") or "").strip()
    github_token = (
        os.environ.get("LVIDEO_GITHUB_TOKEN")
        or os.environ.get("GITHUB_TOKEN")
        or ""
    ).strip()
    update_repo = (os.environ.get("LVIDEO_UPDATE_REPO") or "Ay-cc-coder/L-VIDEO").strip()
    update_ref = (os.environ.get("LVIDEO_UPDATE_REF") or "main").strip() or "main"
    update_api = (os.environ.get("LVIDEO_UPDATE_API") or "https://api.github.com").strip()
    delete_source = _env_bool("LVIDEO_DELETE_SOURCE")
    transmission_url = (os.environ.get("LVIDEO_TRANSMISSION_URL") or "").strip()
    transmission_username = (os.environ.get("LVIDEO_TRANSMISSION_USERNAME") or "").strip()
    transmission_password = os.environ.get("LVIDEO_TRANSMISSION_PASSWORD") or ""
    qbittorrent_url = (os.environ.get("LVIDEO_QBITTORRENT_URL") or "").strip()
    qbittorrent_username = (os.environ.get("LVIDEO_QBITTORRENT_USERNAME") or "").strip()
    qbittorrent_password = os.environ.get("LVIDEO_QBITTORRENT_PASSWORD") or ""
    mdc_url = (os.environ.get("LVIDEO_MDC_URL") or "").strip()
    mdc_username = (os.environ.get("LVIDEO_MDC_USERNAME") or "").strip()
    mdc_password = os.environ.get("LVIDEO_MDC_PASSWORD") or ""
    source_mount = (os.environ.get("LVIDEO_SOURCE_MOUNT") or "/source").strip() or "/source"
    anime_root = (
        os.environ.get("LVIDEO_ANIME_ROOT")
        or os.path.join(source_mount, ANIME_ROOT_NAME)
    ).strip()
    manga_root = (
        os.environ.get("LVIDEO_MANGA_ROOT")
        or os.path.join(source_mount, MANGA_ROOT_NAME)
    ).strip()
    config = Config(
        roots=roots,
        cache_dir=cache_dir,
        host=args.host,
        port=args.port,
        ffmpeg=ffmpeg,
        ffprobe=ffprobe,
        update_token=update_token or None,
        github_token=github_token or None,
        update_repo=update_repo,
        update_ref=update_ref,
        update_api=update_api,
        delete_source=delete_source,
        transmission_url=transmission_url,
        transmission_username=transmission_username,
        transmission_password=transmission_password,
        qbittorrent_url=qbittorrent_url,
        qbittorrent_username=qbittorrent_username,
        qbittorrent_password=qbittorrent_password,
        mdc_url=mdc_url,
        mdc_username=mdc_username,
        mdc_password=mdc_password,
        source_mount=source_mount,
        anime_root=anime_root,
        manga_root=manga_root,
    )

    _log(f"{APP_NAME} v{APP_VERSION}")
    _log(f"媒体目录：{', '.join(str(root) for root in roots)}")
    _log(f"动漫目录：{anime_root}")
    _log(f"漫画目录：{manga_root}")
    _log(f"缓存目录：{cache_dir}")
    if update_token:
        _log(f"代码更新：已启用（{update_repo}@{update_ref}）")
        if not github_token:
            _log("代码更新：未配置 LVIDEO_GITHUB_TOKEN（仅适用于公开仓库）")
    else:
        _log("代码更新：未启用（设置 LVIDEO_UPDATE_TOKEN 后可用）")
    if not ffmpeg:
        _log("警告：未找到 ffmpeg，转码和视频截帧功能不可用")
    if not ffprobe:
        _log("警告：未找到 ffprobe，无法读取视频格式")

    try:
        app = App(config)
    except Exception:
        print("初始化失败：\n" + traceback.format_exc(), file=sys.stderr)
        return 1

    for candidate in app.hardware.candidates:
        state = "可用" if candidate["ok"] else "不可用"
        suffix = f"：{candidate['error']}" if candidate.get("error") else ""
        _log(f"  GPU {candidate['label']} — {state}{suffix}")

    class BoundHandler(Handler):
        pass

    BoundHandler.app = app
    try:
        server = ThreadingServer((config.host, config.port), BoundHandler)
    except OSError as exc:
        print(f"无法监听 {config.host}:{config.port}：{exc}", file=sys.stderr)
        app.shutdown()
        return 1

    app.start()
    _log(f"Web 界面：http://{config.host}:{config.port}/")
    for address in _local_addresses():
        _log(f"  LAN 访问：http://{address}:{config.port}/")
    _log("自动扫描只读；详情页或卡片菜单手动删除会移除本地视频文件和空文件夹。按 Ctrl+C 停止。")

    stopping = threading.Event()

    def request_shutdown(signum: int, frame: Any) -> None:
        if stopping.is_set():
            return
        stopping.set()
        _log(f"收到退出信号 {signum}，正在停止…")
        threading.Thread(target=server.shutdown, daemon=True).start()

    signal.signal(signal.SIGINT, request_shutdown)
    signal.signal(signal.SIGTERM, request_shutdown)

    try:
        server.serve_forever(poll_interval=0.3)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        app.shutdown()
        _log("已停止")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
