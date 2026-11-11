# Decisions

The scientific and analysis choices made in this project, and why: methods,
thresholds, parameters and their defaults, what is excluded, and how results
are reported. Code shows *what* was done; this page records *why*, so the
reasoning survives for reviewers, for the methods section of a paper, and for
whoever works on the project next.

**When to add an entry:** whenever a choice could change the results. Add it
in the same pull request as the change. Newest first. Don't edit old entries
when you change your mind: add a new one that replaces them, and say so.

**How:** copy the template below. The reasons must be the researchers' own;
an AI assistant can draft the entry but shouldn't invent the reasoning.

<!--
## YYYY-MM-DD: Short title of the decision

- **Decision:** what was chosen.
- **Why:** the evidence or reasoning, e.g. a pilot comparison, a reference,
  advice from a colleague.
- **Alternatives considered:** what else was tried or rejected, and why.
- **Effect on results:** what this changes; whether earlier results need
  re-running.
- **Decided by:** who. **Links:** issue / pull request.
-->

## 2026-11-10: Crop boxes are given in micrometres, and keep voxels by their centre

- **Decision:** the crop in `notebooks/view_and_crop.ipynb` and
  `cdc26_proj4.crop` takes its box in physical units, micrometres by default,
  not voxel indices. A voxel is kept when its position (the OME-Zarr
  coordinate of its centre) is at or after the start of the box and before
  its end. The saved crop records where its first voxel sits in the original
  volume.
- **Why:** physical units mean the same box at every pyramid level, so a box
  chosen on a fast, downsampled level can be cut from full resolution.
  Micrometres because this is X-ray data with much larger fields of view than
  volume EM, so nanometres would give unwieldy numbers. The rule for voxels on
  the edge of the box was picked by the AI assistant as a default, to be
  confirmed: *[team to confirm or change]*.
- **Alternatives considered:** voxel indices (differ between pyramid levels);
  nanometres (the template's default for volume EM); keeping every voxel that
  overlaps the box at all (one extra voxel at each edge).
- **Effect on results:** a crop can differ by one voxel at each edge between
  edge rules. No earlier results depend on it.
- **Decided by:** Martin Jones (units); edge rule pending. **Links:** [#4](https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza/pull/4).
