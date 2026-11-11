"""Read and write volumes as OME-Zarr, keeping their physical metadata.

OME-Zarr (also called NGFF) is the community format for large bioimaging
data. Reading is lazy: you get a dask array, and voxels are only loaded from
disk when a calculation needs them, so volumes larger than memory still work.

URLs (such as WEBKNOSSOS Zarr links) work too. Their voxels are read with
zarr-python, which fetches whole chunks, many at once: WEBKNOSSOS serves
small uncompressed chunks and refuses requests for part of one, which
ngff-zarr's own remote reader makes.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import dask.array as da
import ngff_zarr as nz
import numpy as np

_URL_SCHEMES = ("http://", "https://")

# How many chunk requests to a server run at once. WEBKNOSSOS chunks are tiny
# (32^3 voxels), so round trips, not bandwidth, limit reading speed.
REMOTE_CONCURRENCY = 64

# Lazy reads of remote data group this many chunks along each in-plane axis
# into one dask block, so a slice is a few dozen tasks rather than thousands.
_BLOCK_CHUNKS = {"x": 8, "y": 8}

# OME-Zarr version written by default. 0.4 is stored as Zarr v2, which Fiji's
# N5/Zarr importer, BigDataViewer and WEBKNOSSOS read; 0.5 (Zarr v3) is newer
# and Fiji reports "no container exists" for it.
OME_ZARR_VERSION = "0.4"


@dataclass
class Volume:
    """Image or label data together with the metadata needed to interpret it.

    Keeping voxel size and units next to the data means measurements can be
    reported in physical units, and the metadata is not lost when results
    are written back out.

    Parameters
    ----------
    data : dask.array.Array or numpy.ndarray
        Voxel values, with axes in the order given by `dims`.
    dims : tuple of str
        Axis names, e.g. ``("z", "y", "x")``.
    voxel_size : dict of str to float
        Size of one voxel along each spatial axis, in `unit`.
    unit : str
        Physical unit of `voxel_size`, as an OME-Zarr unit name such as
        ``"nanometer"``.
    name : str
        Short name stored in the OME-Zarr metadata.
    translation : dict of str to float, optional
        Position of the first voxel along each spatial axis, in `unit`. A crop
        keeps its position in the original volume this way. None means 0.
    """

    data: da.Array | np.ndarray
    dims: tuple[str, ...]
    voxel_size: dict[str, float]
    unit: str = "nanometer"
    name: str = "image"
    translation: dict[str, float] | None = None


def read_ome_zarr(path: str | Path, level: int = 0) -> Volume:
    """Open one resolution level of an OME-Zarr image without loading it.

    Parameters
    ----------
    path : str or pathlib.Path
        Local path or URL of the ``.ome.zarr`` store.
    level : int
        Pyramid level, where 0 is full resolution and higher levels are
        progressively downsampled.

    Returns
    -------
    Volume
        Lazy (dask) data with the voxel size and unit of that level.
    """
    return read_pyramid(path)[level]


def read_pyramid(path: str | Path) -> list[Volume]:
    """Open every resolution level of an OME-Zarr image without loading it.

    Reads the metadata once, so it is quicker than calling `read_ome_zarr`
    for each level, which matters over a network.

    Parameters
    ----------
    path : str or pathlib.Path
        Local path or URL of the ``.ome.zarr`` store.

    Returns
    -------
    list of Volume
        One lazy volume per level, full resolution first.
    """
    multiscales = nz.from_ngff_zarr(str(path))
    remote = str(path).startswith(_URL_SCHEMES)
    volumes = []
    for image, dataset in zip(multiscales.images, multiscales.metadata.datasets, strict=True):
        spatial = [d for d in image.dims if d in ("z", "y", "x")]
        units = {image.axes_units[d] for d in spatial} if image.axes_units else {None}
        if len(units) != 1:
            # Mixed units would silently corrupt volume calculations downstream.
            raise ValueError(f"Spatial axes use different units: {image.axes_units}")
        data = _read_remote_level(str(path), dataset.path, image.dims) if remote else image.data
        volumes.append(
            Volume(
                data=data,
                dims=tuple(image.dims),
                voxel_size={d: float(image.scale[d]) for d in spatial},
                unit=units.pop() or "unknown",
                name=image.name,
                translation={d: float(image.translation[d]) for d in spatial},
            )
        )
    return volumes


def _read_remote_level(url: str, level_path: str, dims) -> da.Array:
    """One pyramid level over HTTP as a lazy dask array, fetching whole chunks."""
    import zarr

    zarr.config.set({"async.concurrency": REMOTE_CONCURRENCY})
    array = zarr.open_array(f"{url.rstrip('/')}/{level_path}", mode="r")
    blocks = tuple(
        min(size, chunk * _BLOCK_CHUNKS.get(d, 1))
        for d, size, chunk in zip(dims, array.shape, array.chunks, strict=True)
    )
    return da.from_zarr(array, chunks=blocks)


def count_levels(path: str | Path) -> int:
    """Number of resolution levels in an OME-Zarr image pyramid.

    Parameters
    ----------
    path : str or pathlib.Path
        Local path or URL of the ``.ome.zarr`` store.

    Returns
    -------
    int
        How many levels there are; valid levels are 0 to this number minus 1.
    """
    return len(nz.from_ngff_zarr(str(path)).images)


def write_ome_zarr(
    volume: Volume,
    path: str | Path,
    scale_factors: list[int] | None = None,
    labels: bool = False,
    version: str = OME_ZARR_VERSION,
) -> None:
    """Write a volume as OME-Zarr with a multiscale pyramid.

    Parameters
    ----------
    volume : Volume
        Data and metadata to write.
    path : str or pathlib.Path
        Destination ``.ome.zarr`` path. It must not already exist.
    scale_factors : list of int, optional
        Downsampling factor of each extra pyramid level relative to full
        resolution, e.g. ``[2, 4]``. By default one level per halving until
        the image is small.
    labels : bool
        Set to True for segmentations, so downsampling keeps label values
        rather than averaging them into values that are not labels.
    version : str
        OME-Zarr version to write. The default, ``"0.4"`` (Zarr v2), opens in
        Fiji; ``"0.5"`` (Zarr v3) suits newer tools only.
    """
    path = Path(path)
    if path.exists():
        raise FileExistsError(f"{path} already exists; refusing to overwrite it")
    image = nz.to_ngff_image(
        volume.data,
        dims=list(volume.dims),
        scale=volume.voxel_size,
        translation=volume.translation,
        axes_units={d: volume.unit for d in volume.voxel_size},
        name=volume.name,
    )
    method = nz.Methods.ITKWASM_LABEL_IMAGE if labels else nz.Methods.ITKWASM_GAUSSIAN
    multiscales = nz.to_multiscales(image, scale_factors=scale_factors or [2], method=method)
    nz.to_ngff_zarr(str(path), multiscales, version=version)
