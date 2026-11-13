"""Unit tests for scoring a segmentation against the experts' labels.

Each expected value is worked out by hand from a small grid, not by running
the code, so the tests check the answer rather than the implementation.
"""

import numpy as np
import pytest

from cdc26_proj4.semantic_scores import dice, iou


def grid(rows, cols):
    """A 4 x 4 grid where the given rows and columns are germinal centre."""
    labels = np.zeros((4, 4), dtype=bool)
    labels[rows, cols] = True
    return labels


def test_identical_labels_score_one():
    truth = grid(slice(1, 3), slice(1, 3))
    assert dice(truth, truth) == 1.0
    assert iou(truth, truth) == 1.0


def test_no_overlap_scores_zero():
    truth = grid(slice(0, 2), slice(0, 2))
    prediction = grid(slice(2, 4), slice(2, 4))
    assert dice(prediction, truth) == 0.0
    assert iou(prediction, truth) == 0.0


def test_worked_example():
    # Truth is 2 x 2 = 4 pixels. Prediction is 2 x 3 = 6 pixels.
    # They overlap in 4 pixels, and together cover 6.
    truth = grid(slice(1, 3), slice(1, 3))
    prediction = grid(slice(1, 3), slice(1, 4))
    assert iou(prediction, truth) == pytest.approx(4 / 6)
    assert dice(prediction, truth) == pytest.approx(2 * 4 / (4 + 6))


def test_both_empty_scores_one():
    empty = np.zeros((4, 4), dtype=bool)
    assert dice(empty, empty) == 1.0
    assert iou(empty, empty) == 1.0


def test_different_shapes_raise_an_error():
    with pytest.raises(ValueError, match="does not match"):
        dice(np.zeros((4, 4)), np.zeros((4, 5)))


def test_zero_one_integers_work_like_booleans():
    truth = grid(slice(1, 3), slice(1, 3)).astype(np.uint8)
    assert iou(truth, truth) == 1.0


def test_label_tells_classes_apart():
    # The truth is germinal centre (1) in four pixels. The prediction calls the
    # same pixels tumour (2). Ignoring classes it looks perfect, but for either
    # class it is completely wrong.
    truth = np.zeros((4, 4), dtype=np.uint8)
    truth[1:3, 1:3] = 1
    prediction = np.zeros((4, 4), dtype=np.uint8)
    prediction[1:3, 1:3] = 2
    assert dice(prediction, truth) == 1.0  # no label: any non-zero counts
    assert dice(prediction, truth, label=1) == 0.0
    assert iou(prediction, truth, label=2) == 0.0


def test_label_scores_each_class_separately():
    truth = np.zeros((4, 4), dtype=np.uint8)
    truth[0:2, 0:2] = 1  # class 1: 4 pixels
    truth[2:4, 2:4] = 2  # class 2: 4 pixels
    prediction = np.zeros((4, 4), dtype=np.uint8)
    prediction[0:2, 0:3] = 1  # class 1: 6 pixels, 4 of them right
    prediction[2:4, 2:4] = 2  # class 2: exactly right
    assert iou(prediction, truth, label=1) == pytest.approx(4 / 6)
    assert dice(prediction, truth, label=1) == pytest.approx(2 * 4 / (4 + 6))
    assert iou(prediction, truth, label=2) == 1.0


def test_label_missing_from_both_scores_one():
    labels = np.ones((4, 4), dtype=np.uint8)
    assert dice(labels, labels, label=3) == 1.0
