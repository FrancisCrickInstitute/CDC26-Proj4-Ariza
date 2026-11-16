#!/usr/bin/env bash
#SBATCH --job-name=ilastik-6a-test
#SBATCH --partition=ncpu
#SBATCH --cpus-per-task=8
#SBATCH --mem=32G
#SBATCH --time=02:00:00
#SBATCH --output=/nemo/project/proj-datachallenge/2026/proj4-ariza/ilastik/%x-%j.out
set -euo pipefail

ILASTIK_DIR=/nemo/project/proj-datachallenge/2026/proj4-ariza/ilastik
URL="https://webknossos.embl-hamburg.de/data/annotations/zarr/y3Xxd3WhGWIaaUNx/xray/16"

ml purge
ml ilastik/1.4.2-gpu

# Tell ilastik how many threads / how much RAM it may use (keep RAM below --mem)
export LAZYFLOW_THREADS=${SLURM_CPUS_PER_TASK}
export LAZYFLOW_TOTAL_RAM_MB=28000

# Fail fast if the compute node cannot reach WebKnossos
echo "Checking access to WebKnossos from $(hostname)..."
curl -sf -m 30 "${URL}/.zarray" || { echo "ERROR: compute node cannot reach ${URL}"; exit 1; }
echo

run_ilastik.sh --headless \
  --project="${ILASTIK_DIR}/adam_headless_test/adam_16bin_seg_pc.ilp" \
  --input_axes=cxyz \
  --export_source="Simple Segmentation" \
  --output_format="compressed hdf5" \
  --output_filename_format="${ILASTIK_DIR}/adam_headless_test/2a_test_adam_v3.h5" \
  --output_internal_path=segmentation \
  "${URL}"
