"""Crop a volume to a box given in physical units.

Bounds are physical positions (e.g. micrometres) rather than voxel indices, so
the same box means the same region at every pyramid level: choose it on a
fast, downsampled level, then cut it from full resolution.

A voxel is kept when its position, the OME-Zarr coordinate of its centre,
lies inside the box: from the start bound up to, but not including, the end.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

from cdc26_proj4.io import Volume

# Length of each OME-Zarr unit name in metres.
_METRES = {
    "angstrom": 1e-10,
    "nanometer": 1e-9,
    "micrometer": 1e-6,
    "millimeter": 1e-3,
    "centimeter": 1e-2,
    "meter": 1.0,
}

# Positions are computed in floating point, so 0.16 / 0.016 can come out as
# 10.000000000000002; snap values this close to a whole voxel onto it.
_TOLERANCE = 1e-6


def convert_length(value: float, from_unit: str, to_unit: str) -> float:
    """Convert a length between OME-Zarr unit names.

    >>> convert_length(1.5, "micrometer", "nanometer")
    1500.0
    """
    for unit in (from_unit, to_unit):
        if unit not in _METRES:
            raise ValueError(f"Unknown length unit {unit!r}; expected one of {sorted(_METRES)}")
    return value * _METRES[from_unit] / _METRES[to_unit]


def _origin(volume: Volume, axis: str) -> float:
    return (volume.translation or {}).get(axis, 0.0)


def physical_extent(volume: Volume, unit: str = "micrometer") -> dict[str, tuple[float, float]]:
    """Positions of the first and last voxel along each spatial axis.

    Parameters
    ----------
    volume : Volume
        The volume to describe.
    unit : str
        Unit of the returned positions, as an OME-Zarr unit name.

    Returns
    -------
    dict of str to (float, float)
        For each spatial axis, the position of its first and last voxel.
    """
    extent = {}
    for axis, size in volume.voxel_size.items():
        n = volume.data.shape[volume.dims.index(axis)]
        first = _origin(volume, axis)
        last = first + (n - 1) * size
        extent[axis] = (
            convert_length(first, volume.unit, unit),
            convert_length(last, volume.unit, unit),
        )
    return extent


def bounds_from_indices(
    volume: Volume, indices: Mapping[str, tuple[float, float]], unit: str = "micrometer"
) -> dict[str, tuple[float, float]]:
    """The physical box between two voxel positions along each axis.

    The inverse of `crop_slices`, for turning what a viewer shows (which it
    gives in voxels) into a box that means the same region at every level.

    Parameters
    ----------
    volume : Volume
        The volume the indices refer to.
    indices : mapping of str to (float, float)
        Start and end along each axis, in voxels, where voxel i is centred at
        i. They can be fractional and in either order.
    unit : str
        Unit of the returned bounds, as an OME-Zarr unit name.

    Returns
    -------
    dict of str to (float, float)
        Start and end position along each axis, in `unit`, kept within the
        first and last voxel of the volume.
    """
    extent = physical_extent(volume, unit)
    bounds = {}
    for axis, ends in indices.items():
        first, last = extent[axis]
        positions = (
            convert_length(_origin(volume, axis) + i * volume.voxel_size[axis], volume.unit, unit)
            for i in sorted(ends)
        )
        bounds[axis] = tuple(min(max(p, first), last) for p in positions)
    return bounds


def crop_slices(
    volume: Volume, bounds: Mapping[str, tuple[float, float]], unit: str = "micrometer"
) -> dict[str, slice]:
    """Voxel index ranges of the voxels inside a physical box.

    Parameters
    ----------
    volume : Volume
        The volume to crop.
    bounds : mapping of str to (float, float)
        Start and end position along each axis to crop, in `unit`. Axes left
        out are kept whole.
    unit : str
        Unit of `bounds`, as an OME-Zarr unit name.

    Returns
    -------
    dict of str to slice
        Index range along each axis in `bounds`.
    """
    slices = {}
    for axis, (start, end) in bounds.items():
        if axis not in volume.voxel_size:
            spatial = list(volume.voxel_size)
            raise ValueError(f"Can't crop axis {axis!r}; spatial axes are {spatial}")
        if end <= start:
            raise ValueError(f"Crop end must be after its start on axis {axis!r}: {start}, {end}")
        size = volume.voxel_size[axis]
        n = volume.data.shape[volume.dims.index(axis)]
        origin = _origin(volume, axis)
        # The first voxel at or after `start`, up to the first at or after `end`.
        first, stop = (
            math.ceil((convert_length(b, unit, volume.unit) - origin) / size - _TOLERANCE)
            for b in (start, end)
        )
        first, stop = max(first, 0), min(stop, n)
        if stop <= first:
            raise ValueError(f"The crop on axis {axis!r} contains no voxels: {start}, {end} {unit}")
        slices[axis] = slice(first, stop)
    return slices


def crop(
    volume: Volume, bounds: Mapping[str, tuple[float, float]], unit: str = "micrometer"
) -> Volume:
    """Cut out the voxels inside a physical box, keeping their position.

    Nothing is loaded: the result is lazy, like the input. Its translation is
    the position of its first voxel, so it stays aligned with the original.

    Parameters
    ----------
    volume : Volume
        The volume to crop.
    bounds : mapping of str to (float, float)
        Start and end position along each axis to crop, in `unit`. A voxel is
        kept if start <= its position < end. Axes left out are kept whole.
    unit : str
        Unit of `bounds`, as an OME-Zarr unit name. Micrometres by default.

    Returns
    -------
    Volume
        The cropped volume, with the same voxel size and unit.
    """
    slices = crop_slices(volume, bounds, unit)
    index = tuple(slices.get(axis, slice(None)) for axis in volume.dims)
    translation = {
        axis: _origin(volume, axis) + (slices[axis].start if axis in slices else 0) * size
        for axis, size in volume.voxel_size.items()
    }
    return Volume(
        data=volume.data[index],
        dims=volume.dims,
        voxel_size=dict(volume.voxel_size),
        unit=volume.unit,
        name=volume.name,
        translation=translation,
    )
