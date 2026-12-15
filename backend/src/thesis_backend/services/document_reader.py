"""Native PyMuPDF reading with RapidOCR and layout-aware fallback."""
from __future__ import annotations

import logging
import os
import re
import time
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from thesis_backend.config import settings
from thesis_backend.schemas.extraction import SourceDocument, SourceLine, SourcePage
from thesis_backend.services.layout_detector import (
    SmartResumeLayoutDetector,
    hierarchical_order,
)

logger = logging.getLogger("thesis_backend.performance")

SECTION_HEADINGS = {
    "summary": {
        "summary", "professional summary", "career summary", "executive summary",
        "profile", "personal profile", "professional profile", "overview",
        "about", "about me",
    },
    "work_experience": {
        "experience", "work experience", "professional experience", "employment",
        "employment history", "work history", "career history",
        "professional background", "employment experience", "relevant experience",
        "career experience", "internships", "internship experience",
    },
    "education": {
        "education", "academic background", "academic qualifications",
        "educational background", "education and training", "academic history",
        "qualifications",
    },
    "skills": {
        "skills", "skill", "technical skills", "core skills", "key skills",
        "competencies", "core competencies", "skills and competencies",
        "professional skills", "technical expertise", "areas of expertise",
        "expertise", "technologies", "tools and technologies", "tech stack",
        "highlights",
    },
    "projects": {
        "projects", "project", "project experience", "personal projects",
        "academic projects", "selected projects", "key projects",
        "notable projects", "relevant projects", "project portfolio", "portfolio",
    },
    "certifications": {
        "certifications", "certificates", "licenses", "professional certifications",
        "licenses and certifications", "certifications and licenses", "credentials",
    },
    "languages": {
        "languages", "language", "language skills", "language proficiency",
        "foreign languages", "spoken languages",
    },
    "awards": {
        "awards", "honors", "honours", "awards and honors", "honors and awards",
        "achievements",
    },
    "coursework": {
        "coursework", "relevant coursework", "courses", "relevant courses",
    },
    "research": {"research", "research experience"},
    "publications": {"publications"},
    "volunteering": {"volunteering", "volunteer experience", "community"},
    "activities": {
        "activities", "additional activities", "extracurricular activities",
    },
    "references": {"references"},
    "affiliations": {"affiliations", "memberships"},
    "links": {"links", "social links"},
    "contact": {"contact", "contact information", "personal information"},
}



def _normalize_heading(text: str) -> str:
    return re.sub(
        r"\s+",
        " ",
        text.casefold()
        .strip(" \t:#•")
        .replace("&", "and"),
    )


def _detect_section(text: str) -> str | None:
    normalized = _normalize_heading(text)

    for section, headings in SECTION_HEADINGS.items():
        if normalized in headings:
            return section

    # Supports lines such as:
    # Skills: Python, Java, SQL
    # Languages: English, Vietnamese
    if ":" in text:
        prefix, _content = text.split(":", 1)
        normalized_prefix = _normalize_heading(prefix)

        for section, headings in SECTION_HEADINGS.items():
            if normalized_prefix in headings:
                return section

    return None


def label_sections(lines):
    """Assign explicit section labels while preserving independent column state."""
    active: dict[int, tuple[str, str]] = {}

    for line in sorted(lines, key=lambda item: item.reading_order):
        section = _detect_section(line.text)

        if section is not None:
            active[line.column] = (section, line.line_id)

        line.section, line.section_id = active.get(
            line.column,
            (None, None),
        )

    return lines


def _column_order(indexed, page_width):
    """Detect a strong two-column gutter; otherwise retain row-based order."""
    row_key = lambda item: (item[2][1], item[2][0], item[0])
    if len(indexed) < 12 or not page_width or any(item[2] is None for item in indexed):
        return None
    edges = sorted({item[2][edge] for item in indexed for edge in (0, 2)})
    options = []
    for a, b in zip(edges, edges[1:]):
        split = (a + b) / 2
        if b - a < 8 or not page_width * .25 < split < page_width * .7:
            continue
        left = [item for item in indexed if item[2][2] <= split]
        right = [item for item in indexed if item[2][0] >= split]
        crossings = len(indexed) - len(left) - len(right)
        paired = [l[2][1] for l in left if any(abs(l[2][1] - r[2][1]) < 12 for r in right)]
        if min(len(left), len(right)) >= 4 and len(paired) >= 3 and crossings <= max(4, len(indexed) * .15):
            options.append((min(len(left), len(right)), b - a, split, min(paired)))
    if not options:
        return None
    _, _, split, body_top = max(options)
    header = [item for item in indexed if item[2][1] < body_top - 12]
    body = [item for item in indexed if item not in header]
    result = [(item, 0) for item in sorted(header, key=row_key)]
    band = []

    def flush():
        for column in (1, 2):
            result.extend((item, column) for item in sorted(band, key=row_key)
                          if (1 if item[2][2] <= split else 2) == column)
        band.clear()

    for item in sorted(body, key=row_key):
        if item[2][0] < split < item[2][2]:
            flush()
            result.append((item, 0))
        else:
            band.append(item)
    flush()
    return result

