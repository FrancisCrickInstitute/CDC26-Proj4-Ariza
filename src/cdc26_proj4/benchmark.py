"""Building blocks for benchmarking germinal-centre segmentation.

The annotators gave every labelled structure its own ID and kept the tumour
beds in separate folders in WEBKNOSSOS, so the IDs for the two kinds are not
stored in the label files themselves. ``TUMOUR_IDS`` records them here.

``TUMOUR_IDS`` is the mapping for sample **11a only**. The IDs are numbered
afresh in each sample: in sample 2A, for example, IDs 2, 5 and 7 are germinal
centres and only ID 8 is a tumour bed. Pass that sample's own tumour IDs to
``germinal_centre_mask`` for any other sample.
"""

import csv
import json
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import tifffile
from scipy import ndimage
from skimage.feature import multiscale_basic_features
from skimage.future import fit_segmenter, predict_segmenter
from skimage.measure import block_reduce
from sklearn.ensemble import RandomForestClassifier

from cdc26_proj4.provenance import write_provenance
from cdc26_proj4.semantic_scores import dice, iou

# Tumour bed IDs of sample 11a ONLY, from the annotators' WEBKNOSSOS folders
# (the "tumour" group in 11a's seg_Volume_segments.csv). Every other non-zero ID
# is a germinal centre. ID 5 is on the list but has no voxels in 11a. Other
# samples number their IDs differently, so do not use this tuple for them.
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
        germinal centre. The default is the mapping for sample 11a only,
        because other samples number their IDs differently.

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


def slab_features(image, z0, z1, sigma_min=1, sigma_max=4):
    """Features of slices ``z0`` up to ``z1``, computed from a slab with a halo around it.

    Filtering a few slices on their own would distort the features near the slab's
    edges, because the filters look at neighbouring slices. So the slab is cut with
    extra slices on each side, the features are computed on that, and only the
    slices asked for are kept. The result equals what filtering the whole volume
    would give, without holding the whole volume's features in memory.

    Parameters
    ----------
    image : array_like
        The 3D image, indexed (z, y, x). It can be a memory-mapped array.
    z0, z1 : int
        First slice wanted, and one past the last.
    sigma_min, sigma_max : float, optional
        Smallest and largest feature scale, in voxels, as for `fit_baseline`.

    Returns
    -------
    numpy.ndarray
        Features of shape ``(z1 - z0, y, x, n_features)``.
    """
    halo = int(np.ceil(4 * sigma_max))  # the filters stop at four sigma
    lo, hi = max(0, z0 - halo), min(image.shape[0], z1 + halo)
    features = _features(np.asarray(image[lo:hi]), sigma_min, sigma_max)
    return features[z0 - lo : z0 - lo + (z1 - z0)]


def expand_mask(mask, factor, shape):
    """Stretch a mask so each voxel covers ``factor`` voxels in every direction.

    Parameters
    ----------
    mask : array_like
        The mask to stretch.
    factor : int
        How many times wider each voxel becomes.
    shape : tuple of int
        Shape to cut the stretched mask to, from the start of each axis. The
        mask it came from may have been rounded up at an uneven edge.

    Returns
    -------
    numpy.ndarray
        The stretched mask, of the given shape.
    """
    expanded = np.asarray(mask)
    for axis in range(expanded.ndim):
        expanded = np.repeat(expanded, factor, axis=axis)
    return expanded[tuple(slice(0, n) for n in shape)]


def training_quotas(
    positive_keys, tumour_keys, n_per_germinal_centre, n_negative, unlabelled_share=0.5
):
    """Decide how many voxels to train on from each structure.

    Every training germinal centre gets the same number, so the largest ones do
    not dominate. The negatives are split between unlabelled tissue, whose key is
    0, and the tumour beds, which share their part equally.

    Parameters
    ----------
    positive_keys : sequence of int
        IDs of the germinal centres to train on.
    tumour_keys : sequence of int
        IDs of the tumour beds to draw negatives from.
    n_per_germinal_centre : int
        Voxels to draw from each germinal centre.
    n_negative : int
        Voxels to draw in all from unlabelled tissue and tumour beds.
    unlabelled_share : float, optional
        Share of the negatives taken from unlabelled tissue.

    Returns
    -------
    dict
        Voxels to draw for each key.
    """
    quotas = {int(key): n_per_germinal_centre for key in positive_keys}
    tumour_keys = [int(key) for key in tumour_keys]
    n_unlabelled = round(n_negative * unlabelled_share) if tumour_keys else n_negative
    for key in tumour_keys:
        quotas[key] = (n_negative - n_unlabelled) // len(tumour_keys)
    quotas[0] = n_unlabelled
    return quotas


