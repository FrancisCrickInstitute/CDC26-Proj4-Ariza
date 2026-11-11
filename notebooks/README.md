# Notebooks

Jupyter notebooks for **this project's own analysis**: exploring your data,
trying parameters, and making figures. They use the code in `src/`; they
don't replace it.

| Notebook | What it does |
| --- | --- |
| [`view_and_crop.ipynb`](view_and_crop.ipynb) | Opens a WEBKNOSSOS Zarr link, shows the volume in a viewer, saves a cropped box, and explains how to open the crop in Fiji |
| [`example_measure.ipynb`](example_measure.ipynb) | Measures the example volume and plots the object volumes |

## The measurement example

Make a small synthetic label volume and measure the objects in it, from the
command line:

```bash
python examples/make_example_data.py
cdc26-ariza measure examples/params.yml
```

The first command writes `data/example_labels.ome.zarr`: two box-shaped
objects with 8 × 8 × 16 nm voxels. The second measures them and writes:

- `results/example/object_volumes.csv`: the volume of each object in nm³;
- `results/example/provenance.json`: the software version, parameters and
  inputs that produced it.

Object 1 is 8 × 20 × 20 voxels of 1,024 nm³ each, so its volume should be
3,276,800 nm³. `example_measure.ipynb` does the same in a notebook.

## Run them

Install the project with its notebook packages, as described in the
[main README](../README.md#installation), then start Jupyter:

```bash
source .venv/bin/activate
jupyter lab
```

On NEMO, register the `.venv` as a Jupyter kernel once and choose it in each
notebook: see [On NEMO](../README.md#on-nemo).

## Good habits

- **Parameters at the top.** Put paths and settings in the first code cell,
  so it's clear what to change, and never hard-code paths to your own
  computer further down.
- **Run top to bottom before committing:** *Kernel → Restart Kernel and Run
  All Cells*. A notebook that only works when cells are run in a particular
  order can't be reproduced.
- **Outputs aren't saved in git.** Plots and tables in notebooks can be large
  and may show unpublished data, so a pre-commit hook (nbstripout) removes
  them when you commit, and a test checks none slip through. Save figures you
  want to keep to `results/`.
- **Move reusable code into `src/`.** Once a function is used in more than one
  notebook, or other people will run it, move it into the package with a
  docstring and a test, and import it.
- **Record decisions.** If a notebook leads you to choose a threshold or
  method, add it to [`docs/decisions.md`](../docs/decisions.md).
- **No data in notebooks:** read it from `data/` or your institute's storage.
