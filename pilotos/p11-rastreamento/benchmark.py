#!/usr/bin/env python3
# Copyright © 2026, InochiVTuber contributors. SPDX-License-Identifier: BSD-2-Clause
"""One process, one facial provider, one resolution. Input is an annotated local image."""
from __future__ import annotations

import argparse
from contextlib import nullcontext
import json
import math
from pathlib import Path
import sys
from time import perf_counter_ns, process_time_ns
from unittest.mock import patch

import cv2
import numpy as np

RATE = 30
FRAMES = 96
REFERENCE_SIZE = 512
OSF_INDICES = [36, 39, 42, 45, 30, 48, 54]
MP_INDICES = [33, 133, 362, 263, 1, 61, 291]
MIRRORED_POINTS = [3, 2, 1, 0, 4, 6, 5]


def form_frame(source, points, width, height, angle=0, zoom=1, dx=0, dy=0, light=1, mirror=False):
    scale = height / REFERENCE_SIZE
    matrix = cv2.getRotationMatrix2D((223, 113), angle, scale * zoom)
    matrix[:, 2] += [223 * (scale - 1) + (width - height) / 2 + dx, 113 * (scale - 1) + dy]
    frame = cv2.warpAffine(source, matrix, (width, height))
    expected = points @ matrix[:, :2].T + matrix[:, 2]
    if light != 1:
        frame = np.multiply(frame, light).astype(np.uint8)
    if mirror:
        frame = cv2.flip(frame, 1)
        expected = expected[MIRRORED_POINTS]
        expected[:, 0] = width - 1 - expected[:, 0]
    return frame, expected


def measure_error(points, expected):
    eye_distance = np.linalg.norm(expected[0] - expected[3])
    return round(100 * float(np.linalg.norm(points - expected, axis=1).mean()) / eye_distance, 3)


def percentile(values, ratio):
    return round(sorted(values)[math.ceil(len(values) * ratio) - 1], 3)


def make_tracker(args, width, height):
    if args.provider == "mediapipe":
        import mediapipe as mp

        options = mp.tasks.vision.FaceLandmarkerOptions(
            base_options=mp.tasks.BaseOptions(model_asset_path=str(args.task),
                                             delegate=mp.tasks.BaseOptions.Delegate.CPU),
            running_mode=mp.tasks.vision.RunningMode.VIDEO,
            num_faces=1,
            min_face_detection_confidence=args.mp_detection_confidence,
            min_face_presence_confidence=.5,
            min_tracking_confidence=.5,
            output_face_blendshapes=True,
            output_facial_transformation_matrixes=True,
        )
        tracker = mp.tasks.vision.FaceLandmarker.create_from_options(options)
        return tracker, tracker

    import onnxruntime

    sys.path.insert(0, str(args.osf))
    from tracker import Tracker

    onnxruntime.disable_telemetry_events()
    # Upstream passes this list to its ONNX sessions. Limit them to CPU in the pilot.
    with patch.object(onnxruntime.capi._pybind_state, "get_available_providers", return_value=["CPUExecutionProvider"]):
        tracker = Tracker(width, height, model_type=int(args.provider[-1]), max_faces=1, max_threads=1,
                          silent=True, model_dir=str(args.osf / "models"))
    if tracker.session.get_providers() != ["CPUExecutionProvider"]:
        raise RuntimeError("CPUExecutionProvider is required for the comparison")
    return tracker, nullcontext()


