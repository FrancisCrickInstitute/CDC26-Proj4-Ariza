"""Unit tests for the germinal-centre target, shrinking, the split, the sample and the model.

Each expected value is worked out by hand from a small grid, not by running
the code, so the tests check the answer rather than the implementation.
"""

import csv
import json

import numpy as np
import pytest
import tifffile
from skimage.feature import multiscale_basic_features

from cdc26_proj4.benchmark import (
    allocate_sample,
    distance_um,
    draw_training_table,
    expand_mask,
    fit_baseline,
    germinal_centre_mask,
    held_out_region,
    overlap_scores,
    predict_baseline,
    predict_in_region,
    run_roi_benchmark,
    run_scan_benchmark,
    scan_zones,
    shrink_majority,
    shrink_mean,
    slab_features,
    sparse_training_labels,
    split_along_z,
    training_quotas,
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


# --- zones around held-out germinal centres --------------------------------


def test_distance_along_a_line():
    # One marked voxel at the start of a row of 5, voxels 2 um wide: 0, 2, 4, 6, 8.
    mask = np.zeros((1, 1, 5), dtype=bool)
    mask[0, 0, 0] = True
    assert distance_um(mask, 2.0).ravel().tolist() == [0, 2, 4, 6, 8]


def test_distance_across_a_diagonal_is_pythagoras():
    # From the corner to the voxel 3 rows and 4 columns away: 5 voxels, so 5 x 10 um.
    mask = np.zeros((1, 8, 8), dtype=bool)
    mask[0, 0, 0] = True
    assert distance_um(mask, 10.0)[0, 3, 4] == pytest.approx(50.0)


def test_distance_to_nothing_is_infinite():
    assert np.isinf(distance_um(np.zeros((1, 1, 4), dtype=bool), 1.0)).all()


def zone_line():
    """30 voxels of 10 um in a row: held-out germinal centre 3 at 10-11, another
    germinal centre (ID 1) at 13 and 25, and a tumour bed (ID 7) at 14."""
    ids = np.zeros((1, 1, 30), dtype=np.uint8)
    ids[0, 0, [10, 11]] = 3
    ids[0, 0, [13, 25]] = 1
    ids[0, 0, 14] = 7
    return ids


def indices(mask):
    return np.flatnonzero(mask).tolist()


def test_zones_worked_example():
    # Test zone: within 30 um of voxels 10-11, so voxels 7 to 14, except 13, which
    # belongs to another germinal centre and is left out. Training may only use
    # voxels more than 50 um away, which is voxels 0-4 and 17 and beyond. Positives
    # are other germinal centres there: just voxel 25. Negatives are voxels that are
    # not germinal centre, within 60 um of something annotated, and in that area:
    # voxel 4 (60 um from voxel 10) and 17-24 and 26-29.
    zones = scan_zones(
        zone_line(), [3], (7,), 10.0, test_margin_um=30, buffer_um=50, negative_margin_um=60
    )
    assert indices(zones["test"]) == [7, 8, 9, 10, 11, 12, 14]
    assert indices(zones["positive"]) == [25]
    assert indices(zones["negative"]) == [4, *range(17, 25), 26, 27, 28, 29]


def test_no_voxel_is_both_trained_on_and_tested():
    zones = scan_zones(
        zone_line(), [3], (7,), 10.0, test_margin_um=30, buffer_um=50, negative_margin_um=60
    )
    training = zones["positive"] | zones["negative"]
    assert not (training & zones["test"]).any()


def test_tumour_bed_voxels_far_from_a_held_out_germinal_centre_are_negatives():
    ids = zone_line()
    ids[0, 0, 22] = 7
    zones = scan_zones(ids, [3], (7,), 10.0, test_margin_um=30, buffer_um=50, negative_margin_um=60)
    assert 22 in indices(zones["negative"])
    assert 14 in indices(
        zones["test"]
    )  # but the one next to the held-out germinal centre is tested


def test_holding_out_nothing_leaves_no_test_zone():
    zones = scan_zones(
        zone_line(), [], (7,), 10.0, test_margin_um=30, buffer_um=50, negative_margin_um=60
    )
    assert not zones["test"].any()


# --- drawing a fair training sample over a volume read in pieces -----------


def test_allocation_takes_the_requested_number_without_exceeding_any_piece():
    counts = np.array([100, 0, 40, 10])
    quota = allocate_sample(counts, 30, seed=0)
    assert quota.sum() == 30 and (quota <= counts).all() and quota[1] == 0


def test_allocation_takes_everything_when_asked_for_more_than_exists():
    counts = np.array([5, 0, 3])
    assert allocate_sample(counts, 100, seed=0).tolist() == [5, 0, 3]


def test_allocation_repeats_for_one_seed():
    counts = np.array([1000, 500, 250, 125])
    assert np.array_equal(allocate_sample(counts, 40, seed=7), allocate_sample(counts, 40, seed=7))


# --- features computed a few slices at a time ------------------------------
# The reference is the library's own function on the whole volume. A slab with
# enough extra slices around it (the halo) must give the same numbers.


def whole_volume_features(image, sigma_max):
    return multiscale_basic_features(
        image,
        intensity=True,
        edges=True,
        texture=True,
        sigma_min=1,
        sigma_max=sigma_max,
        channel_axis=None,
    )


@pytest.fixture
def noisy_volume():
    return np.random.default_rng(6).random((40, 24, 24)).astype(np.float32)


@pytest.mark.parametrize("z0, z1", [(0, 12), (14, 26), (28, 40)])
def test_slab_features_equal_the_whole_volume_features(noisy_volume, z0, z1):
    # Slabs at the start, in the middle and at the end of the volume.
    whole = whole_volume_features(noisy_volume, 2)
    slab = slab_features(noisy_volume, z0, z1, sigma_min=1, sigma_max=2)
    assert slab.shape == (z1 - z0, 24, 24, whole.shape[-1])
    assert np.allclose(slab, whole[z0:z1], atol=1e-4)


def test_without_a_halo_the_numbers_would_differ(noisy_volume):
    # A control: the same slab cut out on its own gives different features near
    # its edges, so the test above really does need the halo.
    whole = whole_volume_features(noisy_volume, 2)
    alone = whole_volume_features(noisy_volume[14:26], 2)
    assert np.abs(alone - whole[14:26]).max() > 0.01


def test_slab_features_work_for_larger_scales(noisy_volume):
    whole = whole_volume_features(noisy_volume, 4)
    slab = slab_features(noisy_volume, 14, 26, sigma_min=1, sigma_max=4)
    assert np.allclose(slab, whole[14:26], atol=1e-4)


# --- the training sample: a few voxels from each structure -----------------


def test_expand_mask_worked_example():
    # One marked voxel at the corner of a (1, 2, 2) mask, stretched by 2 and cut to (2, 3, 3):
    # it becomes the 2 x 2 x 2 block at the corner, which fits inside the cut.
    mask = np.zeros((1, 2, 2), dtype=bool)
    mask[0, 0, 0] = True
    expanded = expand_mask(mask, 2, (2, 3, 3))
    assert expanded.shape == (2, 3, 3) and expanded.sum() == 8
    assert expanded[:2, :2, :2].all()


def test_quotas_worked_example():
    # Germinal centres 1 and 3 get 100 voxels each. The 200 negatives are shared
    # evenly: half among the tumour beds 7 and 10 (50 each), half from unlabelled
    # tissue, which has key 0 (100).
    quotas = training_quotas([1, 3], [7, 10], n_per_germinal_centre=100, n_negative=200)
    assert quotas == {1: 100, 3: 100, 7: 50, 10: 50, 0: 100}


def test_quotas_can_shift_the_negatives_towards_unlabelled_tissue():
    quotas = training_quotas(
        [1], [7], n_per_germinal_centre=10, n_negative=100, unlabelled_share=0.8
    )
    assert quotas == {1: 10, 7: 20, 0: 80}


@pytest.fixture
def keyed_volume():
    """A volume of 40 slices of 16 x 16 and, for each voxel, the structure it
    belongs to: key 1 in slices 0-9 (2560 voxels), key 2 in slices 20-24
    (1280), key 0 in slices 30-39 (2560), and -1 (not used) elsewhere."""
    image = np.random.default_rng(8).random((40, 16, 16)).astype(np.float32)
    keys = np.full(image.shape, -1, dtype=np.int16)
    keys[0:10], keys[20:25], keys[30:40] = 1, 2, 0
    return image, keys


def test_table_takes_the_requested_number_from_each_structure(keyed_volume):
    image, keys = keyed_volume
    # Key 2 only has 1280 voxels, so all of them are taken.
    table = draw_training_table(image, keys, {1: 50, 2: 3000, 0: 70}, sigma_max=2, slab=8, seed=0)
    X, drawn, coords = table
    # Scales 1 and 2 (the doubling steps up to sigma_max=2) give 2 x 5 = 10 features per voxel.
    assert X.shape == (50 + 1280 + 70, 10)
    assert [int((drawn == k).sum()) for k in (1, 2, 0)] == [50, 1280, 70]


def test_table_rows_belong_to_the_voxels_they_say(keyed_volume):
    image, keys = keyed_volume
    X, drawn, coords = draw_training_table(
        image, keys, {1: 40, 2: 40, 0: 40}, sigma_max=2, slab=8, seed=0
    )
    z, y, x = coords.T
    assert len(np.unique(coords, axis=0)) == len(coords)  # no voxel is drawn twice
    assert np.array_equal(keys[z, y, x], drawn)  # each is in the structure it claims
    whole = whole_volume_features(image, 2)
    assert np.allclose(X, whole[z, y, x], atol=1e-4)  # and its features are the whole-volume ones


def test_table_repeats_for_one_seed_and_differs_for_another(keyed_volume):
    image, keys = keyed_volume
    first = draw_training_table(image, keys, {1: 30}, sigma_max=2, slab=8, seed=1)
    again = draw_training_table(image, keys, {1: 30}, sigma_max=2, slab=8, seed=1)
    other = draw_training_table(image, keys, {1: 30}, sigma_max=2, slab=8, seed=2)
    assert np.array_equal(first[2], again[2])
    assert not np.array_equal(first[2], other[2])


def test_table_samples_across_slabs_in_proportion(keyed_volume):
    # Key 1 fills slices 0-9 in slabs of 8: slab 0 holds 2048 voxels and slab 1 holds 512.
    # A fair draw of 500 takes about 400 from the first and 100 from the second.
    image, keys = keyed_volume
    _, _, coords = draw_training_table(image, keys, {1: 500}, sigma_max=2, slab=8, seed=0)
    in_first = int((coords[:, 0] < 8).sum())
    assert 350 <= in_first <= 450


# --- the test region of one held-out germinal centre -----------------------


def test_held_out_region_worked_example():
    # The same line as the zone example: germinal centre 3 at voxels 10-11, another
    # germinal centre at 13, a tumour bed at 14, voxels 10 um wide, margin 30 um.
    region = held_out_region(zone_line(), 3, (7,), 10.0, margin_um=30)
    assert indices(region) == [7, 8, 9, 10, 11, 12, 14]


def test_held_out_region_matches_the_zone_when_it_is_the_only_one_held_out():
    ids = zone_line()
    zones = scan_zones(ids, [3], (7,), 10.0, test_margin_um=30, buffer_um=50, negative_margin_um=60)
    assert np.array_equal(held_out_region(ids, 3, (7,), 10.0, margin_um=30), zones["test"])


def test_held_out_region_needs_the_id_to_exist():
    with pytest.raises(ValueError, match="99"):
        held_out_region(zone_line(), 99, (7,), 10.0)


# --- predicting only inside a region ---------------------------------------


def test_prediction_inside_a_region_equals_the_whole_volume_prediction_there():
    image, truth = blob_volume((48, 40, 40), (24, 20, 20), 10)
    model = fit_baseline(image, truth, n_per_class=1500, n_estimators=15, sigma_max=2, seed=0)
    whole = predict_baseline(model, image)
    origin = (10, 8, 6)  # a box that starts away from the volume's corner
    box = (slice(10, 40), slice(8, 30), slice(6, 33))
    region = np.zeros((30, 22, 27), dtype=bool)
    region[2:28, 3:19, 4:23] = True
    result = predict_in_region(model, image, region, origin, slab=8)
    assert result.shape == region.shape
    assert not result[~region].any()  # nothing is predicted outside the region
    expected = whole[box] & region
    assert (result != expected).sum() <= 2  # the same, bar a rounding tie


# --- the whole-scan runner --------------------------------------------------
# A small scan with two germinal centres to train on (IDs 1 and 2), one held out
# (ID 3), and a tumour bed (ID 7), all well apart. Voxels are 10 um wide.


@pytest.fixture
def scan_files(tmp_path):
    shape = (48, 48, 48)
    z, y, x = np.indices(shape)

    def ball(centre, radius):
        return (z - centre[0]) ** 2 + (y - centre[1]) ** 2 + (x - centre[2]) ** 2 <= radius**2

    ids = np.zeros(shape, dtype=np.uint8)
    ids[ball((12, 12, 12), 7)] = 1
    ids[ball((12, 36, 36), 7)] = 2
    ids[ball((36, 12, 36), 6)] = 7
    ids[ball((38, 38, 12), 7)] = 3
    noise = np.random.default_rng(9).normal(0, 0.1, shape)
    image = 0.4 + 0.2 * np.isin(ids, (1, 2, 3)) + noise
    tifffile.imwrite(tmp_path / "xray.tif", (image * 10000).astype(np.uint16))
    tifffile.imwrite(tmp_path / "ids.tif", ids)
    return tmp_path / "xray.tif", tmp_path / "ids.tif", tmp_path / "out"


SCAN = dict(
    voxel_um=10.0,
    zone_factor=2,
    test_margin_um=40,
    buffer_um=60,
    negative_margin_um=80,
    n_positive=1000,
    n_negative=1000,
    n_estimators=20,
    sigma_max=2,
    slab=16,
    log=None,
)


def test_scan_runner_scores_a_held_out_germinal_centre(scan_files):
    xray, ids, out = scan_files
    rows = run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    by_name = {row["held_out"]: row for row in rows}
    assert set(by_name) == {"3", "pooled"}
    assert by_name["3"]["train_germinal_centres"] == 2
    assert (
        by_name["3"]["n_train_positive"] == 1000
    )  # two balls of about 1,400 voxels each: the quota is met
    assert by_name["3"]["dice"] > 0.7
    assert by_name["3"]["dice"] > by_name["3"]["dice_if_all_germinal_centre"]


def test_scan_runner_writes_scores_crops_and_provenance(scan_files):
    xray, ids, out = scan_files
    run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    rows = list(csv.DictReader((out / "scores_scan.csv").open()))
    assert [row["held_out"] for row in rows] == ["3", "pooled"]
    for name in ("xray", "target", "prediction"):
        assert (out / f"{name}_gc3.tif").exists()
    assert json.loads((out / "provenance_scan.json").read_text())["parameters"]["test_ids"] == [3]


def test_scan_runner_rejects_a_held_out_id_that_is_missing(scan_files):
    xray, ids, out = scan_files
    with pytest.raises(ValueError, match="99"):
        run_scan_benchmark(xray, ids, [99], out, tumour_ids=(7,), **SCAN)


# --- keeping the training table so it can be used again --------------------


def test_scan_runner_saves_the_training_table(scan_files):
    xray, ids, out = scan_files
    run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    saved = np.load(out / "training_table.npz")
    n = len(saved["keys"])
    assert n == 2000  # 1000 germinal centre and 1000 other voxels
    assert saved["features"].shape == (n, 10)  # scales 1 and 2: 2 x 5 features
    assert saved["coords"].shape == (n, 3)
    assert set(saved["keys"].tolist()) <= {0, 1, 2, 7}  # never the held-out germinal centre 3
    assert saved["gc_keys"].tolist() == [1, 2]
    assert int(saved["sigma_max"]) == 2


def test_scan_runner_can_leave_the_table_unsaved(scan_files):
    xray, ids, out = scan_files
    run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), save_table=False, **SCAN)
    assert not (out / "training_table.npz").exists()


