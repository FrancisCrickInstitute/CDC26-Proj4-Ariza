# ilastik

[ilastik](https://www.ilastik.org/) is an interactive machine learning tool
for segmenting and classifying images. You paint a few strokes of each class
(e.g. "mitochondrion" and "background") and it trains a classifier from them,
showing the result live so you can correct it. No programming needed.

## Running it on NEMO

ilastik needs a graphics card (GPU) to draw its 3D views smoothly, so run it
on one of NEMO's GPU nodes, from a graphical desktop session.

Never run ilastik on a **login node** (the machine you reach when you first
connect to NEMO). Login nodes are shared by everyone on the cluster and are
only for small jobs like copying files and submitting work; training a
classifier there slows NEMO down for everyone. Real work runs on **compute
nodes**, which Slurm (NEMO's job scheduler) hands out on request.

1. **Start a desktop session on a GPU node** in the `ga100` partition (the
   nodes with NVIDIA A100 GPUs). ilastik won't display properly on a node
   without a GPU.
2. **Open a terminal** in that desktop and load the two modules (`ml` is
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

When you've finished, close ilastik and end the desktop session rather than
leaving it open: GPU nodes are scarce, and an idle session keeps one from
everyone else.

## Applying a trained classifier to many volumes

*Not yet tried by the team: update this once someone has.*

Once a classifier is trained, ilastik can apply it without its window
(*headless*), so you can run it as a Slurm batch job: a script you hand to
the scheduler, which runs it on a compute node while you do something else.
This doesn't need a GPU or VirtualGL. Save a script like this in your folder
on project storage (not your home folder), e.g. as `ilastik-batch.sh`:

```bash
#!/usr/bin/env bash
#SBATCH --job-name=ilastik-batch
#SBATCH --partition=ncpu
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=04:00:00
#SBATCH --output=%x-%j.out
set -euo pipefail
ml purge
ml ilastik

# Keep ilastik within what the job asked for (RAM in MB, a bit under --mem,
# since ilastik doesn't always keep exactly to it).
export LAZYFLOW_THREADS=$SLURM_CPUS_PER_TASK
export LAZYFLOW_TOTAL_RAM_MB=28000

run_ilastik.sh --headless \
  --project=MyProject.ilp \
  --export_source="Simple Segmentation" \
  input_volume_1.h5 input_volume_2.h5
```

Then submit it from a NEMO terminal with `sbatch ilastik-batch.sh`. It prints
a job number; its messages go to `ilastik-batch-<job number>.out`.

- **Ask for what the job needs, not a whole node.** After a first run,
  `seff <job number>` shows how much memory and time it really used: size
  the next one from that.
- **Check on it now and then, not constantly.** `squeue --me` lists your
  running jobs. Checking every few minutes, or in a loop, loads the
  scheduler that everyone shares; every 10 minutes is plenty.
- **For many volumes, use one job array** rather than many separate jobs:
  `#SBATCH --array=1-200%10` runs 200 tasks, at most 10 at a time, and each
  task picks its volume using `$SLURM_ARRAY_TASK_ID`.
- The options for choosing what to export, and the output format, are in
  [Headless mode](https://www.ilastik.org/documentation/basics/headless);
  the two `LAZYFLOW_` limits are in [Controlling CPU and RAM
  resources](https://www.ilastik.org/documentation/basics/installation).
  The headless page's list of output formats doesn't include OME-Zarr, so check
  `run_ilastik.sh --headless --help` with NEMO's version before relying on
  it in a batch job.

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
- **OME-Zarr export.** ilastik 1.4.1 and later can export results as
  OME-Zarr, and 1.4.2 and later as *multi-scale OME-Zarr*. When the input
  was OME-Zarr, the export keeps its voxel size and matches its scale
  levels, so results line up with the original volume in other tools. See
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
