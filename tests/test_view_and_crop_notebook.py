"""The view-and-crop notebook runs from top to bottom and saves the right box.

It runs on the synthetic example volume instead of a WEBKNOSSOS link, so the
test needs no network or token, and with the viewer off, since the test
machines have no display.
"""

import importlib.util
from pathlib import Path

import numpy as np
import pytest

from cdc26_proj4.io import read_ome_zarr

nbformat = pytest.importorskip("nbformat")
nbclient = pytest.importorskip("nbclient")
pytest.importorskip("ipywidgets")

ROOT = Path(__file__).resolve().parent.parent
NOTEBOOK = ROOT / "notebooks" / "view_and_crop.ipynb"

_spec = importlib.util.spec_from_file_location(
    "make_example_data", ROOT / "examples" / "make_example_data.py"
)
example = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(example)


def run_notebook(tmp_path, extra_params=""):
    """Run the notebook on the example labels, cropping object 1, viewer off."""
    example.main(tmp_path)
    nb = nbformat.read(NOTEBOOK, as_version=4)
    params = next(c for c in nb.cells if c.cell_type == "code" and "URL = None" in c.source)
    # Object 1 fills voxels z 4-11, y 10-29, x 10-29. With 16 nm slices and
    # 8 nm pixels, that's z from 0.064 to 0.192 µm and y, x from 0.08 to 0.24 µm.
    params.source += f"""
URL = {str(tmp_path / "example_labels.ome.zarr")!r}
CROP = {{"z": (0.064, 0.192), "y": (0.08, 0.24), "x": (0.08, 0.24)}}
IS_LABELS = True
SHOW_VIEWER = False
{extra_params}
"""
    nbclient.NotebookClient(
        nb, timeout=300, kernel_name="python3", resources={"metadata": {"path": NOTEBOOK.parent}}
    ).execute()


def test_view_and_crop_notebook_saves_object_1(tmp_path):
    output = tmp_path / "chosen folder" / "object1.ome.zarr"
    run_notebook(tmp_path, f"OUTPUT_DIR = {str(output.parent)!r}\nOUTPUT_NAME = 'object1.ome.zarr'")

    saved = read_ome_zarr(output)
    data = saved.data.compute()
    assert data.shape == (8, 20, 20)
    assert (data == 1).all()
    assert saved.voxel_size == {"z": 16.0, "y": 8.0, "x": 8.0}
    # The first voxel kept is z 4, y 10, x 10: 4 x 16 = 64 nm and 10 x 8 = 80 nm.
    assert saved.translation == pytest.approx({"z": 64.0, "y": 80.0, "x": 80.0})
    assert np.issubdtype(data.dtype, np.integer)


def test_output_folder_can_come_from_the_environment(tmp_path, monkeypatch):
    # The kernel inherits the test's environment variables.
    monkeypatch.setenv("CDC26_PROJ4_CROPS_DIR", str(tmp_path / "project storage"))
    run_notebook(tmp_path)
    assert read_ome_zarr(tmp_path / "project storage" / "crop.ome.zarr").data.shape == (8, 20, 20)
