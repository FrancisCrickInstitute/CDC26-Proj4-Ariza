# napari-DINOSim

[napari-DINOSim](https://github.com/AAitorG/napari-dinoSim) is a plugin for
[napari](https://napari.org/) (an image viewer written in Python) that
segments an image from a few clicks. You click on one or more examples of
the structure you want, and it marks everything in the image that looks
similar. It needs no training: it compares image patches using DINOv2, a
general-purpose vision model that is already trained. No programming needed.

It gives a *semantic* segmentation: one mask of "this kind of thing", not a
separate label for each object.

**How far this guide has been checked.** With napari-dinosim 0.1.7, napari
0.10.0 and PyTorch 2.15.0 on Python 3.12 (an Apple silicon Mac), the
installation below works and the plugin opens in napari. Nobody on the team
has yet run a segmentation with it, or tried it on NEMO: the notes on both
come from DINOSim's documentation and its code. Update this guide when you
do.

## Installing it

DINOSim has its own optional group, `dinosim`, in this project's
[`pyproject.toml`](../../pyproject.toml). It brings napari and PyTorch (a
deep learning library), about 2 GB, so it isn't installed unless you ask
for it.

First set up the project as in the
[README](../../README.md#installation), then, with the `.venv` active:

```bash
python -c "import sys; print(sys.prefix)"    # should end in .venv
python -m pip install -e ".[notebooks,dinosim]"
```

Using `uv`? Run `uv pip install -e ".[notebooks,dinosim]"` instead. Using
conda as in [Installing with conda](../install-with-conda.md)? Activate
your environment and run the same `python -m pip install` line: `pip`
installs DINOSim there too.

Check it worked:

```bash
python -c "import napari_dinosim, napari, torch; print(napari.__version__, torch.__version__)"
```

## Running it

### On your own computer

1. Start napari from a terminal, with the `.venv` active:

   ```bash
   napari
   ```

2. Drag your image into the napari window. Use a TIFF file (a single
   image or a stack of slices), and keep it small: see
   [Things to know](#things-to-know).
3. Open the plugin: *Plugins → DINOSim Segmentation → DINOSim Widget*. A
   welcome message appears the first time; tick *Don't show this message
   again* if you'd rather it didn't.
4. Wait for the model. The first time, DINOSim downloads the `small`
   DINOv2 model (about 90 MB), then works out a description (an
   *embedding*) of every part of your image. The marker next to *Image to
   segment* is red while there are no embeddings, yellow while they are
   being computed, and a green circle when they're ready.
5. Click on what you want. DINOSim adds a *Points* layer, already selected
   and ready for adding points. Click on one or more examples of the
   structure. A layer called `<image name>_mask` appears and updates each
   time you add or remove a point.
6. Adjust *Segmentation Threshold* (0 to 1, starting at 0.5). A lower
   value keeps only the regions most similar to your clicks.
7. If the result is too coarse or too fine, change *Scale Factor*: higher
   values zoom in for finer detail. The embeddings are then computed again.
   You can also choose a larger model under *Model Size* and click *Load
   Model*: larger models can do better, but are slower, need more memory
   and are a bigger download (several GB for `giant`).
8. Save the mask: select the `_mask` layer, then *File → Save Selected
   Layers…*, and give the file a name ending in `.tif`. Save it with your
   data on project storage, never in this repository.

### On NEMO

*Not yet tried by the team: update this when you do.*

napari is a desktop program, and DINOSim is much faster with a graphics
card (GPU), so use a desktop session on a GPU node from NEMO OnDemand, as
for ilastik: follow steps 1 and 2 of
[Running it interactively on NEMO](ilastik.md#running-it-interactively-on-nemo).
Never run napari on a login node, which everyone shares.

In the session's terminal, go to your copy of this repository in your lab's
working space, set up as in the README's
[On NEMO](../../README.md#on-nemo) section, and install DINOSim once:

```bash
ml purge
ml Python/3.12.3-GCCcore-13.3.0
cd /path/to/your/working/space/CDC26-Proj4-Ariza
source .venv/bin/activate
export PIP_CACHE_DIR=$PWD/.pip-cache
python -m pip install -e ".[notebooks,dinosim]"
```

Then, each time:

```bash
ml purge
ml Python/3.12.3-GCCcore-13.3.0
ml VirtualGL
cd /path/to/your/working/space/CDC26-Proj4-Ariza
source .venv/bin/activate
export TORCH_HOME=/path/to/your/working/space/torch-cache
vglrun napari
```

`TORCH_HOME` is where PyTorch keeps downloaded models. Without it they go
in your home directory (`~/.cache/torch`), which has a small quota.
`vglrun` (from VirtualGL) lets napari draw with the node's GPU, as it does
for ilastik.

If the model won't download in the session, the node may not reach the
internet. Fetch the model once from a login node (a small download, which
is what login nodes are for), with the same `.venv` active and the same
`TORCH_HOME`, using the command under *The model fails to load* below.

When you've finished, close napari and end the session in OnDemand: GPU
nodes are scarce.

## Things to know

- **Work on a crop, not a whole volume.** DINOSim loads the whole image
  into memory and computes embeddings for every slice before you can
  click, so a full volume will take a very long time or run out of memory.
  Start with a single slice or a small crop, and work up.
- **3D stacks are segmented slice by slice.** A stack opens with a slider,
  and your clicks on any slice count as examples for all of them. Nothing
  links one slice to the next.
- **Use TIFF, not a multiscale OME-Zarr.** napari needs another plugin
  ([napari-ome-zarr](https://github.com/ome/napari-ome-zarr), not in the
  `dinosim` group) to open OME-Zarr at all. With it, the crops saved by
  this project's `view_and_crop.ipynb` open as a pyramid of resolutions,
  and DINOSim 0.1.7 then reads the smallest one, so its mask doesn't match
  the image you see. *(Found by checking how DINOSim reads such a layer,
  not by running a segmentation.)*
- **The mask loses the voxel size.** The `_mask` layer is in pixels, with
  values 0 and 255, and carries no voxel size, units or position. Record
  those from the image it came from before measuring anything, and keep
  the image and mask together.
- **Write down what you did.** The result depends on where you clicked,
  the threshold, the scale factor and the model size. *Save Reference*
  stores your clicks (as a `.pt` file) so the same ones can be applied to
  another image with *Load Reference*. Keep `.pt` files on project
  storage: git ignores them here. If a DINOSim mask feeds into a result,
  add the settings to [docs/decisions.md](../decisions.md).
- **Save the embeddings for a big image.** *Save Embeddings* writes them
  to a `.pt` file, and *Load Embeddings* reads them back, so you don't
  wait again next time. They are large files.
- **The model fails to load** (the *Load Model* button never finishes, or
  the terminal shows `HTTP Error 403: rate limit exceeded`). Before
  downloading, PyTorch asks GitHub a question that GitHub only answers a
  limited number of times an hour for each network, and a shared network
  like the Crick's can use that up. Fetch the model once from a terminal
  instead, skipping that question, then start napari again:

  ```bash
  python -c "import torch; torch.hub.load('facebookresearch/dinov2', 'dinov2_vits14_reg', skip_validation=True)"
  ```

  For another model size, replace the `s` in `vits14` with `b` (base), `l`
  (large) or `g` (giant).
- **GPU.** DINOSim uses an NVIDIA GPU if there is one, the GPU in an Apple
  silicon Mac otherwise, and falls back to the processor (slower). The
  *GPU Status* box in the plugin shows which.
- **SAM2 post-processing** (turning the mask into separate objects) is an
  optional extra that DINOSim marks as experimental. It isn't installed by
  the `dinosim` group; see
  [DINOSim's documentation](https://github.com/AAitorG/napari-dinoSim/blob/main/docs/plugin_documentation.md)
  if you need it.

## Learning it

- [Plugin documentation](https://github.com/AAitorG/napari-dinoSim/blob/main/docs/plugin_documentation.md):
  every control in the widget, and the workflow step by step.
- [Example notebook](https://github.com/AAitorG/napari-dinoSim/blob/main/src/DINOSim_example.ipynb):
  using DINOSim from Python instead of the napari window, on a public EM
  dataset. A starting point for running it over many images.
- [napari's getting started guide](https://napari.org/stable/tutorials/start_index.html):
  the viewer itself, layers, and adding points.
- The paper: González-Marfil, Gómez-de-Mariscal and Arganda-Carreras,
  *DINOSim: Training-Free Semantic Segmentation on Microscopy Images*,
  Microscopy Research and Technique (2026),
  [doi:10.1002/jemt.70194](https://doi.org/10.1002/jemt.70194). Cite it if
  you use DINOSim in your results.
- Questions: the [image.sc forum](https://forum.image.sc/), or
  [DINOSim's issue tracker](https://github.com/AAitorG/napari-dinoSim/issues)
  for bugs.