def draw_training_table(image, keys, quotas, sigma_min=1, sigma_max=4, slab=32, seed=0, log=None):
    """Draw training voxels from a volume read in slabs, and keep only their features.

    A first pass counts the voxels of each structure in each slab. The quotas are
    shared out among the slabs fairly (each voxel of a structure is equally likely
    to be drawn, wherever it lies). A second pass computes the features of each
    slab that holds some of the draw, and keeps only the drawn voxels' rows, so the
    features of the whole scan never have to be held at once.

    Parameters
    ----------
    image : array_like
        The 3D image, indexed (z, y, x). It can be a memory-mapped array.
    keys : array_like of int
        For every voxel, the structure it belongs to, with the same shape as the
        image. Negative values mean the voxel is not used.
    quotas : dict
        How many voxels to draw for each key. A structure with fewer voxels than
        its quota contributes all of them.
    sigma_min, sigma_max : float, optional
        Feature scales, as for `fit_baseline`.
    slab : int, optional
        Slices computed at a time.
    seed : int, optional
        Seed for the draw, so it can be repeated.
    log : callable, optional
        Called with the slab number and the number of slabs after each slab with
        some of the draw, to report progress.

    Returns
    -------
    features : numpy.ndarray
        One row of features for each drawn voxel.
    drawn_keys : numpy.ndarray
        The structure each drawn voxel belongs to.
    coords : numpy.ndarray
        Each drawn voxel's (z, y, x) position.

    Raises
    ------
    ValueError
        If no voxel could be drawn.
    """
    n_slices = image.shape[0]
    starts = list(range(0, n_slices, slab))
    top = max(quotas)
    counts = np.zeros((len(starts), top + 1), dtype=np.int64)
    for i, z0 in enumerate(starts):
        block = np.asarray(keys[z0 : z0 + slab])
        counts[i] = np.bincount(block[block >= 0].ravel(), minlength=top + 1)[: top + 1]
    share = {key: allocate_sample(counts[:, key], n, seed + key) for key, n in quotas.items()}

    rows, drawn_keys, coords = [], [], []
    for i, z0 in enumerate(starts):
        wanted = {key: int(a[i]) for key, a in share.items() if a[i] > 0}
        if not wanted:
            continue
        z1 = min(z0 + slab, n_slices)
        block = np.asarray(keys[z0:z1])
        rng = np.random.default_rng([seed, i])
        chosen = {}
        for key, n in wanted.items():
            flat = np.flatnonzero(block == key)
            chosen[key] = flat if flat.size <= n else rng.choice(flat, size=n, replace=False)
        features = slab_features(image, z0, z1, sigma_min, sigma_max)
        for key, flat in chosen.items():
            z, y, x = np.unravel_index(flat, block.shape)
            rows.append(features[z, y, x])
            drawn_keys.append(np.full(len(flat), key))
            coords.append(np.stack([z + z0, y, x], axis=1))
        if log is not None:
            log(i + 1, len(starts))
    if not rows:
        raise ValueError("no voxels could be drawn: the keys hold none of the quotas' structures")
    return np.concatenate(rows), np.concatenate(drawn_keys), np.concatenate(coords)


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