class Recording:
    def __init__(self, tracker, provider, width, height):
        self.tracker = tracker
        self.provider = provider
        self.size = np.array([width, height])
        self.current_frame = 0
        self.sample_shape = None

    def detect(self, frame):
        timestamp = self.current_frame * 1000 // RATE
        self.current_frame += 1
        if self.provider == "mediapipe":
            import mediapipe as mp

            image = mp.Image(image_format=mp.ImageFormat.SRGB, data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            value = self.tracker.detect_for_video(image, timestamp)
            if not value.face_landmarks:
                return None
            landmarks = value.face_landmarks[0]
            points = np.array([(landmarks[i].x, landmarks[i].y) for i in MP_INDICES]) * self.size
            if self.sample_shape is None:
                self.sample_shape = {"landmarks": len(landmarks), "expression_channels": len(value.face_blendshapes[0]),
                                     "pose_matrix_shape": list(value.facial_transformation_matrixes[0].shape)}
        else:
            faces = self.tracker.predict(frame)
            if not faces:
                return None
            face = faces[0]
            points = face.lms[OSF_INDICES, :2][:, ::-1]  # OSF's tracked points are row, column.
            if self.sample_shape is None:
                self.sample_shape = {"landmarks": len(face.lms), "expression_channels": len(face.current_features),
                                     "pose_quaternion_components": len(face.quaternion)}
        if not np.isfinite(points).all():
            raise RuntimeError("Non-finite facial points")
        return points

    def settling_sample(self, frame, count):
        for _ in range(count):
            points = self.detect(frame)
        return points


def benchmark(args):
    width, height = (int(n) for n in args.resolution.split("x"))
    source = cv2.imread(str(args.photo), cv2.IMREAD_COLOR)
    labels = json.loads(args.labels.read_text(encoding="utf-8"))
    points = np.asarray([value["xy"] for value in labels["points"]], dtype=np.float64)
    if source is None or source.shape[:2] != (REFERENCE_SIZE, REFERENCE_SIZE) or points.shape != (7, 2):
        raise RuntimeError("Invalid image or common landmark labels")
    cv2.setNumThreads(1)
    variants = {
        "frontal": {},
        "pouca_luz_simulada": {"light": .60},
        "deslocamento": {"dx": width * .06, "dy": height * .035},
        "roll_menos15": {"angle": -15},
        "roll_mais15": {"angle": 15},
        "afastamento": {"zoom": .80},
        "espelho": {"mirror": True},
    }
    landscape = (width, height)
    frames = {name: form_frame(source, points, *landscape, **options) for name, options in variants.items()}
    neutral = frames["frontal"][0]
    motion = [form_frame(source, points, *landscape, angle=5 * math.sin(i * math.tau / 16),
                         dx=width * .015 * math.sin(i * math.tau / 16))[0] for i in range(16)]
    blank = np.zeros_like(neutral)

    start = perf_counter_ns()
    tracker, context = make_tracker(args, width, height)
    startup_ms = (perf_counter_ns() - start) / 1e6
    with context:
        recording = Recording(tracker, args.provider, width, height)
        errors = {}
        for name, (frame, expected) in frames.items():
            sample = recording.settling_sample(frame, 12)
            errors[name] = measure_error(sample, expected) if sample is not None else None
        recording.settling_sample(neutral, 12)
        cpu_start = process_time_ns()
        wall_start = perf_counter_ns()
        times, tracked = [], 0
        for frame in range(FRAMES):
            started = perf_counter_ns()
            result = recording.detect(motion[frame % len(motion)])
            times.append((perf_counter_ns() - started) / 1e6)
            tracked += result is not None
        elapsed_wall = (perf_counter_ns() - wall_start) / 1e6
        elapsed_cpu = (process_time_ns() - cpu_start) / 1e6

        loss = [recording.detect(blank) is not None for _ in range(12)]
        recovery = [recording.detect(neutral) is not None for _ in range(12)]
        first_lost = next((i for i, found in enumerate(loss, 1) if not found), None)
        reacquired = next((i for i, found in enumerate(recovery, 1) if found), None)
        valid = [x for x in errors.values() if x is not None]
        return {
            "provider": args.provider,
            "input_px": [width, height],
            "frame_timeline_hz": RATE,
            "frames": FRAMES,
            "tracked_frames": tracked,
            "startup_ms": round(startup_ms, 3),
            "inference_ms_p50": percentile(times, .50),
            "inference_ms_p95": percentile(times, .95),
            "cpu_ms_per_frame": round(elapsed_cpu / FRAMES, 3),
            "cpu_utilization_one_core_pct_unpaced": round(100 * elapsed_cpu / elapsed_wall, 2),
            "annotated_variants_tracked": len(valid),
            "mean_landmark_error_pct_interocular": round(sum(valid) / len(valid), 3) if valid else None,
            "landmark_error_pct_interocular_by_variant": errors,
            "loss": {"first_absent_frame": first_lost, "reported_face_on_blank_frames": sum(loss),
                     "final_blank_frame_had_face": loss[-1], "first_reacquired_frame": reacquired,
                     "final_recovery_frame_had_face": recovery[-1]},
            "signals": recording.sample_shape,
        }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--provider", choices=("osf0", "osf3", "mediapipe"), required=True)
    parser.add_argument("--resolution", choices=("640x480", "1280x720"), required=True)
    parser.add_argument("--osf", type=Path, required=True)
    parser.add_argument("--task", type=Path, required=True)
    parser.add_argument("--photo", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--mp-detection-confidence", type=float, default=.5)
    args = parser.parse_args()
    if not 0 <= args.mp_detection_confidence <= 1:
        parser.error("detection confidence must be between 0 and 1")
    result = benchmark(args)
    if args.provider == "mediapipe":
        result["detection_confidence_threshold"] = args.mp_detection_confidence
    print(json.dumps(result, allow_nan=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