def test_a_saved_table_gives_the_same_scores_without_redrawing(scan_files):
    xray, ids, out = scan_files
    first = run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    table = out / "training_table.npz"
    again = run_scan_benchmark(
        xray, ids, [3], out / "again", tumour_ids=(7,), table_path=table, **SCAN
    )
    assert [row["dice"] for row in again] == [row["dice"] for row in first]
    assert again[0]["n_train_positive"] == first[0]["n_train_positive"]


def test_a_saved_table_can_train_a_different_forest(scan_files):
    xray, ids, out = scan_files
    run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    table = out / "training_table.npz"
    fewer_trees = {**SCAN, "n_estimators": 5}
    rows = run_scan_benchmark(
        xray, ids, [3], out / "small", tumour_ids=(7,), table_path=table, **fewer_trees
    )
    assert [row["held_out"] for row in rows] == ["3", "pooled"]
    assert rows[0]["n_estimators"] == 5


@pytest.mark.parametrize(
    "change, name", [({"sigma_max": 3}, "sigma_max"), ({"voxel_um": 20.0}, "voxel_um")]
)
def test_a_table_made_with_other_settings_is_refused(scan_files, change, name):
    xray, ids, out = scan_files
    run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    with pytest.raises(ValueError, match=name):
        run_scan_benchmark(
            xray,
            ids,
            [3],
            out / "x",
            tumour_ids=(7,),
            table_path=out / "training_table.npz",
            **{**SCAN, **change},
        )


def test_a_table_made_for_other_held_out_germinal_centres_is_refused(scan_files):
    xray, ids, out = scan_files
    run_scan_benchmark(xray, ids, [3], out, tumour_ids=(7,), **SCAN)
    with pytest.raises(ValueError, match="held-out"):
        run_scan_benchmark(
            xray,
            ids,
            [1],
            out / "x",
            tumour_ids=(7,),
            table_path=out / "training_table.npz",
            **SCAN,
        )