def overlap_scores(prediction, truth):
    """Dice, IoU, precision and recall of a yes/no prediction.

    Precision is the share of predicted voxels that are right, and recall is
    the share of true voxels that were found. Like Dice and IoU, each is 1.0
    when both the prediction and the truth are empty, because they agree.
    Otherwise a score whose denominator is zero is 0.0.

    Parameters
    ----------
    prediction, truth : array_like
        Boolean arrays of the same shape.

    Returns
    -------
    dict
        The scores under ``dice``, ``iou``, ``precision`` and ``recall``.
    """
    prediction = np.asarray(prediction, dtype=bool)
    truth = np.asarray(truth, dtype=bool)
    overlap = int(np.count_nonzero(prediction & truth))
    n_predicted, n_true = int(np.count_nonzero(prediction)), int(np.count_nonzero(truth))
    return {
        "dice": dice(prediction, truth),
        "iou": iou(prediction, truth),
        "precision": overlap / n_predicted if n_predicted else float(n_true == 0),
        "recall": overlap / n_true if n_true else float(n_predicted == 0),
    }


def _read_slab(path, z0, z1, shape):
    """Read slices ``z0`` up to ``z1`` of a TIFF stack as one 3D array."""
    return tifffile.imread(path, key=range(z0, z1)).reshape(z1 - z0, *shape[1:])


def _write_tiff(path, array, voxel_um):
    """Write a 3D array as an ImageJ TIFF that Fiji shows in micrometres."""
    tifffile.imwrite(
        path,
        array,
        imagej=True,
        resolution=(1 / voxel_um, 1 / voxel_um),
        metadata={"spacing": voxel_um, "unit": "micron", "axes": "ZYX"},
    )


