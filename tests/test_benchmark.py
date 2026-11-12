"""Unit tests for the germinal-centre target and for shrinking volumes.

Each expected value is worked out by hand from a small grid, not by running
the code, so the tests check the answer rather than the implementation.
"""

import numpy as np
import pytest

from cdc26_proj4.benchmark import germinal_centre_mask, shrink_majority, shrink_mean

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
