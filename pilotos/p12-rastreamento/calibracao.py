# Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
"""Filter the current observation and calibrate a fixed neutral frame in the image plane."""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite

import numpy as np

POSE_QUALITY = .60
HAND_SIDE_SCORE = .75
NEUTRAL_SAMPLES = 91  # 0 through 3,000 ms on the 30 Hz test timeline
MIN_SPAN_PX = 8


def image_point(landmark, width, height, *, pose=False):
    if not all(value is not None and isfinite(value) and 0 <= value < 1
               for value in (landmark.x, landmark.y)):
        return None
    if pose:
        scores = (landmark.visibility, landmark.presence)
        if not all(s is not None and isfinite(s) and POSE_QUALITY <= s <= 1 for s in scores):
            return None
    return (landmark.x * width, landmark.y * height)


def assign_hands(result, width, height):
    """Use the category for side selection. Ambiguous duplicates are withheld."""
    sides = {}
    ambiguous = set()
    for handedness, landmarks in zip(result.handedness, result.hand_landmarks, strict=True):
        if not handedness:
            continue
        category = handedness[0]
        side = category.category_name
        if side not in ("Left", "Right") or category.score is None or not HAND_SIDE_SCORE <= category.score <= 1:
            continue
        if side in sides:
            ambiguous.add(side)
            continue
        points = tuple(image_point(p, width, height) for p in landmarks)
        if any(point is not None for point in points):
            sides[side] = points
    return {side: points for side, points in sides.items() if side not in ambiguous}


def anchors(points, subject):
    if subject == "body":
        if len(points) <= 24:
            return None
        values = (points[23], points[24], points[11], points[12])
        if any(value is None for value in values):
            return None
        a, b, c, d = np.asarray(values)
        return (a + b) / 2, (c + d) / 2
    if len(points) <= 9 or points[0] is None or points[9] is None:
        return None
    return np.asarray(points[0]), np.asarray(points[9])


@dataclass(frozen=True)
class NeutralFrame:
    origin_px: tuple[float, float]
    up: tuple[float, float]
    scale_px: float

    def normalize(self, point):
        if point is None:
            return None
        dx, dy = np.asarray(point) - self.origin_px
        up_x, up_y = self.up
        return ((-up_y * dx + up_x * dy) / self.scale_px,
                (up_x * dx + up_y * dy) / self.scale_px)


def calibrate(frames, subject):
    """Use a complete three-second neutral window; each frame must have usable anchors."""
    if len(frames) != NEUTRAL_SAMPLES:
        return None
    samples = []
    for frame in frames:
        points = frame.get(subject)
        sample = anchors(points, subject) if points is not None else None
        if sample is None:
            return None
        origin, upper = sample
        span = float(np.linalg.norm(upper - origin))
        if not isfinite(span) or span < MIN_SPAN_PX:
            return None
        samples.append(sample)
    origin, upper = np.median(samples, axis=0)
    up = upper - origin
    scale = float(np.linalg.norm(up))
    if not isfinite(scale) or scale < MIN_SPAN_PX:
        return None
    return NeutralFrame(tuple(origin), tuple(up / scale), scale)
