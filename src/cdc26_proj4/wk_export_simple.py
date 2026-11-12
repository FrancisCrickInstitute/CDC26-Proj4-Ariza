"""
Export bounding boxes (or the whole volume) from a webknossos annotation as TIFF stacks
and/or Zarr.

Edit the settings below, then run:
    conda activate cdc26-proj4
    python wk_export_simple.py

On NEMO, run the full export as a job, not on the login node:
    sbatch --partition=ncpu --mem=16G --time=08:00:00 \
        --wrap "~/.conda/envs/cdc26-proj4/bin/python wk_export_simple.py"

To test, draw a small bounding box in webknossos and export just that one.
The whole volume is large (prints its size first): give the job more memory and time,
e.g. --mem=32G --time=48:00:00, or use MAG = 2 (8x smaller).
To see what an annotation contains (layers, bounding boxes), run wk_get_metadata.py.
"""
import json
import shutil
import time
import warnings
from pathlib import Path

import numpy as np
import tifffile

warnings.filterwarnings("ignore", message=r"\[(WARNING|INFO)\]")  # harmless webknossos notices
import webknossos as wk  # noqa: E402

# ---------------- settings ----------------
ANNOTATION_ID = "6af47152aca1d2b048af46a0"
OUT_DIR = Path("/nemo/project/proj-datachallenge/2026/proj4-ariza/test_export")  # where to put the output files

SAVE = "both"                     # "image" (raw xray only), "volume" (segmentation only), or "both"
FORMAT = "tif"                    # "tif", "zarr", or "both"
BBOX_NAMES = ["Bounding box 1"]   # list of box names, "all" for every box, or "full" for the whole volume

TOKEN = "tv7UfWv7vvSursCpWWeW9A"  # your personal webknossos token (changes; paste the new one here)
RAW_LAYER = "xray"
SEG_DTYPE = "uint8"               # labels up to 255; use "uint16" or "uint32" if you have more
MAG = 1                           # 1 = full resolution, 2 = half, 4 = quarter ...
CHUNK_Z = 64                      # Z slices downloaded at a time; more = more memory (~160 MB here)
WK_URL = "https://webknossos.embl-hamburg.de"
# ------------------------------------------


def retry(fn):
    """Run fn(), retrying up to 5 times if the server has a hiccup."""
    for attempt in range(1, 6):
        try:
            return fn()
        except Exception as e:
            print(f"  server request failed (attempt {attempt}): {e}")
            if attempt == 5:
                raise
            time.sleep(5 * attempt)


