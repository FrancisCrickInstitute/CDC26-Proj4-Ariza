"""Cropping by physical bounds: expected values are worked out by hand below."""

import numpy as np
import pytest

from cdc26_proj4.crop import (
    bounds_from_indices,
    convert_length,
    crop,
    crop_slices,
    physical_extent,
)
from cdc26_proj4.io import Volume, count_levels, read_ome_zarr, write_ome_zarr


@pytest.fixture
def volume():
    # 10 x 20 x 30 voxels of 500 x 250 x 250 nm, the first slice at z = 1 µm.
    # Voxel positions: z = 1.0, 1.5, 2.0, ... µm; y and x = 0, 0.25, 0.5, ... µm.
    data = np.arange(10 * 20 * 30, dtype=np.uint16).reshape(10, 20, 30)
    return Volume(
        data,
        ("z", "y", "x"),
        {"z": 500.0, "y": 250.0, "x": 250.0},
        unit="nanometer",
        translation={"z": 1000.0, "y": 0.0, "x": 0.0},
    )


def test_convert_length():
    assert convert_length(2.5, "micrometer", "nanometer") == pytest.approx(2500)
    assert convert_length(16, "nanometer", "micrometer") == pytest.approx(0.016)
    with pytest.raises(ValueError, match="Unknown length unit"):
        convert_length(1, "furlong", "nanometer")


def test_physical_extent(volume):
    # z: first voxel at 1.0 µm, last at 1.0 + 9 x 0.5 = 5.5 µm.
    # y: 0 to 19 x 0.25 = 4.75 µm; x: 0 to 29 x 0.25 = 7.25 µm.
    extent = physical_extent(volume)
    assert extent["z"] == pytest.approx((1.0, 5.5))
    assert extent["y"] == pytest.approx((0.0, 4.75))
    assert extent["x"] == pytest.approx((0.0, 7.25))


def test_crop_keeps_voxels_from_start_up_to_end(volume):
    # z in [2.0, 3.0) µm keeps the voxels at 2.0 and 2.5 µm: indices 2 and 3.
    # y in [0.5, 1.0) µm keeps the voxels at 0.5 and 0.75 µm: indices 2 and 3.
    # x isn't given, so it is kept whole.
    cropped = crop(volume, {"z": (2.0, 3.0), "y": (0.5, 1.0)})
    np.testing.assert_array_equal(cropped.data, volume.data[2:4, 2:4, :])
    assert cropped.voxel_size == volume.voxel_size
    assert cropped.unit == "nanometer"
    # The first kept voxel is at z = 2.0 µm and y = 0.5 µm.
    assert cropped.translation == pytest.approx({"z": 2000.0, "y": 500.0, "x": 0.0})


def test_bounds_from_indices(volume):
    # z voxels 2 to 4.5 are at 1.0 + 2 x 0.5 = 2.0 and 1.0 + 4.5 x 0.5 = 3.25 µm.
    # x is given end first: voxels 3 and 1.5 are at 0.75 and 0.375 µm.
    bounds = bounds_from_indices(volume, {"z": (2, 4.5), "x": (3, 1.5)})
    assert bounds == {"z": pytest.approx((2.0, 3.25)), "x": pytest.approx((0.375, 0.75))}
    # In nanometres, the same z box is 2000 to 3250 nm.
    assert bounds_from_indices(volume, {"z": (2, 4.5)}, "nanometer")["z"] == pytest.approx(
        (2000, 3250)
    )


def test_bounds_from_indices_stay_inside_the_volume(volume):
    # y has 20 voxels, from 0 to 4.75 µm: -3 and 40 are clipped to those.
    assert bounds_from_indices(volume, {"y": (-3, 40)})["y"] == pytest.approx((0.0, 4.75))


def test_bounds_on_a_voxel_boundary_despite_rounding():
    # 0.16 µm is exactly voxel 10 of 16 nm, though 0.16e-6 / 1e-9 isn't exactly
    # 160 in floating point. [0.16, 0.32) µm keeps voxels 10 to 19.
    vol = Volume(np.zeros((1, 1, 64)), ("z", "y", "x"), {"z": 16.0, "y": 16.0, "x": 16.0})
    assert crop_slices(vol, {"x": (0.16, 0.32)})["x"] == slice(10, 20)


def test_bounds_outside_the_volume_are_clipped(volume):
    assert crop_slices(volume, {"z": (-100, 100)})["z"] == slice(0, 10)


def test_crop_with_no_voxels_is_an_error(volume):
    # The volume starts at z = 1 µm, so nothing lies in [0.1, 0.2) µm.
    with pytest.raises(ValueError, match="contains no voxels"):
        crop(volume, {"z": (0.1, 0.2)})
    with pytest.raises(ValueError, match="end must be after its start"):
        crop(volume, {"z": (3.0, 2.0)})
    with pytest.raises(ValueError, match="Can't crop axis"):
        crop(volume, {"c": (0, 1)})


def test_crop_works_by_axis_name_in_any_order():
    # WEBKNOSSOS stores axes as c, x, y, z. 1 µm voxels; x in [2, 5) keeps 2, 3, 4.
    data = np.arange(2 * 8 * 6 * 4).reshape(2, 8, 6, 4)
    vol = Volume(data, ("c", "x", "y", "z"), {"x": 1.0, "y": 1.0, "z": 1.0}, unit="micrometer")
    cropped = crop(vol, {"x": (2, 5)})
    np.testing.assert_array_equal(cropped.data, data[:, 2:5, :, :])


def test_cropped_volume_round_trips_with_its_position(volume, tmp_path):
    path = tmp_path / "crop.ome.zarr"
    write_ome_zarr(crop(volume, {"z": (2.0, 3.0), "y": (0.5, 1.0)}), path, scale_factors=[2])
    assert count_levels(path) == 2
    back = read_ome_zarr(path)
    np.testing.assert_array_equal(back.data.compute(), volume.data[2:4, 2:4, :])
    assert back.voxel_size == {"z": 500.0, "y": 250.0, "x": 250.0}
    assert back.translation == pytest.approx({"z": 2000.0, "y": 500.0, "x": 0.0})
