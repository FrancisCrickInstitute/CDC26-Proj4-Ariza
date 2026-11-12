# ilastik, headless

*Not yet tried by the team: update this once someone has.*

Once you've trained a classifier interactively (see [ilastik.md](ilastik.md)),
ilastik can apply it to many volumes without opening its window. This is
called running it *headless*. On NEMO you do this as a Slurm **batch job**: a
script you hand to Slurm, NEMO's job scheduler, which runs it on a compute
node while you get on with something else.

Never run it on a **login node** (the machine you reach when you first
connect to NEMO). Login nodes are shared by everyone on the cluster and are
only for small jobs like copying files and submitting work.

## Running it as a batch job

1. **Save a script** like this in your folder on project storage (not your
   home folder), e.g. as `ilastik-batch.sh`. Change the project file and
   input volumes to yours:

   ```bash
   #!/usr/bin/env bash
   #SBATCH --job-name=ilastik-batch
   #SBATCH --partition=ga100
   #SBATCH --cpus-per-task=8
   #SBATCH --mem=32G
   #SBATCH --time=04:00:00
   #SBATCH --output=%x-%j.out
   set -euo pipefail
   ml purge
   ml ilastik

   # Keep ilastik within what the job asked for (RAM in MB, a bit under
   # --mem, since ilastik doesn't always keep exactly to it).
   export LAZYFLOW_THREADS=$SLURM_CPUS_PER_TASK
   export LAZYFLOW_TOTAL_RAM_MB=28000

   run_ilastik.sh --headless \
     --project=MyProject.ilp \
     --export_source="Simple Segmentation" \
     input_volume_1.h5 input_volume_2.h5
   ```

   The lines starting `#SBATCH` tell Slurm what the job needs: the `ga100`
   partition (the GPU nodes), 8 CPU cores, 32 GB of memory, and at most
   4 hours. `--export_source` chooses what to save: `"Simple Segmentation"`
   gives one label per class, `"Probabilities"` a probability map.
2. **Submit it** from a NEMO terminal:

   ```bash
   sbatch ilastik-batch.sh
   ```

   It prints a job number. The job's messages go to
   `ilastik-batch-<job number>.out`, next to the script.
3. **Check on it now and then:** `squeue --me` lists your jobs that are
   waiting or running. Checking every few minutes, or in a loop, loads the
   scheduler that everyone shares; every 10 minutes is plenty.

## Things to know

- **Use the same ilastik version** that trained the project. Check it in
  the window (*Help → About*), and load that version: `ml spider ilastik`
  lists them, and `ml ilastik/<version>` loads one.
- **Ask for what the job needs, not a whole node.** After a first run,
  `seff <job number>` shows how much memory and time it really used: size
  the next one from that.
- **For many volumes, use one job array** rather than many separate jobs:
  `#SBATCH --array=1-200%10` runs 200 tasks, at most 10 at a time, and each
  task picks its volume using `$SLURM_ARRAY_TASK_ID`.
- **Output formats.** ilastik's headless page doesn't list OME-Zarr among
  its output formats (`--output_format`), so check
  `run_ilastik.sh --headless --help` with NEMO's version before relying on
  it. HDF5 is the safe choice.
- **Paths.** NEMO's storage can be reached as both `/nemo/...` and
  `/camp/...` (two names for the same place): pick one and use it in the
  project and the script alike.

## Running it at scale: being considered

For the whole dataset, the team is considering running this stage with a
workflow manager rather than hand-written job scripts:

- [Nextflow](https://www.nextflow.io/) would submit one Slurm job per volume,
  restart only the ones that failed (`-resume`), and record how each result
  was made. Nextflow itself runs for the whole run, so it's started as a
  small batch job too, never on a login node.
- [AI OnDemand](ai-ondemand.md) already runs segmentation models on NEMO from
  napari. Whether it can run a trained ilastik project is still to be found
  out.

Until that's decided, use the batch job above. The decision is tracked in
[ROADMAP.md](../../ROADMAP.md).

## Learning it

- [Headless mode](https://www.ilastik.org/documentation/basics/headless):
  every option, for each workflow.
- [Controlling CPU and RAM
  resources](https://www.ilastik.org/documentation/basics/installation):
  the two `LAZYFLOW_` settings.
- Questions about Slurm on NEMO: ask in `#proj4-ariza` on Slack.