def _pdf_bytes(source: str | Path | bytes) -> bytes:
    maximum = int(os.getenv("CV_MAX_PDF_BYTES", str(25 * 1024 * 1024)))
    if isinstance(source, bytes):
        data = source
    else:
        path = Path(source)
        if path.stat().st_size > maximum:
            raise ValueError(f"PDF exceeds CV_MAX_PDF_BYTES ({maximum})")
        data = path.read_bytes()
    if len(data) > maximum:
        raise ValueError(f"PDF exceeds CV_MAX_PDF_BYTES ({maximum})")
    return data


def has_usable_text(text: str, minimum_characters: int = 100) -> bool:
    compact = "".join(text.split())
    if len(compact) < minimum_characters:
        return False
    readable = sum(character.isprintable() and character != "\ufffd" for character in compact)
    return readable / len(compact) >= 0.95


def _check_render_size(page: Any, dpi: int) -> None:
    scale = dpi / 72
    pixels = page.rect.width * scale * page.rect.height * scale
    maximum = int(os.getenv("CV_MAX_RENDER_PIXELS", "40000000"))
    if pixels > maximum:
        raise ValueError(f"Rendered page exceeds CV_MAX_RENDER_PIXELS ({maximum})")


def _ordered_source_lines(
    candidates: list[tuple[str, tuple[float, float, float, float] | None, float | None]],
    page_number: int,
    source_method: str,
    page_width: float | None = None,
) -> list[SourceLine]:
    indexed = [
        (original_order, text.strip(), bbox, confidence)
        for original_order, (text, bbox, confidence) in enumerate(candidates)
        if text.strip()
    ]
    ordered = sorted(
        indexed,
        key=lambda item: (
            item[2][1] if item[2] else float("inf"),
            item[2][0] if item[2] else item[0],
            item[0],
        ),
    )
    layout = _column_order(indexed, page_width) or [(item, 0) for item in ordered]
    return label_sections([
        SourceLine(
            line_id=f"P{page_number}-L{reading_order:03d}",
            page=page_number,
            text=text,
            bbox=bbox,
            source_method=source_method,
            confidence=confidence,
            original_order=original_order,
            reading_order=reading_order,
            column=column,
        )
        for reading_order, ((original_order, text, bbox, confidence), column) in enumerate(
            layout, 1
        )
    ])


def _native_page_lines(page: Any, page_number: int) -> list[SourceLine]:
    candidates = []
    for block in page.get_text("dict", sort=False)["blocks"]:
        for line in block.get("lines", []):
            text = "".join(span.get("text", "") for span in line.get("spans", []))
            bbox = tuple(float(value) for value in line["bbox"])
            candidates.append((text, bbox, None))
    return _ordered_source_lines(candidates, page_number, "native:pymupdf", page.rect.width)


def native_pdf_text(document: Any) -> tuple[str | None, str]:
    """Use text only when every page has usable native text and no large raster region."""
    import pymupdf

    pages = []
    for number, page in enumerate(document, 1):
        # A text header over a scanned body must retain the image content.
        # Small portraits and logos can coexist with a native-text CV.
        bounds = page.rect
        image_area = sum(
            (pymupdf.Rect(image["bbox"]) & bounds).get_area()
            for image in page.get_image_info()
        )
        if image_area >= bounds.get_area() * 0.20:
            return None, f"page_{number}_substantial_image"
        lines = _native_page_lines(page, number)
        text = "\n".join(line.text for line in lines)
        if not has_usable_text(text, minimum_characters=50):
            return None, f"page_{number}_insufficient_text"
        pages.append(f"--- Page {number} ---\n{text}")
    if not pages:
        return None, "no_pages"
    return "\n\n".join(pages), "all_pages_native"


@lru_cache(maxsize=1)
def _load_ocr_engine():
    from rapidocr import RapidOCR
    from rapidocr.utils.typings import EngineType

    return RapidOCR(params={
        "Det.engine_type": EngineType.OPENVINO,
        "Cls.engine_type": EngineType.OPENVINO,
        "Rec.engine_type": EngineType.OPENVINO,
        "EngineConfig.openvino.inference_num_threads": 6,
        "EngineConfig.openvino.performance_hint": "LATENCY",
    })


def _box_bounds(box: Any, scale: float = 1.0) -> tuple[float, float, float, float] | None:
    try:
        points = list(box)
        xs = [float(point[0]) / scale for point in points]
        ys = [float(point[1]) / scale for point in points]
        return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError, IndexError):
        return None


