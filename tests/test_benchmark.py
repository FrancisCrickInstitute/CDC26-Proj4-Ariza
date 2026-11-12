"""Unit tests for the germinal-centre target, shrinking, the split, the sample and the model.

Each expected value is worked out by hand from a small grid, not by running
the code, so the tests check the answer rather than the implementation.
"""

import csv
import json

import numpy as np
import pytest
import tifffile

from cdc26_proj4.benchmark import (
    fit_baseline,
    germinal_centre_mask,
    overlap_scores,
    predict_baseline,
    run_roi_benchmark,
    shrink_majority,
    shrink_mean,
    sparse_training_labels,
    split_along_z,
)
from cdc26_proj4.semantic_scores import dice

# --- the target: germinal centre = non-zero and not a tumour bed ID ---------


def test_target_worked_example():
    # 0 is unlabelled; 1, 3 and 11 are germinal centres; 7 and 25 are tumour beds.
    labels = np.array([[0, 1, 3], [7, 25, 11]], dtype=np.uint8)
    expected = np.array([[False, True, True], [False, False, True]])
    assert np.array_equal(germinal_centre_mask(labels), expected)


def test_every_tumour_bed_id_is_left_out():
    labels = np.array([2, 5, 7, 10, 25, 26, 27])
    assert not germinal_centre_mask(labels).any()


def test_unlabelled_voxels_are_not_germinal_centre():
    assert not germinal_centre_mask(np.zeros((2, 3, 4), dtype=np.uint32)).any()


def test_an_id_on_neither_list_counts_as_germinal_centre():
    # The annotators said every ID that is not a tumour bed is a germinal centre.
    assert germinal_centre_mask(np.array([99]))[0]


def test_tumour_ids_can_be_changed():
    labels = np.array([1, 3])
    assert germinal_centre_mask(labels, tumour_ids=(3,)).tolist() == [True, False]


def test_target_leaves_its_input_alone():
    labels = np.array([[0, 7], [3, 1]], dtype=np.uint32)
    before = labels.copy()
    germinal_centre_mask(labels)
    assert np.array_equal(labels, before)


# --- shrinking: the image takes the mean of each block ----------------------


def test_mean_worked_example():
    # Each 2 x 2 block averages to one number, as in the hand-worked example:
    # (1+3+1+3)/4 = 2, (5+7+5+7)/4 = 6, (2+4+2+4)/4 = 3, (6+8+6+8)/4 = 7.
    image = np.array([[1, 3, 5, 7], [1, 3, 5, 7], [2, 4, 6, 8], [2, 4, 6, 8]])
    assert np.array_equal(shrink_mean(image, 2), [[2, 6], [3, 7]])


def test_mean_of_a_partial_edge_block_uses_only_the_voxels_there():
    # Three slices, factor 2: slices 0 and 1 average to 3, and slice 2 stands
    # alone (10), not diluted by an imaginary empty slice.
    image = np.zeros((3, 2, 2))
    image[0], image[1], image[2] = 2, 4, 10
    result = shrink_mean(image, 2)
    assert result.shape == (2, 1, 1)
    assert result[:, 0, 0].tolist() == [3.0, 10.0]


# --- shrinking: the target takes a majority vote, ties count as no ----------


def test_majority_worked_example():
    # Top left: 3 of 4 are True, so True. Top right: 2 of 4 is a tie, so False.
    # Bottom left: 0 of 4, so False. Bottom right: 4 of 4, so True.
    mask = np.array(
        [
            [1, 1, 1, 1],
            [1, 0, 0, 0],
            [0, 0, 1, 1],
            [0, 0, 1, 1],
        ],
        dtype=bool,
    )
    expected = np.array([[True, False], [False, True]])
    assert np.array_equal(shrink_majority(mask, 2), expected)


def test_majority_of_a_partial_edge_block_uses_only_the_voxels_there():
    # Slices 0 and 1 are all False, and the lone slice 2 is all True: True.
    mask = np.zeros((3, 2, 2), dtype=bool)
    mask[2] = True
    assert shrink_majority(mask, 2)[:, 0, 0].tolist() == [False, True]


def test_majority_returns_booleans():
    assert shrink_majority(np.ones((4, 4), dtype=bool), 2).dtype == bool


# --- shrinking: shared rules -------------------------------------------------


def test_factor_one_changes_nothing():
    image = np.arange(8.0).reshape(2, 2, 2)
    assert np.array_equal(shrink_mean(image, 1), image)


@pytest.mark.parametrize("factor", [0, -2])
def test_a_factor_below_one_is_an_error(factor):
    with pytest.raises(ValueError, match="factor"):
        shrink_mean(np.ones((2, 2)), factor)
    with pytest.raises(ValueError, match="factor"):
        shrink_majority(np.ones((2, 2), dtype=bool), factor)


# --- the split: train, a gap, then test, along z ---------------------------


def test_split_worked_example():
    # 100 slices, half for training: 0-49. The gap of 10 starts at 50, so the
    # test part starts at 60 and runs to the end.
    train, test = split_along_z(100, train_fraction=0.5, gap=10, align=10)
    assert (train, test) == (slice(0, 50), slice(60, 100))


