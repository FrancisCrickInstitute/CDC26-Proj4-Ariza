"""Scores for comparing a predicted segmentation with the experts' labels.

Both scores take two arrays of the same shape, where any non-zero value means
germinal centre, and return a number from 0 (no overlap) to 1 (identical).
"""

import numpy as np


def _overlap_and_sizes(prediction, truth):
    """Count the voxels in both, in the prediction, and in the truth."""
    # Arrays are held in memory: use this on regions, not whole volumes.
    prediction = np.asarray(prediction) != 0
    truth = np.asarray(truth) != 0
    if prediction.shape != truth.shape:
        raise ValueError(
            f"prediction shape {prediction.shape} does not match truth shape {truth.shape}"
        )
    overlap = np.count_nonzero(prediction & truth)
    return overlap, np.count_nonzero(prediction), np.count_nonzero(truth)


def dice(prediction, truth):
    """Dice score: twice the overlap divided by the two sizes added together.

    Parameters
    ----------
    prediction, truth : array_like
        Arrays of the same shape. Non-zero means germinal centre.

    Returns
    -------
    float
        From 0 (no overlap) to 1 (identical). 1.0 if both are empty.

    Raises
    ------
    ValueError
        If the two shapes differ.
    """
    overlap, n_prediction, n_truth = _overlap_and_sizes(prediction, truth)
    if n_prediction + n_truth == 0:
        return 1.0  # both agree there is nothing
    return 2 * overlap / (n_prediction + n_truth)


def iou(prediction, truth):
    """Intersection over union: the overlap divided by the voxels in either.

    Parameters
    ----------
    prediction, truth : array_like
        Arrays of the same shape. Non-zero means germinal centre.

    Returns
    -------
    float
        From 0 (no overlap) to 1 (identical). 1.0 if both are empty.

    Raises
    ------
    ValueError
        If the two shapes differ.
    """
    overlap, n_prediction, n_truth = _overlap_and_sizes(prediction, truth)
    union = n_prediction + n_truth - overlap
    if union == 0:
        return 1.0  # both agree there is nothing
    return overlap / union