def run_roi_benchmark(
    image_path,
    labels_path,
    factor,
    output_dir,
    voxel_um=0.65,
    n_per_class=200_000,
    sigma_min=1,
    sigma_max=4,
    n_estimators=100,
    seed=0,
    train_fraction=0.65,
    gap=40,
    align=16,
):
    """Train and test the baseline on one labelled region at one shrink factor.

    The stacks are read a few slices at a time and shrunk as they are read, so
    the full-size volume is never held in memory, except the test part of the
    target, which is kept at full size so the score does not depend on the
    shrink factor. The volume is cut along z into a training part, a gap and
    a test part. The forest is trained on the first and scored on the last.

    Parameters
    ----------
    image_path, labels_path : str or pathlib.Path
        TIFF stacks of the image and of the labels, with the same shape. In
        the labels 0 is unlabelled and each other value is a structure's ID.
    factor : int
        Shrink factor in every direction. It must divide ``align``.
    output_dir : str or pathlib.Path
        Folder for the results. It is created if needed.
    voxel_um : float, optional
        Voxel size of the stacks in micrometres. The files do not record it.
    n_per_class, sigma_min, sigma_max, n_estimators, seed : optional
        Passed to `fit_baseline`.
    train_fraction, gap, align : optional
        Passed to `split_along_z`.

    Returns
    -------
    dict
        The settings and scores of this run, as written to ``scores.csv``.
        Scores without a suffix compare at full resolution, and the ones ending
        ``_at_scale`` compare at the shrunk resolution.

    Raises
    ------
    ValueError
        If ``factor`` does not divide ``align``, or the stacks differ in shape.

    Notes
    -----
    Writes ``scores.csv`` (one row appended per run), the shrunk image, target
    and prediction of the test part as ``*_x<factor>_test.tif``, and a
    ``provenance_x<factor>.json`` record.
    """
    started = time.perf_counter()
    if align % factor:
        raise ValueError(
            f"factor {factor} must divide align {align}, so the cuts fall on block edges"
        )
    with tifffile.TiffFile(image_path) as tif:
        shape = tuple(tif.series[0].shape)
    with tifffile.TiffFile(labels_path) as tif:
        if tuple(tif.series[0].shape) != shape:
            raise ValueError("the image and label stacks differ in shape")
    nz, ny, nx = shape
    train, test = split_along_z(nz, train_fraction, gap, align)

    step = factor * -(-64 // factor)  # about 64 slices, in whole blocks
    small_images, small_targets, full_test_targets = [], [], []
    for z0 in range(0, nz, step):
        z1 = min(z0 + step, nz)
        target = germinal_centre_mask(_read_slab(labels_path, z0, z1, shape))
        small_images.append(shrink_mean(_read_slab(image_path, z0, z1, shape), factor))
        small_targets.append(shrink_majority(target, factor))
        if z1 > test.start:
            full_test_targets.append(target[max(z0, test.start) - z0 :])
    small_image = np.concatenate(small_images)
    small_target = np.concatenate(small_targets)
    full_target = np.concatenate(full_test_targets)

    train_s = slice(train.start // factor, train.stop // factor)
    test_s = slice(test.start // factor, small_image.shape[0])
    model = fit_baseline(
        small_image[train_s],
        small_target[train_s],
        n_per_class,
        sigma_min,
        sigma_max,
        n_estimators,
        seed,
    )
    prediction = predict_baseline(model, small_image[test_s])

    stretched = prediction
    for axis in range(3):
        stretched = np.repeat(stretched, factor, axis=axis)
    stretched = stretched[: full_target.shape[0], :ny, :nx]
    at_scale = overlap_scores(prediction, small_target[test_s])
    full = overlap_scores(stretched, full_target)

    scale_um = voxel_um * factor
    result = {
        "factor": factor,
        "voxel_um_at_scale": scale_um,
        "seed": seed,
        "n_per_class": n_per_class,
        "sigma_min": sigma_min,
        "sigma_max": sigma_max,
        "n_estimators": n_estimators,
        "train_slices": f"{train.start}-{train.stop - 1}",
        "test_slices": f"{test.start}-{test.stop - 1}",
        "test_germinal_centre_fraction": float(full_target.mean()),
        **full,
        **{f"{name}_at_scale": value for name, value in at_scale.items()},
        "seconds": round(time.perf_counter() - started, 1),
    }

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    scores_path = out / "scores.csv"
    new_file = not scores_path.exists()
    with scores_path.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(result))
        if new_file:
            writer.writeheader()
        writer.writerow(result)
    files = {
        "xray": small_image[test_s].astype(np.float32),
        "target": small_target[test_s].astype(np.uint8),
        "prediction": prediction.astype(np.uint8),
    }
    written = [scores_path]
    for name, array in files.items():
        written.append(out / f"{name}_x{factor}_test.tif")
        _write_tiff(written[-1], array, scale_um)
    write_provenance(
        out / f"provenance_x{factor}.json",
        parameters={**result, "tumour_ids": list(TUMOUR_IDS), "voxel_um": voxel_um},
        inputs=[image_path, labels_path],
        outputs=written,
    )
    return result


def distance_um(mask, voxel_um):
    """Distance from every voxel to the nearest marked voxel, in micrometres.

    Parameters
    ----------
    mask : array_like
        Boolean array, True for the voxels to measure from.
    voxel_um : float
        Voxel width in micrometres, the same in every direction.

    Returns
    -------
    numpy.ndarray
        32-bit array of the mask's shape: 0 on marked voxels, and infinity
        everywhere if nothing is marked.
    """
    mask = np.asarray(mask, dtype=bool)
    if not mask.any():
        return np.full(mask.shape, np.inf, dtype=np.float32)
    return ndimage.distance_transform_edt(~mask, sampling=voxel_um).astype(np.float32)


def scan_zones(
    ids,
    test_ids,
    tumour_ids,
    voxel_um,
    test_margin_um=100.0,
    buffer_um=150.0,
    negative_margin_um=150.0,
):
    """Split a scan into a test zone and the voxels that may be trained on.

    The held-out germinal centres are tested, together with the tissue within
    ``test_margin_um`` of them. Nothing within ``buffer_um`` of a held-out
    germinal centre is trained on, so no training voxel can see test tissue
    through its features. Voxels that are not germinal centre are only used for
    training near annotated structures, because far from them an unmarked
    germinal centre could be hiding in the unlabelled voxels.

    Parameters
    ----------
    ids : array_like
        Label volume with one ID per structure and 0 for unlabelled.
    test_ids : sequence of int
        IDs of the germinal centres to hold out.
    tumour_ids : sequence of int
        IDs that are tumour beds. Every other non-zero ID is a germinal centre.
    voxel_um : float
        Voxel width in micrometres.
    test_margin_um, buffer_um, negative_margin_um : float, optional
        How far around a held-out germinal centre the test zone reaches, how far
        training is kept away from it, and how far from any annotated structure
        a negative voxel may lie.

    Returns
    -------
    dict of numpy.ndarray
        Boolean arrays under ``test`` (score here; other germinal centres are
        left out, tumour beds and unlabelled voxels stay in), ``positive``
        (germinal-centre voxels to train on) and ``negative`` (other voxels to
        train on). Training voxels and test voxels never overlap.
    """
    ids = np.asarray(ids)
    germinal_centre = germinal_centre_mask(ids, tumour_ids)
    held_out = np.isin(ids, test_ids)
    from_held_out = distance_um(held_out, voxel_um)
    allowed = from_held_out > buffer_um
    near_annotated = distance_um(ids != 0, voxel_um) <= negative_margin_um
    return {
        "test": (from_held_out <= test_margin_um) & ~(germinal_centre & ~held_out),
        "positive": germinal_centre & ~held_out & allowed,
        "negative": ~germinal_centre & near_annotated & allowed,
    }


def allocate_sample(counts, n, seed=0):
    """Share a random sample of ``n`` voxels among the pieces a volume is read in.

    Each voxel of the group has the same chance of being drawn, wherever it
    lies, so the sample is fair even though no single piece holds them all.

    Parameters
    ----------
    counts : array_like of int
        How many voxels of the group lie in each piece.
    n : int
        Sample size. If the group has fewer voxels, all of them are taken.
    seed : int, optional
        Seed for the random draw.

    Returns
    -------
    numpy.ndarray
        How many voxels to draw from each piece. It sums to ``n`` (or to the
        group's size if that is smaller) and never exceeds a piece's count.
    """
    counts = np.asarray(counts, dtype=np.int64)
    if n >= counts.sum():
        return counts.copy()
    return np.random.default_rng(seed).multivariate_hypergeometric(counts, n)


def held_out_region(ids, held_out_id, tumour_ids, voxel_um, margin_um=100.0):
    """The voxels to score for one held-out germinal centre.

    That is the germinal centre itself and the tissue within ``margin_um`` of it,
    leaving out voxels that belong to any other germinal centre.

    Parameters
    ----------
    ids : array_like
        Label volume with one ID per structure and 0 for unlabelled.
    held_out_id : int
        ID of the germinal centre.
    tumour_ids : sequence of int
        IDs that are tumour beds. Every other non-zero ID is a germinal centre.
    voxel_um : float
        Voxel width in micrometres.
    margin_um : float, optional
        How far from the germinal centre the region reaches.

    Returns
    -------
    numpy.ndarray
        Boolean array of the volume's shape.

    Raises
    ------
    ValueError
        If the ID does not occur in the volume.
    """
    ids = np.asarray(ids)
    own = ids == held_out_id
    if not own.any():
        raise ValueError(f"germinal centre {held_out_id} does not occur in the label volume")
    other_germinal_centre = germinal_centre_mask(ids, tumour_ids) & ~own
    return (distance_um(own, voxel_um) <= margin_um) & ~other_germinal_centre


def predict_in_region(model, image, region, origin, slab=32):
    """Predict germinal centre only for the voxels of a region.

    Features are computed a few slices at a time and only for the box around the
    region, so a small region of a big scan needs little memory.

    Parameters
    ----------
    model : Baseline
        A trained model.
    image : array_like
        The whole 3D image, indexed (z, y, x). It can be a memory-mapped array.
    region : array_like
        Boolean array covering a box of the image: True for the voxels to predict.
    origin : tuple of int
        The (z, y, x) position in the image of the box's first voxel.
    slab : int, optional
        Slices computed at a time.

    Returns
    -------
    numpy.ndarray
        Boolean array of the region's shape, True where germinal centre is
        predicted. It is False outside the region.
    """
    region = np.asarray(region, dtype=bool)
    oz, oy, ox = origin
    size_z, size_y, size_x = region.shape
    halo = int(np.ceil(4 * model.sigma_max))
    y0, y1 = max(0, oy - halo), min(image.shape[1], oy + size_y + halo)
    x0, x1 = max(0, ox - halo), min(image.shape[2], ox + size_x + halo)
    window = image[:, y0:y1, x0:x1]
    predicted = np.zeros(region.shape, dtype=bool)
    for start in range(0, size_z, slab):
        stop = min(start + slab, size_z)
        wanted = region[start:stop]
        if not wanted.any():
            continue
        features = slab_features(window, oz + start, oz + stop, model.sigma_min, model.sigma_max)
        features = features[:, oy - y0 : oy - y0 + size_y, ox - x0 : ox - x0 + size_x]
        predicted[start:stop][wanted] = model.forest.predict(features[wanted]) == 2
    return predicted


def run_scan_benchmark(
    xray_path,
    ids_path,
    test_ids,
    output_dir,
    tumour_ids=TUMOUR_IDS,
    voxel_um=2.6,
    zone_factor=2,
    test_margin_um=100.0,
    buffer_um=150.0,
    negative_margin_um=150.0,
    n_positive=200_000,
    n_negative=200_000,
    unlabelled_share=0.5,
    sigma_min=1,
    sigma_max=4,
    n_estimators=100,
    slab=32,
    seed=0,
    save_crops=True,
    save_table=True,
    table_path=None,
    log=print,
):
    """Train on a whole scan with germinal centres held out, and score each held-out one.

    The zones around the held-out germinal centres are worked out on a coarser grid
    to save time. Training voxels are drawn equally from every other germinal
    centre, and the negatives from unlabelled tissue near annotated structures and
    from the tumour beds, all well away from the held-out ones. The forest is
    trained on those, then predicts only the voxels of each held-out germinal
    centre's region, which is scored separately and pooled. Alongside each score is
    the score that calling every voxel of the region germinal centre would get.

    Parameters
    ----------
    xray_path, ids_path : str or pathlib.Path
        TIFF stacks of the image and of the label IDs, with the same shape.
    test_ids : sequence of int
        IDs of the germinal centres to hold out.
    output_dir : str or pathlib.Path
        Folder for the results. It is created if needed.
    tumour_ids : sequence of int, optional
        IDs that are tumour beds in this sample. Every other non-zero ID is a
        germinal centre. The default is the mapping for sample 11a only.
    voxel_um : float, optional
        Voxel width in micrometres.
    zone_factor : int, optional
        How many times coarser the grid is that the zones are worked out on.
    test_margin_um, buffer_um, negative_margin_um : float, optional
        Distances that define the zones, as for `scan_zones`.
    n_positive, n_negative : int, optional
        Training voxels in all from germinal centres and from other tissue.
    unlabelled_share : float, optional
        Share of the negatives taken from unlabelled tissue.
    sigma_min, sigma_max, n_estimators, seed : optional
        Passed to the model, as for `fit_baseline`.
    slab : int, optional
        Slices computed at a time.
    save_crops : bool, optional
        Whether to save each held-out germinal centre's image, target and
        prediction as TIFFs that Fiji shows in micrometres.
    save_table : bool, optional
        Whether to save the training table (the drawn voxels' features, keys and
        positions) as ``training_table.npz``, so another forest can be trained on
        it without drawing the sample again.
    table_path : str or pathlib.Path, optional
        A table saved by an earlier run. If given, the zones and the sample are
        not worked out again and the forest is trained on this table. It must have
        been made with the same feature scales, voxel size, held-out germinal
        centres and tumour IDs.
    log : callable, optional
        Called with progress messages. ``None`` is silent.

    Returns
    -------
    list of dict
        One row of settings and scores for each held-out germinal centre and one
        pooled over all of them, as written to ``scores_scan.csv``.

    Raises
    ------
    ValueError
        If the stacks differ in shape, a held-out ID is missing or is a tumour
        bed, or no germinal centre is left to train on.
    """
    started = time.perf_counter()

    def say(message):
        if log is not None:
            log(message)

    ids = tifffile.imread(ids_path)
    image = tifffile.memmap(xray_path)
    if ids.shape != image.shape:
        raise ValueError(
            f"the label stack {ids.shape} and the image stack {image.shape} differ in shape"
        )
    test_ids = [int(i) for i in test_ids]
    present = set(np.unique(ids).tolist())
    for held_out in test_ids:
        if held_out not in present or held_out in tumour_ids:
            raise ValueError(
                f"germinal centre {held_out} is not in the label volume, or is a tumour bed"
            )

    out = Path(output_dir)
    out.mkdir(parents=True, exist_ok=True)
    coarse = ids[::zone_factor, ::zone_factor, ::zone_factor]
    zone_um = voxel_um * zone_factor
    table_parameters = None
    if table_path is None:
        say("working out the zones on the coarse grid ...")
        zones = scan_zones(
            coarse, test_ids, tumour_ids, zone_um, test_margin_um, buffer_um, negative_margin_um
        )
        n_z, n_y, n_x = ids.shape
        keys = np.full(ids.shape, -1, dtype=np.int16)
        step = zone_factor * -(-64 // zone_factor)
        for z0 in range(0, n_z, step):
            z1 = min(z0 + step, n_z)
            coarse_rows = slice(z0 // zone_factor, -(-z1 // zone_factor))
            used = expand_mask(
                zones["positive"][coarse_rows] | zones["negative"][coarse_rows],
                zone_factor,
                (z1 - z0, n_y, n_x),
            )
            keys[z0:z1][used] = ids[z0:z1][used]
        used_keys = np.unique(keys[keys >= 0]).tolist()
        gc_keys = [k for k in used_keys if k != 0 and k not in tumour_ids]
        tumour_keys = [k for k in used_keys if k in tumour_ids]
        if not gc_keys:
            raise ValueError("no germinal centre is left to train on")
        quotas = training_quotas(
            gc_keys, tumour_keys, n_positive // len(gc_keys), n_negative, unlabelled_share
        )

        say(
            f"drawing the training sample ({len(gc_keys)} germinal centres, "
            f"{len(tumour_keys)} tumour beds) ..."
        )
        table, drawn, coords = draw_training_table(
            image,
            keys,
            quotas,
            sigma_min,
            sigma_max,
            slab,
            seed,
            log=lambda done, total: say(f"  training features: slab {done} of {total}"),
        )
        del keys
        if save_table:
            sample_parameters = {
                "zone_factor": zone_factor,
                "buffer_um": buffer_um,
                "negative_margin_um": negative_margin_um,
                "n_positive": n_positive,
                "n_negative": n_negative,
                "unlabelled_share": unlabelled_share,
                "slab": slab,
                "seed": seed,
            }
            np.savez_compressed(
                out / "training_table.npz",
                features=table,
                keys=drawn.astype(np.int16),
                coords=coords.astype(np.int32),
                gc_keys=np.array(gc_keys, dtype=np.int16),
                sigma_min=sigma_min,
                sigma_max=sigma_max,
                voxel_um=voxel_um,
                test_ids=np.array(test_ids, dtype=np.int16),
                tumour_ids=np.array(sorted(tumour_ids), dtype=np.int16),
                parameters_json=json.dumps(sample_parameters),
            )
    else:
        say(f"using the saved training table {table_path} ...")
        saved = np.load(table_path)
        _check_saved_table(saved, sigma_min, sigma_max, voxel_um, test_ids, tumour_ids)
        table, drawn = saved["features"], saved["keys"].astype(int)
        gc_keys = saved["gc_keys"].tolist()
        table_parameters = json.loads(str(saved["parameters_json"]))
    is_positive = np.isin(drawn, gc_keys)
    n_germinal_centre = int(is_positive.sum())
    say(f"fitting the forest on {len(table):,} voxels ({n_germinal_centre:,} germinal centre) ...")
    forest = RandomForestClassifier(n_estimators=n_estimators, n_jobs=-1, random_state=seed)
    forest.fit(table, np.where(is_positive, 2, 1))
    model = Baseline(forest, sigma_min, sigma_max)

    settings = {
        "voxel_um": voxel_um,
        "sigma_min": sigma_min,
        "sigma_max": sigma_max,
        "n_estimators": n_estimators,
        "seed": seed,
        "train_germinal_centres": len(gc_keys),
        "n_train_positive": int(is_positive.sum()),
        "n_train_negative": int((~is_positive).sum()),
    }
    rows, pooled_prediction, pooled_truth, written = [], [], [], []
    for held_out in test_ids:
        say(f"predicting held-out germinal centre {held_out} ...")
        region_coarse = held_out_region(coarse, held_out, tumour_ids, zone_um, test_margin_um)
        spans = [np.nonzero(region_coarse.any(axis=other))[0] for other in ((1, 2), (0, 2), (0, 1))]
        low = [int(span.min()) for span in spans]
        high = [int(span.max()) + 1 for span in spans]
        origin = tuple(lo * zone_factor for lo in low)
        shape = tuple(
            min((hi - lo) * zone_factor, n - o)
            for lo, hi, o, n in zip(low, high, origin, ids.shape, strict=True)
        )
        region = expand_mask(
            region_coarse[low[0] : high[0], low[1] : high[1], low[2] : high[2]], zone_factor, shape
        )
        box = tuple(slice(o, o + n) for o, n in zip(origin, shape, strict=True))
        truth = ids[box] == held_out
        prediction = predict_in_region(model, image, region, origin, slab)
        pooled_prediction.append(prediction[region])
        pooled_truth.append(truth[region])
        rows.append(
            {
                "held_out": str(held_out),
                **settings,
                "test_voxels": int(region.sum()),
                "test_germinal_centre_voxels": int(truth[region].sum()),
                "test_germinal_centre_fraction": float(truth[region].mean()),
                **_scores_against_the_reference(prediction[region], truth[region]),
            }
        )
        if save_crops:
            crops = {
                "xray": np.asarray(image[box]),
                "target": truth.astype(np.uint8),
                "prediction": prediction.astype(np.uint8),
            }
            for name, array in crops.items():
                written.append(out / f"{name}_gc{held_out}.tif")
                _write_tiff(written[-1], array, voxel_um)
    all_prediction, all_truth = np.concatenate(pooled_prediction), np.concatenate(pooled_truth)
    rows.append(
        {
            "held_out": "pooled",
            **settings,
            "test_voxels": int(all_truth.size),
            "test_germinal_centre_voxels": int(all_truth.sum()),
            "test_germinal_centre_fraction": float(all_truth.mean()),
            **_scores_against_the_reference(all_prediction, all_truth),
        }
    )
    elapsed = round(time.perf_counter() - started, 1)
    for row in rows:
        row["seconds"] = elapsed

    scores_path = out / "scores_scan.csv"
    new_file = not scores_path.exists()
    with scores_path.open("a", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]))
        if new_file:
            writer.writeheader()
        writer.writerows(rows)
    write_provenance(
        out / "provenance_scan.json",
        parameters={
            **settings,
            "test_ids": test_ids,
            "tumour_ids": list(tumour_ids),
            "zone_factor": zone_factor,
            "test_margin_um": test_margin_um,
            "buffer_um": buffer_um,
            "negative_margin_um": negative_margin_um,
            "n_positive": n_positive,
            "n_negative": n_negative,
            "unlabelled_share": unlabelled_share,
            "slab": slab,
            "training_table": None if table_path is None else str(table_path),
            "table_parameters": table_parameters,
        },
        inputs=[xray_path, ids_path, *([] if table_path is None else [table_path])],
        outputs=[scores_path, *written],
    )
    return rows


def _check_saved_table(saved, sigma_min, sigma_max, voxel_um, test_ids, tumour_ids):
    """Refuse a saved training table that was made with different settings."""
    expected = {
        "sigma_min": (float(saved["sigma_min"]), float(sigma_min)),
        "sigma_max": (float(saved["sigma_max"]), float(sigma_max)),
        "voxel_um": (float(saved["voxel_um"]), float(voxel_um)),
        "held-out germinal centres": (sorted(saved["test_ids"].tolist()), sorted(test_ids)),
        "tumour IDs": (sorted(saved["tumour_ids"].tolist()), sorted(int(t) for t in tumour_ids)),
    }
    for name, (found, wanted) in expected.items():
        if found != wanted:
            raise ValueError(
                f"the saved training table has {name} {found}, but {wanted} was asked for"
            )


def _scores_against_the_reference(prediction, truth):
    """Scores of a prediction, and of calling every voxel germinal centre."""
    scores = overlap_scores(prediction, truth)
    reference = overlap_scores(np.ones(truth.shape, dtype=bool), truth)
    return {
        **scores,
        "dice_if_all_germinal_centre": reference["dice"],
        "precision_if_all_germinal_centre": reference["precision"],
    }
