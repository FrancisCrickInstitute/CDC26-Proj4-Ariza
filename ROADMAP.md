# Roadmap

What's left to do, most important first. Finished work moves to
[CHANGELOG.md](CHANGELOG.md). Link each item to its issue.

## Next

- [ ] Protect `main` on GitHub with `.github/rulesets/main.json`, requiring
      one approving review. The setup has merged, but `main` isn't
      protected yet.
- [ ] Data access: `read_ome_zarr` reads WEBKNOSSOS Zarr links, but there is
      no reader for the TIFF stacks on NEMO yet, no dataset catalogue in
      `data/`, and `data/README.md` doesn't describe either source.
- [ ] Confirm the crop edge rule in [docs/decisions.md](docs/decisions.md)
      (keep voxels whose centre lies inside the box).
- [ ] Try `notebooks/view_and_crop.ipynb` in Jupyter on NEMO: the ndv viewer
      draws on the server, which may be slow without a GPU. If it is,
      consider vizarr, which draws in the browser.
- [ ] Saving a crop that is one voxel thick along any axis fails while
      making its pyramid ("The overlapping depth 2 is larger than your array
      1"). `write_ome_zarr` should skip downsampling along such axes, or warn.
- [ ] Show segmentation layers in the notebook with a label colour map:
      `uint32` label IDs look almost black in grey.
- [ ] Keep access tokens out of git: a git-ignored `.env` with a committed
      `.env.example`, and a secret check (gitleaks) before each commit as
      well as on GitHub.
- [ ] Workstreams: one folder per question under `notebooks/`, each with a
      README naming the question, the people and the status.
- [ ] Issue forms for a biological question and for asking for help, labels
      (`needs-biology-input`, `needs-coding-help`, `good-first-task`), and a
      project board for who's doing what.
- [ ] Turn off the wiki and Discussions, so everything lives in the
      repository, the issues and Slack.

## Later

- [ ] When the first deep learning model is needed (the survey of
      pretrained models is [#6](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/issues/6)): an optional `dl` group in
      `pyproject.toml` (PyTorch from pip), CPU-only PyTorch in CI, and GPU
      tests marked `gpu`. See *Project-specific notes* in AGENTS.md.
- [ ] Fill in the team's names in `CITATION.cff` ([#3](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/issues/3)).
- [ ] Replace the example code, notebook and Fiji script with the project's
      own once there is some.
