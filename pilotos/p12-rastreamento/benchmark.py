#!/usr/bin/env python3
# Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
"""Compare local MediaPipe models by replaying fixed 640x480 pose and hand cases."""
from __future__ import annotations

import argparse
from dataclasses import asdict, dataclass
import json
import math
from pathlib import Path
from time import perf_counter_ns, process_time_ns

import cv2
import mediapipe as mp
import numpy as np

from calibracao import NEUTRAL_SAMPLES, anchors, assign_hands, calibrate, image_point

WIDTH, HEIGHT = 640, 480
RATE = 30
MOTION_FRAMES = 96
SCENARIO_FRAMES = 12


def fit(source, width=WIDTH, height=HEIGHT):
    h, w = source.shape[:2]
    scale = min(width / w, height / h)
    matrix = np.asarray([[scale, 0, (width - scale * w) / 2], [0, scale, (height - scale * h) / 2]])
    return cv2.warpAffine(source, matrix, (width, height))


def read_photo(path):
    image = cv2.imread(str(path), cv2.IMREAD_COLOR)
    if image is None:
        raise RuntimeError(f"Imagem de ensaio inválida: {path.name}")
    return image


def cover(frame, rectangle):
    image = frame.copy()
    x0, y0, x1, y1 = rectangle
    image[y0:y1, x0:x1] = 0
    return image


@dataclass
class Observation:
    points: dict
    raw_subjects: int
    raw_points: int
    world_points: int
    point_confidence_reported: bool