def _ocr_page_lines(
    image_rgb: np.ndarray,
    page_number: int,
    dpi: int,
    runtime: Any,
    layout_runtime: Any | None,
) -> tuple[list[SourceLine], str, str | None]:
    started = time.perf_counter()
    result = runtime(np.ascontiguousarray(image_rgb[:, :, ::-1]))
    ocr_seconds = time.perf_counter() - started

    prepare_started = time.perf_counter()
    texts = list(result.txts or ())
    boxes = getattr(result, "boxes", None)
    scores = getattr(result, "scores", None)
    candidates = []

    for index, text in enumerate(texts):
        box = boxes[index] if boxes is not None and index < len(boxes) else None
        score = scores[index] if scores is not None and index < len(scores) else None
        candidates.append(
            (
                index,
                text.strip(),
                _box_bounds(box),
                float(score) if score is not None else None,
            )
        )
    candidates = [candidate for candidate in candidates if candidate[1]]
    prepare_seconds = time.perf_counter() - prepare_started

    warning = None
    regions = []
    layout_started = time.perf_counter()
    if layout_runtime is not None:
        try:
            regions = layout_runtime.detect(image_rgb)
        except Exception as error:
            warning = (
                f"Page {page_number}: layout detection failed: "
                f"{type(error).__name__}: {error}"
            )
    layout_seconds = time.perf_counter() - layout_started

    ordering_started = time.perf_counter()
    ordered, region_count = hierarchical_order(
        candidates,
        regions,
        minimum_text_density=settings.layout_min_text_density,
    )
    ordering_seconds = time.perf_counter() - ordering_started
    method = (
        "ocr:rapidocr+smartresume-yolov10"
        if region_count
        else "ocr:rapidocr+coordinate-order"
    )
    scale = dpi / 72

    assembly_started = time.perf_counter()
    lines = []
    for reading_order, (candidate, column) in enumerate(ordered, start=1):
        original_order, text, box, confidence = candidate
        stored_box = (
            tuple(value / scale for value in box)
            if box is not None
            else None
        )
        lines.append(
            SourceLine(
                line_id=f"P{page_number}-L{reading_order:03d}",
                page=page_number,
                text=text,
                bbox=stored_box,
                source_method=method,
                confidence=confidence,
                original_order=original_order,
                reading_order=reading_order,
                column=column,
            )
        )
    lines = label_sections(lines)
    assembly_seconds = time.perf_counter() - assembly_started
    logger.info(
        "Reader OCR stages: page=%d ocr=%.3fs prepare=%.3fs "
        "layout_detection=%.3fs ordering=%.3fs assembly=%.3fs "
        "ocr_items=%d regions=%d method=%s",
        page_number,
        ocr_seconds,
        prepare_seconds,
        layout_seconds,
        ordering_seconds,
        assembly_seconds,
        len(texts),
        region_count,
        method,
    )
    return lines, method, warning


@lru_cache(maxsize=1)
def _load_layout_engine():
    if not settings.layout_enabled:
        return None
    path = settings.layout_model_path
    if not path.is_file():
        raise FileNotFoundError(f"Layout model not found: {path}")
    return SmartResumeLayoutDetector(
        str(path),
        confidence=settings.layout_confidence,
        target_size=settings.layout_target_size,
    )


