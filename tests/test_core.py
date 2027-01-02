#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L-VIDEO 核心识别逻辑测试。

运行：python3 -m unittest discover -s tests -v
依赖：ffmpeg / ffprobe（用于集成测试；不存在时自动跳过）。
"""

from __future__ import annotations

import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.parse
import urllib.request
import zipfile
from unittest import mock

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import server  # noqa: E402


FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


class _FakeHTTPResponse:
    def __init__(self, body: bytes) -> None:
        self._body = body

    def read(self) -> bytes:
        return self._body

    def __enter__(self) -> "_FakeHTTPResponse":
        return self

    def __exit__(self, *_exc: object) -> bool:
        return False


class NameAndRangeTests(unittest.TestCase):
    def test_video_name_parser(self) -> None:
        cases = {
            "星际穿越.2014.1080p.BluRay.x264": ("星际穿越", 2014, None, None, False),
            "Blade.Runner.2049.2017.2160p.x265": ("Blade Runner 2049", 2017, None, None, False),
            "1917": ("1917", None, None, None, False),
            "Charlotte's Web (2006)": ("Charlotte's Web", 2006, None, None, False),
            "Show.Name.S01E02.The.Title.1080p.WEB-DL": ("The Title", None, 1, 2, True),
            "Another.Show.1x02.720p": ("Another Show", None, 1, 2, True),
            "某剧.第1季.第2集.1080p": ("某剧", None, 1, 2, True),
            "Dune Part Two (2024) [2160p HDR]": ("Dune Part Two", 2024, None, None, False),
        }
        for stem, expected in cases.items():
            with self.subTest(stem=stem):
                parsed = server.parse_video_name(stem)
                self.assertEqual(
                    (parsed["title"], parsed["year"], parsed["season"], parsed["episode"], parsed["is_tv"]),
                    expected,
                )
        self.assertEqual(server.make_episode_code(1, 2), "S01E02")
        self.assertEqual(server.make_episode_code(None, 2), "E02")

    def test_range_header(self) -> None:
        self.assertIsNone(server._range_header(None, 100))
        self.assertEqual(server._range_header("bytes=0-9", 100), (0, 9))
        self.assertEqual(server._range_header("bytes=90-", 100), (90, 99))
        self.assertEqual(server._range_header("bytes=-10", 100), (90, 99))
        self.assertEqual(server._range_header("bytes=0-500", 100), (0, 99))
        self.assertEqual(server._range_header("bytes=100-", 100), "invalid")
        self.assertEqual(server._range_header("bytes=9-2", 100), "invalid")
        self.assertIsNone(server._range_header("bytes=0-1,3-4", 100))

    def test_rotation_metadata(self) -> None:
        self.assertEqual(server._normalize_rotation("90"), 90)
        self.assertEqual(server._normalize_rotation(-90), 270)
        self.assertEqual(server._normalize_rotation(540), 180)
        self.assertEqual(server._normalize_rotation(None), 0)
        self.assertEqual(
            server._stream_rotation({
                "side_data_list": [{"side_data_type": "Display Matrix", "rotation": 270}],
            }),
            270,
        )
        self.assertEqual(
            server._stream_rotation({"side_data_list": [{"side_data_type": "Display Matrix", "rotation": 90}], "tags": {"rotate": "270"}}),
            90,
        )
        self.assertEqual(server._stream_rotation({"tags": {"rotate": "90"}}), 90)
        self.assertEqual(server._stream_rotation({}), 0)


class NfoTests(unittest.TestCase):
    def test_nfo_reading_and_image_candidates(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "library"
            root.mkdir()
            (root / "poster.jpg").write_bytes(b"fake")
            (root / "fanart.jpg").write_bytes(b"fake")
            (root / "actor.jpg").write_bytes(b"fake")
            (base / "outside.jpg").write_bytes(b"outside")
            nfo = root / "movie.nfo"
            nfo.write_text(
                """<?xml version="1.0" encoding="UTF-8"?>
<movie>
  <title>测试电影</title>
  <originaltitle>Test Movie</originaltitle>
  <year>2024</year>
  <plot>第一行
第二行</plot>
  <genre>科幻</genre><genre>冒险</genre>
  <rating>8.4</rating>
  <thumb aspect="poster">poster.jpg</thumb>
  <fanart><thumb>fanart.jpg</thumb></fanart>
  <actor><name>A</name><thumb>actor.jpg</thumb></actor>
</movie>
""",
                encoding="utf-8",
            )
            info = server.NfoReader().get(str(nfo))
            self.assertIsNotNone(info)
            assert info is not None
            self.assertEqual(info["title"], "测试电影")
            self.assertEqual(info["original_title"], "Test Movie")
            self.assertEqual(info["year"], 2024)
            self.assertEqual(info["genres"], ["科幻", "冒险"])
            self.assertEqual(info["rating"], 8.4)
            self.assertIn("第一行\n第二行", info["overview"])
            self.assertEqual(info["poster_values"], ["poster.jpg"])
            self.assertEqual(info["backdrop_values"], ["fanart.jpg"])
            self.assertNotIn("actor.jpg", info["poster_values"] + info["backdrop_values"])
            self.assertEqual(
                server._resolve_nfo_image("poster.jpg", str(root), [root.resolve()]),
                (root / "poster.jpg").resolve(),
            )
            self.assertIsNone(server._resolve_nfo_image("https://example.com/x.jpg", str(root), [root.resolve()]))
            self.assertIsNone(server._resolve_nfo_image("../outside.jpg", str(root), [root.resolve()]))


def _make_video(path: pathlib.Path, seconds: int = 1) -> None:
    if not FFMPEG:
        raise RuntimeError("ffmpeg not available")
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", f"testsrc2=size=320x240:rate=24:duration={seconds}",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "64k", "-shortest", str(path),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def _make_image(path: pathlib.Path) -> None:
    if not FFMPEG:
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(
        [
            FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
            "-f", "lavfi", "-i", "color=c=0x244466:size=300x450",
            "-frames:v", "1", str(path),
        ],
        check=True,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
    )


def _wait_snapshot(library: server.Library, predicate, timeout: float = 10.0):
    deadline = time.time() + timeout
    snapshot = library.snapshot()
    while time.time() < deadline:
        snapshot = library.snapshot()
        if predicate(snapshot):
            return snapshot
        time.sleep(0.08)
    return snapshot


@unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg 与 ffprobe")
class LibraryScanTests(unittest.TestCase):
    def test_library_detection(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            library_root = base / "library"
            outside = base / "outside"
            library_root.mkdir()
            outside.mkdir()

            # 电影：同名海报 + NFO + 硬链接
            movie_dir = library_root / "Demo Movie (2024)"
            movie_dir.mkdir()
            _make_video(outside / "Demo.Movie.2024.1080p.mp4")
            movie = movie_dir / "Demo.Movie.2024.1080p.mp4"
            os.link(outside / "Demo.Movie.2024.1080p.mp4", movie)
            _make_image(movie_dir / "poster.jpg")
            (movie_dir / "Demo.Movie.2024.1080p.nfo").write_text(
                """<movie><title>Demo &amp; Movie</title><year>2024</year>