class Detector:
    def __init__(self, tracker, *, pose):
        self.tracker = tracker
        self.pose = pose
        self.frame = 0

    def capture(self, frame, *, mirrored=False):
        if mirrored:
            frame = cv2.flip(frame, 1)
        rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
        result = self.tracker.detect_for_video(image, self.frame * 1000 // RATE)
        self.frame += 1
        if self.pose:
            landmarks = result.pose_landmarks
            world = result.pose_world_landmarks
            body = tuple(image_point(p, WIDTH, HEIGHT, pose=True) for p in landmarks[0]) if landmarks else ()
            points = {"body": body} if any(point is not None for point in body) else {}
        else:
            landmarks = result.hand_landmarks
            world = result.hand_world_landmarks
            points = assign_hands(result, WIDTH, HEIGHT)
        return Observation(points, len(landmarks), sum(map(len, landmarks)), sum(map(len, world)),
                           any(p.visibility is not None and p.presence is not None for body in landmarks for p in body))


def make_tracker(path, pose):
    options = mp.tasks.BaseOptions(model_asset_path=str(path), delegate=mp.tasks.BaseOptions.Delegate.CPU)
    mode = mp.tasks.vision.RunningMode.VIDEO
    if pose:
        return mp.tasks.vision.PoseLandmarker.create_from_options(mp.tasks.vision.PoseLandmarkerOptions(
            base_options=options, running_mode=mode, num_poses=1))
    return mp.tasks.vision.HandLandmarker.create_from_options(mp.tasks.vision.HandLandmarkerOptions(
        base_options=options, running_mode=mode, num_hands=2))


def summarize(sample):
    accepted = {name: sum(point is not None for point in points) for name, points in sample.points.items()}
    return {"accepted_points": accepted, "raw_subjects": sample.raw_subjects, "raw_points": sample.raw_points,
            "world_points": sample.world_points, "withheld_points": sample.raw_points - sum(accepted.values()),
            "point_confidence_reported": sample.point_confidence_reported}


def snapshots(detector, frame, count=SCENARIO_FRAMES, *, mirrored=False):
    return [detector.capture(frame, mirrored=mirrored) for _ in range(count)]


def normalized_difference(a, b, frame_a, frame_b, indices):
    errors = [math.dist(frame_a.normalize(a[i]), frame_b.normalize(b[i]))
              for i in indices if a[i] is not None and b[i] is not None]
    return {"compared_points": len(errors), "mean_unit_error": round(float(np.mean(errors)), 6) if errors else None}


def manual_error(group, references, subject):
    annotated_anchors = anchors([references.get(i) for i in range(max(references) + 1)], subject)
    if annotated_anchors is None:
        raise RuntimeError(f"Anotação incompleta das âncoras: {subject}")
    span = math.dist(*annotated_anchors)
    errors = [math.dist(group[index], point) for index, point in references.items() if group[index] is not None]
    return {"annotated_points_detected": len(errors), "annotated_anchor_span_px": round(span, 3),
            "mean_error_pct_of_anchor_span": round(100 * float(np.mean(errors)) / span, 3) if errors else None}


def occlusion_report(observation, rectangle, labels):
    x0, y0, x1, y1 = rectangle
    covered = {side: [i for i, (x, y) in refs.items() if x0 <= x < x1 and y0 <= y < y1]
               for side, refs in labels.items()}
    supported = {side: [i for i in indices if side in observation.points and observation.points[side][i] is not None]
                 for side, indices in covered.items()}
    return {**summarize(observation), "masked_reference_indices": covered, "masked_indices_still_returned": supported}


def measure_motion(detector, base, subjects):
    patterns = []
    for frame in range(16):
        phase = math.sin(frame * math.tau / 16)
        transform = cv2.getRotationMatrix2D((WIDTH / 2, HEIGHT / 2), 3 * phase, 1)
        transform[0, 2] += 8 * phase
        patterns.append(cv2.warpAffine(base, transform, (WIDTH, HEIGHT)))
    times = []
    tracked = dict.fromkeys(subjects, 0)
    cpu = process_time_ns()
    for index in range(MOTION_FRAMES):
        start = perf_counter_ns()
        points = detector.capture(patterns[index % len(patterns)]).points
        times.append((perf_counter_ns() - start) / 1e6)
        for side in tracked:
            tracked[side] += side in points
    return {"frames": MOTION_FRAMES, "tracked_frames_by_subject": tracked,
            "p50_ms": round(sorted(times)[math.ceil(.50 * len(times)) - 1], 3),
            "p95_ms": round(sorted(times)[math.ceil(.95 * len(times)) - 1], 3),
            "cpu_ms_per_frame": round((process_time_ns() - cpu) / (1e6 * MOTION_FRAMES), 3)}


def assess(args):
    config = json.loads(args.labels.read_text(encoding="utf-8"))
    masks = config["oclusoes_xyxy"]
    pose = args.profile != "hand"
    source = read_photo(args.photo)
    if pose:
        base = fit(source)
        groups = ("body",)
        scenarios = ("antebraco", "pernas")
    else:
        groups = ("Left", "Right")
        scenarios = ("dedos", "mao_inteira")
        half = fit(source, 300, 460)
        base = np.zeros((HEIGHT, WIDTH, 3), np.uint8)
        base[10:470, 10:310] = half
        base[10:470, 330:630] = cv2.flip(half, 1)
    labels = {side: {int(index): tuple(point) for index, point in config["referencias"][side].items()}
              for side in groups if side != "Right"}
    if not pose:
        labels["Right"] = {index: (WIDTH - 1 - x, y) for index, (x, y) in labels["Left"].items()}
    blank = np.zeros_like(base)
    moved_matrix = cv2.getRotationMatrix2D((WIDTH / 2, HEIGHT / 2), 7, .85)
    moved_matrix[:, 2] += [-19, 10]
    moved = cv2.warpAffine(base, moved_matrix, (WIDTH, HEIGHT))
    started = perf_counter_ns()
    tracker = make_tracker(args.model, pose)
    startup_ms = round((perf_counter_ns() - started) / 1e6, 3)
    with tracker:
        detector = Detector(tracker, pose=pose)
        snapshots(detector, base)
        rest_window = snapshots(detector, base, NEUTRAL_SAMPLES)
        reference = rest_window[-1]
        profiles = {side: calibrate([x.points for x in rest_window], side) for side in groups}
        if any(profile is None for profile in profiles.values()):
            raise RuntimeError(f"{args.profile}: sem 3 s completos com âncoras válidas no neutro")
        accuracy = {side: manual_error(reference.points[side], labels[side], side) for side in groups}

        if not pose and not reference.points["Left"][0][0] < WIDTH / 2 < reference.points["Right"][0][0]:
            raise RuntimeError("Lateralidade da amostra de mãos invertida no quadro original")
        motion = measure_motion(detector, base, groups)
        occlusion = {}
        for name in scenarios:
            trial = snapshots(detector, cover(base, masks[name]))
            occlusion[name] = occlusion_report(trial[-1], masks[name], labels)
            snapshots(detector, base)
        if not pose and set(occlusion["mao_inteira"]["accepted_points"]) != {"Right"}:
            raise RuntimeError("A oclusão da mão esquerda deve preservar somente a direita")

        absent = snapshots(detector, blank)
        back = snapshots(detector, base)
        loss = {side: {"first_absent_frame": next((i for i, x in enumerate(absent, 1) if side not in x.points), None),
                       "frames_reported_in_blank": sum(side in x.points for x in absent),
                       "first_reacquired_frame": next((i for i, x in enumerate(back, 1) if side in x.points), None)}
                for side in groups}
        if absent[-1].points or set(back[-1].points) != set(groups):
            raise RuntimeError(f"{args.profile}: o provedor manteve pontos no quadro vazio ou não recuperou o alvo")

        mirrored = snapshots(detector, cv2.flip(base, 1), mirrored=True)[-1]
        if set(mirrored.points) != set(groups):
            raise RuntimeError(f"{args.profile}: grupos ausentes após normalizar o espelhamento")
        mirror_error = {side: normalized_difference(reference.points[side], mirrored.points[side],
                                                     profiles[side], profiles[side], labels[side]) for side in groups}
        if not pose and not mirrored.points["Left"][0][0] < WIDTH / 2 < mirrored.points["Right"][0][0]:
            raise RuntimeError("Lateralidade da amostra de mãos invertida após espelhamento")
        snapshots(detector, moved)
        moved_window = snapshots(detector, moved, NEUTRAL_SAMPLES)
        moved_profiles = {side: calibrate([x.points for x in moved_window], side) for side in groups}
        if any(profile is None for profile in moved_profiles.values()):
            raise RuntimeError(f"{args.profile}: não recalibrou após mudar o enquadramento")
        recapture = {side: normalized_difference(reference.points[side], moved_window[-1].points[side],
                                                   profiles[side], moved_profiles[side], labels[side]) for side in groups}
        report = {"profile": args.profile, "startup_ms": startup_ms, "reference": summarize(reference),
                  "manual_reference_error": accuracy, "motion": motion, "occlusion": occlusion, "loss": loss,
                  "mirror_compensation": mirror_error, "neutral_samples": NEUTRAL_SAMPLES, "neutral_duration_ms": 3000,
                  "neutral": {side: asdict(profile) for side, profile in profiles.items()}, "recalibration": recapture}
        if not pose:
            snapshots(detector, blank)
            overlap = snapshots(detector, fit(read_photo(args.overlap)))
            report["natural_touching_hands"] = summarize(overlap[-1])
        return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", choices=("pose_lite", "pose_full", "hand"), required=True)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--photo", type=Path, required=True)
    parser.add_argument("--overlap", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    args = parser.parse_args()
    cv2.setNumThreads(1)
    print(json.dumps(assess(args), allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
