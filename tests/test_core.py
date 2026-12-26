#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""L-VIDEO 核心识别逻辑测试。

运行：python3 -m unittest discover -s tests -v
依赖：ffmpeg / ffprobe（用于集成测试；不存在时自动跳过）。
"""

from __future__ import annotations

import os
import pathlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest

ROOT_DIR = pathlib.Path(__file__).resolve().parents[1]
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import server  # noqa: E402


FFMPEG = shutil.which("ffmpeg")
FFPROBE = shutil.which("ffprobe")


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
                "vaapi": server.TranscodeMethod("vaapi", "VAAPI", "VAAPI", "VAAPI", "/dev/dri/renderD128"),
                "qsv": server.TranscodeMethod("qsv", "QSV", "QSV", "QSV", "/dev/dri/renderD128"),
                "cpu": server.CPU_METHOD,
            }
            expected = {
                "cuda": ("scale_cuda=w=1920:h=1080:format=nv12", "h264_nvenc"),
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
                cuda_cmd, *_ = manager._build_command(item, methods["cuda"], "720", cache / "out")
                self.assertIn("scale_cuda=w=1280:h=720:format=nv12", cuda_cmd)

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
            finally:
                manager.shutdown()


if __name__ == "__main__":
    unittest.main()
