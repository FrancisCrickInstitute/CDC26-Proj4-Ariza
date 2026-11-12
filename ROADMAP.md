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
- [ ] Decide how to run headless ilastik over the whole dataset: Nextflow
      or AI OnDemand (can it run a trained ilastik project?). Until then,
      the batch job in
      [docs/tool-guides/ilastik-headless.md](docs/tool-guides/ilastik-headless.md),
      which nobody has tried on NEMO yet.
- [ ] Try napari-DINOSim on a crop of our data, on a laptop and in a GPU
      desktop session on NEMO, and update
      [docs/tool-guides/napari-dinosim.md](docs/tool-guides/napari-dinosim.md),
      which so far only has the installation checked. If it's useful on
      OME-Zarr crops, work out how to open one resolution level in napari.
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
- [ ] If the viewer freezes again, or to remove the workaround in
      `cdc26_proj4.viewer.keep_on_main_thread` (from
      [#14](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/14)),
      report the bug upstream to `jupyter_rfb` (and `rendercanvas`). Not
      reported yet. What we found, with JupyterLab 4.6.6, ipykernel 7.4.0,
      jupyter_rfb 1.0.2, rendercanvas 3.0.0, pygfx 0.17.0 and ndv 0.5.0:
      - JupyterLab sends widget messages to a kernel subshell, its own
        thread, by default (setting `commsOverSubshells`, default
        `perCommTarget`).
      - `jupyter_rfb` schedules a draw on whichever event loop receives the
        frame confirmation (`_rfb_schedule_maybe_draw` uses
        `asyncio.get_running_loop()`), so it sometimes draws on the subshell
        thread.
      - rendercanvas's scheduler, on the main thread, is then woken with a
        `call_soon` that isn't thread-safe. It sleeps, ignoring mouse events,
        until something else wakes the main loop, such as running a cell.
      - Reproduce by sending the canvas's comm messages (mouse drags and
        `_frame_feedback` updates) with a `subshell_id` in the message
        header: about half of 10-drag runs froze. Sent to the main shell, it
        never froze.
      - Before reporting, check whether newer releases have fixed it; if so,
        drop the workaround and require those versions.
