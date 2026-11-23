from __future__ import annotations

from typing import Any

import numpy as np
from openvino import Core
from PIL import Image

Box = tuple[float, float, float, float]
Candidate = tuple[int, str, Box | None, float | None]
Region = dict[str, float]


class SmartResumeLayoutDetector:
    def __init__(
        self,
        model_path: str,
        *,
        confidence: float = 0.50,
        target_size: int = 640,
    ) -> None:
        self.session = Core().compile_model(
            model_path,
            "CPU",
            {"INFERENCE_NUM_THREADS": "6", "PERFORMANCE_HINT": "LATENCY"},
        )
        self.input_name = self.session.input(0)
        self.output_name = self.session.output(0)
        self.confidence = confidence
        self.target_size = target_size

    def detect(self, image: Image.Image | np.ndarray) -> list[Region]:
        pixels = (
            np.asarray(image.convert("RGB"), dtype=np.uint8)
            if isinstance(image, Image.Image)
            else np.asarray(image, dtype=np.uint8)
        )
        height, width = pixels.shape[:2]
        scale = self.target_size / max(width, height)
        resized = np.asarray(
            Image.fromarray(pixels).resize(
                (
                    max(1, round(width * scale)),
                    max(1, round(height * scale)),
                ),
                Image.Resampling.BILINEAR,
            ),
            dtype=np.uint8,
        )

        padded = np.zeros(
            (self.target_size, self.target_size, 3),
            dtype=np.uint8,
        )
        padded[: resized.shape[0], : resized.shape[1]] = resized
        tensor = np.expand_dims(
            np.transpose(padded.astype(np.float32) / 255.0, (2, 0, 1)),
            0,
        )

        output = np.asarray(
            self.session({self.input_name: tensor})[self.output_name]
        )
        if output.ndim == 3 and output.shape[0] == 1:
            output = output[0]
        if output.ndim == 2 and output.shape[0] == 5 and output.shape[1] != 5:
            output = output.T
        if output.ndim != 2 or output.shape[1] != 5:
            raise ValueError(
                f"Unexpected SmartResume YOLO output shape: {output.shape}"
            )

        regions = []
        for detection in output:
            center_x, center_y, box_width, box_height, score = map(
                float,
                detection,
            )
            if score <= self.confidence:
                continue

            center_x *= self.target_size
            center_y *= self.target_size
            box_width *= self.target_size
            box_height *= self.target_size

            x1 = max(0.0, (center_x - box_width / 2) / scale)
            y1 = max(0.0, (center_y - box_height / 2) / scale)
            x2 = min(float(width), (center_x + box_width / 2) / scale)
            y2 = min(float(height), (center_y + box_height / 2) / scale)
            if x2 > x1 and y2 > y1:
                regions.append(
                    {
                        "x1": x1,
                        "y1": y1,
                        "x2": x2,
                        "y2": y2,
                        "score": score,
                    }
                )
        return regions


def line_order(items: list[Candidate]) -> list[Candidate]:
    positioned = [item for item in items if item[2] is not None]
    missing = [item for item in items if item[2] is None]
    positioned.sort(
        key=lambda item: (
            (item[2][1] + item[2][3]) / 2,
            (item[2][0] + item[2][2]) / 2,
            item[0],
        )
    )

    rows: list[list[Candidate]] = []
    for item in positioned:
        box = item[2]
        assert box is not None
        center_y = (box[1] + box[3]) / 2
        height = max(1.0, box[3] - box[1])
        if not rows:
            rows.append([item])
            continue

        previous = rows[-1]
        previous_y = sum(
            (value[2][1] + value[2][3]) / 2
            for value in previous
            if value[2] is not None
        ) / len(previous)
        previous_height = sum(
            max(1.0, value[2][3] - value[2][1])
            for value in previous
            if value[2] is not None
        ) / len(previous)

        if abs(center_y - previous_y) <= max(
            10.0,
            0.5 * min(height, previous_height),
        ):
            previous.append(item)
        else:
            rows.append([item])

    ordered = []
    for row in rows:
        ordered.extend(
            sorted(
                row,
                key=lambda item: (
                    (item[2][0] + item[2][2]) / 2,
                    item[0],
                ),
            )
        )
    return ordered + sorted(missing, key=lambda item: item[0])


def hierarchical_order(
    items: list[Candidate],
    regions: list[Region],
    *,
    minimum_text_density: float,
) -> tuple[list[tuple[Candidate, int]], int]:
    if not regions:
        return [(item, 0) for item in line_order(items)], 0

    members: dict[int, list[Candidate]] = {
        index: [] for index in range(len(regions))
    }
    unassigned: list[Candidate] = []

    for item in items:
        box = item[2]
        if box is None:
            unassigned.append(item)
            continue

        center_x = (box[0] + box[2]) / 2
        center_y = (box[1] + box[3]) / 2
        containing = []
        for index, region in enumerate(regions):
            if (
                region["x1"] <= center_x <= region["x2"]
                and region["y1"] <= center_y <= region["y2"]
            ):
                area = (region["x2"] - region["x1"]) * (
                    region["y2"] - region["y1"]
                )
                containing.append((area, index))

        if containing:
            members[min(containing)[1]].append(item)
        else:
            unassigned.append(item)

    active = []
    for index, region in enumerate(regions):
        region_area = (region["x2"] - region["x1"]) * (
            region["y2"] - region["y1"]
        )
        text_area = sum(
            max(0.0, item[2][2] - item[2][0])
            * max(0.0, item[2][3] - item[2][1])
            for item in members[index]
            if item[2] is not None
        )
        if (
            members[index]
            and region_area > 0
            and text_area / region_area >= minimum_text_density
        ):
            active.append(index)
        else:
            unassigned.extend(members[index])
            members[index] = []

    if not active:
        return [(item, 0) for item in line_order(items)], 0

    def distance(item: Candidate, index: int) -> float:
        box = item[2]
        assert box is not None
        center_x = (box[0] + box[2]) / 2
        center_y = (box[1] + box[3]) / 2
        region = regions[index]
        dx = max(
            region["x1"] - center_x,
            0.0,
            center_x - region["x2"],
        )
        dy = max(
            region["y1"] - center_y,
            0.0,
            center_y - region["y2"],
        )
        return dx * dx + dy * dy

    missing_geometry = []
    for item in unassigned:
        if item[2] is None:
            missing_geometry.append(item)
        else:
            members[min(active, key=lambda index: distance(item, index))].append(
                item
            )

    active.sort(key=lambda index: (regions[index]["y1"], regions[index]["x1"]))
    ordered = []
    for column, index in enumerate(active, start=1):
        ordered.extend((item, column) for item in line_order(members[index]))
    ordered.extend((item, 0) for item in sorted(missing_geometry, key=lambda x: x[0]))
    return ordered, len(active)