def test_split_of_the_real_roi_uses_multiples_of_16():
    # 1113 slices. 65% is 723.45, so 723, which rounds down to 720 (45 x 16).
    # 720 + 40 = 760 rounds up to 768 (48 x 16). The test part is 768 to 1112.
    assert split_along_z(1113) == (slice(0, 720), slice(768, 1113))


def test_the_split_leaves_at_least_the_gap_between_the_parts():
    train, test = split_along_z(500, train_fraction=0.6, gap=25, align=8)
    assert test.start - train.stop >= 25
    assert train.stop % 8 == 0 and test.start % 8 == 0


@pytest.mark.parametrize("fraction", [0, 1, -0.2, 1.5])
def test_split_rejects_a_fraction_outside_zero_and_one(fraction):
    with pytest.raises(ValueError, match="train_fraction"):
        split_along_z(100, train_fraction=fraction)


def test_split_rejects_a_gap_that_leaves_no_test_slices():
    with pytest.raises(ValueError, match="test"):
        split_along_z(100, train_fraction=0.9, gap=50, align=10)


# --- the training sample: a few voxels of each class ------------------------


def test_sample_worked_example():
    # Positives at 2, 5 and 7. Two of each class are labelled: 2 for a
    # germinal-centre voxel, 1 for any other, and 0 for voxels left out.
    target = np.zeros(10, dtype=bool)
    target[[2, 5, 7]] = True
    labels = sparse_training_labels(target, n_per_class=2, seed=0)
    assert (labels == 2).sum() == 2 and (labels == 1).sum() == 2
    assert set(np.flatnonzero(labels == 2)) <= {2, 5, 7}
    assert set(np.flatnonzero(labels == 1)) <= set(range(10)) - {2, 5, 7}
    assert (labels == 0).sum() == 6


def test_sample_uses_every_voxel_of_a_class_that_is_short():
    target = np.zeros(10, dtype=bool)
    target[[2, 5, 7]] = True
    labels = sparse_training_labels(target, n_per_class=50, seed=0)
    expected = np.where(target, 2, 1)
    assert np.array_equal(labels, expected)


def test_sample_keeps_the_shape_and_is_8_bit():
    target = np.zeros((4, 5, 6), dtype=bool)
    target[0, 0, :3] = True
    labels = sparse_training_labels(target, n_per_class=2, seed=0)
    assert labels.shape == (4, 5, 6) and labels.dtype == np.uint8


def test_sample_repeats_for_one_seed_and_differs_for_another():
    target = np.zeros(1000, dtype=bool)
    target[::2] = True
    first = sparse_training_labels(target, n_per_class=10, seed=0)
    assert np.array_equal(first, sparse_training_labels(target, n_per_class=10, seed=0))
    assert not np.array_equal(first, sparse_training_labels(target, n_per_class=10, seed=1))


@pytest.mark.parametrize("fill", [True, False])
def test_sample_needs_both_classes(fill):
    with pytest.raises(ValueError, match="both"):
        sparse_training_labels(np.full(10, fill), n_per_class=2, seed=0)


# --- the model: a random forest on multi-scale features ---------------------
# The blob is made here, so the true mask is known exactly. The score limits
# are set well under what the model reaches: they catch a broken model, not a
# small change in the random draw.


def blob_volume(shape, centre, radius, seed=0):
    """A noisy volume with a brighter ball in it, and the ball's exact mask."""
    z, y, x = np.indices(shape)
    truth = ((z - centre[0]) ** 2 + (y - centre[1]) ** 2 + (x - centre[2]) ** 2) <= radius**2
    rng = np.random.default_rng(seed)
    image = 0.4 + 0.2 * truth + rng.normal(0, 0.1, shape)
    return image.astype(np.float32), truth


def test_model_finds_a_known_blob():
    image, truth = blob_volume((48, 48, 48), (24, 24, 24), 12)
    model = fit_baseline(image, truth, n_per_class=2000, n_estimators=20, seed=0)
    prediction = predict_baseline(model, image)
    assert prediction.shape == truth.shape and prediction.dtype == bool
    assert dice(prediction, truth) > 0.85


def test_model_trained_on_one_half_finds_the_blob_in_the_other():
    # The blob spans the cut at z = 32, so each half holds part of it.
    image, truth = blob_volume((64, 40, 40), (32, 20, 20), 12)
    model = fit_baseline(image[:32], truth[:32], n_per_class=2000, n_estimators=20, seed=0)
    prediction = predict_baseline(model, image[32:])
    assert dice(prediction, truth[32:]) > 0.8


def test_the_same_seed_gives_the_same_prediction():
    image, truth = blob_volume((32, 32, 32), (16, 16, 16), 8)
    first = predict_baseline(
        fit_baseline(image, truth, n_per_class=500, n_estimators=10, seed=3), image
    )
    second = predict_baseline(
        fit_baseline(image, truth, n_per_class=500, n_estimators=10, seed=3), image
    )
    assert np.array_equal(first, second)