def extract_document(
    pdf: str | Path | bytes,
    *,
    ocr_dpi: int = 150,
    force_ocr: bool = False,
    ocr_runtime: Any | None = None,
    layout_runtime: Any | None = None,
) -> SourceDocument:
    """Read explicit UTF-8 text paths, or route PDF pages through native text/OCR."""
    reader_started = time.perf_counter()
    source_name = "<bytes>" if isinstance(pdf, bytes) else Path(pdf).name
    if not isinstance(pdf, bytes) and Path(pdf).suffix.lower() in {".txt", ".md"}:
        input_started = time.perf_counter()
        text = _pdf_bytes(pdf).decode("utf-8-sig")
        input_seconds = time.perf_counter() - input_started
        assembly_started = time.perf_counter()
        lines = [
            SourceLine(
                line_id=f"P1-L{index + 1:03d}",
                page=1,
                text=line,
                source_method="native:plain_text",
                original_order=index,
                reading_order=index + 1,
            )
            for index, line in enumerate(text.splitlines())
            if line.strip()
        ]
        result = SourceDocument(pages=[SourcePage(
            page=1, width=0, height=0, source_method="native:plain_text", lines=label_sections(lines),
        )])
        logger.info(
            "Reader finished: source=%s input=%.3fs assembly=%.3fs total=%.3fs "
            "pages=1 lines=%d method=native:plain_text",
            source_name,
            input_seconds,
            time.perf_counter() - assembly_started,
            time.perf_counter() - reader_started,
            len(lines),
        )
        return result
    import_started = time.perf_counter()
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("PDF extraction requires PyMuPDF") from exc
    import_seconds = time.perf_counter() - import_started

    if not 72 <= ocr_dpi <= 400:
        raise ValueError("OCR DPI must be between 72 and 400")
    pages = []
    warnings = []
    input_started = time.perf_counter()
    pdf_bytes = _pdf_bytes(pdf)
    input_seconds = time.perf_counter() - input_started
    open_started = time.perf_counter()
    document = pymupdf.open(stream=pdf_bytes, filetype="pdf")
    open_seconds = time.perf_counter() - open_started
    logger.info(
        "Reader opened: source=%s bytes=%d pymupdf_import=%.3fs input=%.3fs "
        "pdf_open=%.3fs pages=%d ocr_dpi=%d force_ocr=%s",
        source_name,
        len(pdf_bytes),
        import_seconds,
        input_seconds,
        open_seconds,
        len(document),
        ocr_dpi,
        force_ocr,
    )
    with document:
        maximum_pages = int(os.getenv("CV_MAX_PAGES", "20"))
        if len(document) > maximum_pages:
            raise ValueError(f"PDF exceeds CV_MAX_PAGES ({maximum_pages})")
        layout_load_attempted = layout_runtime is not None
        for page_number, page in enumerate(document, 1):
            page_started = time.perf_counter()
            native_started = time.perf_counter()
            native_lines = _native_page_lines(page, page_number)
            native_text = "\n".join(line.text for line in native_lines)
            native_seconds = time.perf_counter() - native_started
            if not force_ocr and has_usable_text(native_text, minimum_characters=50):
                lines = native_lines
                source_method = "native:pymupdf"
                logger.info(
                    "Reader page: source=%s page=%d route=native native_extract=%.3fs "
                    "total=%.3fs lines=%d",
                    source_name,
                    page_number,
                    native_seconds,
                    time.perf_counter() - page_started,
                    len(lines),
                )
            else:
                engine_started = time.perf_counter()
                ocr_runtime = ocr_runtime or _load_ocr_engine()
                engine_seconds = time.perf_counter() - engine_started
                layout_load_seconds = 0.0
                if not layout_load_attempted:
                    layout_load_attempted = True
                    layout_load_started = time.perf_counter()
                    try:
                        layout_runtime = _load_layout_engine()
                    except Exception as error:
                        warnings.append(
                            "Layout model unavailable; using coordinate ordering: "
                            f"{type(error).__name__}: {error}"
                        )
                        layout_runtime = None
                    layout_load_seconds = time.perf_counter() - layout_load_started

                render_started = time.perf_counter()
                _check_render_size(page, ocr_dpi)
                matrix = pymupdf.Matrix(ocr_dpi / 72, ocr_dpi / 72)
                pixmap = page.get_pixmap(matrix=matrix, alpha=False)
                image = np.frombuffer(pixmap.samples, dtype=np.uint8).reshape(
                    pixmap.height, pixmap.width, pixmap.n
                )[:, :, :3]
                render_seconds = time.perf_counter() - render_started
                pipeline_started = time.perf_counter()
                lines, source_method, layout_warning = _ocr_page_lines(
                    image,
                    page_number,
                    ocr_dpi,
                    ocr_runtime,
                    layout_runtime,
                )
                pipeline_seconds = time.perf_counter() - pipeline_started
                if layout_warning:
                    warnings.append(layout_warning)
                if not lines:
                    warnings.append(f"Page {page_number}: OCR returned no text")
                logger.info(
                    "Reader page: source=%s page=%d route=ocr native_probe=%.3fs "
                    "ocr_engine_load=%.3fs layout_engine_load=%.3fs render=%.3fs "
                    "ocr_pipeline=%.3fs total=%.3fs image_bytes=%d lines=%d method=%s",
                    source_name,
                    page_number,
                    native_seconds,
                    engine_seconds,
                    layout_load_seconds,
                    render_seconds,
                    pipeline_seconds,
                    time.perf_counter() - page_started,
                    image.nbytes,
                    len(lines),
                    source_method,
                )
            pages.append(
                SourcePage(
                    page=page_number,
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                    source_method=source_method,
                    lines=lines,
                )
            )
    result = SourceDocument(pages=pages, warnings=warnings)
    logger.info(
        "Reader finished: source=%s total=%.3fs pymupdf_import=%.3fs input=%.3fs "
        "pdf_open=%.3fs pages=%d lines=%d warnings=%d methods=%s",
        source_name,
        time.perf_counter() - reader_started,
        import_seconds,
        input_seconds,
        open_seconds,
        len(pages),
        sum(len(page.lines) for page in pages),
        len(warnings),
        sorted({page.source_method for page in pages}),
    )
    return result

