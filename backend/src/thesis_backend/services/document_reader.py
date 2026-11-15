"""Native PyMuPDF reading with RapidOCR and layout-aware fallback."""
from __future__ import annotations

import os
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from typing import Any

from PIL import Image

from thesis_backend.config import settings
from thesis_backend.schemas.extraction import SourceDocument, SourceLine, SourcePage
from thesis_backend.services.layout_detector import (
    SmartResumeLayoutDetector,
    hierarchical_order,
)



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


@lru_cache(maxsize=1)
def _load_ocr_engine():
    from rapidocr import RapidOCR
    return RapidOCR()


def _box_bounds(box: Any, scale: float = 1.0) -> tuple[float, float, float, float] | None:
    try:
        points = list(box)
        xs = [float(point[0]) / scale for point in points]
        ys = [float(point[1]) / scale for point in points]
        return min(xs), min(ys), max(xs), max(ys)
    except (TypeError, ValueError, IndexError):
        return None


def _ocr_page_lines(
    image_bytes: bytes,
    page_number: int,
    dpi: int,
    runtime: Any,
    layout_runtime: Any | None,
) -> tuple[list[SourceLine], str, str | None]:
    result = runtime(image_bytes)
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

    warning = None
    regions = []
    if layout_runtime is not None:
        try:
            with Image.open(BytesIO(image_bytes)) as opened:
                regions = layout_runtime.detect(opened.convert("RGB"))
        except Exception as error:
            warning = (
                f"Page {page_number}: layout detection failed: "
                f"{type(error).__name__}: {error}"
            )

    ordered, region_count = hierarchical_order(
        candidates,
        regions,
        minimum_text_density=settings.layout_min_text_density,
    )
    method = (
        "ocr:rapidocr+smartresume-yolov10"
        if region_count
        else "ocr:rapidocr+coordinate-order"
    )
    scale = dpi / 72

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
    return label_sections(lines), method, warning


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
    ocr_dpi: int = 200,
    force_ocr: bool = False,
    ocr_runtime: Any | None = None,
    layout_runtime: Any | None = None,
) -> SourceDocument:
    """Read explicit UTF-8 text paths, or route PDF pages through native text/OCR."""
    if not isinstance(pdf, bytes) and Path(pdf).suffix.lower() in {".txt", ".md"}:
        text = _pdf_bytes(pdf).decode("utf-8-sig")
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
        return SourceDocument(pages=[SourcePage(
            page=1, width=0, height=0, source_method="native:plain_text", lines=label_sections(lines),
        )])
    try:
        import pymupdf
    except ImportError as exc:
        raise RuntimeError("PDF extraction requires PyMuPDF") from exc

    if not 72 <= ocr_dpi <= 400:
        raise ValueError("OCR DPI must be between 72 and 400")
    pages = []
    warnings = []
    with pymupdf.open(stream=_pdf_bytes(pdf), filetype="pdf") as document:
        maximum_pages = int(os.getenv("CV_MAX_PAGES", "20"))
        if len(document) > maximum_pages:
            raise ValueError(f"PDF exceeds CV_MAX_PAGES ({maximum_pages})")
        layout_load_attempted = layout_runtime is not None
        for page_number, page in enumerate(document, 1):
            native_lines = _native_page_lines(page, page_number)
            native_text = "\n".join(line.text for line in native_lines)
            if not force_ocr and has_usable_text(native_text, minimum_characters=50):
                lines = native_lines
                source_method = "native:pymupdf"
            else:
                ocr_runtime = ocr_runtime or _load_ocr_engine()
                if not layout_load_attempted:
                    layout_load_attempted = True
                    try:
                        layout_runtime = _load_layout_engine()
                    except Exception as error:
                        warnings.append(
                            "Layout model unavailable; using coordinate ordering: "
                            f"{type(error).__name__}: {error}"
                        )
                        layout_runtime = None

                _check_render_size(page, ocr_dpi)
                matrix = pymupdf.Matrix(ocr_dpi / 72, ocr_dpi / 72)
                image = page.get_pixmap(matrix=matrix, alpha=False).tobytes("png")
                lines, source_method, layout_warning = _ocr_page_lines(
                    image,
                    page_number,
                    ocr_dpi,
                    ocr_runtime,
                    layout_runtime,
                )
                if layout_warning:
                    warnings.append(layout_warning)
                if not lines:
                    warnings.append(f"Page {page_number}: OCR returned no text")
            pages.append(
                SourcePage(
                    page=page_number,
                    width=float(page.rect.width),
                    height=float(page.rect.height),
                    source_method=source_method,
                    lines=lines,
                )
            )
    return SourceDocument(pages=pages, warnings=warnings)

