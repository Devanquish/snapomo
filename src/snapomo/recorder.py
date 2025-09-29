"""Video capture and export utilities."""

from __future__ import annotations

import asyncio
import json
import shutil
import os
import tempfile
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional

from playwright.async_api import Page

from .logging_utils import get_logger
from .models import VideoArtifact
from .paths import SitePaths
from .utils import find_ffmpeg

FFMPEG_ARGS = [
    "-c:v",
    "libx264",
    "-crf",
    "16",
    "-preset",
    "slow",
    "-pix_fmt",
    "yuv420p",
    "-profile:v",
    "high",
    "-bf",
    "2",
]

logger = get_logger(__name__)


@dataclass(slots=True)
class Recorder:
    paths: SitePaths
    run_date: date
    with_watermark: bool = False
    ffmpeg_path: Optional[str] = None
    ffprobe_path: Optional[str] = None
    page_counter: int = 0

    def __post_init__(self) -> None:
        self.ffmpeg_path = self.ffmpeg_path or find_ffmpeg()
        self.ffprobe_path = self.ffprobe_path or shutil.which("ffprobe")
        self.page_counter = 0

    async def capture_page_video(self, page: Page, role: str, path: str) -> Optional[VideoArtifact]:
        video = getattr(page, "video", None)
        if video is None:
            logger.warning("Video capture skipped for %s (%s): no video object", role, path)
            return None
        try:
            fd, temp_name = tempfile.mkstemp(suffix=".webm")
        except Exception as exc:
            logger.warning("Failed to allocate temp file for %s (%s): %s", role, path, exc)
            return None
        temp_path = Path(temp_name)
        try:
            os.close(fd)
        except Exception:
            pass
        Path(temp_path).unlink(missing_ok=True)
        try:
            await video.save_as(str(temp_path))
            await video.delete()
        except Exception as exc:
            logger.warning("Video save failed for %s (%s): %s", role, path, exc)
            temp_path.unlink(missing_ok=True)
            return None
        target_name = self._target_filename(role)
        target_path = self.paths.video_root / target_name
        target_path.parent.mkdir(parents=True, exist_ok=True)

        if self.ffmpeg_path:
            await self._convert_with_ffmpeg(temp_path, target_path)
        else:
            fallback_path = target_path.with_suffix(".webm")
            temp_path.replace(fallback_path)
            target_path = fallback_path
        duration = await self._probe_duration(target_path)
        return VideoArtifact(role=role, file=target_path.name, duration_sec=duration, path=path)

    async def capture_cover(self, page: Page) -> None:
        await page.screenshot(path=self.paths.cover_file, full_page=False)

    def _target_filename(self, role: str) -> str:
        date_prefix = self.run_date.strftime("%Y%m%d")
        if role == "main":
            return f"{date_prefix}_main.mp4"
        self.page_counter += 1
        return f"{date_prefix}_page_{self.page_counter:02d}.mp4"

    async def _convert_with_ffmpeg(self, source: Path, target: Path) -> None:
        cmd = [
            self.ffmpeg_path,
            "-y",
            "-i",
            str(source),
            *self._watermark_args(),
            *FFMPEG_ARGS,
            str(target),
        ]
        process = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, stderr = await process.communicate()
        if process.returncode != 0:
            raise RuntimeError(
                "ffmpeg failed: " + stderr.decode("utf-8", errors="ignore")
            )
        try:
            source.unlink(missing_ok=True)
        except Exception:
            pass

    def _watermark_args(self) -> list[str]:
        if not self.with_watermark:
            return []
        text = f"{self.run_date.isoformat()}"
        return [
            "-vf",
            f"drawtext=text='Site • {text} • Desktop':fontcolor=white:fontsize=24:x=(w-text_w)/2:y=h-40:box=1:boxcolor=0x00000088",
        ]

    async def _probe_duration(self, video_path: Path) -> float:
        if not self.ffprobe_path:
            return 0.0
        cmd = [self.ffprobe_path, "-v", "error", "-print_format", "json", "-show_entries", "format=duration", str(video_path)]
        process = await asyncio.create_subprocess_exec(*cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE)
        stdout, _stderr = await process.communicate()
        if process.returncode != 0:
            return 0.0
        try:
            payload = json.loads(stdout.decode("utf-8"))
            return float(payload["format"]["duration"])
        except Exception:
            return 0.0
