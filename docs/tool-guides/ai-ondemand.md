# AI OnDemand

*Stub: fill this in once someone on the team has used it.*

[AI OnDemand (AIoD)](https://franciscrickinstitute.github.io/aiod_docs/) is
the Crick's framework for running pretrained segmentation models (such as
Segment Anything, Cellpose and MitoNet: see the [list of available
models](https://franciscrickinstitute.github.io/aiod_docs/sections/model_registry/models/))
on large volumes. You choose the data, model and
parameters in a napari plugin, and it runs the work on NEMO for you. Crick
users have access with no extra setup.

## Using it

For now, follow the official documentation:

- [Getting started](https://franciscrickinstitute.github.io/aiod_docs/sections/getting_started)
- [Your first segmentation (napari)](https://franciscrickinstitute.github.io/aiod_docs/sections/getting_started/first_segmentation/):
  the beginner tutorial, from nothing installed to a first result
- [The napari plugin](https://franciscrickinstitute.github.io/aiod_docs/sections/front_ends/napari_plugin):
  installing it, and choosing the `crick` profile to run on NEMO
- [Running inference](https://franciscrickinstitute.github.io/aiod_docs/sections/front_ends/napari_plugin/inference)

## To add

- How the team ran it on NEMO, step by step, and which models worked on our
  data.
- File formats it reads and writes, and whether OME-Zarr works.
- Where results end up, and how to open them alongside the original volume.
