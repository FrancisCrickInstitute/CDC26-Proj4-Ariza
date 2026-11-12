# ilastik

[ilastik](https://www.ilastik.org/) is an interactive machine learning tool
for segmenting and classifying images. You paint a few strokes of each class
(e.g. "mitochondrion" and "background") and it trains a classifier from them,
showing the result live so you can correct it. No programming needed.

## Running it interactively on NEMO

ilastik needs a graphics card (GPU) to draw its 3D views smoothly, so run it
on one of NEMO's GPU nodes, in a desktop session from NEMO OnDemand (a
website that starts sessions on NEMO's compute nodes for you).

Never run ilastik on a **login node** (the machine you reach when you
connect to NEMO with `ssh`). Login nodes are shared by everyone on the
cluster and are only for small jobs like copying files and submitting work;
training a classifier there slows NEMO down for everyone. OnDemand avoids
this: it runs your session on a **compute node** set aside for you.

1. **Request a desktop session on a GPU node in OnDemand**, choosing the
   `ga100` partition (the nodes with NVIDIA A100 GPUs). The Crick's
   [OnDemand guide](https://wiki.thecrick.org/display/HPCuserwiki/OnDemand)
   (Crick sign-in needed) shows how. ilastik won't display properly on a
   node without a GPU. When the session is ready, open it.
2. **Open a terminal** in that desktop. It's already running on the GPU
   node, so there's nothing else to request. Load the two modules (`ml` is
   short for `module load`):

   ```bash
   ml purge
   ml VirtualGL
   ml ilastik
   ```

   `ml purge` first unloads anything loaded earlier, so it can't clash.

   VirtualGL lets programs in a remote desktop use the node's GPU for 3D
   graphics.
3. **Start ilastik through VirtualGL:**

   ```bash
   vglrun run_ilastik.sh
   ```

   `vglrun` hands ilastik's 3D drawing to the GPU. Without it, the 3D view
   may be very slow or fail to show.

To see which ilastik versions NEMO has, run `ml spider ilastik`. The
features below depend on the version, so check it (*Help → About*) before
relying on them.

When you've finished, close ilastik and end the session in OnDemand rather
than leaving it open: GPU nodes are scarce, and an idle session keeps one from
everyone else.

Once your classifier is trained, apply it to all your volumes without the
window: see [ilastik-headless.md](ilastik-headless.md).

## Things to know

- **OME-Zarr input (ilastik 1.4.1 and later).** Use *Add New… → Add
  multiscale dataset* and paste a path or URL; it must contain `.zarr`.
  ilastik lists the pyramid's levels (scales) and you choose which one to
  work on. Training on a downsampled level is much faster, and often good
  enough to try ideas. See [Loading multiscale
  data](https://www.ilastik.org/documentation/basics/dataselection).
- **OME-Zarr version 0.4 only.** ilastik can't open OME-Zarr 0.5 (stores
  with a `zarr.json` file instead of `.zattrs`). Crops saved by this
  project's `view_and_crop.ipynb` notebook are 0.4, so they open.
- **If ilastik finds nothing at a `.zarr` path**, some tools nest the image
  one folder down: try the subfolders inside it.
- **WEBKNOSSOS Zarr links** may work as URLs, but they carry an access
  token: anything you type into ilastik is saved in the project (`.ilp`)
  file, so never commit or share that file. They're also slow (every small
  chunk is a separate download). Prefer working on a saved crop or the
  TIFF stacks on NEMO. *(Not yet tried by the team: update this if you do.)*
- **OME-Zarr export.** From the window, ilastik 1.4.1 and later can
  export results as OME-Zarr, and 1.4.2 and later as *multi-scale
  OME-Zarr*. When the input was OME-Zarr, the export keeps its voxel size
  and matches its scale levels, so results line up with the original
  volume in other tools. See
  [Exporting](https://www.ilastik.org/documentation/basics/export).
- **Project files store paths, not data.** If you move or rename the input
  files, ilastik asks you to find them again. Keep `.ilp` files, and the
  data, on NEMO project storage, not in this repository. NEMO's storage can
  be reached as both `/nemo/...` and `/camp/...` (two names for the same
  place): pick one and use it throughout, so paths in shared projects
  match.

## Learning it

Start with Pixel Classification: it's the workflow most others build on.

- [ilastik documentation](https://www.ilastik.org/documentation/): every
  workflow, each with a step-by-step tutorial and example data.
- [Pixel Classification](https://www.ilastik.org/documentation/pixelclassification/pixelclassification):
  paint labels, train, and export a probability map or segmentation. The
  best place to begin.
- [Autocontext](https://www.ilastik.org/documentation/autocontext/autocontext):
  pixel classification run twice, the second time using the first's output.
  Often better on EM, where texture alone is ambiguous.
- [Object Classification](https://www.ilastik.org/documentation/objects/objects):
  turn a segmentation into objects and classify them by size, shape and
  intensity.
- Questions: the [image.sc forum](https://forum.image.sc/), tag `ilastik`,
  where the developers answer.
