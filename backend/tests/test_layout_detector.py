from thesis_backend.services.layout_detector import hierarchical_order


def test_hierarchical_order_keeps_columns_together():
    items = [
        (0, "left one", (10, 10, 90, 20), 0.9),
        (1, "right one", (210, 10, 290, 20), 0.9),
        (2, "left two", (10, 30, 90, 40), 0.9),
        (3, "right two", (210, 30, 290, 40), 0.9),
    ]
    regions = [
        {"x1": 0, "y1": 0, "x2": 100, "y2": 100, "score": 0.9},
        {"x1": 200, "y1": 0, "x2": 300, "y2": 100, "score": 0.9},
    ]

    ordered, count = hierarchical_order(
        items,
        regions,
        minimum_text_density=0.01,
    )

    assert count == 2
    assert [item[0][1] for item in ordered] == [
        "left one",
        "left two",
        "right one",
        "right two",
    ]
    assert [item[1] for item in ordered] == [1, 1, 2, 2]
