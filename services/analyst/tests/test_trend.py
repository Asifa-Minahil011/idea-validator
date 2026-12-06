from src.trend import label, slope


def test_rising_series():
    assert slope([1, 2, 3, 4, 5, 6]) > 0.1


def test_flat_series():
    assert abs(slope([5, 5, 5, 5, 5, 5])) < 1e-9


def test_empty_series_is_zero():
    assert slope([0] * 6) == 0.0


def test_labels():
    assert label(0.3, 10, 20) == "rising"
    assert label(0.0, 50, 20) == "saturated"
    assert label(0.0, 10, 20) == "flat"
