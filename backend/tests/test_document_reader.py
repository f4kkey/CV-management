import sys
from types import SimpleNamespace

from thesis_backend.services.document_reader import _load_ocr_engine


def test_ocr_engine_is_cached(monkeypatch):
    created = []

    class FakeRapidOCR:
        def __init__(self):
            created.append(self)

    monkeypatch.setitem(
        sys.modules,
        "rapidocr",
        SimpleNamespace(RapidOCR=FakeRapidOCR),
    )
    _load_ocr_engine.cache_clear()

    first = _load_ocr_engine()
    second = _load_ocr_engine()

    assert first is second
    assert len(created) == 1