def test_model_works_on_a_shrunk_volume():
    # Shrink the image and the mask together by 2, then train and score there.
    image, truth = blob_volume((64, 64, 64), (32, 32, 32), 20)
    small_image, small_truth = shrink_mean(image, 2), shrink_majority(truth, 2)
    model = fit_baseline(small_image, small_truth, n_per_class=2000, n_estimators=20, seed=0)
    assert dice(predict_baseline(model, small_image), small_truth) > 0.85


# --- scores: Dice, IoU, precision and recall -------------------------------


def test_overlap_scores_worked_example():
    # The truth has 4 voxels, the prediction 6, and they share 4: the same
    # example as the Dice and IoU tests. Precision is 4 of the 6 predicted,
    # and recall is 4 of the 4 true.
    truth = np.zeros((4, 4), dtype=bool)
    truth[1:3, 1:3] = True
    prediction = np.zeros((4, 4), dtype=bool)
    prediction[1:3, 1:4] = True
    scores = overlap_scores(prediction, truth)
    assert scores["dice"] == pytest.approx(0.8)
    assert scores["iou"] == pytest.approx(4 / 6)
    assert scores["precision"] == pytest.approx(4 / 6)
    assert scores["recall"] == pytest.approx(1.0)


def test_overlap_scores_when_nothing_is_predicted_or_nothing_is_true():
    some = np.array([True, True, False])
    none = np.zeros(3, dtype=bool)
    missed = overlap_scores(none, some)
    assert (missed["precision"], missed["recall"]) == (0.0, 0.0)
    invented = overlap_scores(some, none)
    assert (invented["precision"], invented["recall"]) == (0.0, 0.0)
    both = overlap_scores(none, none)
    assert both == {"dice": 1.0, "iou": 1.0, "precision": 1.0, "recall": 1.0}


# --- the runner: stacks on disk in, scores and files out -------------------
# A small stack with a ball of germinal centre (ID 3) that spans the cut
# between training and test, and a block of tumour bed (ID 7) in the test part.


@pytest.fixture
def roi_files(tmp_path):
    image, ball = blob_volume((96, 48, 48), (48, 24, 24), 20)
    labels = np.zeros(image.shape, dtype=np.uint32)
    labels[ball] = 3
    labels[70:90, 0:10, 0:10] = 7  # tumour bed, not germinal centre
    tifffile.imwrite(tmp_path / "xray.tif", (image * 10000).astype(np.uint16))
    tifffile.imwrite(tmp_path / "labels.tif", labels)
    return tmp_path / "xray.tif", tmp_path / "labels.tif", tmp_path / "out"


SMALL = dict(n_per_class=2000, n_estimators=20, train_fraction=0.5, gap=8, align=8)


def test_runner_scores_a_small_roi(roi_files):
    image_path, labels_path, out = roi_files
    result = run_roi_benchmark(image_path, labels_path, 2, out, voxel_um=0.65, **SMALL)
    # Train is slices 0-47 and test is 56-95: the split worked out by hand.
    assert (result["train_slices"], result["test_slices"]) == ("0-47", "56-95")
    assert result["dice"] > 0.7
    assert 0 <= result["precision"] <= 1 and 0 <= result["recall"] <= 1


def test_runner_writes_scores_files_and_provenance(roi_files):
    image_path, labels_path, out = roi_files
    run_roi_benchmark(image_path, labels_path, 2, out, voxel_um=0.65, **SMALL)
    run_roi_benchmark(image_path, labels_path, 2, out, voxel_um=0.65, **SMALL)
    rows = list(csv.DictReader((out / "scores.csv").open()))
    assert len(rows) == 2 and rows[0]["factor"] == "2"
    # The test part is slices 56-95 = 40 slices, which is 20 after shrinking by 2.
    prediction = tifffile.imread(out / "prediction_x2_test.tif")
    assert prediction.shape == (20, 24, 24)
    with tifffile.TiffFile(out / "prediction_x2_test.tif") as tif:
        # 0.65 um voxels become 1.3 um after shrinking by 2.
        assert tif.imagej_metadata["spacing"] == pytest.approx(1.3)
    record = json.loads((out / "provenance_x2.json").read_text())
    assert record["parameters"]["factor"] == 2


def test_runner_does_not_count_tumour_bed_as_germinal_centre(roi_files):
    image_path, labels_path, out = roi_files
    run_roi_benchmark(image_path, labels_path, 2, out, **SMALL)
    target = tifffile.imread(out / "target_x2_test.tif")
    # The tumour block is slices 70-89, rows and columns 0-9. In the test part
    # (which starts at slice 56) that is shrunk slices 7-16, rows 0-4, columns 0-4.
    assert target[7:17, 0:5, 0:5].sum() == 0
    assert target.sum() > 0  # but the ball is there


def test_runner_needs_a_factor_that_fits_the_cuts(roi_files):
    image_path, labels_path, out = roi_files
    with pytest.raises(ValueError, match="factor"):
        run_roi_benchmark(image_path, labels_path, 3, out, **SMALL)