def export_box(mag_view, offset, size, writers, convert_to=None):
    """Download one box in slabs of CHUNK_Z slices and give each slab to every writer.
    Returns the largest value seen (the largest label, for segmentation)."""
    largest = 0
    mag = wk.Mag(MAG)
    sx, sy, sz = (s // m for s, m in zip(size, mag.to_list()))   # output size in voxels
    for z0 in range(0, sz, CHUNK_Z):
        dz = min(CHUNK_Z, sz - z0)
        box = wk.BoundingBox(
            (offset[0], offset[1], offset[2] + z0 * mag.z), (sx * mag.x, sy * mag.y, dz * mag.z)
        )
        data = retry(lambda: mag_view.read(absolute_bounding_box=box)[0])  # first channel, (x, y, z)
        if convert_to is not None:
            if data.max() > np.iinfo(convert_to).max:
                raise SystemExit(f"Label {data.max()} doesn't fit in {SEG_DTYPE}; change SEG_DTYPE.")
            data = data.astype(convert_to)
        largest = max(largest, int(data.max()))
        for write in writers:
            write(z0, data)
        print(f"  z {z0 + dz}/{sz}", flush=True)
    return largest


def main():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mag = wk.Mag(MAG)
    end = "" if MAG == 1 else f"_mag{MAG}"

    with wk.webknossos_context(url=WK_URL, token=TOKEN):
        ann = retry(lambda: wk.Annotation.download(ANNOTATION_ID, skip_volume_data=True))
        base = retry(lambda: wk.RemoteDataset.open(
            dataset_name_or_url=ann.dataset_name,
            organization_id=ann.organization_id,
            webknossos_url=WK_URL,
        ))
        ann_ds = retry(ann.get_remote_annotation_dataset)

        # what to export: (kind, layer name, remote layer)
        layers = []
        if SAVE in ("image", "both"):
            layers.append(("raw", RAW_LAYER, base.get_layer(RAW_LAYER)))
        if SAVE in ("volume", "both"):
            for name in ann.get_volume_layer_names():
                layers.append(("seg", name, ann_ds.get_layer(name)))

        # which regions: (name, box in mag 1 voxels)
        if BBOX_NAMES == "full":
            boxes = [("full volume", layers[0][2].bounding_box)]
        else:
            boxes = [(b.name, wk.BoundingBox(b.topleft, b.size)) for b in ann.user_bounding_boxes]
            if BBOX_NAMES != "all":
                missing = set(BBOX_NAMES) - {n for n, _ in boxes}
                if missing:
                    raise SystemExit(f"Not found: {missing}. Boxes: {[n for n, _ in boxes]}")
                boxes = [(n, bb) for n, bb in boxes if n in BBOX_NAMES]

        for box_name, box in boxes:
            box = box.align_with_mag(mag, ceil=True)
            offset, size = box.topleft.to_tuple(), box.size.to_tuple()
            name = box_name.replace(" ", "_") + end
            out_size = tuple(s // m for s, m in zip(size, mag.to_list()))
            voxels = int(np.prod(out_size))
            print(f"\n{box_name}: offset {offset}, size {size} (mag 1 voxels)")
            print(f"output {out_size[::-1]} (z, y, x) = {voxels / 1e9:.1f} billion voxels; "
                  f"raw ~{voxels * 2 / 1e9:.1f} GB, segmentation ~{voxels / 1e9:.1f} GB as uint8")

            zarr_ds = None
            if FORMAT in ("zarr", "both"):
                zarr_path = OUT_DIR / f"{name}.zarr"
                if zarr_path.exists():
                    shutil.rmtree(zarr_path)
                zarr_ds = wk.Dataset(zarr_path, voxel_size_with_unit=base.voxel_size_with_unit)

            for kind, layer_name, layer in layers:
                dtype = np.dtype(layer.dtype_per_channel)
                convert_to = None
                if kind == "seg" and SEG_DTYPE != str(dtype):
                    convert_to = dtype = np.dtype(SEG_DTYPE)
                writers = []

                if FORMAT in ("tif", "both"):
                    path = OUT_DIR / f"{kind}_{layer_name}_{name}.tif"
                    print(f"{kind} -> {path}")
                    tif = tifffile.memmap(path, shape=out_size[::-1], dtype=dtype, bigtiff=True)
                    writers.append(lambda z0, d, t=tif: t.__setitem__(
                        slice(z0, z0 + d.shape[2]), d.transpose(2, 1, 0)))

                if zarr_ds is not None:
                    category = "color" if kind == "raw" else "segmentation"
                    extra = {"largest_segment_id": 0} if kind == "seg" else {}
                    zlayer = zarr_ds.add_layer(
                        layer_name, category, dtype_per_channel=dtype,
                        bounding_box=wk.BoundingBox((0, 0, 0), size), **extra,
                    )
                    # shards one slab deep, so writing needs ~64 MB, not the default 4 GB
                    zmag = zlayer.add_mag(mag, shard_shape=(512, 512, -(-CHUNK_Z // 32) * 32))
                    print(f"{kind} -> {zarr_path}/{layer_name}")
                    writers.append(lambda z0, d, m=zmag: m.write(d, absolute_offset=(0, 0, z0 * MAG)))

                largest = export_box(layer.get_mag(mag), offset, size, writers, convert_to)
                if FORMAT in ("tif", "both"):
                    tif.flush()
                if zarr_ds is not None and kind == "seg":
                    zlayer.largest_segment_id = largest

            # where this box sits in the full volume, for later
            info = {"annotation_id": ANNOTATION_ID, "dataset": ann.dataset_name, "box": box_name,
                    "offset_xyz": list(offset), "size_xyz": list(size), "mag": MAG,
                    "voxel_size_nm": list(base.voxel_size_with_unit.factor)}
            (OUT_DIR / f"{name}.json").write_text(json.dumps(info, indent=2))

    print("\nDone. Files are in", OUT_DIR)


if __name__ == "__main__":
    main()
