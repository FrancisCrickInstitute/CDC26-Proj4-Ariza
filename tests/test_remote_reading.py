"""Reading OME-Zarr over HTTP from a server like WEBKNOSSOS.

WEBKNOSSOS serves small, uncompressed chunks and ignores HTTP range requests
(it always sends the whole file). A reader that asks for part of a chunk
then fails with "Range request not supported", so these tests serve a
volume the same way from a local server and check it reads correctly.
"""

import functools
import threading
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import numpy as np
import pytest

from cdc26_proj4.crop import crop
from cdc26_proj4.io import count_levels, read_ome_zarr

zarr = pytest.importorskip("zarr")

SHAPE = (1, 64, 48, 40)  # c, x, y, z, as WEBKNOSSOS orders them
CHUNKS = (1, 16, 16, 16)
VOXEL = {"x": 650.0, "y": 650.0, "z": 650.0}  # nanometres


def _write_webknossos_like(root):
    """A two-level OME-Zarr v0.4 group like a WEBKNOSSOS Zarr link serves."""
    data = np.arange(np.prod(SHAPE), dtype=np.uint16).reshape(SHAPE)
    group = zarr.open_group(root, mode="w", zarr_format=2)
    datasets = []
    for path, factor in [("1", 1), ("2-2-2", 2)]:
        level_data = data[:, ::factor, ::factor, ::factor]
        array = group.create_array(
            path, shape=level_data.shape, chunks=CHUNKS, dtype=data.dtype,
            compressors=None, order="F", chunk_key_encoding={"name": "v2", "separator": "."},
        )  # fmt: skip
        array[...] = level_data
        scale = [1.0] + [VOXEL[a] * factor for a in "xyz"]
        transform = [{"type": "scale", "scale": scale}]
        datasets.append({"path": path, "coordinateTransformations": transform})
    axes = [{"name": "c", "type": "channel"}] + [
        {"name": a, "type": "space", "unit": "nanometer"} for a in "xyz"
    ]
    group.attrs["multiscales"] = [
        {"version": "0.4", "name": "color", "axes": axes, "datasets": datasets}
    ]
    return data


class _NoRangeHandler(SimpleHTTPRequestHandler):
    """Serves files whole, like WEBKNOSSOS, and records any range requests."""

    range_requests: list[str] = []

    def do_GET(self):
        if "Range" in self.headers:
            self.range_requests.append(self.path)
        super().do_GET()

    def log_message(self, *args):
        pass


@pytest.fixture
def server(tmp_path):
    data = _write_webknossos_like(tmp_path / "color")
    _NoRangeHandler.range_requests = []
    handler = functools.partial(_NoRangeHandler, directory=str(tmp_path))
    httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{httpd.server_address[1]}/color/", data
    httpd.shutdown()


def test_reads_metadata_and_levels(server):
    url, _ = server
    assert count_levels(url) == 2
    volume = read_ome_zarr(url)
    assert volume.dims == ("c", "x", "y", "z")
    assert volume.data.shape == SHAPE
    assert volume.voxel_size == VOXEL
    assert volume.unit == "nanometer"
    assert read_ome_zarr(url, level=1).voxel_size == {"x": 1300.0, "y": 1300.0, "z": 1300.0}


def test_reads_a_slice_through_the_middle_of_chunks(server):
    # z = 20 is in the middle of a 16-slice chunk: a reader that asks for
    # only that part of the chunk is refused by WEBKNOSSOS.
    url, data = server
    volume = read_ome_zarr(url)
    np.testing.assert_array_equal(np.asarray(volume.data[0, :, :, 20]), data[0, :, :, 20])
    assert _NoRangeHandler.range_requests == []


def test_crop_not_aligned_to_chunks(server):
    # x from 6.5 to 13 µm keeps the voxels at 6.5, 7.15, ..., 12.35 µm, which
    # are x indices 10 to 19 (6.5 / 0.65 = 10; 13 / 0.65 = 20): across a
    # chunk boundary at 16. y and z likewise.
    url, data = server
    cropped = crop(read_ome_zarr(url), {"x": (6.5, 13.0), "y": (1.3, 3.25), "z": (9.75, 11.05)})
    np.testing.assert_array_equal(np.asarray(cropped.data), data[:, 10:20, 2:5, 15:17])
    assert _NoRangeHandler.range_requests == []


def test_reads_level_1(server):
    url, data = server
    level1 = read_ome_zarr(url, level=1)
    np.testing.assert_array_equal(np.asarray(level1.data), data[:, ::2, ::2, ::2])
