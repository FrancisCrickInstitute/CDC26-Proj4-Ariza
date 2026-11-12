"""Building blocks for benchmarking germinal-centre segmentation.

The annotators gave every labelled structure its own ID and kept the tumour
beds in separate folders in WEBKNOSSOS, so the IDs for the two kinds are not
stored in the label files themselves. ``TUMOUR_IDS`` records them here.
"""

import numpy as np
from skimage.measure import block_reduce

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
