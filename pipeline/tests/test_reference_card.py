"""Unit tests for normalized crop geometry and multi-player reference card layout."""

from __future__ import annotations

import pytest

from pipeline.build_reference_card import compute_grid_layout, normalized_box_to_pixels


def test_normalized_box_to_pixels_1080p_and_4k_scaling() -> None:
    w1, h1, x1, y1 = normalized_box_to_pixels(1920, 1080, cx=0.5, cy=0.5, box_w=0.1, box_h=0.4)
    assert (w1, h1) == (192, 432)
    assert (x1, y1) == (864, 324)

    # Identical normalized spec scales cleanly to 4K (3840x2160)
    w4, h4, x4, y4 = normalized_box_to_pixels(3840, 2160, cx=0.5, cy=0.5, box_w=0.1, box_h=0.4)
    assert (w4, h4, x4, y4) == (384, 864, 1728, 648)


def test_normalized_box_clamps_safely_at_edges() -> None:
    w, h, x, y = normalized_box_to_pixels(1920, 1080, cx=0.01, cy=0.99, box_w=0.12, box_h=0.40)
    assert x == 0
    assert y + h <= 1080
    assert x + w <= 1920
    assert w % 2 == 0 and h % 2 == 0

    w2, h2, x2, y2 = normalized_box_to_pixels(1280, 720, cx=0.98, cy=0.02, box_w=0.15, box_h=0.35)
    assert x2 + w2 == 1280
    assert y2 == 0


def test_compute_grid_layout_handles_4_to_8_players() -> None:
    assert compute_grid_layout(4) == (4, 1)
    assert compute_grid_layout(6) == (6, 1)
    assert compute_grid_layout(7) == (4, 2)
    assert compute_grid_layout(8) == (4, 2)
    assert compute_grid_layout(9) == (5, 2)
    with pytest.raises(ValueError):
        compute_grid_layout(0)
