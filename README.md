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
├── src/cdc26_ariza/       the shared Python code: reading data, measurements
├── fiji/                  Fiji scripts, Groovy with Script Parameters
├── notebooks/             each person's analysis and figures, outputs stripped
├── tests/                 tests of the code (Python and Fiji)
│   └── repository/          the template's checks on the repository itself
├── examples/              how to run it, and test data for Python and Fiji
├── docs/                  the decision log: why each scientific choice was made
└── .github/               how to contribute (CONTRIBUTING.md) and review (REVIEWING.md),
                           checks that run on GitHub, and maintenance scripts (tools/)
```

The data is never stored here: see [data/README.md](data/README.md).

The example package measures the physical volume of labelled objects in a
segmented OME-Zarr volume. It's deliberately small, but shows the patterns the
guide recommends. Adapt it, or delete it once the project has its own code.

## Installation

You need Python 3.11 or newer. Use a virtual environment, so this project's
packages don't interfere with others:

```bash
git clone https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza.git
cd CDC26-Proj4-Ariza
python -m venv .venv
source .venv/bin/activate        # Windows: .venv\Scripts\activate
python -m pip install -e ".[dev]"
pre-commit install
```

Check it worked:

```bash
cdc26-ariza --version
```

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
4. Move the sliders to choose a box, in micrometres, and run the last cell to
   save it to `results/crops/` as OME-Zarr. The crop keeps its voxel size and
   its position in the original volume.

To try the measurement example on synthetic data instead, see
[`notebooks/README.md`](notebooks/README.md).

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
