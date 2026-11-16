# Crick Data Challenge 2026: Project 4

[![Tests](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/actions/workflows/tests.yml/badge.svg)](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/actions/workflows/tests.yml)

A repository for work on Project 4 at the Crick Data Challenge 2026.

**New to coding or GitHub? Read [START_HERE.md](START_HERE.md) first.** It
explains, in plain language, how to take part, and how an AI assistant can do
the technical parts for you. The team talks on Slack in `#proj4-ariza`.

## What's in the repository

```text
├── START_HERE.md          plain-language guide for people new to coding or GitHub
├── AGENTS.md              instructions for any AI assistant (CLAUDE.md points here)
├── CHANGELOG.md           what changed
├── ROADMAP.md             what's planned next
├── CITATION.cff           how to cite this work
├── guidance/              the CCP-volumeEM good practice guide, distilled into checklists
├── .agents/skills/        step-by-step procedures for AI assistants
├── src/cdc26_proj4/       the shared Python code: OME-Zarr reading and writing, cropping, measurements
├── fiji/                  Fiji scripts, Groovy with Script Parameters
├── notebooks/             each person's analysis and figures, outputs stripped
├── tests/                 tests of the code (Python and Fiji)
│   └── repository/          the template's checks on the repository itself
├── examples/              how to run it, and test data for Python and Fiji
├── docs/                  the decision log (why each scientific choice was made), installing with conda,
│   └── tool-guides/         and short guides to tools the team uses (ilastik, AI OnDemand, …)
└── .github/               how to contribute (CONTRIBUTING.md) and review (REVIEWING.md),
                           checks that run on GitHub, and maintenance scripts (tools/)
```

The data is never stored here: see [data/README.md](data/README.md).

The Python package, `cdc26_proj4`, holds the code the notebooks and the
command line share. It's small, but shows the patterns the guide recommends:
every function keeps the voxel size, units and position with the data, and
has tests.

