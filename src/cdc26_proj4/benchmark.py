"""Building blocks for benchmarking germinal-centre segmentation.

The annotators gave every labelled structure its own ID and kept the tumour
beds in separate folders in WEBKNOSSOS, so the IDs for the two kinds are not
stored in the label files themselves. ``TUMOUR_IDS`` records them here.
"""

from dataclasses import dataclass

import numpy as np
from skimage.feature import multiscale_basic_features
from skimage.future import fit_segmenter, predict_segmenter
from skimage.measure import block_reduce
from sklearn.ensemble import RandomForestClassifier

# Tumour bed IDs from the annotators' WEBKNOSSOS folders. Every other non-zero
# ID is a germinal centre. ID 5 is on their list but has no voxels in 11a.
TUMOUR_IDS = (2, 5, 7, 10, 25, 26, 27)


def germinal_centre_mask(labels, tumour_ids=TUMOUR_IDS):
    """Mark the germinal-centre voxels of a label volume.

    Parameters
    ----------
    labels : array_like
        Label volume. 0 means unlabelled, and every other value is the ID of
        one annotated structure.
    tumour_ids : sequence of int, optional
        IDs that are tumour beds. Every other non-zero ID counts as a
        germinal centre.

    Returns
    -------
    numpy.ndarray
        Boolean array of the same shape, True where the voxel belongs to a
        germinal centre. Unlabelled voxels and tumour beds are both False.
    """
    labels = np.asarray(labels)
    return (labels != 0) & ~np.isin(labels, tumour_ids)


def _block_mean(array, factor):
    """Average each ``factor`` voxel wide block, using only the voxels present.

    ``block_reduce`` pads an uneven edge with zeros, which would drag the
    average of an edge block down, so the number of real voxels in each block
    is counted separately and the sum is divided by that.
    """
    if factor < 1:
        raise ValueError(f"factor must be 1 or more, got {factor}")
    block = (factor,) * array.ndim
    total = block_reduce(array.astype(np.float32), block, func=np.sum)
    count = block_reduce(np.ones(array.shape, dtype=np.float32), block, func=np.sum)
    return total / count


def shrink_mean(image, factor):
    """Shrink an image by averaging blocks of ``factor`` voxels in every direction.

    Parameters
    ----------
    image : array_like
        Image of any number of dimensions.
    factor : int
        Block width in voxels. 1 leaves the image as it is.

    Returns
    -------
    numpy.ndarray
        The averaged image, ``ceil(size / factor)`` voxels long along each
        axis. A block at an uneven edge averages only the voxels it has.
        Each voxel is ``factor`` times wider than before, so the voxel size
        grows by the same factor.

    Raises
    ------
    ValueError
        If ``factor`` is less than 1.
    """
    return _block_mean(np.asarray(image), factor)


def shrink_majority(mask, factor):
    """Shrink a yes/no mask by a majority vote in blocks of ``factor`` voxels.

    Parameters
    ----------
    mask : array_like
        Boolean array of any number of dimensions.
    factor : int
        Block width in voxels. 1 leaves the mask as it is.

    Returns
    -------
    numpy.ndarray
        Boolean array, True where more than half of the voxels in the block
        are True. A tie counts as False. A block at an uneven edge votes with
        only the voxels it has.

    Raises
    ------
    ValueError
        If ``factor`` is less than 1.
    """
    return _block_mean(np.asarray(mask, dtype=np.float32), factor) > 0.5


