# Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
"""Checks for the exact calibration and input gates exercised by the P12 pilot."""
from __future__ import annotations

import json
from math import cos, sin
from types import SimpleNamespace

import numpy as np

from calibracao import NEUTRAL_SAMPLES, assign_hands, calibrate, image_point


def check():
    def point(x=.4, y=.3, visibility=.9, presence=.9):
        return SimpleNamespace(x=x, y=y, visibility=visibility, presence=presence)

    assert image_point(point(), 640, 480, pose=True) == (256, 144)
    for candidate in (point(x=float("nan")), point(y=1.01), point(visibility=.3),
                      point(presence=None), point(visibility=1.2), point(y=None)):
        assert image_point(candidate, 640, 480, pose=True) is None
    missing_quality = point(visibility=None, presence=None)
    assert image_point(missing_quality, 640, 480) == (256, 144)
    left = [SimpleNamespace(category_name="Left", score=.97)]
    right = [SimpleNamespace(category_name="Right", score=.94)]
    weak = [SimpleNamespace(category_name="Left", score=.60)]
    hands = SimpleNamespace(handedness=[left, right], hand_landmarks=[[point()] * 21] * 2)
    assert set(assign_hands(hands, 640, 480)) == {"Left", "Right"}
    hands.handedness = [left, left]
    assert not assign_hands(hands, 640, 480)
    hands.handedness = [weak, right]
    assert set(assign_hands(hands, 640, 480)) == {"Right"}

    body = [None] * 33
    body[11], body[12], body[23], body[24], body[15] = [(310, 220), (290, 220), (310, 320), (290, 320), (345, 205)]
    hand = [None] * 21
    hand[0], hand[9], hand[12] = [(300, 320), (295, 258), (292, 209)]
    rot = np.array([[cos(.22), -sin(.22)], [sin(.22), cos(.22)]])
    errors = []
    for subject, points, landmark in (("body", body, 15), ("Right", hand, 12)):
        frames = [{subject: points}] * NEUTRAL_SAMPLES
        reference = calibrate(frames, subject)
        assert reference is not None and reference.normalize(None) is None
        moved = [1.18 * rot @ p + np.array([21, -32]) if p else None for p in points]
        transformed = calibrate([{subject: moved}] * NEUTRAL_SAMPLES, subject)
        assert transformed is not None
        difference = np.asarray(reference.normalize(points[landmark])) - transformed.normalize(moved[landmark])
        errors.append(float(np.linalg.norm(difference)))
        assert calibrate(frames[:-1], subject) is None
        assert calibrate([*frames[:-1], {}], subject) is None
        assert calibrate([*frames[:-1], {subject: []}], subject) is None
        collapsed = [{subject: [(30, 80)] * len(points)}] * NEUTRAL_SAMPLES
        assert calibrate(collapsed, subject) is None
    assert max(errors) < 1e-12
    return {"normalized_anchor_transform_max_error": max(errors), "invalid_pose_rejected": 6,
            "missing_ambiguous_hand_withheld": True, "neutral_dropout_rejected": True}


if __name__ == "__main__":
    print(json.dumps(check(), separators=(",", ":")))