| Module | What it does |
| --- | --- |
| `io` | Reads OME-Zarr volumes, from a folder or a WEBKNOSSOS Zarr link, without loading them into memory; writes them as OME-Zarr 0.4, which Fiji opens |
| `crop` | Cuts out a box given in micrometres (or any unit), keeping its position in the original volume |
| `measure` | Measures the volume of each labelled object, in physical units: the measurement example |
| `cli` | The `cdc26-proj4` command, for batch runs, e.g. `cdc26-proj4 measure params.yml` |
| `provenance` | Records the software version, parameters and inputs next to each result |
| `viewer` | Helpers for the [ndv](https://github.com/pyapp-kit/ndv) viewer in Jupyter |
| `wk_export_simple` | Downloads a Webknossos dataset and/or segmentation as tiff or Zarr |
| `wk_quantify` | Runs measurements on Webknossos segmentation |
| `wk_upload_seg` | Uploads local segmentation to webknossos annotation |
| `run_ilastik_inference` | bash script for running Ilastik model on webknossos dataset |

The measurement example (`measure`, `cli` and `examples/`) came with the
project template; replace it with the project's own analysis when there is
some.

## Installation

Everyone uses the same set of packages, listed in
[`pyproject.toml`](pyproject.toml), installed with `pip` into a *virtual
environment*: a folder (`.venv`) holding this project's own Python packages,
so they don't interfere with anything else on your computer. There are no
per-person requirements or conda files. To try a package just for yourself,
`pip install` it into your `.venv`. If a notebook or script others will run
needs it, add it to `pyproject.toml` in a pull request.

**Already use conda?** That works for running the notebooks too: see
[Installing with conda](docs/install-with-conda.md).

You need **Python 3.11 or newer**. Check with `python3 --version`. If you
don't have it, install it from [python.org](https://www.python.org/downloads/);
on NEMO, see [below](#on-nemo).

### On your own computer

```bash
git clone https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza.git
cd CDC26-Proj4-Ariza
python3 -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[notebooks]"
```

Then `jupyter lab` opens Jupyter in your browser. Run
`source .venv/bin/activate` again in each new terminal before using the
project.

**To change the code** (rather than only run notebooks), install the
development tools too, which include everything above:

```bash
python -m pip install -e ".[dev]"
pre-commit install               # checks each commit; blocks commits on main
pytest                           # everything should pass
```

Check it worked:

```bash
cdc26-proj4 --version
```

### On NEMO

Load Python first, and make the `.venv` in your lab's working space rather
than your home directory: the environment and pip's download cache can grow
to several GB (more with deep learning libraries), and home directories have
small quotas. Replace the path below with your own working folder.

```bash
module load Python/3.12.3-GCCcore-13.3.0
cd /path/to/your/working/space
git clone https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza.git
cd CDC26-Proj4-Ariza
export PIP_CACHE_DIR=$PWD/.pip-cache    # keep pip's cache out of your home too
python -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[notebooks]"
```

NEMO's own Jupyter can't see this `.venv` until you register it as a
*kernel* (the Python that runs a notebook's cells). Do this once:

```bash
python -m ipykernel install --user --name cdc26-proj4 --display-name "CDC26 Proj4"
```

To have the view-and-crop notebook save crops straight to your project
storage, add the folder to the kernel when you register it (replace the
path with your own):

```bash
python -m ipykernel install --user --name cdc26-proj4 --display-name "CDC26 Proj4" \
    --env CDC26_PROJ4_CROPS_DIR /path/to/project/storage/crops
```

Running this again replaces the kernel, so you can change the folder later.

Then, in Jupyter on NEMO, choose the **CDC26 Proj4** kernel (*Kernel → Change
Kernel*). If a notebook says `ModuleNotFoundError: No module named
'cdc26_proj4'`, it is using a different kernel.

### Notes

- **Using `uv`?** That's fine, but a `.venv` made by `uv venv` has no `pip` in
  it, so install with `uv pip install -e ".[notebooks]"` instead of
  `python -m pip install`.
- **Prefer conda?** You can use a conda environment instead of a `.venv` to
  run the notebooks: see [Installing with conda](docs/install-with-conda.md).
  Conda provides Python, and `pip` still installs the project's packages, so
  everyone has the same ones. The `.venv` route above is the main one, and
  the one to use if you'll change the code: every package this project uses,
  including deep learning libraries such as PyTorch, installs with `pip`
  (PyTorch's Linux wheels bring their own CUDA, so you only need the GPU
  driver NEMO already has).
- **Deep learning:** when the project's own code needs PyTorch or similar,
  it will go in its own optional group (`.[dl]`), so people who only view
  and crop volumes don't download several GB they don't use. The
  napari-DINOSim plugin already has a group of its own (`.[dinosim]`): see
  its [tool guide](docs/tool-guides/napari-dinosim.md).

More detail is in [CONTRIBUTING.md](.github/CONTRIBUTING.md).

## Quick start

Open a volume from the WEBKNOSSOS server, look through it, and save a cropped
box of it:

1. Copy the **Zarr link** of the dataset layer you want from the team's list.
   The link contains an access token: treat it like a password, and never
   commit it or post it in public.
2. Start Jupyter and open
   [`notebooks/view_and_crop.ipynb`](notebooks/view_and_crop.ipynb):

   ```bash
   jupyter lab notebooks/view_and_crop.ipynb
   ```

3. Run the cells from the top (*Run → Run All Cells*). The notebook asks you
   to paste the link, so it is never saved in the notebook.
4. Zoom and pan the viewer to the region you want, and move it to the slice
   at the centre of the box. Then run the crop cell: the box starts from what
   the viewer shows. Fine-tune it with the sliders, in micrometres, and run
   the last cell to save it as OME-Zarr, in `results/crops/` unless you
   choose another folder (`OUTPUT_DIR` in the parameters cell). The crop
   keeps its voxel size and its position in the original volume.
5. To look at the crop in Fiji, use *Plugins › BigDataViewer ›
   HDF5/N5/Zarr/OME-NGFF Viewer*. The end of the notebook explains this
   step by step, and how to open the crop as an ordinary ImageJ image
   instead.

To try the measurement example on synthetic data instead, see
[`notebooks/README.md`](notebooks/README.md).

## Tool guides

Short guides by team members to other tools used in the project, such as
ilastik on NEMO and napari-DINOSim, are in
[docs/tool-guides/](docs/tool-guides/README.md).
Used a tool and worked out how to get it going? Add a guide there.

## Getting help

Ask on Slack in `#proj4-ariza`. Report problems and suggest work in the
[issue tracker](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/issues).
For general image analysis questions, use the
[image.sc forum](https://forum.image.sc/).

## Contributing

New to coding or GitHub? Start with [START_HERE.md](START_HERE.md). The full
details are in [CONTRIBUTING.md](.github/CONTRIBUTING.md).

## Citation

If you use this work, please cite it using [CITATION.cff](CITATION.cff)
(GitHub's **Cite this repository** button).

This project was set up with the
[CCP-volumeEM project template](https://github.com/ccp-volume-em/vem-project-template).

## Use of AI

Generative AI coding assistants were used in developing this software. All
changes were reviewed by a person before merging, and are covered by the
automated tests.

## Licence

[BSD-3-Clause](LICENSE).
