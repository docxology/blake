"""Synthetic image compatibility, separate from historical corpus evidence."""

from pathlib import Path

import numpy as np
import pytest
from PIL import Image

from blake.downloader.scraper import ImageDownloader


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "format_name,suffix,mode",
    [
        ("JPEG", "jpg", "RGB"),
        ("PNG", "png", "RGBA"),
        ("TIFF", "tiff", "L"),
        ("GIF", "gif", "P"),
        ("WEBP", "webp", "RGB"),
        ("BMP", "bmp", "RGB"),
    ],
)
async def test_real_codecs_preserve_source_and_match_decoded_image_measurements(
    tmp_path: Path, format_name: str, suffix: str, mode: str
) -> None:
    values = np.arange(32 * 24 * 3, dtype=np.uint8).reshape(24, 32, 3)
    downloader = ImageDownloader(tmp_path / "data")
    path = downloader.images_dir / f"control.{suffix}"
    Image.fromarray(values).convert(mode).save(path, format=format_name)
    original = path.read_bytes()

    downloader._validate_image(path)
    actual = await downloader._process_image(path)
    thumbnail = await downloader._create_thumbnail(path, path.name)

    assert (actual["width"], actual["height"], actual["format"]) == (
        32,
        24,
        format_name,
    )
    with Image.open(path) as decoded:
        pixels = np.asarray(decoded.convert("RGB"))
    assert actual["brightness"] == pytest.approx(float(pixels.mean()))
    assert actual["contrast"] == pytest.approx(float(pixels.std()))
    assert actual["dominant_colors"]
    assert thumbnail is not None
    with Image.open(thumbnail) as decoded_thumbnail:
        decoded_thumbnail.load()
        assert decoded_thumbnail.format == "JPEG"
        assert decoded_thumbnail.mode == "RGB"
        assert decoded_thumbnail.size == (32, 24)
    assert path.read_bytes() == original


def test_truncated_jpeg_refuses_validation_without_rewriting_input(
    tmp_path: Path,
) -> None:
    path = tmp_path / "truncated.jpg"
    Image.new("RGB", (32, 24), "red").save(path, format="JPEG")
    truncated = path.read_bytes()[:40]
    path.write_bytes(truncated)

    with pytest.raises((OSError, ValueError)):
        ImageDownloader._validate_image(path)

    assert path.read_bytes() == truncated


@pytest.mark.asyncio
async def test_dominant_colors_are_deterministic_and_isolate_global_rngs(
    tmp_path: Path,
) -> None:
    import random

    from blake.analysis.visual_analysis import VisualAnalyzer

    values = np.arange(120 * 100, dtype=np.int32).reshape(100, 120)
    image = np.stack(
        [
            (values % 256).astype(np.uint8),
            ((values * 3) % 256).astype(np.uint8),
            ((values * 7) % 256).astype(np.uint8),
        ],
        axis=-1,
    )
    random.seed(12345)
    np.random.seed(12345)
    python_state = random.getstate()
    numpy_state = np.random.get_state()

    analyzer = VisualAnalyzer()
    analyzer_first = await analyzer._extract_dominant_colors(image)
    analyzer_second = await analyzer._extract_dominant_colors(image)
    downloader = ImageDownloader(tmp_path / "data")
    downloader_first = downloader._extract_dominant_colors(image)
    downloader_second = downloader._extract_dominant_colors(image)

    assert analyzer_first
    assert analyzer_first == analyzer_second
    assert downloader_first
    assert downloader_first == downloader_second
    assert random.getstate() == python_state
    after = np.random.get_state()
    assert after[0] == numpy_state[0]
    np.testing.assert_array_equal(after[1], numpy_state[1])
    assert after[2:] == numpy_state[2:]