def split_along_z(n_slices, train_fraction=0.65, gap=40, align=16):
    """Cut a volume along z into a training part and a test part with a gap.

    The test part runs to the last slice. Neighbouring slices look almost the
    same, so the gap keeps the model from being tested on slices next door to
    ones it trained on. Both cuts fall on multiples of ``align`` so the same
    cut stays on a block edge at every shrink factor up to ``align``.

    Parameters
    ----------
    n_slices : int
        Number of slices along z.
    train_fraction : float, optional
        Share of the slices for training, strictly between 0 and 1. The
        training part is rounded down to a multiple of ``align``.
    gap : int, optional
        Fewest slices to leave unused between the two parts. The test part
        starts at the next multiple of ``align`` at or after the gap's end.
    align : int, optional
        The cuts fall on multiples of this many slices.

    Returns
    -------
    train, test : slice
        Slices to index the training and test parts of the volume.

    Raises
    ------
    ValueError
        If ``train_fraction`` is outside 0 to 1, or the arguments leave no
        slices for training or for testing.
    """
    if not 0 < train_fraction < 1:
        raise ValueError(f"train_fraction must be between 0 and 1, got {train_fraction}")
    train_stop = int(n_slices * train_fraction) // align * align
    test_start = -(-(train_stop + gap) // align) * align  # round up to a multiple
    if train_stop < 1:
        raise ValueError(f"no slices left for training out of {n_slices} (align {align})")
    if test_start >= n_slices:
        raise ValueError(
            f"no slices left for testing: it would start at {test_start}, "
            f"but there are only {n_slices} slices"
        )
    return slice(0, train_stop), slice(test_start, n_slices)


def sparse_training_labels(target, n_per_class, seed=0):
    """Label a random sample of voxels of each class, ready for training.

    Only a few voxels are used because a volume has billions, and the sample
    has equal numbers of each class because germinal centre is rare.

    Parameters
    ----------
    target : array_like
        Boolean array, True for germinal centre.
    n_per_class : int
        Voxels to draw from each class. A class with fewer voxels than this
        contributes all of them.
    seed : int, optional
        Seed for the random draw, so the same sample can be drawn again.

    Returns
    -------
    numpy.ndarray
        8-bit array of the same shape: 2 on sampled germinal-centre voxels,
        1 on sampled other voxels, and 0 everywhere else (not used).

    Raises
    ------
    ValueError
        If the target has no germinal-centre voxels or no other voxels.
    """
    target = np.asarray(target, dtype=bool)
    classes = ((2, np.flatnonzero(target)), (1, np.flatnonzero(~target)))
    if any(indices.size == 0 for _, indices in classes):
        raise ValueError("the target needs both germinal-centre and other voxels to sample from")
    rng = np.random.default_rng(seed)
    labels = np.zeros(target.size, dtype=np.uint8)
    for value, indices in classes:
        if indices.size > n_per_class:
            indices = rng.choice(indices, size=n_per_class, replace=False)
        labels[indices] = value
    return labels.reshape(target.shape)


@dataclass(frozen=True)
class Baseline:
    """A trained forest, with the feature settings it needs again to predict.

    Attributes
    ----------
    forest : sklearn.ensemble.RandomForestClassifier
        The fitted forest. Class 2 is germinal centre and class 1 is not.
    sigma_min, sigma_max : float
        Smallest and largest feature scale, in voxels of the image it was
        trained on.
    """

    forest: RandomForestClassifier
    sigma_min: float
    sigma_max: float


def _features(image, sigma_min, sigma_max):
    """Brightness, edge and texture features of every voxel at several scales."""
    return multiscale_basic_features(
        np.asarray(image, dtype=np.float32),
        intensity=True,
        edges=True,
        texture=True,
        sigma_min=sigma_min,
        sigma_max=sigma_max,
        channel_axis=None,
    )


def fit_baseline(
    image, target, n_per_class=200_000, sigma_min=1, sigma_max=4, n_estimators=100, seed=0
):
    """Train a random forest to tell germinal centre from the rest.

    Parameters
    ----------
    image : array_like
        The training image.
    target : array_like
        Boolean array of the same shape, True for germinal centre.
    n_per_class : int, optional
        Voxels drawn from each class for training.
    sigma_min, sigma_max : float, optional
        Smallest and largest feature scale, in voxels. The scales in between
        double each step, so 1 to 4 gives 1, 2 and 4.
    n_estimators : int, optional
        Number of trees in the forest.
    seed : int, optional
        Seed for the voxel draw and the forest, so a run can be repeated.

    Returns
    -------
    Baseline
        The trained model.

    Raises
    ------
    ValueError
        If the image and target differ in shape, or the target lacks either
        class.
    """
    image = np.asarray(image)
    if image.shape != np.shape(target):
        raise ValueError(
            f"image shape {image.shape} does not match target shape {np.shape(target)}"
        )
    labels = sparse_training_labels(target, n_per_class, seed)
    forest = RandomForestClassifier(n_estimators=n_estimators, n_jobs=-1, random_state=seed)
    forest = fit_segmenter(labels, _features(image, sigma_min, sigma_max), forest)
    return Baseline(forest, sigma_min, sigma_max)


def predict_baseline(model, image):
    """Predict which voxels of an image are germinal centre.

    Parameters
    ----------
    model : Baseline
        A model from `fit_baseline`.
    image : array_like
        An image at the same shrink factor as the one the model was trained on.

    Returns
    -------
    numpy.ndarray
        Boolean array of the image's shape, True where the forest predicts
        germinal centre.
    """
    features = _features(image, model.sigma_min, model.sigma_max)
    return predict_segmenter(features, model.forest) == 2
