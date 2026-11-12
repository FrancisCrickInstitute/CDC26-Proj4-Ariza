# Changelog

All notable changes to this project are documented here.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project follows [Semantic Versioning](https://semver.org/).
Sections: Added, Changed, Deprecated, Removed, Fixed, Security, and
Development (tests, CI and developer docs).

## [Unreleased]

### Added

- A tool guide for [napari-DINOSim](https://github.com/AAitorG/napari-dinoSim),
  a napari plugin that segments from a few clicks with no training, and a
  new optional group to install it with napari and PyTorch:
  `python -m pip install -e ".[notebooks,dinosim]"`. The installation is
  checked; nobody has run a segmentation with it or tried it on NEMO yet
  ([#26](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/26)).
- `docs/tool-guides/`: short guides to tools the team uses, written by team
  members. The first are ilastik on NEMO, interactively (a GPU desktop
  session from NEMO OnDemand, VirtualGL, OME-Zarr input and export,
  beginner tutorials) and headless (a Slurm batch job applying a trained
  classifier to many volumes), with a stub for AI OnDemand that points to
  its documentation
  ([#24](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/24)).
- The view-and-crop notebook can save crops to any folder, for example
  project storage on NEMO: set `OUTPUT_DIR`, or the environment variable
  `CDC26_PROJ4_CROPS_DIR` (which the README shows how to set once in the
  NEMO Jupyter kernel). `OUTPUT_NAME` names the crop. These replace
  `OUTPUT`; the default is still `results/crops/crop.ome.zarr`
  ([#22](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/22)).
- The project, set up from the
  [CCP-volumeEM project template](https://github.com/ccp-volume-em/vem-project-template):
  the example `cdc26-proj4` package (OME-Zarr reading, object volumes, a
  command-line tool), an example Fiji script, an example notebook, and
  guidance for people new to coding and GitHub
  ([#1](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/1)).
- `notebooks/view_and_crop.ipynb`: opens a WEBKNOSSOS Zarr link (pasted when
  run, never saved), shows the volume in the ndv viewer (opening on the middle
  slice, with contrast from percentiles so empty edges and very bright voxels
  don't leave it black), and saves a box
  chosen in micrometres as OME-Zarr. It replaces the README's Quick start;
  the measurement example moved to `notebooks/README.md`
  ([#4](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/4),
  [#8](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/8)).
- `cdc26_proj4.crop`: crop a volume to a box in physical units, keeping its
  position. `Volume` now has a `translation`, read from and written to
  OME-Zarr, and `count_levels` gives the number of pyramid levels
  ([#4](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/4)).
- Reading OME-Zarr over https (the `ngff-zarr[remote]` extra), and `ndv` and
  `ipywidgets` in the `notebooks` and `test` extras ([#4](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/4)).
- WEBKNOSSOS Zarr links now read reliably and much faster: voxels come from
  `zarr` and `fsspec[http]`, which fetch whole chunks many at a time, since
  WEBKNOSSOS refuses requests for part of a chunk ("Range request not
  supported"). `read_pyramid` opens every level from one metadata read, and
  the view-and-crop notebook browses a whole level loaded into memory, so
  moving around needs no network
  ([#10](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/10)).

### Fixed

- The view-and-crop notebook's viewer no longer stops responding to pan and
  zoom after a few seconds in JupyterLab 4.4 and later. JupyterLab handles
  widget messages on a separate kernel thread (a subshell), so the viewer
  sometimes drew there and its draw scheduler was never woken.
  `cdc26_proj4.viewer.keep_on_main_thread` moves that work back to the main
  thread
  ([#14](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/14)).
  This works around a bug in `jupyter_rfb`/`rendercanvas`, not yet reported
  upstream; the ROADMAP has the details. Without the fix, setting
  JupyterLab's *Kernel Comms over subshells* to *Disabled* also stops it.
- Saved crops, and other volumes written with `write_ome_zarr`, open in Fiji:
  they are now written as OME-Zarr 0.4 (Zarr v2) rather than 0.5 (Zarr v3),
  which Fiji's importer reported as "No container exists". `version="0.5"`
  still writes the newer format
  ([#12](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/12)).

### Changed

- **Breaking:** the package is renamed after the project rather than one
  lead: `cdc26_ariza` → `cdc26_proj4` for imports, and `cdc26-ariza` →
  `cdc26-proj4` for installing and the command. Existing environments need
  `pip uninstall cdc26-ariza` and the project installed again; on NEMO,
  register the Jupyter kernel again. The repository name is unchanged
  ([#20](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/20)).
- The view-and-crop notebook starts the crop box from what the viewer shows:
  the x and y on screen, and a z range centred on the current slice. Browse
  to the region in the full view, then fine-tune the box with the sliders.
  `cdc26_proj4.crop.bounds_from_indices` turns voxel positions into a
  physical box for this
  ([#13](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/13)).
- Installation instructions: separate routes for running notebooks, changing
  the code, and NEMO (Python module, keeping the `.venv` out of the home
  directory, registering it as a Jupyter kernel), and why the project uses
  `pip` and a `.venv` rather than conda. `ipykernel` is now in the
  `notebooks` extra, for registering the kernel
  ([#7](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/7)).

### Development

- `docs/decisions.md`: records that the team is investigating downscaling
  the volumes so pretrained cell models (Cellpose, StarDist) can segment
  germinal centres, based on ReScale4DL
  ([#25](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/25)).
- `CITATION.cff`: Martin Jones added as an author, with affiliation and
  ORCID; the team entry stays until everyone has added themselves (part of
  [#3](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/issues/3),
  [#23](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/23)).
- `docs/install-with-conda.md`: how to install and use the project in a conda
  environment, for people who already use conda. Conda provides Python and
  `pip` installs the packages, so `pyproject.toml` stays the one list of
  packages. The `.venv` route stays the main one, and the one for developers
  ([#21](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/21)).
- README: describe what each module of the `cdc26_proj4` package does, now
  that it reads WEBKNOSSOS links, crops and writes Fiji-readable OME-Zarr as
  well as measuring. The view-and-crop notebook ends with how to open the
  saved crop in Fiji, in BigDataViewer or as an ImageJ image
  ([#18](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/18)).

[Unreleased]: https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/commits/main