<plot>Line one
Line two</plot><genre>Sci-Fi</genre>
<thumb aspect="poster">poster.jpg</thumb></movie>""",
                encoding="utf-8",
            )

            # 只有一张任意命名的图片：应被当作目录图片
            single_dir = library_root / "Single Image (2020)"
            single_dir.mkdir()
            _make_video(single_dir / "Single.Image.2020.1080p.mkv")
            _make_image(single_dir / "random-artwork.jpg")

            # 剧集：上一级目录海报
            show_dir = library_root / "Parent Show (2021)"
            season_dir = show_dir / "Season 01"
            season_dir.mkdir(parents=True)
            _make_video(season_dir / "Parent.Show.S01E01.Pilot.720p.mkv")
            _make_image(show_dir / "poster.jpg")

            library = server.Library(
                roots=[library_root.resolve()],
                cache_dir=base / "cache",
                nfo_reader=server.NfoReader(),
                ffprobe=FFPROBE,
            )
            library.start()
            try:
                snapshot = _wait_snapshot(
                    library,
                    lambda value: value["count"] == 3 and not value["scanning"],
                    timeout=10,
                )
            finally:
                library.stop()
            self.assertIsNone(snapshot["scan_error"])
            self.assertEqual(snapshot["count"], 3)
            by_title = {item["title"]: item for item in snapshot["items"]}
            self.assertIn("Demo & Movie", by_title)

            movie_item = by_title["Demo & Movie"]
            self.assertEqual(movie_item["year"], 2024)
            self.assertEqual(movie_item["poster_source"], "nfo")
            self.assertEqual(movie_item["poster_label"], "NFO 海报")
            self.assertTrue(movie_item["hardlinked"])
            self.assertEqual(movie_item["link_count"], 2)
            self.assertTrue(movie_item["direct_playable"])
            self.assertIn("Line one\nLine two", movie_item["overview"])
            self.assertEqual(movie_item["media"]["video"]["codec"], "h264")
            self.assertEqual(movie_item["media"]["container"], "MP4")

            single_item = by_title["Single Image"]
            self.assertEqual(single_item["year"], 2020)
            self.assertEqual(single_item["poster_source"], "folder")
            self.assertEqual(single_item["poster_label"], "目录图片")
            self.assertFalse(single_item["direct_playable"])
            self.assertEqual(single_item["media"]["container"], "MKV")

            episode_item = by_title["Pilot"]
            self.assertEqual(episode_item["series_title"], "Parent Show")
            self.assertEqual(episode_item["episode_code"], "S01E01")
            self.assertEqual(episode_item["poster_source"], "parent")
            self.assertEqual(episode_item["poster_label"], "剧集海报")

    def test_anime_series_metadata_and_ignored_items(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            legacy = base / "library"
            anime_root = base / "cartoon"
            videos = [
                anime_root / "妹妹的日常" / "01.mp4",
                anime_root / "妹妹的日常" / "2.mp4",
                anime_root / "妹妹的日常" / "10.mp4",
                anime_root / "妹妹的日常" / "测试_11.mp4",
                anime_root / "妹妹的日常" / "预览" / "12.mp4",
                anime_root / "AI 成人短剧4部" / "连载中-催眠神瞳" / "01.mp4",
                anime_root / "AI 成人短剧4部" / "连载中-9PM-黑暗圣经 AI成人短剧" / "第一季" / "01.mp4",
                anime_root / "AI 成人短剧4部" / "连载中-9PM-黑暗圣经 AI成人短剧" / "第一季" / "02.mp4",
                anime_root / "孤立.mp4",
                legacy / "动漫" / "旧系列" / "ep1.mp4",
                legacy / "动漫" / "旧系列" / "ep2.mp4",
                legacy / "动漫" / "旧系列" / "预览" / "ep3.mp4",
                legacy / "动漫" / "旧系列" / "测试.mp4",
                legacy / "电影" / "test.mp4",
                legacy / "电影" / "sample.mp4",
            ]
            for path in videos:
                _make_video(path)

            library = server.Library(
                roots=[legacy.resolve(), anime_root.resolve()],
                cache_dir=base / "cache",
                nfo_reader=server.NfoReader(),
                ffprobe=FFPROBE,
            )
            library.start()
            try:
                snapshot = _wait_snapshot(
                    library,
                    lambda value: value["count"] == 11 and not value["scanning"],
                    timeout=20,
                )
            finally:
                library.stop()
            self.assertIsNone(snapshot["scan_error"])
            self.assertEqual(snapshot["count"], 11)
            by_path = {pathlib.Path(item["path"]): item for item in snapshot["items"]}

            ignored = [
                anime_root / "妹妹的日常" / "测试_11.mp4",
                anime_root / "妹妹的日常" / "预览" / "12.mp4",
                legacy / "动漫" / "旧系列" / "预览" / "ep3.mp4",
                legacy / "动漫" / "旧系列" / "测试.mp4",
            ]
            for path in ignored:
                self.assertNotIn(path, by_path)

            for name in ("test.mp4", "sample.mp4"):
                movie = by_path[legacy / "电影" / name]
                self.assertEqual(movie["category"], "影视")
                self.assertNotIn("anime_series_key", movie)

            sister_items = sorted(
                (
                    item for item in snapshot["items"]
                    if item.get("anime_series_path") == "妹妹的日常"
                ),
                key=lambda item: item["anime_series_index"],
            )
            self.assertEqual(
                [item["filename"] for item in sister_items],
                ["01.mp4", "2.mp4", "10.mp4"],
            )
            self.assertEqual([item["anime_series_index"] for item in sister_items], [1, 2, 3])
            self.assertEqual({item["anime_series_count"] for item in sister_items}, {3})
            self.assertEqual({item["anime_series_title"] for item in sister_items}, {"妹妹的日常"})
            self.assertEqual(len({item["anime_series_key"] for item in sister_items}), 1)
            sister_key = sister_items[0]["anime_series_key"]
            self.assertEqual(len(sister_key), 16)
            int(sister_key, 16)

            ai_item = by_path[
                anime_root / "AI 成人短剧4部" / "连载中-催眠神瞳" / "01.mp4"
            ]
            self.assertEqual(ai_item["anime_series_title"], "连载中-催眠神瞳")
            self.assertEqual(
                ai_item["anime_series_path"],
                "AI 成人短剧4部/连载中-催眠神瞳",
            )
            self.assertEqual(ai_item["anime_series_count"], 1)

            season_items = sorted(
                (
                    item for item in snapshot["items"]
                    if item.get("anime_series_title") == "第一季"
                ),
                key=lambda item: item["anime_series_index"],
            )
            self.assertEqual([item["anime_series_index"] for item in season_items], [1, 2])
            self.assertEqual({item["anime_series_count"] for item in season_items}, {2})
            self.assertEqual(
                season_items[0]["anime_series_path"],
                "AI 成人短剧4部/连载中-9PM-黑暗圣经 AI成人短剧/第一季",
            )
            self.assertNotEqual(season_items[0]["anime_series_key"], ai_item["anime_series_key"])

            legacy_items = sorted(
                (
                    item for item in snapshot["items"]
                    if item.get("anime_series_path") == "旧系列"
                ),
                key=lambda item: item["anime_series_index"],
            )
            self.assertEqual([item["anime_series_index"] for item in legacy_items], [1, 2])
            self.assertEqual({item["anime_series_count"] for item in legacy_items}, {2})
            self.assertEqual({item["anime_series_title"] for item in legacy_items}, {"旧系列"})
            self.assertNotEqual(legacy_items[0]["anime_series_key"], sister_key)

            orphan = by_path[anime_root / "孤立.mp4"]
            self.assertEqual(orphan["anime_series_title"], "未分类")
            self.assertEqual(orphan["anime_series_path"], "")
            self.assertEqual(orphan["anime_series_count"], 1)
            self.assertEqual(orphan["anime_series_index"], 1)

            for item in snapshot["items"]:
                if item["category"] != "动漫":
                    continue
                self.assertEqual(len(item["anime_series_key"]), 16)
                int(item["anime_series_key"], 16)


@unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg 与 ffprobe")
class LiveWatchTests(unittest.TestCase):
    def test_event_driven_ingest_waits_for_completion_and_stays_idle(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            library_root = base / "library"
            seed_dir = base / "seed"
            library_root.mkdir()
            _make_video(seed_dir / "seed.mp4")

            library = server.Library(
                roots=[library_root.resolve()],
                cache_dir=base / "cache",
                nfo_reader=server.NfoReader(),
                ffprobe=FFPROBE,
            )
            library.start()
            try:
                initial = _wait_snapshot(
                    library,
                    lambda value: value["last_scan"] > 0 and not value["scanning"],
                    timeout=10,
                )
                if initial.get("watch_mode") != "inotify":
                    self.skipTest(f"当前环境无法使用 inotify：{initial.get('watch_error')}")

                # 硬链接创建是完整的，事件到达后只需一次防抖读取。
                os.link(seed_dir / "seed.mp4", library_root / "Fast.2025.1080p.mp4")
                snapshot = _wait_snapshot(
                    library,
                    lambda value: value["count"] == 1 and not value["scanning"],
                    timeout=10,
                )
                self.assertEqual(snapshot["count"], 1)
                idle_scan = snapshot["last_scan"]
                time.sleep(2.2)
                self.assertEqual(library.snapshot()["last_scan"], idle_scan)

                # 正在写入的文件不能被读取；即使旁边出现了海报触发扫描，也要等 close_write。
                data = (seed_dir / "seed.mp4").read_bytes()
                slow = library_root / "Slow.2025.1080p.mp4"
                with open(slow, "wb") as handle:
                    handle.write(data[:len(data) // 2])
                    handle.flush()
                    _make_image(library_root / "poster.jpg")
                    time.sleep(2.2)
                    mid = library.snapshot()
                    self.assertEqual(mid["count"], 1)
                    # 还有文件在写入时，连海报触发的读取也要延后；空闲读取时间不应变化。
                    self.assertEqual(mid["last_scan"], idle_scan)
                    self.assertGreaterEqual(mid["writing"], 1)
                    handle.write(data[len(data) // 2:])
                    handle.flush()

                snapshot = _wait_snapshot(
                    library,
                    lambda value: value["count"] == 2 and not value["scanning"],
                    timeout=10,
                )
                self.assertEqual(snapshot["count"], 2)
                idle_scan = snapshot["last_scan"]
                time.sleep(2.2)
                self.assertEqual(library.snapshot()["last_scan"], idle_scan)
                self.assertEqual(library.snapshot()["pending_new"], 0)
            finally:
                library.stop()


class CommandBuilderTests(unittest.TestCase):
    def test_hardware_commands_use_expected_filters_and_encoders(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(
                ffmpeg=FFMPEG or "ffmpeg",
                cache_dir=cache,
                hardware=server.HardwareDetector(FFMPEG, cache),
            )
            item = {
                "path": str(cache / "input.mkv"),
                "media": {
                    "video": {"width": 1920, "height": 1080, "fps": 24.0, "index": 0},
                    "audio": {"index": 1},
                },
            }
            methods = {
                "cuda": server.TranscodeMethod("cuda", "CUDA", "CUDA", "CUDA", "0"),
                "cuda_sw": server.CUDA_SW_METHOD,
                "nvenc": server.NVENC_METHOD,
                "vaapi": server.TranscodeMethod("vaapi", "VAAPI", "VAAPI", "VAAPI", "/dev/dri/renderD128"),
                "qsv": server.TranscodeMethod("qsv", "QSV", "QSV", "QSV", "/dev/dri/renderD128"),
                "cpu": server.CPU_METHOD,
            }
            expected = {
                "cuda": ("scale_cuda=w=1920:h=1080:format=nv12", "h264_nvenc"),
                "cuda_sw": ("scale=1920:1080:flags=bicubic,format=yuv420p", "h264_nvenc"),
                "nvenc": ("scale=1920:1080:flags=bicubic,format=yuv420p", "h264_nvenc"),
                "vaapi": ("scale_vaapi=w=1920:h=1080:format=nv12", "h264_vaapi"),
                "qsv": ("scale_qsv=w=1920:h=1080:format=nv12", "h264_qsv"),
                "cpu": ("scale=1920:1080:flags=bicubic,format=yuv420p", "libx264"),
            }
            try:
                for name, method in methods.items():
                    cmd, width, height, _, _ = manager._build_command(item, method, "auto", cache / "out")
                    self.assertEqual((width, height), (1920, 1080))
                    self.assertIn(expected[name][0], cmd)
                    self.assertIn(expected[name][1], cmd)
                    self.assertIn("hls", cmd)
                    self.assertIn("-muxdelay", cmd)
                    self.assertEqual(cmd[cmd.index("-muxdelay") + 1], "0")
                    self.assertIn("-muxpreload", cmd)
                    self.assertEqual(cmd[cmd.index("-muxpreload") + 1], "0")
                    self.assertNotIn("-extra_hw_frames", cmd)
                    if name in ("cuda", "cuda_sw"):
                        self.assertIn("-hwaccel", cmd)
                        self.assertLess(cmd.index("-hwaccel"), cmd.index("-i"))
                    elif name in ("nvenc", "cpu"):
                        self.assertNotIn("-hwaccel", cmd)
                cuda_cmd, *_ = manager._build_command(item, methods["cuda"], "720", cache / "out")
                self.assertIn("scale_cuda=w=1280:h=720:format=nv12", cuda_cmd)
                self.assertIn("-hwaccel_output_format", cuda_cmd)
                cuda_sw_cmd, *_ = manager._build_command(item, methods["cuda_sw"], "720", cache / "out")
                self.assertIn("-hwaccel", cuda_sw_cmd)
                self.assertNotIn("-hwaccel_output_format", cuda_sw_cmd)
                self.assertIn("h264_nvenc", cuda_sw_cmd)
                nvenc_cmd, *_ = manager._build_command(item, methods["nvenc"], "720", cache / "out")
                self.assertNotIn("-hwaccel", nvenc_cmd)
                self.assertIn("h264_nvenc", nvenc_cmd)

                vod_cmd, *_ = manager._build_command(
                    item, server.CPU_METHOD, "720", cache / "out",
                    vod=True, window=60, progressive=False
                )
                self.assertEqual(vod_cmd[vod_cmd.index("-hls_playlist_type") + 1], "vod")
                progressive_cmd, *_ = manager._build_command(
                    item, server.CPU_METHOD, "720", cache / "out",
                    vod=True, window=60, progressive=True
                )
                self.assertEqual(
                    progressive_cmd[progressive_cmd.index("-hls_playlist_type") + 1], "event"
                )

                seek_cmd, *_ = manager._build_command(
                    item, server.CPU_METHOD, "480", cache / "out", 12.5
                )
                self.assertLess(seek_cmd.index("-ss"), seek_cmd.index("-i"))
                self.assertEqual(seek_cmd[seek_cmd.index("-ss") + 1], "12.500")

                # 原画直连是显式选择，即使服务端保守判断浏览器通常不支持该封装，
                # 也应把原始文件交给浏览器尝试；失败后由前端提供转码回退。
                direct_item = {
                    "id": "test-item",
                    "direct_playable": False,
                    "media": {"video": {"codec": "hevc"}, "duration": 60},
                }
                direct = manager.play(direct_item, mode="direct", start=30)
                self.assertEqual(direct["kind"], "direct")
                self.assertEqual(direct["start"], 30.0)
                self.assertEqual(direct["url"], "/api/stream/test-item")

                # 手机竖拍常见：编码分辨率 640×360，显示矩阵旋转 90°。
                rotated_item = {
                    "path": str(cache / "portrait.mp4"),
                    "media": {
                        "video": {
                            "width": 640,
                            "height": 360,
                            "display_width": 360,
                            "display_height": 640,
                            "rotation": 90,
                            "fps": 24.0,
                            "index": 0,
                        },
                        "audio": {"index": 1},
                    },
                }
                self.assertEqual(server.PlaybackManager._target_dimensions(rotated_item["media"]["video"], "auto"), (360, 640))
                self.assertEqual(server.PlaybackManager._target_dimensions(rotated_item["media"]["video"], "480"), (270, 480))
                portrait_cmd, width, height, _, _ = manager._build_command(
                    rotated_item, server.CPU_METHOD, "auto", cache / "portrait-out"
                )
                self.assertEqual((width, height), (360, 640))
                self.assertIn("scale=360:640:flags=bicubic,format=yuv420p", portrait_cmd)
            finally:
                manager.shutdown()

    def test_anime_episode_order_places_decimals_after_base(self) -> None:
        names = [
            "1.5-IF线、妹妹留学.mp4",
            "1.5、妹妹的日常-小裤裤.mp4",
            "1、妹妹的日常.mp4",
            "2.5-IF线、山炮学长.mp4",
            "2、妹妹写小说.mp4",
            "10、大学前的浪漫暑假.mp4",
            "11.5、EXTRA-卿卿怒骂黄毛一分钟.mp4",
            "11、妹妹大学篇-开学的烦恼（上）.mp4",
            "4.5、妹妹看医生-起床了2.mp4",
            "4、妹妹看医生（超长篇）.mp4",
        ]
        ordered = sorted(names, key=server.anime_episode_sort_key)
        self.assertEqual(
            ordered,
            [
                "1、妹妹的日常.mp4",
                "1.5-IF线、妹妹留学.mp4",
                "1.5、妹妹的日常-小裤裤.mp4",
                "2、妹妹写小说.mp4",
                "2.5-IF线、山炮学长.mp4",
                "4、妹妹看医生（超长篇）.mp4",
                "4.5、妹妹看医生-起床了2.mp4",
                "10、大学前的浪漫暑假.mp4",
                "11、妹妹大学篇-开学的烦恼（上）.mp4",
                "11.5、EXTRA-卿卿怒骂黄毛一分钟.mp4",
            ],
        )

    def test_hardware_detection_prefers_nvidia_then_vaapi(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            detector = server.HardwareDetector(FFMPEG or "ffmpeg", cache)
            probe = cache / "probe.mp4"
            probe.write_bytes(b"x")
            calls: list[str] = []
            detector._ensure_probe_clip = lambda: probe  # type: ignore[method-assign]
            detector._detect_nvidia = lambda value: calls.append("nvidia")  # type: ignore[method-assign]
            detector._detect_vaapi = lambda value: calls.append("vaapi")  # type: ignore[method-assign]
            detector._detect_qsv = lambda value: calls.append("qsv")  # type: ignore[method-assign]
            detector.detect()
            self.assertEqual(calls, ["nvidia", "vaapi"])

    def test_normal_video_falls_back_to_cpu_when_gpu_fails(self) -> None:
        class FakeHardware:
            def __init__(self) -> None:
                self.methods = [
                    server.TranscodeMethod("vaapi", "VAAPI", "VAAPI", "VAAPI", "/dev/dri/renderD128"),
                ]

        class FakeSession:
            token = "cpu-session"
            start = 0.0
            dimensions = "1920x1080"

        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(None, cache, FakeHardware())
            calls: list[str] = []

            def fake_start(item, method, quality, label, start=0.0, vod=False, window=None):
                calls.append(method.id)
                if method.id == "cpu":
                    return FakeSession()
                raise server.PlaybackError("GPU 失败")

            manager._start_hls = fake_start  # type: ignore[method-assign]
            item = {
                "id": "test-item",
                "path": str(cache / "input.mp4"),
                "direct_playable": False,
                "media": {
                    "duration": 60,
                    "video": {"width": 1920, "height": 1080, "fps": 24.0, "index": 0},
                    "audio": {"index": 1},
                },
            }
            try:
                response = manager.play(item, mode="transcode", quality="1080")
                self.assertEqual(calls, ["vaapi", "cpu"])
                self.assertEqual(response["method"], "cpu")
                self.assertTrue(response["fallback"])
                self.assertIn("软件转码", response["note"])

                calls.clear()
                response = manager.play(item, mode="auto", quality="1080")
                self.assertEqual(calls, ["vaapi", "cpu"])
                self.assertEqual(response["method"], "cpu")

                # 显式 gpu 请求仍然不会悄悄回退 CPU。
                calls.clear()
                with self.assertRaises(server.PlaybackError):
                    manager.play(item, mode="gpu", quality="1080")
                self.assertEqual(calls, ["vaapi"])

                calls.clear()
                response = manager.play(item, mode="software", quality="1080")
                self.assertEqual(calls, ["cpu"])
                self.assertEqual(response["method"], "cpu")
                self.assertFalse(response["fallback"])
            finally:
                manager.shutdown()

    def test_cuda_retries_once_before_other_hardware(self) -> None:
        cuda = server.TranscodeMethod("cuda", "CUDA", "CUDA", "CUDA", "0")
        vaapi = server.TranscodeMethod("vaapi", "VAAPI", "VAAPI", "VAAPI", "/dev/dri/renderD128")
        qsv = server.TranscodeMethod("qsv", "QSV", "QSV", "QSV", "/dev/dri/renderD128")
        expanded = server.PlaybackManager._retry_methods([cuda, vaapi, qsv])
        self.assertEqual(
            [method.id for method in expanded],
            ["cuda", "cuda_sw", "nvenc", "cuda", "vaapi", "qsv"],
        )
        self.assertEqual(
            [method.id for method in server.PlaybackManager._retry_methods([vaapi])],
            ["vaapi"],
        )

        class FakeSession:
            token = "fake-session"
            start = 0.0
            dimensions = "1920x1080"

        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            hardware = server.HardwareDetector(None, cache)
            hardware.methods = [cuda, vaapi]
            manager = server.PlaybackManager(ffmpeg="ffmpeg", cache_dir=cache, hardware=hardware)
            calls: list[str] = []

            def fake_start(item, method, quality, label, start=0.0, vod=False, window=None):
                calls.append(method.id)
                if method.id in server.NVIDIA_METHOD_IDS:
                    raise server.PlaybackError("NVIDIA 启动失败")
                return FakeSession()

            manager._start_hls = fake_start  # type: ignore[method-assign]
            item = {
                "id": "test-item",
                "path": str(cache / "input.mp4"),
                "direct_playable": False,
                "media": {
                    "duration": 60,
                    "video": {
                        "width": 1920, "height": 1080, "fps": 24.0,
                        "index": 0, "rotation": 0,
                    },
                    "audio": {"index": 1},
                },
            }
            try:
                response = manager.play(item, mode="auto", quality="1080", start=0)
                self.assertEqual(calls, ["cuda", "cuda_sw", "nvenc", "cuda", "vaapi"])
                self.assertEqual(response["method"], "vaapi")
                self.assertTrue(response["fallback"])
                self.assertIn("核显硬解启动失败", response["note"])
            finally:
                manager.shutdown()


class NvidiaFallbackTests(unittest.TestCase):
    def test_nvenc_fallback_does_not_warn_about_other_gpu(self) -> None:
        class FakeHardware:
            def __init__(self) -> None:
                self.methods = [
                    server.TranscodeMethod("cuda", "CUDA", "CUDA", "CUDA", "0"),
                    server.TranscodeMethod("vaapi", "VAAPI", "VAAPI", "VAAPI", "/dev/dri/renderD128"),
                ]

        class FakeSession:
            token = "nvenc-session"
            start = 0.0
            dimensions = "1920x1080"

        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(None, cache, FakeHardware())
            calls: list[str] = []

            def fake_start(item, method, quality, label, start=0.0, vod=False, window=None):
                calls.append(method.id)
                if method.id in ("cuda", "cuda_sw"):
                    raise server.PlaybackError("NVDEC 校验失败")
                return FakeSession()

            manager._start_hls = fake_start  # type: ignore[method-assign]
            item = {
                "id": "test-item",
                "path": str(cache / "input.mp4"),
                "direct_playable": False,
                "media": {
                    "duration": 60,
                    "video": {"width": 1920, "height": 1080, "fps": 24.0, "index": 0},
                    "audio": {"index": 1},
                },
            }
            try:
                response = manager.play(item, mode="transcode", quality="1080")
                self.assertEqual(calls, ["cuda", "cuda_sw", "nvenc"])
                self.assertEqual(response["method"], "nvenc")
                self.assertTrue(response["fallback"])
                self.assertIsNone(response["note"])
            finally:
                manager.shutdown()


class HardwareProbeTests(unittest.TestCase):
    def test_probe_error_prefers_root_cause_over_generic_tail(self) -> None:
        message = server._probe_error(
            "[AVHWDeviceContext @ 0x1] Failed to initialise VAAPI connection: -1\n"
            "Failed to set value '/dev/dri/renderD128' for option 'vaapi_device': Input/output error\n"
            "Error parsing global options: Input/output error\n",
            "失败",
        )
        self.assertIn("Failed to initialise VAAPI connection", message)

    def test_nvidia_falls_back_to_nvenc_when_cuda_and_cuda_sw_fail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            detector = server.HardwareDetector("ffmpeg", pathlib.Path(td))
            probe = pathlib.Path(td) / "probe.mp4"
            probe.write_bytes(b"x")

            def fake_run(cmd, timeout=20, env=None):
                if "scale_cuda" in cmd:
                    return 1, "", "[h264 @ 0x1] Error while processing the decoded data for stream #0:0\n"
                if "-hwaccel" in cmd:
                    return 1, "", "[AVHWDeviceContext @ 0x1] NVDEC init failed: unsupported device\n"
                return 0, "", ""

            with mock.patch.object(server.Path, "exists", lambda self: True), \
                    mock.patch.object(server.os, "access", return_value=True), \
                    mock.patch.object(server, "_run_command", side_effect=fake_run):
                detector._detect_nvidia(probe)

            self.assertEqual([method.id for method in detector.methods], ["nvenc"])
            self.assertTrue(detector.candidates[-1]["ok"])
            self.assertEqual(
                [item["id"] for item in detector.diagnostics],
                ["nvidia:cuda", "nvidia:cuda_sw", "nvidia:nvenc"],
            )

    def test_nvidia_registers_only_cuda_when_full_pipeline_works(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            detector = server.HardwareDetector("ffmpeg", pathlib.Path(td))
            probe = pathlib.Path(td) / "probe.mp4"
            probe.write_bytes(b"x")
            with mock.patch.object(server.Path, "exists", lambda self: True), \
                    mock.patch.object(server.os, "access", return_value=True), \
                    mock.patch.object(server, "_run_command", return_value=(0, "", "")):
                detector._detect_nvidia(probe)
            self.assertEqual([method.id for method in detector.methods], ["cuda"])

    def test_vaapi_skips_nvidia_drm_node_and_uses_i965_when_ihd_fails(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            detector = server.HardwareDetector("ffmpeg", pathlib.Path(td))
            probe = pathlib.Path(td) / "probe.mp4"
            probe.write_bytes(b"x")
            calls: list[tuple[str, str | None]] = []

            def fake_run(cmd, timeout=20, env=None):
                node = cmd[cmd.index("-vaapi_device") + 1]
                driver = (env or {}).get("LIBVA_DRIVER_NAME")
                calls.append((node, driver))
                if driver == "iHD":
                    return 1, "", (
                        "Failed to initialise VAAPI connection: -1 (unknown libva error).\n"
                        "Error parsing global options: Input/output error\n"
                    )
                if driver == "i965":
                    return 0, "", ""
                return 1, "", "VAAPI auto 检测失败\n"

            with mock.patch.object(
                detector,
                "_render_nodes",
                return_value=["/dev/dri/renderD128", "/dev/dri/renderD129"],
            ), mock.patch.object(
                detector,
                "_dri_vendor",
                side_effect=lambda node: "0x8086" if node.endswith("128") else "0x10de",
            ), mock.patch.object(
                detector,
                "_dri_label",
                return_value="Intel / I915 / renderD128",
            ), mock.patch.object(
                server.os, "access", return_value=True
            ), mock.patch.object(
                server, "_run_command", side_effect=fake_run
            ):
                detector._detect_vaapi(probe)

            self.assertEqual(
                calls,
                [("/dev/dri/renderD128", "iHD"), ("/dev/dri/renderD128", "i965")],
            )
            self.assertEqual([method.id for method in detector.methods], ["vaapi"])
            self.assertEqual(
                detector.methods[0].env,
                (("LIBVA_DRIVER_NAME", "i965"),),
            )


class HlsHealthTests(unittest.TestCase):
    @unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg / ffprobe")
    def test_health_rejects_offset_or_audio_loss(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(
                FFMPEG, cache, server.HardwareDetector(None, cache), ffprobe=FFPROBE
            )
            try:
                good_dir = cache / "good"
                no_audio_dir = cache / "no_audio"
                offset_dir = cache / "offset"
                good_dir.mkdir()
                no_audio_dir.mkdir()
                offset_dir.mkdir()
                base = [
                    FFMPEG, "-hide_banner", "-loglevel", "error", "-nostdin", "-y",
                    "-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=1",
                    "-f", "lavfi", "-i", "sine=frequency=440:duration=1",
                    "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                    "-c:a", "aac", "-shortest", "-f", "mpegts",
                ]
                subprocess.run(base + [str(good_dir / "seg_00000.ts")], check=True)
                subprocess.run(
                    base[:2] + ["-f", "lavfi", "-i", "testsrc2=size=320x240:rate=25:duration=1"]
                    + ["-an", "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                       "-f", "mpegts", str(no_audio_dir / "seg_00000.ts")],
                    check=True,
                )
                subprocess.run(
                    base + ["-output_ts_offset", "100.2", str(offset_dir / "seg_00000.ts")],
                    check=True,
                )

                self.assertIsNone(manager._hls_health_error(good_dir, expect_audio=True))
                self.assertIn(
                    "没有音频",
                    manager._hls_health_error(no_audio_dir, expect_audio=True) or "",
                )
                self.assertIn(
                    "时间戳异常",
                    manager._hls_health_error(offset_dir, expect_audio=True) or "",
                )
            finally:
                manager.shutdown()


class CodeUpdaterTests(unittest.TestCase):
    def _zip(self, server_source: str, static: dict[str, str], extra: dict[str, str] | None = None) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as zf:
            root = "L-VIDEO-test/"
            zf.writestr(root + "server.py", server_source)
            for path, content in static.items():
                zf.writestr(root + "static/" + path, content)
            for path, content in (extra or {}).items():
                zf.writestr(root + path, content)
        return buffer.getvalue()

    def _app(self, base: pathlib.Path) -> pathlib.Path:
        app = base / "app"
        (app / "static").mkdir(parents=True)
        (app / "server.py").write_text("APP_VERSION = 'old'\n", encoding="utf-8")
        (app / "static" / "index.html").write_text("old index", encoding="utf-8")
        (app / "static" / "app.js").write_text("old app", encoding="utf-8")
        (app / "static" / "style.css").write_text("old style", encoding="utf-8")
        (app / "static" / "old-only.txt").write_text("old extra", encoding="utf-8")
        return app

    def test_managed_path_filter(self) -> None:
        self.assertTrue(server.CodeUpdater._is_managed("server.py"))
        self.assertTrue(server.CodeUpdater._is_managed("package/module.py"))
        self.assertTrue(server.CodeUpdater._is_managed("static/index.html"))
        self.assertTrue(server.CodeUpdater._is_managed("static/vendor/hls.min.js"))
        self.assertFalse(server.CodeUpdater._is_managed("tests/test_core.py"))
        self.assertFalse(server.CodeUpdater._is_managed("docs/readme.md"))
        self.assertFalse(server.CodeUpdater._is_managed("../evil.py"))
        self.assertFalse(server.CodeUpdater._is_managed("static/../evil.py"))
        self.assertFalse(server.CodeUpdater._is_managed("/evil.py"))
        self.assertFalse(server.CodeUpdater._is_managed("README.md"))
        self.assertFalse(server.CodeUpdater._is_managed("static/__pycache__/x.pyc"))

    def test_apply_archive_updates_code_and_static(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = self._app(pathlib.Path(td))
            updater = server.CodeUpdater(app, "owner/repo", "main", None, "http://127.0.0.1:1")
            archive = self._zip(
                "APP_VERSION = 'new'\n",
                {
                    "index.html": "new index",
                    "app.js": "new app",
                    "style.css": "new style",
                    "vendor/hls.min.js": "new vendor",
                },
                {
                    "helper.py": "VALUE = 1\n",
                    "README.md": "ignored",
                    "docs/guide.md": "ignored",
                    "tests/test_core.py": "ignored",
                },
            )
            result = updater._apply_archive(archive, "abc123")
            self.assertTrue(result.updated)
            self.assertFalse(result.up_to_date)
            self.assertEqual(result.revision, "abc123")
            self.assertIn("server.py", result.changed)
            self.assertIn("static", result.changed)
            self.assertEqual((app / "server.py").read_text(), "APP_VERSION = 'new'\n")
            self.assertEqual((app / "helper.py").read_text(), "VALUE = 1\n")
            self.assertEqual((app / "static" / "index.html").read_text(), "new index")
            self.assertEqual((app / "static" / "vendor" / "hls.min.js").read_text(), "new vendor")
            self.assertFalse((app / "static" / "old-only.txt").exists())
            self.assertFalse((app / "README.md").exists())
            self.assertFalse((app / "tests").exists())
            self.assertEqual(list(app.glob(".lvideo-update-*")), [])

            again = updater._apply_archive(archive, "abc123")
            self.assertFalse(again.updated)
            self.assertTrue(again.up_to_date)
            self.assertEqual(again.changed, [])

    def test_invalid_python_does_not_modify_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = self._app(pathlib.Path(td))
            updater = server.CodeUpdater(app, "owner/repo", "main", None, "http://127.0.0.1:1")
            archive = self._zip(
                "def broken(:\n",
                {
                    "index.html": "new",
                    "app.js": "new",
                    "style.css": "new",
                },
            )
            with self.assertRaises(server.UpdateError):
                updater._apply_archive(archive, "bad")
            self.assertEqual((app / "server.py").read_text(), "APP_VERSION = 'old'\n")
            self.assertEqual((app / "static" / "index.html").read_text(), "old index")
            self.assertTrue((app / "static" / "old-only.txt").exists())
            self.assertEqual(list(app.glob(".lvideo-update-*")), [])

    def test_path_traversal_entry_is_ignored(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            app = self._app(pathlib.Path(td))
            updater = server.CodeUpdater(app, "owner/repo", "main", None, "http://127.0.0.1:1")
            archive = self._zip(
                "APP_VERSION = 'new'\n",
                {
                    "index.html": "new",
                    "app.js": "new",
                    "style.css": "new",
                },
                {"static/../evil.py": "EVIL = True\n"},
            )
            result = updater._apply_archive(archive, "abc")
            self.assertTrue(result.updated)
            self.assertFalse((app / "evil.py").exists())
            self.assertFalse((app.parent / "evil.py").exists())


class RotatedPlaybackTests(unittest.TestCase):
    class FakeHardware:
        def __init__(self) -> None:
            self.methods = [
                server.TranscodeMethod("cuda", "CUDA", "CUDA", "CUDA", "0"),
            ]

    def _manager(self, cache: pathlib.Path):
        manager = server.PlaybackManager(None, cache, self.FakeHardware())
        attempts: list[str] = []

        def fake_start_hls(item, method, quality, quality_label, start=0.0):
            attempts.append(method.id)
            return server.Session(
                token="test",
                item_id=item["id"],
                method=method,
                directory=cache / "hls" / "test",
                process=None,  # type: ignore[arg-type]
                log_path=cache / "hls" / "test" / "ffmpeg.log",
                started_at=0.0,
                last_access=0.0,
                quality=quality_label,
                start=start,
                dimensions="360x640",
                width=360,
                height=640,
            )

        manager._start_hls = fake_start_hls  # type: ignore[method-assign]
        return manager, attempts

    def test_rotated_source_uses_software_transcode(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager, attempts = self._manager(cache)
            try:
                item = {
                    "id": "rotated",
                    "title": "Rotated",
                    "direct_playable": False,
                    "media": {
                        "video": {
                            "width": 640,
                            "height": 360,
                            "display_width": 360,
                            "display_height": 640,
                            "rotation": 90,
                            "index": 0,
                        },
                        "duration": 60,
                    },
                }
                result = manager.play(item, mode="transcode", quality="720")
                self.assertEqual(attempts, ["cpu"])
                self.assertEqual(result["method"], "cpu")
                with self.assertRaises(server.ApiError):
                    manager.play(item, mode="gpu", quality="720")
            finally:
                manager.shutdown()

            manager, attempts = self._manager(cache)
            try:
                upright = {
                    "id": "upright",
                    "title": "Upright",
                    "direct_playable": False,
                    "media": {
                        "video": {
                            "width": 640,
                            "height": 360,
                            "rotation": 0,
                            "index": 0,
                        },
                        "duration": 60,
                    },
                }
                result = manager.play(upright, mode="transcode", quality="720")
                self.assertEqual(attempts, ["cuda"])
                self.assertEqual(result["method"], "cuda")
            finally:
                manager.shutdown()


class VodHlsTests(unittest.TestCase):
    class FakeHardware:
        def __init__(self) -> None:
            self.methods = [
                server.TranscodeMethod("cuda", "CUDA", "CUDA", "CUDA", "0"),
            ]

    def _item(self, cache: pathlib.Path, codec: str = "h264") -> dict:
        return {
            "id": "vod-item",
            "path": str(cache / "input.mkv"),
            "title": "Vod",
            "direct_playable": False,
            "media": {
                "video": {
                    "width": 1920,
                    "height": 1080,
                    "display_width": 1920,
                    "display_height": 1080,
                    "rotation": 0,
                    "codec": codec,
                    "bit_depth": 8,
                    "pix_fmt": "yuv420p",
                    "fps": 24.0,
                    "index": 0,
                },
                "audio": {"index": 1, "codec": "aac"},
                "duration": 120.0,
            },
        }

    def test_vod_uses_bounded_window(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(None, cache, self.FakeHardware())
            calls: list[tuple] = []

            def fake_start_hls(
                item, method, quality, quality_label, start=0.0, vod=False, window=None
            ):
                calls.append((method.id, start, vod, window))
                return server.Session(
                    token="vod",
                    item_id=item["id"],
                    method=method,
                    directory=cache / "hls" / "vod",
                    process=None,  # type: ignore[arg-type]
                    log_path=cache / "hls" / "vod" / "ffmpeg.log",
                    started_at=0.0,
                    last_access=0.0,
                    quality=quality_label,
                    start=start,
                    dimensions="1920x1080",
                    width=1920,
                    height=1080,
                )

            manager._start_hls = fake_start_hls  # type: ignore[method-assign]
            try:
                result = manager.play(
                    self._item(cache), mode="transcode", quality="1080", start=30.0, vod=True
                )
                self.assertEqual(calls, [("cuda", 30.0, True, 300.0)])
                self.assertTrue(result["vod"])
                self.assertEqual(result["start"], 30.0)
                self.assertEqual(result["window_end"], 120.0)
            finally:
                manager.shutdown()

    def test_vod_progressive_forwards_early_event_window(self) -> None:
        class FakeSession:
            token = "progressive"
            start = 30.0
            dimensions = "1920x1080"

        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(None, cache, self.FakeHardware())
            calls: list[tuple] = []

            def fake_start_hls(
                item, method, quality, quality_label, start=0.0, vod=False, window=None,
                progressive=False
            ):
                calls.append((method.id, start, vod, window, progressive))
                return FakeSession()

            manager._start_hls = fake_start_hls  # type: ignore[method-assign]
            try:
                result = manager.play(
                    self._item(cache), mode="transcode", quality="1080",
                    start=30.0, vod=True, window=60.0, progressive=True
                )
                self.assertEqual(calls, [("cuda", 30.0, True, 60.0, True)])
                self.assertTrue(result["vod"])
                self.assertEqual(result["window_end"], 90.0)
            finally:
                manager.shutdown()

    def test_vod_can_request_short_initial_window(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(None, cache, self.FakeHardware())
            calls: list[tuple] = []

            def fake_start_hls(
                item, method, quality, quality_label, start=0.0, vod=False, window=None
            ):
                calls.append((method.id, start, vod, window))
                return server.Session(
                    token="short",
                    item_id=item["id"],
                    method=method,
                    directory=cache / "hls" / "short",
                    process=None,  # type: ignore[arg-type]
                    log_path=cache / "hls" / "short" / "ffmpeg.log",
                    started_at=0.0,
                    last_access=0.0,
                    quality=quality_label,
                    start=start,
                    dimensions="1280x720",
                    width=1280,
                    height=720,
                )

            manager._start_hls = fake_start_hls  # type: ignore[method-assign]
            try:
                result = manager.play(
                    self._item(cache),
                    mode="transcode",
                    quality="720",
                    start=0.0,
                    vod=True,
                    window=60.0,
                )
                self.assertEqual(calls, [("cuda", 0.0, True, 60.0)])
                self.assertEqual(result["window_end"], 60.0)
            finally:
                manager.shutdown()

    def test_vod_falls_back_to_cpu_when_gpu_unavailable(self) -> None:
        class NoHardware:
            methods: list = []

        class FakeSession:
            token = "cpu-vod"
            start = 0.0
            dimensions = "1920x1080"

        with tempfile.TemporaryDirectory() as td:
            cache = pathlib.Path(td)
            manager = server.PlaybackManager(None, cache, NoHardware())
            calls: list[tuple] = []

            def fake_start_hls(
                item, method, quality, quality_label, start=0.0, vod=False, window=None
            ):
                calls.append((method.id, start, vod, window))
                return FakeSession()

            manager._start_hls = fake_start_hls  # type: ignore[method-assign]
            try:
                result = manager.play(
                    self._item(cache), mode="transcode", quality="1080", vod=True
                )
                self.assertEqual(calls, [("cpu", 0.0, True, 120.0)])
                self.assertEqual(result["method"], "cpu")
                self.assertFalse(result["fallback"])
            finally:
                manager.shutdown()


class LinkSyncMonitorTests(unittest.TestCase):
    class FakeLibrary:
        def __init__(self, root):
            self.roots = [root]
        def snapshot(self):
            return {"revision": 0}

    def _app(self, base, current_groups, snapshot):
        app = object.__new__(server.App)
        app._link_sync_lock = threading.RLock()
        app._link_sync_path = base / "link_sync.json"
        app._link_sync_last_refresh = 0.0
        app._link_sync_last_revision = None
        app.source_root = base / "source"
        app.delete_source_enabled = True
        app.transmission_url = "http://tr/transmission/rpc"
        app.transmission_username = "admin"
        app.transmission_password = "pass"
        app.qbittorrent_url = "http://qb:8080"
        app.qbittorrent_username = "admin"
        app.qbittorrent_password = ""
        app.library = self.FakeLibrary(base / "library")
        app._link_current_groups = lambda: (current_groups, [])
        app._link_manager_snapshot = lambda: (snapshot, [])
        return app

    @staticmethod
    def _group(source, library, pending=None):
        file_stat = source.stat()
        identity = server.App._link_task_identity("Transmission", 1, "taskhash")
        now = server._now()
        return {
            "key": f"{file_stat.st_dev}:{file_stat.st_ino}",
            "source_dev": file_stat.st_dev,
            "source_inode": file_stat.st_ino,
            "size": file_stat.st_size,
            "source_paths": {str(source)},
            "libraries": {"lib-a": str(library)},
            "torrents": {
                identity: {
                    "manager": "Transmission",
                    "id": 1,
                    "hash": "taskhash",
                    "name": "Torrent",
                    "identity": identity,
                }
            },
            "first_seen": now,
            "last_seen": now,
            "pending_since": pending,
        }

    @staticmethod
    def _snapshot(size, present=True):
        identity = server.App._link_task_identity("Transmission", 1, "taskhash")
        if not present:
            return {"Transmission": {}}
        return {
            "Transmission": {
                identity: {
                    "manager": "Transmission",
                    "id": 1,
                    "hash": "taskhash",
                    "name": "Torrent",
                    "files": [{"name": "movie.mp4", "length": size}],
                }
            }
        }

    @staticmethod
    def _torrent(manager, hash_value, torrent_id, name="Torrent"):
        identity = server.App._link_task_identity(manager, torrent_id, hash_value)
        return identity, {
            "manager": manager,
            "id": torrent_id,
            "hash": hash_value,
            "name": name,
            "identity": identity,
        }

    def _files(self, base):
        source_root = base / "source"
        library_root = base / "library"
        source_root.mkdir()
        library_root.mkdir()
        source = source_root / "movie.mp4"
        source.write_bytes(b"video-data")
        library = library_root / "movie.mp4"
        os.link(source, library)
        return source, library, source_root, library_root

    def test_initial_cycle_only_builds_baseline(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, source_root, library_root = self._files(base)
            source_root.mkdir(exist_ok=True)
            group = self._group(source, library)
            snapshot = self._snapshot(source.stat().st_size)
            app = self._app(base, {group["key"]: group}, snapshot)
            app._link_sync_cycle()
            self.assertTrue(source.exists())
            self.assertTrue(library.exists())
            saved = app._link_load_map()
            self.assertIsNotNone(saved)
            self.assertEqual(len(saved), 1)

    def test_library_missing_waits_for_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            library.unlink()
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size))
            app._link_save_map([group])

            class FakeRpc:
                removed = []
                def __init__(self, *args, **kwargs):
                    pass
                def remove(self, ids, delete_data=True):
                    FakeRpc.removed.append((ids, delete_data))

            original = server.TransmissionRpc
            server.TransmissionRpc = FakeRpc
            try:
                app._link_sync_cycle()
                self.assertTrue(source.exists())
                self.assertIsNotNone(app._link_load_map()[0]["pending_since"])
                # 超过旧宽限期也不能自动删除，必须由用户确认。
                group = app._link_load_map()[0]
                group["pending_since"] = server._now() - 120
                app._link_save_map([group])
                app._link_sync_cycle()
                self.assertTrue(source.exists())
                self.assertEqual(FakeRpc.removed, [])
                result = app.link_sync_delete(group["key"])
            finally:
                server.TransmissionRpc = original
            self.assertTrue(result["deleted"])
            self.assertFalse(source.exists())
            self.assertEqual(FakeRpc.removed, [([1], True)])
            self.assertEqual(app._link_load_map(), [])

    def test_source_missing_waits_for_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            size = source.stat().st_size
            group = self._group(source, library)
            source.unlink()
            app = self._app(base, {}, self._snapshot(size))
            app._link_save_map([group])

            class FakeRpc:
                def __init__(self, *args, **kwargs):
                    pass
                def remove(self, ids, delete_data=True):
                    return None

            original = server.TransmissionRpc
            server.TransmissionRpc = FakeRpc
            try:
                app._link_sync_cycle()
                self.assertTrue(library.exists())
                saved = app._link_load_map()
                self.assertIsNotNone(saved[0]["pending_since"])
                result = app.link_sync_delete(saved[0]["key"])
            finally:
                server.TransmissionRpc = original
            self.assertTrue(result["deleted"])
            self.assertFalse(library.exists())
            self.assertEqual(app._link_load_map(), [])

    def test_task_missing_waits_for_confirmation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size, present=False))
            app._link_save_map([group])
            app._link_sync_cycle()
            self.assertTrue(source.exists())
            self.assertTrue(library.exists())
            saved = app._link_load_map()
            self.assertIsNotNone(saved[0]["pending_since"])
            result = app.link_sync_delete(saved[0]["key"])
            self.assertTrue(result["deleted"])
            self.assertFalse(source.exists())
            self.assertFalse(library.exists())
            self.assertEqual(app._link_load_map(), [])

    def test_pending_summary_and_detail_statuses(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            library.unlink()
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size))
            app._link_save_map([group])
            pending = app.link_sync_pending()
            self.assertEqual(pending["pending"], 1)
            self.assertEqual(pending["task_errors"], [])
            item = pending["items"][0]
            self.assertEqual(item["title"], "movie.mp4")
            self.assertEqual(
                [entry["status"] for entry in item["source_paths"]],
                ["ok"],
            )
            self.assertEqual(
                [entry["status"] for entry in item["libraries"]],
                ["missing"],
            )
            self.assertEqual(
                [entry["status"] for entry in item["torrents"]],
                ["present"],
            )
            self.assertIn(str(library), item["missing_libraries"])
            self.assertEqual(item["missing_sources"], [])
            self.assertEqual(app.link_sync_summary()["pending"], 1)

    def test_keep_ignores_repeat_and_restore_clears_ignore(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            library.unlink()
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size))
            app._link_save_map([group])
            app._link_sync_cycle()
            key = app._link_load_map()[0]["key"]
            result = app.link_sync_ignore(key)
            self.assertTrue(result["ignored"])
            saved = app._link_load_map()[0]
            self.assertIsNone(saved["pending_since"])
            self.assertTrue(saved["ignored_signature"])

            app._link_sync_cycle()
            saved = app._link_load_map()[0]
            self.assertIsNone(saved["pending_since"])
            self.assertEqual(app.link_sync_summary()["pending"], 0)
            with self.assertRaises(server.ApiError) as raised:
                app.link_sync_delete(key)
            self.assertEqual(raised.exception.status, 409)
            self.assertTrue(source.exists())

            os.link(source, library)
            app._link_sync_cycle(force_refresh=True)
            saved = app._link_load_map()[0]
            self.assertIsNone(saved["pending_since"])
            self.assertEqual(saved["ignored_signature"], "")

    def test_confirm_delete_rechecks_and_keeps_restored_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            library.unlink()
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size))
            app._link_save_map([group])
            app._link_sync_cycle()
            self.assertIsNotNone(app._link_load_map()[0]["pending_since"])
            os.link(source, library)
            result = app.link_sync_delete(app._link_load_map()[0]["key"])
            self.assertTrue(result["resolved"])
            self.assertFalse(result["deleted"])
            self.assertTrue(source.exists())
            self.assertTrue(library.exists())
            self.assertIsNone(app._link_load_map()[0]["pending_since"])

    def test_torrent_moved_from_qbittorrent_to_transmission_keeps_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            qb_identity, qb_torrent = self._torrent("qBittorrent", "taskhash", "taskhash")
            # 模拟上一轮已经进入“等待确认”，下一轮把 qB 任务加入 TR 后必须取消删除。
            group = self._group(source, library, pending=server._now() - 120)
            group["torrents"] = {qb_identity: qb_torrent}
            tr_identity, tr_torrent = self._torrent("Transmission", "taskhash", 7)
            snapshot = {
                "qBittorrent": {},
                "Transmission": {
                    tr_identity: {
                        **tr_torrent,
                        "files": [{"name": "movie.mp4", "length": source.stat().st_size}],
                    },
                },
            }
            app = self._app(base, {}, snapshot)
            app._link_save_map([group])
            app._link_sync_cycle()
            self.assertTrue(source.exists())
            self.assertTrue(library.exists())
            saved = app._link_load_map()
            self.assertEqual(len(saved), 1)
            self.assertIn(tr_identity, saved[0]["torrents"])
            self.assertNotIn(qb_identity, saved[0]["torrents"])
            self.assertIsNone(saved[0]["pending_since"])

    def test_torrent_removed_from_one_manager_but_other_task_present_keeps_files(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            qb_identity, qb_torrent = self._torrent("qBittorrent", "oldhash", "oldhash")
            tr_identity, tr_torrent = self._torrent("Transmission", "newhash", 8)
            group = self._group(source, library)
            group["torrents"] = {
                qb_identity: qb_torrent,
                tr_identity: tr_torrent,
            }
            snapshot = {
                "qBittorrent": {},
                "Transmission": {
                    tr_identity: {
                        **tr_torrent,
                        "files": [{"name": "movie.mp4", "length": source.stat().st_size}],
                    },
                },
            }
            app = self._app(base, {}, snapshot)
            app._link_save_map([group])
            app._link_sync_cycle()
            self.assertTrue(source.exists())
            self.assertTrue(library.exists())
            self.assertIsNone(app._link_load_map()[0]["pending_since"])

    def test_task_missing_triggers_full_mapping_refresh_before_delete(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            qb_identity, qb_torrent = self._torrent("qBittorrent", "oldhash", "oldhash")
            group = self._group(source, library)
            group["torrents"] = {qb_identity: qb_torrent}
            tr_identity, tr_torrent = self._torrent("Transmission", "newhash", 9)
            snapshot = {
                "qBittorrent": {},
                "Transmission": {
                    tr_identity: {
                        **tr_torrent,
                        "files": [{"name": "movie.mp4", "length": source.stat().st_size}],
                    },
                },
            }
            current = self._group(source, library)
            current["torrents"] = {tr_identity: tr_torrent}
            app = self._app(base, {current["key"]: current}, snapshot)
            app._link_save_map([group])
            # 跳过周期开头按时间触发的完整刷新，只验证“任务缺失”触发的确认刷新。
            app._link_sync_last_refresh = server._now()
            app._link_sync_last_revision = 0
            calls: list[int] = []

            def load_current():
                calls.append(1)
                return ({current["key"]: current}, [])

            app._link_current_groups = load_current
            app._link_sync_cycle()
            self.assertEqual(calls, [1])
            self.assertTrue(source.exists())
            self.assertTrue(library.exists())
            saved = app._link_load_map()[0]
            self.assertIn(tr_identity, saved["torrents"])
            self.assertIsNone(saved["pending_since"])

    def test_library_rename_is_updated_not_deleted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, old_library, _, library_root = self._files(base)
            new_library = library_root / "renamed.mp4"
            os.link(source, new_library)
            old_library.unlink()
            group = self._group(source, old_library)
            current = self._group(source, new_library)
            snapshot = self._snapshot(source.stat().st_size)
            app = self._app(base, {current["key"]: current}, snapshot)
            app._link_save_map([group])
            app._link_sync_cycle()
            self.assertTrue(source.exists())
            self.assertTrue(new_library.exists())
            saved = app._link_load_map()
            self.assertEqual(len(saved), 1)
            self.assertIn(str(new_library), saved[0]["libraries"].values())

    def test_multi_large_video_torrent_blocks_confirmed_delete(self) -> None:
        class FakeRpc:
            removed = []
            def __init__(self, *args, **kwargs):
                pass
            def remove(self, ids, delete_data=True):
                FakeRpc.removed.append((ids, delete_data))

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, source_root, _ = self._files(base)
            with source.open("wb") as handle:
                handle.truncate(60 * 1024 * 1024)
            # Recreate the library hardlink so the inode record has the large size.
            library = library.parent / "movie.mp4"
            library.unlink()
            os.link(source, library)
            group = self._group(source, library, pending=server._now() - 120)
            library.unlink()
            identity = server.App._link_task_identity("Transmission", 1, "taskhash")
            snapshot = {
                "Transmission": {
                    identity: {
                        "manager": "Transmission",
                        "id": 1,
                        "hash": "taskhash",
                        "name": "Pack",
                        "files": [
                            {"name": "movie.mp4", "length": 60 * 1024 * 1024},
                            {"name": "bonus.mp4", "length": 60 * 1024 * 1024},
                        ],
                    }
                }
            }
            app = self._app(base, {}, snapshot)
            app._link_save_map([group])
            original = server.TransmissionRpc
            server.TransmissionRpc = FakeRpc
            try:
                app._link_sync_cycle()
                self.assertTrue(source.exists())
                self.assertIsNotNone(app._link_load_map()[0]["pending_since"])
                with self.assertRaises(server.ApiError) as raised:
                    app.link_sync_delete(group["key"])
            finally:
                server.TransmissionRpc = original
            self.assertEqual(raised.exception.status, 409)
            self.assertTrue(source.exists())
            self.assertEqual(FakeRpc.removed, [])
            self.assertIsNotNone(app._link_load_map())

    def test_forget_link_library_removes_group(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size))
            app._link_save_map([group])
            app.forget_link_library("lib-a")
            self.assertEqual(app._link_load_map(), [])

    def test_cycle_publishes_pending_summary(self) -> None:
        class FakeBroker:
            def __init__(self) -> None:
                self.events: list[tuple[str, dict]] = []

            def publish(self, event: str, payload: dict) -> None:
                self.events.append((event, payload))

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self._files(base)
            library.unlink()
            group = self._group(source, library)
            app = self._app(base, {}, self._snapshot(source.stat().st_size))
            app.broker = FakeBroker()
            app._link_save_map([group])
            app._link_sync_cycle()
            events = [payload for name, payload in app.broker.events if name == "link-sync"]
            self.assertTrue(events)
            self.assertEqual(events[-1]["pending"], 1)
            self.assertEqual(events[-1]["ignored"], 0)


class LinkSyncHttpApiTests(unittest.TestCase):
    monitor = LinkSyncMonitorTests()

    def _server(self, app) -> str:
        class Handler(server.Handler):
            pass

        Handler.app = app  # type: ignore[assignment]
        httpd = server.ThreadingServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(httpd.server_close)
        self.addCleanup(httpd.shutdown)
        return f"http://127.0.0.1:{httpd.server_address[1]}"

    @staticmethod
    def _post(url: str, payload: dict, content_type: str | None = "application/json"):
        headers = {"Content-Type": content_type} if content_type else {}
        return urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )

    def test_summary_pending_detail_and_ignore_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self.monitor._files(base)
            library.unlink()
            group = self.monitor._group(source, library, pending=server._now())
            app = self.monitor._app(base, {}, self.monitor._snapshot(source.stat().st_size))
            app._link_save_map([group])
            base_url = self._server(app)

            with urllib.request.urlopen(base_url + "/api/link-sync/summary", timeout=10) as response:
                summary = json.loads(response.read().decode("utf-8"))
            self.assertEqual(summary["pending"], 1)

            with urllib.request.urlopen(base_url + "/api/link-sync/pending", timeout=10) as response:
                pending = json.loads(response.read().decode("utf-8"))
            self.assertEqual(pending["pending"], 1)
            item = pending["items"][0]
            self.assertEqual(item["source_paths"][0]["status"], "ok")
            self.assertEqual(item["libraries"][0]["status"], "missing")
            self.assertEqual(item["torrents"][0]["status"], "present")

            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(
                    self._post(
                        base_url + "/api/link-sync/delete",
                        {"key": group["key"]},
                    ),
                    timeout=10,
                )
            self.assertEqual(raised.exception.code, 400)

            with self.assertRaises(urllib.error.HTTPError) as raised:
                urllib.request.urlopen(
                    self._post(
                        base_url + "/api/link-sync/ignore",
                        {"key": group["key"]},
                        content_type=None,
                    ),
                    timeout=10,
                )
            self.assertEqual(raised.exception.code, 415)

            with urllib.request.urlopen(
                self._post(base_url + "/api/link-sync/ignore", {"key": group["key"]}),
                timeout=10,
            ) as response:
                result = json.loads(response.read().decode("utf-8"))
            self.assertTrue(result["ignored"])
            self.assertTrue(source.exists())
            with urllib.request.urlopen(base_url + "/api/link-sync/summary", timeout=10) as response:
                summary = json.loads(response.read().decode("utf-8"))
            self.assertEqual(summary["pending"], 0)
            self.assertEqual(summary["ignored"], 1)

    def test_confirmed_delete_endpoint_removes_source_and_task(self) -> None:
        class FakeRpc:
            removed = []

            def __init__(self, *args, **kwargs):
                pass

            def remove(self, ids, delete_data=True):
                FakeRpc.removed.append((ids, delete_data))

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, library, _, _ = self.monitor._files(base)
            library.unlink()
            group = self.monitor._group(source, library, pending=server._now())
            app = self.monitor._app(base, {}, self.monitor._snapshot(source.stat().st_size))
            app._link_save_map([group])
            base_url = self._server(app)
            original = server.TransmissionRpc
            server.TransmissionRpc = FakeRpc
            try:
                with urllib.request.urlopen(
                    self._post(
                        base_url + "/api/link-sync/delete",
                        {"key": group["key"], "confirm": True},
                    ),
                    timeout=10,
                ) as response:
                    result = json.loads(response.read().decode("utf-8"))
            finally:
                server.TransmissionRpc = original
            self.assertTrue(result["deleted"])
            self.assertFalse(source.exists())
            self.assertEqual(FakeRpc.removed, [([1], True)])
            self.assertEqual(app._link_load_map(), [])


class DiscoveryProbeTests(unittest.TestCase):
    def test_service_signatures(self) -> None:
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self):
                if self.path == "/api/v2/app/version":
                    body = b"v5.1.4"
                    self.send_response(200)
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                if self.path == "/api/auth/session":
                    body = json.dumps({
                        "authenticated": False,
                        "noAuth": False,
                        "csrfToken": "token",
                    }).encode("utf-8")
                    self.send_response(200)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                if self.path == "/transmission/rpc":
                    body = b"<h1>401: Unauthorized</h1>"
                    self.send_response(401)
                    self.send_header("Server", "Transmission")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args):
                return

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            base = f"http://127.0.0.1:{httpd.server_port}"
            self.assertTrue(server.App._probe_transmission_url(base + "/transmission/rpc"))
            self.assertTrue(server.App._probe_qbittorrent_url(base))
            self.assertTrue(server.App._probe_mdc_url(base))
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)


class MDCClientTests(unittest.TestCase):
    def test_login_uses_csrf_token_and_cookie(self) -> None:
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        state = {"login": 0}

        class Handler(BaseHTTPRequestHandler):
            def _json(self, data, status=200):
                payload = json.dumps(data).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                if self.path == "/api/auth/session":
                    cookie = self.headers.get("Cookie") or ""
                    if "mdc_sid=ok" in cookie:
                        self._json({"authenticated": True, "noAuth": False, "user": {"username": "admin"}})
                    else:
                        self.send_response(200)
                        self.send_header("Set-Cookie", "mdc_csrf=csrf; Path=/")
                        payload = json.dumps({
                            "authenticated": False,
                            "noAuth": False,
                            "csrfToken": "csrf-token",
                        }).encode("utf-8")
                        self.send_header("Content-Type", "application/json")
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length).decode("utf-8"))
                if self.path == "/api/auth/login":
                    state["login"] += 1
                    if (
                        self.headers.get("X-CSRF-Token") == "csrf-token"
                        and body == {"username": "admin", "password": "pass"}
                    ):
                        self.send_response(200)
                        self.send_header("Set-Cookie", "mdc_sid=ok; Path=/")
                        self.send_header("Content-Type", "application/json")
                        payload = b'{"ok":true}'
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                    else:
                        self._json({"error": "用户名或密码错误"}, 401)
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args):
                return

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            client = server.MDCClient(f"http://127.0.0.1:{httpd.server_port}", "admin", "pass")
            result = client.test_login()
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)
        self.assertEqual(result["ok"], True)
        self.assertEqual(result["username"], "admin")
        self.assertEqual(state["login"], 1)


class SettingsStoreTests(unittest.TestCase):
    def test_persist_masks_passwords_and_allows_clear(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source = base / "source"
            source.mkdir()
            defaults = server.RuntimeSettings(
                delete_source=True,
                transmission_url="http://tr:1311/transmission/rpc",
                transmission_username="admin",
                transmission_password="tr-secret",
                qbittorrent_url="http://qb:8080",
                qbittorrent_username="admin",
                qbittorrent_password="qb-secret",
                mdc_url="http://mdc:9208",
                mdc_username="admin",
                mdc_password="mdc-secret",
            )
            store = server.SettingsStore(base / "settings.json", defaults)
            app = object.__new__(server.App)
            app._settings_lock = threading.RLock()
            app._link_sync_lock = threading.RLock()
            app._link_sync_path = base / "link_sync.json"
            app.source_root = source
            app.settings_store = store
            app.runtime_settings = store.snapshot()
            app._apply_runtime_settings(app.runtime_settings)
            (base / "link_sync.json").write_text('{"groups": []}', encoding="utf-8")
            public = app.settings_public()
            self.assertTrue(public["transmission"]["password_set"])
            self.assertTrue(public["qbittorrent"]["password_set"])
            self.assertTrue(public["delete_source"])
            for section in ("transmission", "qbittorrent", "mdc"):
                self.assertNotIn("password", public[section])
            updated = app.update_settings({
                "delete_source": False,
                "transmission": {"password": "", "clear_password": False},
                "qbittorrent": {"password": "", "clear_password": True},
                "mdc": {"password": "new-mdc"},
            })
            self.assertFalse(updated["delete_source"])
            self.assertTrue(updated["transmission"]["password_set"])
            self.assertFalse(updated["qbittorrent"]["password_set"])
            self.assertTrue(updated["mdc"]["password_set"])
            self.assertFalse(app.delete_source_enabled)
            self.assertFalse((base / "link_sync.json").exists())
            saved = json.loads((base / "settings.json").read_text(encoding="utf-8"))
            self.assertEqual(saved["transmission_password"], "tr-secret")
            self.assertEqual(saved["qbittorrent_password"], "")
            self.assertEqual(saved["mdc_password"], "new-mdc")
            self.assertEqual((base / "settings.json").stat().st_mode & 0o777, 0o600)
            reloaded = server.SettingsStore(base / "settings.json", defaults)
            self.assertEqual(reloaded.snapshot().mdc_password, "new-mdc")

    def test_mapping_reports_hardlink_and_size_only_rows(self) -> None:
        class FakeLibrary:
            def __init__(self, items):
                self.items = items
            def snapshot(self):
                return {"items": self.items}

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source_root = base / "source"
            download = source_root / "download"
            download.mkdir(parents=True)
            source = download / "movie.mp4"
            source.write_bytes(b"same-size-video")
            library = base / "library"
            library.mkdir()
            linked = library / "movie.mp4"
            os.link(source, linked)
            other = library / "other.mp4"
            other.write_bytes(b"same-size-video")
            items = [
                {"id": "a", "title": "Movie", "filename": "movie.mp4", "path": str(linked), "hardlinked": True},
                {"id": "b", "title": "Other", "filename": "other.mp4", "path": str(other), "hardlinked": True},
            ]
            app = object.__new__(server.App)
            app.source_root = source_root
            app.library = FakeLibrary(items)
            by_size, count = app._library_hardlink_index()
            self.assertEqual(count, 2)
            rows = app._mapping_rows_for_file(
                "Transmission", 7, "Torrent",
                {"name": "movie.mp4", "length": source.stat().st_size},
                "/media/download", by_size,
            )
            self.assertEqual(len(rows), 2)
            self.assertEqual(sum(1 for row in rows if row["hardlink"]), 1)
            self.assertEqual(sum(1 for row in rows if not row["hardlink"]), 1)


class TransmissionRpcTests(unittest.TestCase):
    def test_session_retry_and_remove_payload(self) -> None:
        import base64
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

        received = []

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length)
                received.append({
                    "authorization": self.headers.get("Authorization"),
                    "session": self.headers.get("X-Transmission-Session-Id"),
                    "body": json.loads(body.decode("utf-8")),
                })
                if len(received) == 1:
                    self.send_response(409)
                    self.send_header("X-Transmission-Session-Id", "session-1")
                    self.end_headers()
                    return
                payload = json.dumps({"result": "success", "arguments": {}}).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def log_message(self, *args):
                return

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            rpc = server.TransmissionRpc(
                f"http://127.0.0.1:{httpd.server_port}/transmission/rpc",
                "admin",
                "pass",
            )
            rpc.remove([5], delete_data=True)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)
        self.assertEqual(len(received), 2)
        self.assertEqual(
            received[0]["authorization"],
            "Basic " + base64.b64encode(b"admin:pass").decode("ascii"),
        )
        self.assertIsNone(received[0]["session"])
        self.assertEqual(received[1]["session"], "session-1")
        self.assertEqual(received[1]["body"]["method"], "torrent-remove")
        self.assertEqual(received[1]["body"]["arguments"]["ids"], [5])
        self.assertTrue(received[1]["body"]["arguments"]["delete-local-data"])


class QBittorrentRpcTests(unittest.TestCase):
    def test_login_cookie_list_and_remove(self) -> None:
        import json
        import threading
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.parse import parse_qs

        received = {"login": 0, "delete": None}

        class Handler(BaseHTTPRequestHandler):
            def _has_cookie(self):
                return "SID=abc" in (self.headers.get("Cookie") or "")

            def _json(self, data):
                payload = json.dumps(data).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                self.wfile.write(payload)

            def do_GET(self):
                if self.path.startswith("/api/v2/torrents/info"):
                    if not self._has_cookie():
                        self.send_response(403)
                        self.end_headers()
                        return
                    self._json([{"hash": "h1", "name": "QB release"}])
                    return
                self.send_response(404)
                self.end_headers()

            def do_POST(self):
                length = int(self.headers.get("Content-Length") or 0)
                body = self.rfile.read(length).decode("utf-8")
                form = parse_qs(body)
                if self.path == "/api/v2/auth/login":
                    received["login"] += 1
                    if form.get("username") == ["admin"] and form.get("password") == ["pass"]:
                        payload = b"Ok."
                        self.send_response(200)
                        self.send_header("Set-Cookie", "SID=abc; Path=/")
                        self.send_header("Content-Length", str(len(payload)))
                        self.end_headers()
                        self.wfile.write(payload)
                    else:
                        self.send_response(200)
                        self.send_header("Content-Length", "6")
                        self.end_headers()
                        self.wfile.write(b"Fails.")
                    return
                if self.path == "/api/v2/torrents/delete":
                    if not self._has_cookie():
                        self.send_response(403)
                        self.end_headers()
                        return
                    received["delete"] = form
                    self.send_response(200)
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                self.send_response(404)
                self.end_headers()

            def log_message(self, *args):
                return

        httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        thread = threading.Thread(target=httpd.serve_forever, daemon=True)
        thread.start()
        try:
            rpc = server.QBittorrentRpc(
                f"http://127.0.0.1:{httpd.server_port}",
                "admin",
                "pass",
            )
            torrents = rpc.list_torrents()
            rpc.remove(["h1", "h2"], delete_data=True)
        finally:
            httpd.shutdown()
            httpd.server_close()
            thread.join(timeout=2)
        self.assertEqual(torrents, [{"hash": "h1", "name": "QB release"}])
        self.assertEqual(received["login"], 1)
        self.assertEqual(received["delete"]["hashes"], ["h1|h2"])
        self.assertEqual(received["delete"]["deleteFiles"], ["true"])


class CascadeDeleteTests(unittest.TestCase):
    def test_size_match_and_code_disambiguation(self) -> None:
        torrents = [
            {"id": 1, "name": "START-695", "files": [{"name": "a.mp4", "length": 100}]},
            {"id": 2, "name": "OTHER-1", "files": [{"name": "b.mp4", "length": 100}]},
        ]
        all_matches = server._match_transmission_torrents(torrents, 100)
        self.assertEqual({t["id"] for t, _ in all_matches}, {1, 2})
        narrowed = server._match_transmission_torrents(torrents, 100, "START-695")
        self.assertEqual([t["id"] for t, _ in narrowed], [1])

    def test_inode_verification_and_torrent_remove(self) -> None:
        class FakeLibrary:
            def __init__(self, item):
                self.item = item
            def get_item(self, item_id):
                return self.item

        class FakeRpc:
            removed = []
            def __init__(self, *args, **kwargs):
                pass
            def list_torrents(self):
                return [{
                    "id": 7,
                    "name": "START-695",
                    "downloadDir": "/media/download",
                    "files": [{"name": "movie.mp4", "length": self.file.stat().st_size}],
                }]
            def remove(self, ids, delete_data=True):
                FakeRpc.removed.append((ids, delete_data))

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source_root = base / "source"
            source_dir = source_root / "download"
            source_dir.mkdir(parents=True)
            source = source_dir / "movie.mp4"
            source.write_bytes(b"video-data")
            library = base / "library"
            library.mkdir()
            target = library / "movie.mp4"
            os.link(source, target)
            item = {"id": "item", "hidden": True, "path": str(target), "hardlinked": True}
            app = object.__new__(server.App)
            app.library = FakeLibrary(item)
            app.source_root = source_root
            app.transmission_url = "http://tr/transmission/rpc"
            app.transmission_username = "admin"
            app.transmission_password = "secret"
            app.transmission_ready = True
            app.qbittorrent_ready = False
            app.delete_source_enabled = True
            FakeRpc.file = source
            FakeRpc.removed = []
            original = server.TransmissionRpc
            server.TransmissionRpc = FakeRpc
            try:
                result = app.delete_source_for_item("item")
            finally:
                server.TransmissionRpc = original
            self.assertTrue(result["source_deleted"])
            self.assertEqual(result["torrent_removed"], ["START-695"])
            self.assertEqual(FakeRpc.removed, [([7], True)])

    def test_qbittorrent_inode_match_and_remove(self) -> None:
        class FakeLibrary:
            def __init__(self, item):
                self.item = item
            def get_item(self, item_id):
                return self.item

        class FakeQb:
            removed = []
            def __init__(self, *args, **kwargs):
                pass
            def list_torrents(self):
                return [{
                    "hash": "abc123",
                    "name": "QB release",
                    "save_path": "/media/download/刷流/天空",
                    "total_size": self.file.stat().st_size,
                }]
            def list_files(self, torrent_hash):
                return [{"name": "QB release/movie.mp4", "size": self.file.stat().st_size}]
            def remove(self, hashes, delete_data=True):
                FakeQb.removed.append((hashes, delete_data))

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source_root = base / "source"
            source_dir = source_root / "download" / "刷流" / "天空" / "QB release"
            source_dir.mkdir(parents=True)
            source = source_dir / "movie.mp4"
            source.write_bytes(b"video-data")
            library = base / "library"
            library.mkdir()
            target = library / "movie.mp4"
            os.link(source, target)
            item = {"id": "item", "path": str(target), "hardlinked": True}
            app = object.__new__(server.App)
            app.library = FakeLibrary(item)
            app.source_root = source_root
            app.transmission_ready = False
            app.qbittorrent_ready = True
            app.qbittorrent_url = "http://qb:8080"
            app.qbittorrent_username = ""
            app.qbittorrent_password = ""
            app.delete_source_enabled = True
            FakeQb.file = source
            FakeQb.removed = []
            original = server.QBittorrentRpc
            server.QBittorrentRpc = FakeQb
            try:
                result = app.delete_source_for_item("item")
            finally:
                server.QBittorrentRpc = original
            self.assertTrue(result["source_deleted"])
            self.assertEqual(result["torrent_removed"], ["QB release"])
            self.assertEqual(result["torrent_managers"], ["qBittorrent"])
            self.assertEqual(FakeQb.removed, [(["abc123"], True)])

    def test_shared_large_video_torrent_is_rejected(self) -> None:
        class FakeLibrary:
            def __init__(self, item):
                self.item = item
            def get_item(self, item_id):
                return self.item

        class FakeRpc:
            def __init__(self, *args, **kwargs):
                pass
            def list_torrents(self):
                return [{
                    "id": 8,
                    "name": "PACK",
                    "downloadDir": "/media/download",
                    "files": [
                        {"name": "episode1.mp4", "length": self.file.stat().st_size},
                        {"name": "episode2.mp4", "length": 60 * 1024 * 1024},
                    ],
                }]
            def remove(self, ids, delete_data=True):
                raise AssertionError("must not remove multi-video torrent")

        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source_root = base / "source"
            (source_root / "download").mkdir(parents=True)
            source = source_root / "download" / "episode1.mp4"
            source.write_bytes(b"episode-one")
            library = base / "library"
            library.mkdir()
            target = library / "episode1.mp4"
            os.link(source, target)
            item = {"id": "item", "path": str(target), "hardlinked": True}
            app = object.__new__(server.App)
            app.library = FakeLibrary(item)
            app.source_root = source_root
            app.transmission_url = "http://tr/transmission/rpc"
            app.transmission_username = "admin"
            app.transmission_password = "secret"
            app.transmission_ready = True
            app.qbittorrent_ready = False
            app.delete_source_enabled = True
            FakeRpc.file = source
            original = server.TransmissionRpc
            server.TransmissionRpc = FakeRpc
            try:
                with self.assertRaises(server.ApiError) as caught:
                    app.delete_source_for_item("item")
            finally:
                server.TransmissionRpc = original
            self.assertEqual(caught.exception.status, 409)


class EntrypointTests(unittest.TestCase):
    def test_supplementary_groups_survive_gosu(self) -> None:
        script = (ROOT_DIR / "docker-entrypoint.sh").read_text(encoding="utf-8")
        self.assertIn("stat -c '%g'", script)
        self.assertIn('exec gosu "$RUN_USER" "$@"', script)
        self.assertNotIn('exec gosu "$PUID:$PGID"', script)


class IsoSupportTests(unittest.TestCase):
    def test_iso_uses_bluray_protocol_and_forces_transcode(self) -> None:
        self.assertIn(".iso", server.VIDEO_EXTS)
        self.assertEqual(server._media_input_url("/tmp/movie.iso"), "bluray:/tmp/movie.iso")
        self.assertEqual(server._media_input_url("/tmp/movie.ISO"), "bluray:/tmp/movie.ISO")
        self.assertEqual(server._media_input_url("/tmp/movie.mkv"), "/tmp/movie.mkv")
        self.assertFalse(
            server._direct_playable(
                ".iso",
                {"video": {"codec": "h264", "bit_depth": 8}, "audio": {"codec": "aac"}},
            )
        )


class PlaybackProgressTests(unittest.TestCase):
    def test_progress_persists_and_finishes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = server.PlaybackProgressStore(pathlib.Path(temp))
            record = store.update("abc12345", 12.5, 100.0)
            self.assertFalse(record["finished"])
            self.assertAlmostEqual(store.get("abc12345")["position"], 12.5)

            reloaded = server.PlaybackProgressStore(pathlib.Path(temp))
            self.assertAlmostEqual(reloaded.get("abc12345")["position"], 12.5)

            finished = reloaded.update("abc12345", 99.0, 100.0)
            self.assertTrue(finished["finished"])
            self.assertAlmostEqual(finished["position"], 99.0)

            reloaded.prune({"other-id"})
            self.assertIsNone(reloaded.get("abc12345"))

    def test_progress_clamps_position(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            store = server.PlaybackProgressStore(pathlib.Path(temp))
            record = store.update("abc12345", 500.0, 100.0)
            self.assertAlmostEqual(record["position"], 100.0)
            self.assertTrue(record["finished"])


class SubtitleTests(unittest.TestCase):
    def test_srt_to_webvtt(self) -> None:
        srt = "1\n00:00:01,000 --> 00:00:02,500\n<i>Hello</i> &amp; world\n\n2\n00:00:03,000 --> 00:00:04,000\n第二行\n"
        vtt = server._srt_to_webvtt(srt)
        self.assertTrue(vtt.startswith("WEBVTT\n\n"))
        self.assertIn("00:00:01.000 --> 00:00:02.500", vtt)
        self.assertIn("Hello & world", vtt)
        self.assertIn("第二行", vtt)
        self.assertNotIn("<i>", vtt)

    def test_external_subtitle_discovery_matches_media_code(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = pathlib.Path(temp)
            (root / "ABP-123 Title.mkv").write_bytes(b"")
            (root / "XYZ-999 Other.mkv").write_bytes(b"")
            (root / "ABP-123.chs.srt").write_text("", encoding="utf-8")
            (root / "ABP-123-C.1080p.srt").write_text("", encoding="utf-8")
            (root / "XYZ-999.en.srt").write_text("", encoding="utf-8")
            listing = server.inspect_directory(str(root))
            entries = server._external_subtitle_entries(
                "item", str(root / "ABP-123 Title.mkv"), root, listing
            )
            labels = {entry["label"] for entry in entries}
            self.assertEqual(labels, {"简体中文", "中文字幕"})
            self.assertTrue(all(entry["id"].startswith("ext-") for entry in entries))
            self.assertTrue(all("_path" in entry for entry in entries))

    def test_embedded_subtitles_filter_bitmap(self) -> None:
        media = {
            "subtitles": [
                {"index": 2, "codec": "subrip", "language": "chi", "title": "中文", "default": True, "forced": False},
                {"index": 3, "codec": "hdmv_pgs_subtitle", "language": "eng", "title": "", "default": False, "forced": False},
            ],
        }
        tracks = server._embedded_subtitle_tracks("item", media)
        self.assertEqual(len(tracks), 1)
        self.assertEqual(tracks[0]["language"], "zh")
        self.assertIn("内嵌", tracks[0]["label"])
        self.assertTrue(tracks[0]["default"])


@unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg 与 ffprobe")
class DeleteTests(unittest.TestCase):
    def test_delete_local_file_and_empty_parent_folders(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            library_root = base / "library"
            library_root.mkdir()
            outside = base / "outside-source.mp4"
            _make_video(outside)

            empty_movie = library_root / "Movie Empty"
            _make_video(empty_movie / "movie.mp4")
            keep_movie = library_root / "Movie Keep"
            _make_video(keep_movie / "keep.mp4")
            (keep_movie / "readme.txt").write_text("keep", encoding="utf-8")
            show_dir = library_root / "Show"
            _make_video(show_dir / "Season 01" / "Show.S01E01.mkv")
            linked_dir = library_root / "Linked"
            _make_video(linked_dir / "linked.mp4")
            os.unlink(linked_dir / "linked.mp4")
            os.link(outside, linked_dir / "linked.mp4")
            root_video = library_root / "RootMovie.mp4"
            _make_video(root_video)

            library = server.Library(
                roots=[library_root.resolve()],
                cache_dir=base / "cache",
                nfo_reader=server.NfoReader(),
                ffprobe=FFPROBE,
            )
            library.start()
            try:
                snapshot = _wait_snapshot(
                    library,
                    lambda value: value["count"] == 5 and not value["scanning"],
                    timeout=15,
                )
                self.assertIsNone(snapshot["scan_error"])
                self.assertTrue(snapshot["roots"][0]["writable"])
                by_path = {
                    pathlib.Path(item["path"]).resolve(): item
                    for item in snapshot["items"]
                }

                result = library.delete_item(by_path[(empty_movie / "movie.mp4").resolve()]["id"])
                self.assertTrue(result["deleted"])
                self.assertIn("Movie Empty", result["removed_folders"])
                self.assertFalse((empty_movie / "movie.mp4").exists())
                self.assertFalse(empty_movie.exists())
                self.assertTrue(library_root.exists())

                result = library.delete_item(by_path[(keep_movie / "keep.mp4").resolve()]["id"])
                self.assertTrue(result["deleted"])
                self.assertEqual(result["removed_folders"], [])
                self.assertFalse((keep_movie / "keep.mp4").exists())
                self.assertTrue((keep_movie / "readme.txt").exists())
                self.assertTrue(keep_movie.exists())

                result = library.delete_item(by_path[(show_dir / "Season 01" / "Show.S01E01.mkv").resolve()]["id"])
                self.assertTrue(result["deleted"])
                self.assertIn("Show/Season 01", result["removed_folders"])
                self.assertIn("Show", result["removed_folders"])
                self.assertFalse(show_dir.exists())

                result = library.delete_item(by_path[(linked_dir / "linked.mp4").resolve()]["id"])
                self.assertTrue(result["deleted"])
                self.assertFalse(linked_dir.exists())
                self.assertTrue(outside.exists())

                result = library.delete_item(by_path[root_video.resolve()]["id"])
                self.assertTrue(result["deleted"])
                self.assertTrue(library_root.exists())

                snapshot = library.request_scan()
                self.assertEqual(snapshot["count"], 0)
                self.assertTrue(library_root.exists())

                # 伪造路径不能被删除：必须仍位于媒体目录内。
                outside_id = "deadbeefdeadbeef"
                library._by_id[outside_id] = {
                    "id": outside_id,
                    "path": str(outside),
                    "root": str(library_root.resolve()),
                    "title": "Outside",
                    "filename": outside.name,
                }
                with self.assertRaises(server.ApiError) as raised:
                    library.delete_item(outside_id)
                self.assertEqual(raised.exception.status, 400)
                self.assertTrue(outside.exists())

                # 扫描器不会收录符号链接，即使伪造 item 也不能通过删除接口删除链接目标。
                link_path = library_root / "evil-link.mp4"
                os.symlink(outside, link_path)
                link_id = "beefbeefbeefbeef"
                library._by_id[link_id] = {
                    "id": link_id,
                    "path": str(link_path),
                    "root": str(library_root.resolve()),
                    "title": "Link",
                    "filename": link_path.name,
                }
                with self.assertRaises(server.ApiError) as raised:
                    library.delete_item(link_id)
                self.assertEqual(raised.exception.status, 400)
                self.assertTrue(link_path.exists())
                self.assertTrue(outside.exists())
            finally:
                library.stop()


class MediaCategoryTests(unittest.TestCase):
    def test_video_category_helper(self) -> None:
        cases = {
            "动漫/One Piece/001.mkv": "动漫",
            "动漫/001.mkv": "动漫",
            "电影/Demo/001.mkv": "影视",
            "动漫合集/001.mkv": "影视",
            "001.mkv": "影视",
        }
        for relative, expected in cases.items():
            with self.subTest(relative=relative):
                self.assertEqual(server.video_category(relative), expected)
        self.assertEqual(server.video_category("妹妹的日常/01.mp4", "/media/cartoon"), "动漫")
        self.assertEqual(server.video_category("AI短剧/第1集/01.mp4", "/media/cartoon"), "动漫")
        self.assertEqual(server.video_category("某人/作品/01.mp4", "/media/library"), "影视")


class AnimeIgnoreRulesTests(unittest.TestCase):
    def test_ignore_names_and_english_token_boundaries(self) -> None:
        for name in (
            "预览图.jpg", "测试视频.mp4", "废案", "无主题片段",
            "其他", "已废", "预告", "临时",
            "preview.mp4", "Sample_01.mkv", "my.test.video.mp4",
            "Trailer.mp4", "debug",
        ):
            with self.subTest(name=name):
                self.assertTrue(server.is_ignored_media_name(name))
        for name in (
            "latest.mp4", "contest.mp4", "attest.mkv",
            "testament.mp4", "Series A", "Teste.mp4",
            "extras", "11.5、EXTRA-卿卿怒骂黄毛一分钟.mp4",
        ):
            with self.subTest(name=name):
                self.assertFalse(server.is_ignored_media_name(name))
        self.assertTrue(server.is_ignored_anime_path("剧集/预览/第01集.mp4"))
        self.assertTrue(server.is_ignored_anime_path("剧集/test/第01集.mp4"))
        self.assertFalse(server.is_ignored_anime_path("剧集/latest/第01集.mp4"))


class AnimeSeriesPayloadTests(unittest.TestCase):
    class FakeLibrary:
        def __init__(self, items: list[dict]) -> None:
            self.items = items

        def snapshot(self) -> dict:
            return {"items": self.items, "scanning": False}

    class FakeProgress:
        def prune(self, _valid_ids) -> None:
            pass

        def all(self) -> dict:
            return {}

    def test_library_payload_adds_series_metadata_for_anime(self) -> None:
        items = [
            {
                "id": "b", "category": "动漫", "root": "/media/cartoon",
                "relative_path": "妹妹的日常/02.mp4", "filename": "02.mp4",
            },
            {
                "id": "a", "category": "动漫", "root": "/media/cartoon",
                "relative_path": "妹妹的日常/01.mp4", "filename": "01.mp4",
            },
            {
                "id": "c", "category": "动漫", "root": "/media/cartoon",
                "relative_path": "妹妹的日常/10.mp4", "filename": "10.mp4",
            },
            {
                "id": "d", "category": "影视", "root": "/media/library",
                "relative_path": "电影/01.mp4", "filename": "01.mp4",
            },
        ]
        app = object.__new__(server.App)
        app.library = self.FakeLibrary(items)
        app.playback_progress = self.FakeProgress()
        payload = app.library_payload()
        by_id = {item["id"]: item for item in payload["items"]}
        self.assertEqual(
            [by_id[item_id]["anime_series_index"] for item_id in ("a", "b", "c")],
            [1, 2, 3],
        )
        self.assertEqual({by_id[item_id]["anime_series_count"] for item_id in ("a", "b", "c")}, {3})
        self.assertEqual(
            {by_id[item_id]["anime_series_title"] for item_id in ("a", "b", "c")},
            {"妹妹的日常"},
        )
        self.assertEqual(
            {by_id[item_id]["anime_series_path"] for item_id in ("a", "b", "c")},
            {"妹妹的日常"},
        )
        self.assertEqual(len({by_id[item_id]["anime_series_key"] for item_id in ("a", "b", "c")}), 1)
        self.assertNotIn("anime_series_key", by_id["d"])


class MangaLibraryTests(unittest.TestCase):
    def test_scan_image_directories_in_natural_page_order(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            chapter = root / "Series" / "Chapter 1"
            chapter.mkdir(parents=True)
            (chapter / "page_10.jpg").write_bytes(b"10")
            (chapter / "page_2.jpg").write_bytes(b"2")
            (chapter / "page_1.jpg").write_bytes(b"1")
            other = root / "Series" / "Chapter 2"
            other.mkdir(parents=True)
            (other / "cover.png").write_bytes(b"cover")
            # 以下两个目录都必须被漫画扫描器忽略。
            ignored = root / "_archives" / "Ignored"
            ignored.mkdir(parents=True)
            (ignored / "page.jpg").write_bytes(b"ignored")
            hidden = root / ".hidden"
            hidden.mkdir()
            (hidden / "page.jpg").write_bytes(b"hidden")

            library = server.MangaLibrary(root, base / "cache")
            snapshot = library.snapshot()
            self.assertEqual(snapshot["count"], 2)
            self.assertGreaterEqual(snapshot["revision"], 1)
            by_title = {item["title"]: item for item in snapshot["items"]}
            self.assertEqual(set(by_title), {"Chapter 1", "Chapter 2"})
            chapter_item = by_title["Chapter 1"]
            self.assertEqual(chapter_item["type"], "images")
            self.assertEqual(chapter_item["series"], "Series")
            self.assertEqual(chapter_item["page_count"], 3)
            self.assertEqual(
                chapter_item["cover_url"],
                f"/api/manga/{chapter_item['id']}/cover",
            )
            detail = library.detail(chapter_item["id"])
            self.assertEqual(detail["page_count"], 3)
            self.assertEqual(
                [page["url"] for page in detail["pages"]],
                [
                    f"/api/manga/{chapter_item['id']}/page/{index}"
                    for index in range(3)
                ],
            )
            paths = [
                library.page_file(chapter_item["id"], index)[0].name
                for index in range(3)
            ]
            self.assertEqual(paths, ["page_1.jpg", "page_2.jpg", "page_10.jpg"])
            with self.assertRaises(server.ApiError) as raised:
                library.page_file(chapter_item["id"], 3)
            self.assertEqual(raised.exception.status, 404)
            with self.assertRaises(server.ApiError) as raised:
                library.page_file("0" * 16, 0)
            self.assertEqual(raised.exception.status, 404)

    def test_pdf_page_count_and_on_demand_render(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            pdf = root / "Series" / "Book.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.4\nfake\n")
            # 用假工具验证 pdfinfo 页数解析与缓存目录中的按需渲染，
            # 这样即使测试机没有安装 poppler 也能覆盖完整流程。
            tools = base / "tools"
            tools.mkdir()
            pdfinfo = tools / "pdfinfo"
            pdfinfo.write_text(
                "#!/bin/sh\nprintf 'Pages:           2\\n'\n",
                encoding="utf-8",
            )
            pdfinfo.chmod(0o755)
            pdftoppm = tools / "pdftoppm"
            pdftoppm.write_text(
                "#!/bin/sh\n"
                "for arg in \"$@\"; do last=\"$arg\"; done\n"
                "printf '\\377\\330\\377\\331' > \"$last.jpg\"\n",
                encoding="utf-8",
            )
            pdftoppm.chmod(0o755)
            library = server.MangaLibrary(
                root,
                base / "cache",
                pdfinfo=str(pdfinfo),
                pdftoppm=str(pdftoppm),
            )
            snapshot = library.snapshot()
            self.assertEqual(snapshot["count"], 1)
            item = snapshot["items"][0]
            self.assertEqual(item["type"], "pdf")
            self.assertEqual(item["title"], "Book")
            self.assertEqual(item["series"], "Series")
            self.assertEqual(item["page_count"], 2)
            self.assertEqual(item["cover_url"], f"/api/manga/{item['id']}/cover")
            detail = library.detail(item["id"])
            self.assertEqual([page["index"] for page in detail["pages"]], [0, 1])
            cache_path, content_type = library.page_file(item["id"], 1)
            self.assertEqual(content_type, "image/jpeg")
            self.assertEqual(cache_path.name, "page-2.jpg")
            self.assertEqual(cache_path.parent.name, item["id"])
            self.assertEqual(cache_path.read_bytes(), b"\xff\xd8\xff\xd9")

    @staticmethod
    def _make_image(ffmpeg: str, target: pathlib.Path, width: int, height: int) -> None:
        code, _stdout, stderr = server._run_command(
            [
                ffmpeg, "-hide_banner", "-loglevel", "error", "-y",
                "-f", "lavfi", "-i", f"testsrc=size={width}x{height}",
                "-frames:v", "1", str(target),
            ],
            timeout=30,
        )
        if code != 0:
            raise AssertionError(f"ffmpeg 生成测试图片失败：{stderr}")

    @staticmethod
    def _image_size(ffprobe: str, path: pathlib.Path) -> tuple[int, int]:
        code, stdout, stderr = server._run_command(
            [
                ffprobe, "-v", "error", "-select_streams", "v:0",
                "-show_entries", "stream=width,height", "-of", "json", str(path),
            ],
            timeout=20,
        )
        if code != 0:
            raise AssertionError(f"ffprobe 读取测试图片失败：{stderr}")
        stream = json.loads(stdout)["streams"][0]
        return int(stream["width"]), int(stream["height"])

    @unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg / ffprobe")
    def test_cover_thumbnail_generation_and_mtime_invalidation(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            chapter = root / "Series" / "Chapter"
            chapter.mkdir(parents=True)
            page = chapter / "1.png"
            self._make_image(FFMPEG, page, 800, 1200)
            library = server.MangaLibrary(root, base / "cache", ffmpeg=FFMPEG)
            item = library.snapshot()["items"][0]
            cover_path, content_type = library.cover_file(item["id"])
            self.assertEqual(content_type, "image/jpeg")
            self.assertEqual(
                cover_path,
                base / "cache" / "manga-covers" / f"{item['id']}.jpg",
            )
            self.assertEqual(self._image_size(FFPROBE, cover_path), (420, 630))
            old_cover_mtime = cover_path.stat().st_mtime_ns
            # 首图变更且 mtime 变新后，封面必须重新生成而不是继续使用旧缓存。
            self._make_image(FFMPEG, page, 800, 400)
            source_mtime = max(page.stat().st_mtime_ns, old_cover_mtime) + 1_000_000_000
            os.utime(page, ns=(source_mtime, source_mtime))
            regenerated, _ = library.cover_file(item["id"])
            self.assertEqual(regenerated, cover_path)
            self.assertEqual(self._image_size(FFPROBE, cover_path), (420, 210))

    def test_cover_falls_back_to_first_page_without_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            chapter = root / "Series" / "Chapter"
            chapter.mkdir(parents=True)
            page = chapter / "1.jpg"
            page.write_bytes(b"\xff\xd8fallback")
            library = server.MangaLibrary(root, base / "cache", ffmpeg="")
            item = library.snapshot()["items"][0]
            cover_path, content_type = library.cover_file(item["id"])
            self.assertEqual(cover_path, page.resolve())
            self.assertEqual(content_type, "image/jpeg")
            self.assertFalse(
                (base / "cache" / "manga-covers" / f"{item['id']}.jpg").exists()
            )
            # ffmpeg 可执行文件不存在时也要优雅回退，而不是抛出 500。
            broken = server.MangaLibrary(
                root, base / "cache-broken", ffmpeg=str(base / "no-such-ffmpeg")
            )
            broken_path, broken_type = broken.cover_file(item["id"])
            self.assertEqual(broken_path, page.resolve())
            self.assertEqual(broken_type, "image/jpeg")

    @unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg / ffprobe")
    def test_pdf_cover_uses_rendered_first_page(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            pdf = root / "Series" / "Book.pdf"
            pdf.parent.mkdir(parents=True)
            pdf.write_bytes(b"%PDF-1.4\nfake\n")
            fixture = base / "fixture.jpg"
            self._make_image(FFMPEG, fixture, 800, 1200)
            tools = base / "tools"
            tools.mkdir()
            pdfinfo = tools / "pdfinfo"
            pdfinfo.write_text(
                "#!/bin/sh\nprintf 'Pages:           2\\n'\n",
                encoding="utf-8",
            )
            pdfinfo.chmod(0o755)
            pdftoppm = tools / "pdftoppm"
            pdftoppm.write_text(
                "#!/bin/sh\n"
                "for arg in \"$@\"; do last=\"$arg\"; done\n"
                f"cp \"{fixture}\" \"$last.jpg\"\n",
                encoding="utf-8",
            )
            pdftoppm.chmod(0o755)
            library = server.MangaLibrary(
                root,
                base / "cache",
                pdfinfo=str(pdfinfo),
                pdftoppm=str(pdftoppm),
                ffmpeg=FFMPEG,
            )
            item = library.snapshot()["items"][0]
            self.assertEqual(item["type"], "pdf")
            cover_path, content_type = library.cover_file(item["id"])
            self.assertEqual(content_type, "image/jpeg")
            self.assertEqual(
                cover_path,
                base / "cache" / "manga-covers" / f"{item['id']}.jpg",
            )
            self.assertEqual(self._image_size(FFPROBE, cover_path), (420, 630))


class AnimeOrganizerTests(unittest.TestCase):
    @staticmethod
    def _target_files(target: pathlib.Path) -> set[str]:
        files: set[str] = set()
        for current, _dirnames, filenames in os.walk(target):
            for name in filenames:
                files.add(pathlib.Path(current, name).relative_to(target).as_posix())
        return files

    def _make_tree(self, base: pathlib.Path) -> tuple[pathlib.Path, pathlib.Path]:
        (base / "library").mkdir()
        source = base / "source"
        (source / "Series A" / "subs").mkdir(parents=True)
        (source / "Series A" / "ep1.mp4").write_bytes(b"episode")
        (source / "Series A" / "subs" / "ep1.srt").write_bytes(b"sub")
        (source / "Series B").mkdir()
        (source / "Series B" / "movie.mkv").write_bytes(b"movie")
        (source / "loose.txt").write_bytes(b"loose")
        return source, base / "library" / "动漫"

    def test_plan_execute_and_idempotence(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target = self._make_tree(base)
            organizer = server.AnimeOrganizer(source, target)
            plan = organizer.plan()
            self.assertTrue(plan["available"])
            self.assertEqual(plan["kind"], "anime")
            self.assertEqual(plan["source"], str(source))
            self.assertEqual(plan["target"], str(target))
            self.assertEqual(plan["summary"]["files"], 3)
            self.assertEqual(plan["summary"]["new"], 3)
            self.assertEqual(plan["summary"]["exists"], 0)
            self.assertEqual(plan["summary"]["conflicts"], 0)
            self.assertEqual(plan["summary"]["bytes"], 15)
            self.assertEqual(plan["summary"]["video_count"], 2)
            self.assertEqual(plan["summary"]["ignored"], 1)
            self.assertEqual(plan["summary"]["removed"], 0)
            groups = {group["series"]: group for group in plan["groups"]}
            self.assertEqual(set(groups), {"Series A", "Series B"})
            self.assertEqual(groups["Series A"]["video_count"], 1)
            self.assertEqual(
                [entry["status"] for entry in groups["Series A"]["files"]],
                ["new", "new"],
            )

            result = organizer.execute()
            self.assertTrue(result["ok"])
            self.assertEqual(result["kind"], "anime")
            self.assertEqual(result["linked"], 3)
            self.assertEqual(result["skipped"], 0)
            self.assertEqual(result["removed"], 0)
            self.assertEqual(result["conflicts"], [])
            self.assertEqual(result["errors"], [])
            for relative in (
                "Series A/ep1.mp4",
                "Series A/subs/ep1.srt",
                "Series B/movie.mkv",
            ):
                self.assertTrue(
                    os.path.samefile(source / relative, target / relative),
                    relative,
                )
            self.assertFalse((target / "loose.txt").exists())
            self.assertTrue((source / "Series A" / "ep1.mp4").is_file())

            again = organizer.execute()
            self.assertEqual(again["linked"], 0)
            self.assertEqual(again["skipped"], 3)
            self.assertEqual(again["removed"], 0)
            self.assertEqual(again["conflicts"], [])
            self.assertEqual(again["errors"], [])
            self.assertEqual(
                {
                    entry["status"]
                    for group in organizer.plan()["groups"]
                    for entry in group["files"]
                },
                {"exists"},
            )

    def test_conflict_does_not_overwrite_existing_target(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target = self._make_tree(base)
            existing = target / "Series A" / "ep1.mp4"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"different")
            organizer = server.AnimeOrganizer(source, target)
            plan = organizer.plan()
            self.assertEqual(plan["summary"]["conflicts"], 1)
            self.assertEqual(plan["summary"]["new"], 2)
            result = organizer.execute()
            self.assertEqual(result["linked"], 2)
            self.assertEqual(result["skipped"], 0)
            self.assertEqual(len(result["conflicts"]), 1)
            self.assertEqual(result["errors"], [])
            self.assertEqual(existing.read_bytes(), b"different")
            self.assertTrue(
                os.path.samefile(
                    source / "Series B" / "movie.mkv",
                    target / "Series B" / "movie.mkv",
                )
            )

    def test_ignores_preview_test_and_images(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            (base / "library").mkdir()
            source = base / "source"
            target = base / "library" / "动漫"
            kept = [
                "妹妹的日常/01.mp4",
                "妹妹的日常/02.mp4",
                "Series/latest.mp4",
                "Series/contest.mp4",
                "Series/11.5、EXTRA-卿卿怒骂黄毛一分钟.mp4",
                "Series/subs/latest.srt",
            ]
            ignored = [
                "妹妹的日常/测试_03.mp4",
                "妹妹的日常/预览/04.mp4",
                "Series/preview.mp4",
                "Series/sample_01.mp4",
                "Series/preview/bonus.mp4",
                "Series/Season 1/test/01.mp4",
                "Series/cover.jpg",
                "Series/notes.txt",
            ]
            for relative in kept + ignored:
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"data")

            organizer = server.AnimeOrganizer(source, target)
            plan = organizer.plan()
            self.assertEqual(plan["summary"]["files"], len(kept))
            self.assertEqual(plan["summary"]["new"], len(kept))
            self.assertEqual(plan["summary"]["video_count"], 5)
            self.assertEqual(plan["summary"]["ignored"], len(ignored))
            planned = {
                pathlib.Path(entry["target"]).relative_to(target).as_posix()
                for group in plan["groups"]
                for entry in group["files"]
            }
            self.assertEqual(planned, set(kept))

            result = organizer.execute()
            self.assertEqual(result["linked"], len(kept))
            self.assertEqual(result["removed"], 0)
            self.assertEqual(result["conflicts"], [])
            self.assertEqual(result["errors"], [])
            self.assertEqual(self._target_files(target), set(kept))
            for relative in kept:
                self.assertTrue(os.path.samefile(source / relative, target / relative), relative)
            for relative in ignored:
                self.assertFalse((target / relative).exists(), relative)

    def test_cleanup_removes_only_same_inode_ignored_outputs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            (base / "library").mkdir()
            source = base / "source"
            target = base / "library" / "动漫"
            kept = ["Series A/ep1.mp4", "Series A/sub.srt"]
            ignored_linked = [
                "Series A/cover.jpg",
                "Series A/测试.mp4",
                "Series A/预览/ep2.mp4",
                "Series A/废案/deep/ep3.mp4",
                "Series A/notes.txt",
            ]
            different = "Series A/Sample.mp4"
            for relative in kept + ignored_linked + [different]:
                path = source / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"source-" + relative.encode("utf-8"))
            for relative in kept + ignored_linked:
                target_path = target / relative
                target_path.parent.mkdir(parents=True, exist_ok=True)
                os.link(source / relative, target_path)
            different_target = target / different
            different_target.parent.mkdir(parents=True, exist_ok=True)
            different_target.write_bytes(b"different inode")
            unrelated = target / "Series A" / "unrelated.mp4"
            unrelated.write_bytes(b"unrelated")

            organizer = server.AnimeOrganizer(source, target)
            plan = organizer.plan()
            self.assertEqual(plan["summary"]["files"], len(kept))
            self.assertEqual(plan["summary"]["ignored"], len(ignored_linked) + 1)
            self.assertEqual(plan["summary"]["removed"], len(ignored_linked))

            result = organizer.execute()
            self.assertEqual(result["linked"], 0)
            self.assertEqual(result["skipped"], len(kept))
            self.assertEqual(result["removed"], len(ignored_linked))
            self.assertEqual(result["conflicts"], [])
            self.assertEqual(result["errors"], [])
            self.assertEqual(
                self._target_files(target),
                set(kept) | {different, "Series A/unrelated.mp4"},
            )
            self.assertFalse((target / "Series A" / "预览").exists())
            self.assertFalse((target / "Series A" / "废案").exists())
            self.assertTrue(target.is_dir())
            self.assertEqual(different_target.read_bytes(), b"different inode")
            self.assertEqual(unrelated.read_bytes(), b"unrelated")
            for relative in kept:
                self.assertTrue(os.path.samefile(source / relative, target / relative), relative)
            for relative in kept + ignored_linked + [different]:
                self.assertTrue((source / relative).is_file(), relative)

            again = organizer.execute()
            self.assertEqual(again["linked"], 0)
            self.assertEqual(again["skipped"], len(kept))
            self.assertEqual(again["removed"], 0)
            self.assertEqual(again["conflicts"], [])
            self.assertEqual(again["errors"], [])

    def test_unavailable_source_returns_4xx_on_execute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            (base / "library").mkdir()
            organizer = server.AnimeOrganizer(
                base / "missing",
                base / "library" / "动漫",
            )
            plan = organizer.plan()
            self.assertFalse(plan["available"])
            self.assertEqual(plan["groups"], [])
            with self.assertRaises(server.ApiError) as raised:
                organizer.execute()
            self.assertEqual(raised.exception.status, 409)


class MangaOrganizerTests(unittest.TestCase):
    def _organizer(
        self,
        base: pathlib.Path,
    ) -> tuple[pathlib.Path, pathlib.Path, server.MangaOrganizer]:
        (base / "library").mkdir()
        source = base / "source"
        source.mkdir()
        target = base / "library" / "漫画"
        return source, target, server.MangaOrganizer(source, target)

    def test_zip_extracts_pages_and_archive_is_ignored_by_scanner(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            archive_path = source / "Series" / "vol1.zip"
            archive_path.parent.mkdir(parents=True)
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("1.jpg", b"1")
                archive.writestr("2.jpg", b"2")
                archive.writestr("sub/10.jpg", b"10")
                archive.writestr("__MACOSX/._1.jpg", b"junk")
                archive.writestr("notes.txt", b"notes")

            plan = organizer.plan()
            self.assertTrue(plan["available"])
            self.assertEqual(plan["summary"]["items"], 1)
            self.assertEqual(plan["summary"]["new"], 1)
            self.assertEqual(plan["summary"]["pages"], 3)
            item = plan["items"][0]
            self.assertEqual(item["kind"], "zip")
            self.assertEqual(item["status"], "new")
            self.assertEqual(item["pages"], 3)
            self.assertEqual(item["target"], str(target / "Series" / "vol1"))

            result = organizer.execute()
            self.assertTrue(result["ok"])
            self.assertEqual(result["kind"], "manga")
            self.assertEqual(result["linked"], 1)
            self.assertEqual(result["extracted"], 3)
            self.assertEqual(result["skipped"], 0)
            self.assertEqual(result["conflicts"], [])
            self.assertEqual(result["errors"], [])
            stored_archive = target / "_archives" / "Series" / "vol1.zip"
            self.assertTrue(os.path.samefile(archive_path, stored_archive))
            chapter = target / "Series" / "vol1"
            self.assertEqual(
                sorted(path.name for path in chapter.iterdir()),
                ["page_0001_1.jpg", "page_0002_2.jpg", "page_0003_10.jpg"],
            )
            self.assertEqual((chapter / "page_0001_1.jpg").read_bytes(), b"1")
            self.assertEqual((chapter / "page_0003_10.jpg").read_bytes(), b"10")
            self.assertTrue(archive_path.is_file())

            # _archives 内的图片不能被漫画扫描器当成章节。
            ignored = target / "_archives" / "Ignored"
            ignored.mkdir()
            (ignored / "page.jpg").write_bytes(b"ignored")
            library = server.MangaLibrary(target, base / "cache")
            snapshot = library.snapshot()
            self.assertEqual(snapshot["count"], 1)
            self.assertEqual(snapshot["items"][0]["title"], "vol1")
            self.assertEqual(snapshot["items"][0]["series"], "Series")
            self.assertEqual(snapshot["items"][0]["page_count"], 3)

            again = organizer.execute()
            self.assertEqual(again["linked"], 0)
            self.assertEqual(again["extracted"], 0)
            self.assertEqual(again["skipped"], 1)
            self.assertEqual(again["conflicts"], [])
            self.assertEqual(organizer.plan()["items"][0]["status"], "exists")

    def test_zip_without_images_extracts_pdfs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            archive_path = source / "Pack.zip"
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("sub/book.pdf", b"%PDF-book")
                archive.writestr("notes.txt", b"notes")
            plan = organizer.plan()
            self.assertEqual(plan["summary"]["items"], 1)
            item = plan["items"][0]
            self.assertEqual(item["kind"], "zip")
            self.assertEqual(item["pages"], 1)
            result = organizer.execute()
            self.assertEqual(result["linked"], 1)
            self.assertEqual(result["extracted"], 1)
            self.assertEqual(result["errors"], [])
            chapter = target / "Pack"
            self.assertEqual(
                sorted(path.name for path in chapter.iterdir()),
                ["document_0001_book.pdf"],
            )
            self.assertEqual(
                (chapter / "document_0001_book.pdf").read_bytes(),
                b"%PDF-book",
            )

    def test_pdf_and_image_sources_are_hardlinked(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            chapter = source / "Series" / "Chapter"
            chapter.mkdir(parents=True)
            (chapter / "1.jpg").write_bytes(b"1")
            (chapter / "2.png").write_bytes(b"2")
            pdf = source / "Series" / "Book.pdf"
            pdf.write_bytes(b"%PDF")
            (source / "Series" / "readme.txt").write_bytes(b"skip")

            plan = organizer.plan()
            self.assertEqual(plan["summary"]["items"], 3)
            kinds = {item["kind"] for item in plan["items"]}
            self.assertEqual(kinds, {"images", "pdf"})
            self.assertEqual(plan["summary"]["pages"], 2)
            result = organizer.execute()
            self.assertEqual(result["linked"], 3)
            self.assertEqual(result["extracted"], 0)
            self.assertEqual(result["skipped"], 0)
            self.assertEqual(result["errors"], [])
            for relative in ("Series/Chapter/1.jpg", "Series/Chapter/2.png", "Series/Book.pdf"):
                self.assertTrue(
                    os.path.samefile(source / relative, target / relative),
                    relative,
                )
            self.assertFalse((target / "Series" / "readme.txt").exists())
            again = organizer.execute()
            self.assertEqual(again["linked"], 0)
            self.assertEqual(again["extracted"], 0)
            self.assertEqual(again["skipped"], 3)

    def test_existing_different_page_is_reported_not_overwritten(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            archive_path = source / "Series" / "vol2.zip"
            archive_path.parent.mkdir(parents=True)
            with zipfile.ZipFile(archive_path, "w") as archive:
                archive.writestr("1.jpg", b"new")
            existing = target / "Series" / "vol2" / "page_0001_1.jpg"
            existing.parent.mkdir(parents=True)
            existing.write_bytes(b"old")
            plan = organizer.plan()
            self.assertEqual(plan["summary"]["conflicts"], 1)
            result = organizer.execute()
            self.assertEqual(result["extracted"], 0)
            self.assertTrue(result["conflicts"])
            self.assertEqual(existing.read_bytes(), b"old")
            self.assertFalse((target / "_archives" / "Series" / "vol2.zip").exists())

    def test_unavailable_source_returns_4xx_on_execute(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            (base / "library").mkdir()
            organizer = server.MangaOrganizer(
                base / "missing",
                base / "library" / "漫画",
            )
            plan = organizer.plan()
            self.assertFalse(plan["available"])
            self.assertEqual(plan["items"], [])
            with self.assertRaises(server.ApiError) as raised:
                organizer.execute()
            self.assertEqual(raised.exception.status, 409)


class MangaAutoIngestTests(unittest.TestCase):
    def _organizer(
        self,
        base: pathlib.Path,
    ) -> tuple[pathlib.Path, pathlib.Path, server.MangaOrganizer]:
        (base / "library").mkdir()
        source = base / "source"
        source.mkdir()
        target = base / "library" / "漫画"
        return source, target, server.MangaOrganizer(source, target)

    @staticmethod
    def _write_zip(path: pathlib.Path, images: dict[str, bytes] | None = None) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(path, "w") as archive:
            for name, content in (images or {"1.jpg": b"1", "2.jpg": b"2"}).items():
                archive.writestr(name, content)

    def test_stable_archive_is_imported_automatically(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            calls: list[list[str]] = []

            def import_cb(entries):
                calls.append([entry["relative"] for entry in entries])
                return organizer.execute(auto=True, source_entries=entries)

            watcher = server.MangaAutoIngest(
                organizer,
                import_cb,
                interval=1.0,
                stable_seconds=10.0,
            )
            archive = source / "Series" / "vol1.zip"
            self._write_zip(archive)

            self.assertIsNone(watcher.run_once(now=0.0))
            self.assertIsNone(watcher.run_once(now=5.0))
            self.assertEqual(calls, [])
            result = watcher.run_once(now=11.0)
            self.assertIsNotNone(result)
            self.assertEqual(len(calls), 1)
            self.assertEqual(result["linked"], 1)
            self.assertEqual(result["extracted"], 2)
            self.assertTrue((target / "Series" / "vol1" / "page_0001_1.jpg").is_file())
            self.assertTrue(os.path.samefile(archive, target / "_archives" / "Series" / "vol1.zip"))

            self.assertIsNone(watcher.run_once(now=12.0))
            self.assertEqual(len(calls), 1)

            pdf = source / "Series" / "Book.pdf"
            pdf.write_bytes(b"%PDF-1.4")
            self.assertIsNone(watcher.run_once(now=13.0))
            self.assertIsNone(watcher.run_once(now=20.0))
            result = watcher.run_once(now=24.0)
            self.assertEqual(len(calls), 2)
            self.assertIsNotNone(result)
            self.assertEqual(result["linked"], 1)
            self.assertTrue(os.path.samefile(pdf, target / "Series" / "Book.pdf"))

            status = watcher.status()
            self.assertIsNone(status["last_error"])
            self.assertEqual(status["last_result"]["linked"], 1)
            self.assertEqual(status["last_result"]["extracted"], 0)

    def test_stability_resets_while_source_is_still_changing(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            calls: list[int] = []

            def import_cb(entries):
                calls.append(1)
                return organizer.execute(auto=True, source_entries=entries)

            watcher = server.MangaAutoIngest(
                organizer,
                import_cb,
                interval=1.0,
                stable_seconds=10.0,
            )
            pdf = source / "book.pdf"
            pdf.write_bytes(b"a")
            self.assertIsNone(watcher.run_once(now=0.0))
            self.assertIsNone(watcher.run_once(now=5.0))

            with open(pdf, "ab") as handle:
                handle.write(b"b")
            self.assertIsNone(watcher.run_once(now=6.0))
            self.assertIsNone(watcher.run_once(now=12.0))
            self.assertEqual(calls, [])
            self.assertIsNotNone(watcher.run_once(now=17.0))
            self.assertEqual(calls, [1])
            self.assertEqual((target / "book.pdf").read_bytes(), b"ab")

    def test_busy_organize_lock_retries_without_marking_done(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            busy = {"value": True}

            def import_cb(entries):
                if busy["value"]:
                    return None
                return organizer.execute(auto=True, source_entries=entries)

            watcher = server.MangaAutoIngest(
                organizer,
                import_cb,
                interval=1.0,
                stable_seconds=10.0,
            )
            pdf = source / "book.pdf"
            pdf.write_bytes(b"pdf")
            self.assertIsNone(watcher.run_once(now=0.0))
            self.assertIsNone(watcher.run_once(now=11.0))
            self.assertFalse((target / "book.pdf").exists())

            busy["value"] = False
            self.assertIsNotNone(watcher.run_once(now=12.5))
            self.assertTrue((target / "book.pdf").exists())

    def test_linked_archive_skips_page_crc_verification(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, _target, organizer = self._organizer(base)
            self._write_zip(source / "Series" / "vol1.zip")
            organizer.execute()
            with mock.patch.object(
                organizer,
                "_file_crc32",
                side_effect=AssertionError("已建立硬链接的漫画不应重新读取全部页面做 CRC"),
            ):
                plan = organizer.plan()
            self.assertEqual(plan["items"][0]["status"], "exists")

    def test_auto_execute_only_processes_new_source(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, _target, organizer = self._organizer(base)
            self._write_zip(source / "Series" / "vol1.zip")
            organizer.execute()
            self._write_zip(source / "Series" / "vol2.zip")
            result = organizer.execute(auto=True, source_entries=organizer.source_entries())
            self.assertEqual(result["linked"], 1)
            self.assertEqual(result["extracted"], 2)
            self.assertEqual(result["skipped"], 0)
            self.assertEqual(result["conflicts"], [])
            self.assertEqual(result["errors"], [])

    def test_auto_execute_skips_entries_changed_after_snapshot(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            pdf = source / "book.pdf"
            pdf.write_bytes(b"original")
            entries = organizer.source_entries()
            pdf.write_bytes(b"download still running")
            result = organizer.execute(auto=True, source_entries=entries)
            self.assertEqual(result["linked"], 0)
            self.assertFalse((target / "book.pdf").exists())

    def test_auto_import_publishes_manga_event(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            source, target, organizer = self._organizer(base)
            self._write_zip(source / "Series" / "vol1.zip")

            class FakeBroker:
                def __init__(self) -> None:
                    self.events: list[tuple[str, dict]] = []

                def publish(self, event: str, payload: dict) -> None:
                    self.events.append((event, payload))

            app = object.__new__(server.App)
            app._organize_lock = threading.RLock()
            app.manga_organizer = organizer
            app.manga = server.MangaLibrary(target, base / "cache")
            app.broker = FakeBroker()
            result = app.organize_manga_auto_execute(organizer.source_entries())
            self.assertTrue(result["ok"])
            self.assertEqual([event for event, _payload in app.broker.events], ["manga"])
            self.assertEqual(app.broker.events[0][1]["linked"], 1)
            self.assertEqual(app.broker.events[0][1]["extracted"], 2)
            self.assertEqual(app.manga.snapshot()["count"], 1)


class MangaHttpApiTests(unittest.TestCase):
    def test_manga_list_detail_and_page_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            chapter = root / "Series" / "Chapter"
            chapter.mkdir(parents=True)
            (chapter / "1.jpg").write_bytes(b"page-one")

            app = object.__new__(server.App)
            app.manga = server.MangaLibrary(root, base / "cache")

            class Handler(server.Handler):
                pass

            Handler.app = app  # type: ignore[assignment]
            httpd = server.ThreadingServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                port = httpd.server_address[1]
                base_url = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(base_url + "/api/manga", timeout=10) as response:
                    listing = json.loads(response.read().decode("utf-8"))
                self.assertEqual(set(listing), {"items", "count", "revision"})
                self.assertEqual(listing["count"], 1)
                item = listing["items"][0]
                self.assertEqual(item["cover_url"], f"/api/manga/{item['id']}/cover")
                with urllib.request.urlopen(
                    f"{base_url}/api/manga/{item['id']}",
                    timeout=10,
                ) as response:
                    detail = json.loads(response.read().decode("utf-8"))
                self.assertEqual(detail["page_count"], 1)
                self.assertEqual(
                    detail["pages"][0]["url"],
                    f"/api/manga/{item['id']}/page/0",
                )
                with urllib.request.urlopen(
                    f"{base_url}/api/manga/{item['id']}/page/0",
                    timeout=10,
                ) as response:
                    self.assertEqual(response.read(), b"page-one")
                    self.assertEqual(response.headers.get("Content-Type"), "image/jpeg")
                with self.assertRaises(urllib.error.HTTPError) as raised:
                    urllib.request.urlopen(
                        f"{base_url}/api/manga/{item['id']}/page/99",
                        timeout=10,
                    )
                self.assertEqual(raised.exception.code, 404)
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=5)

    @unittest.skipUnless(FFMPEG and FFPROBE, "需要 ffmpeg / ffprobe")
    def test_manga_cover_endpoint_returns_jpeg_thumbnail(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            root = base / "漫画"
            chapter = root / "Series" / "Chapter"
            chapter.mkdir(parents=True)
            page = chapter / "1.png"
            MangaLibraryTests._make_image(FFMPEG, page, 800, 1200)

            app = object.__new__(server.App)
            app.manga = server.MangaLibrary(root, base / "cache", ffmpeg=FFMPEG)

            class Handler(server.Handler):
                pass

            Handler.app = app  # type: ignore[assignment]
            httpd = server.ThreadingServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                port = httpd.server_address[1]
                base_url = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(base_url + "/api/manga", timeout=10) as response:
                    item = json.loads(response.read().decode("utf-8"))["items"][0]
                with urllib.request.urlopen(
                    f"{base_url}/api/manga/{item['id']}/cover",
                    timeout=10,
                ) as response:
                    body = response.read()
                    self.assertEqual(response.headers.get("Content-Type"), "image/jpeg")
                self.assertTrue(body.startswith(b"\xff\xd8"))
                saved = base / "cover.jpg"
                saved.write_bytes(body)
                self.assertEqual(
                    MangaLibraryTests._image_size(FFPROBE, saved),
                    (420, 630),
                )
                with urllib.request.urlopen(
                    f"{base_url}/api/manga/{item['id']}",
                    timeout=10,
                ) as response:
                    detail = json.loads(response.read().decode("utf-8"))
                self.assertEqual(
                    detail["pages"][0]["url"],
                    f"/api/manga/{item['id']}/page/0",
                )
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=5)


class TitleTranslatorTests(unittest.TestCase):
    @staticmethod
    def _google_response(translated: str, source: str = "") -> _FakeHTTPResponse:
        data = [[[translated, source, None, None]], None, "ja"]
        return _FakeHTTPResponse(json.dumps(data, ensure_ascii=False).encode("utf-8"))

    @staticmethod
    def _query_from_request(request: urllib.request.Request) -> tuple[str, str]:
        body = (request.data or b"").decode("utf-8")
        query = urllib.parse.parse_qs(body)["q"][0]
        return request.full_url, query

    def test_skips_non_kana_batches_and_uses_disk_cache(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            titles = [f"日本語のタイトル{i}" for i in range(25)]
            texts = ["中文标题", "English Title", "日本語"] + titles
            captured: list[tuple[str, str]] = []

            def fake_urlopen(request: urllib.request.Request, timeout: float = 10):
                url, query = self._query_from_request(request)
                captured.append((url, query))
                translated = "\n".join("译:" + line for line in query.split("\n"))
                return self._google_response(translated, query)

            with mock.patch.object(server.urllib.request, "urlopen", fake_urlopen):
                result = server.TitleTranslator(base / "cache").translate(texts)
            self.assertEqual(len(captured), 2)
            self.assertEqual(
                [len(query.split("\n")) for _url, query in captured],
                [20, 5],
            )
            params = urllib.parse.parse_qs(urllib.parse.urlsplit(captured[0][0]).query)
            self.assertEqual(params["client"], ["gtx"])
            self.assertEqual(params["sl"], ["auto"])
            self.assertEqual(params["tl"], ["zh-CN"])
            self.assertEqual(params["dt"], ["t"])
            self.assertNotIn("中文标题", result["translations"])
            self.assertNotIn("English Title", result["translations"])
            self.assertNotIn("日本語", result["translations"])
            for title in titles:
                self.assertEqual(result["translations"][title], "译:" + title)
            self.assertNotIn("error", result)
            cache_file = base / "cache" / "title_translations.json"
            self.assertTrue(cache_file.is_file())
            cached = json.loads(cache_file.read_text(encoding="utf-8"))
            self.assertEqual(cached["日本語のタイトル0"], "译:日本語のタイトル0")

            def fail_urlopen(request: urllib.request.Request, timeout: float = 10):
                raise AssertionError("重复请求应直接使用磁盘缓存")

            with mock.patch.object(server.urllib.request, "urlopen", fail_urlopen):
                again = server.TitleTranslator(base / "cache").translate(texts)
            self.assertEqual(again["translations"], result["translations"])

    def test_preserves_newlines_in_batch_mapping(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)

            def fake_urlopen(request: urllib.request.Request, timeout: float = 10):
                _url, query = self._query_from_request(request)
                translated = "\n".join("译:" + line for line in query.split("\n"))
                return self._google_response(translated, query)

            with mock.patch.object(server.urllib.request, "urlopen", fake_urlopen):
                result = server.TitleTranslator(base / "cache").translate(
                    ["はじめの話\nつづきの話", "さいごの話"]
                )
            self.assertEqual(
                result["translations"]["はじめの話\nつづきの話"],
                "译:はじめの話\n译:つづきの話",
            )
            self.assertEqual(result["translations"]["さいごの話"], "译:さいごの話")
            self.assertNotIn("error", result)

    def test_falls_back_per_title_when_line_count_differs(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            calls: list[str] = []

            def fake_urlopen(request: urllib.request.Request, timeout: float = 10):
                _url, query = self._query_from_request(request)
                calls.append(query)
                if query == "はじめの話\nつづきの話\nさいごの話":
                    return self._google_response("行数不一致", query)
                translated = "\n".join("译:" + line for line in query.split("\n"))
                return self._google_response(translated, query)

            with mock.patch.object(server.urllib.request, "urlopen", fake_urlopen):
                result = server.TitleTranslator(base / "cache").translate(
                    ["はじめの話\nつづきの話", "さいごの話"]
                )
            self.assertEqual(
                calls,
                [
                    "はじめの話\nつづきの話\nさいごの話",
                    "はじめの話\nつづきの話",
                    "さいごの話",
                ],
            )
            self.assertEqual(
                result["translations"]["はじめの話\nつづきの話"],
                "译:はじめの話\n译:つづきの話",
            )
            self.assertEqual(result["translations"]["さいごの話"], "译:さいごの話")
            self.assertNotIn("error", result)

    def test_network_failure_keeps_partial_translations_and_reports_error(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            texts = [f"タイトル{i}" for i in range(25)]
            calls: list[str] = []

            def fake_urlopen(request: urllib.request.Request, timeout: float = 10):
                _url, query = self._query_from_request(request)
                calls.append(query)
                if len(query.split("\n")) == 20:
                    translated = "\n".join("译:" + line for line in query.split("\n"))
                    return self._google_response(translated, query)
                raise urllib.error.URLError("offline")

            with mock.patch.object(server.time, "sleep", return_value=None), \
                    mock.patch.object(server.urllib.request, "urlopen", fake_urlopen):
                result = server.TitleTranslator(base / "cache").translate(texts)
            self.assertEqual(len(calls), 4)
            self.assertEqual(len(result["translations"]), 20)
            self.assertIn("error", result)


class TranslateHttpApiTests(unittest.TestCase):
    def test_translate_endpoint_validation_and_mocked_google(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            app = object.__new__(server.App)
            app.title_translator = server.TitleTranslator(base / "cache")

            class Handler(server.Handler):
                pass

            Handler.app = app  # type: ignore[assignment]
            httpd = server.ThreadingServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            local_urlopen = urllib.request.urlopen
            try:
                port = httpd.server_address[1]
                base_url = f"http://127.0.0.1:{port}"

                def post(payload: object = None, raw: bytes = None) -> tuple[int, dict]:
                    data = raw if raw is not None else json.dumps(payload).encode("utf-8")
                    request = urllib.request.Request(
                        base_url + "/api/translate",
                        data=data,
                        headers={"Content-Type": "application/json"},
                        method="POST",
                    )
                    try:
                        with local_urlopen(request, timeout=10) as response:
                            return response.status, json.loads(
                                response.read().decode("utf-8")
                            )
                    except urllib.error.HTTPError as exc:
                        return exc.code, json.loads(exc.read().decode("utf-8"))

                invalid_payloads = [
                    ({"texts": []}, None),
                    ({"texts": ["a"] * 81}, None),
                    ({"texts": ["漢" * 6001]}, None),
                    ({"texts": "not-a-list"}, None),
                    ({"texts": [1]}, None),
                    (None, b"not-json"),
                ]
                for payload, raw in invalid_payloads:
                    with self.subTest(payload=payload, raw=raw):
                        status, _body = post(payload, raw)
                        self.assertEqual(status, 400)

                def fail_urlopen(request: urllib.request.Request, timeout: float = 10):
                    raise AssertionError("不含假名的标题不应触发翻译请求")

                with mock.patch.object(server.urllib.request, "urlopen", fail_urlopen):
                    status, body = post({"texts": ["中文标题", "English Title"]})
                self.assertEqual(status, 200)
                self.assertEqual(body, {"translations": {}})

                def fake_urlopen(request: urllib.request.Request, timeout: float = 10):
                    _url, query = TitleTranslatorTests._query_from_request(request)
                    translated = "\n".join("译:" + line for line in query.split("\n"))
                    return TitleTranslatorTests._google_response(translated, query)

                with mock.patch.object(server.urllib.request, "urlopen", fake_urlopen):
                    status, body = post({"texts": ["日本語のタイトル"]})
                self.assertEqual(status, 200)
                self.assertEqual(
                    body,
                    {"translations": {"日本語のタイトル": "译:日本語のタイトル"}},
                )

                def broken_urlopen(request: urllib.request.Request, timeout: float = 10):
                    raise urllib.error.URLError("offline")

                with mock.patch.object(server.time, "sleep", return_value=None), \
                        mock.patch.object(
                            server.urllib.request, "urlopen", broken_urlopen
                        ):
                    status, body = post({"texts": ["失敗テスト"]})
                self.assertEqual(status, 200)
                self.assertEqual(body["translations"], {})
                self.assertIn("error", body)
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=5)


class OrganizeHttpApiTests(unittest.TestCase):
    class FakeLibrary:
        def __init__(self) -> None:
            self.refreshed = 0

        def request_refresh(self) -> None:
            self.refreshed += 1

    def test_organize_preview_and_execute_endpoints(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            base = pathlib.Path(td)
            (base / "library").mkdir()
            anime_source = base / "anime-source"
            (anime_source / "Series").mkdir(parents=True)
            (anime_source / "Series" / "ep1.mp4").write_bytes(b"episode")
            anime_target = base / "library" / "动漫"
            manga_source = base / "manga-source"
            manga_source.mkdir()
            with zipfile.ZipFile(manga_source / "vol1.zip", "w") as archive:
                archive.writestr("1.jpg", b"1")
                archive.writestr("2.jpg", b"2")
            manga_target = base / "library" / "漫画"

            app = object.__new__(server.App)
            app._organize_lock = threading.RLock()
            app._organize_jobs = {}
            app._organize_jobs_lock = threading.Lock()
            app.anime_organizer = server.AnimeOrganizer(anime_source, anime_target)
            app.manga_organizer = server.MangaOrganizer(manga_source, manga_target)
            app.manga = server.MangaLibrary(manga_target, base / "cache")
            fake_library = self.FakeLibrary()
            app.library = fake_library

            class Handler(server.Handler):
                pass

            Handler.app = app  # type: ignore[assignment]
            httpd = server.ThreadingServer(("127.0.0.1", 0), Handler)
            thread = threading.Thread(target=httpd.serve_forever, daemon=True)
            thread.start()
            try:
                port = httpd.server_address[1]
                base_url = f"http://127.0.0.1:{port}"
                with urllib.request.urlopen(
                    base_url + "/api/organize/anime",
                    timeout=10,
                ) as response:
                    preview = json.loads(response.read().decode("utf-8"))
                self.assertTrue(preview["available"])
                self.assertEqual(preview["summary"]["files"], 1)
                self.assertEqual(preview["summary"]["video_count"], 1)
                with urllib.request.urlopen(
                    urllib.request.Request(
                        base_url + "/api/organize/anime",
                        data=b"{}",
                        method="POST",
                    ),
                    timeout=10,
                ) as response:
                    result = json.loads(response.read().decode("utf-8"))
                self.assertTrue(result["ok"])
                self.assertEqual(result["linked"], 1)
                self.assertEqual(fake_library.refreshed, 1)

                with urllib.request.urlopen(
                    base_url + "/api/organize/manga",
                    timeout=10,
                ) as response:
                    preview = json.loads(response.read().decode("utf-8"))
                self.assertTrue(preview["available"])
                self.assertEqual(preview["summary"]["items"], 1)
                self.assertEqual(preview["summary"]["pages"], 2)
                self.assertEqual(preview["items"][0]["kind"], "zip")
                with urllib.request.urlopen(
                    urllib.request.Request(
                        base_url + "/api/organize/manga",
                        data=b"{}",
                        method="POST",
                    ),
                    timeout=10,
                ) as response:
                    result = json.loads(response.read().decode("utf-8"))
                self.assertTrue(result["ok"])
                self.assertEqual(result["linked"], 1)
                self.assertEqual(result["extracted"], 2)

                with urllib.request.urlopen(
                    base_url + "/api/manga",
                    timeout=10,
                ) as response:
                    listing = json.loads(response.read().decode("utf-8"))
                self.assertEqual(listing["count"], 1)
                self.assertEqual(listing["items"][0]["title"], "vol1")

                with urllib.request.urlopen(
                    urllib.request.Request(
                        base_url + "/api/organize/anime/start",
                        data=b"{}",
                        method="POST",
                    ),
                    timeout=10,
                ) as response:
                    started = json.loads(response.read().decode("utf-8"))
                self.assertTrue(started["running"])
                job_id = started["job_id"]
                job = None
                for _ in range(80):
                    with urllib.request.urlopen(
                        base_url + f"/api/organize/jobs/{job_id}",
                        timeout=10,
                    ) as response:
                        job = json.loads(response.read().decode("utf-8"))
                    if not job["running"]:
                        break
                    time.sleep(0.05)
                self.assertIsNotNone(job)
                self.assertFalse(job["running"])
                self.assertEqual(job["kind"], "anime")
                self.assertTrue(job["result"]["ok"])
            finally:
                httpd.shutdown()
                httpd.server_close()
                thread.join(timeout=5)


if __name__ == "__main__":
    unittest.main()
