"""
Upload a segmentation made on a binned, cropped sub-volume to webknossos as a volume annotation.

The labels TIFF is (Z, Y, X) on a volume binned BIN x BIN x BIN, cropped so its first voxel sits
at OFFSET (x, y, z in *binned* voxels) of the full dataset. webknossos works in full-resolution
(Mag 1) coordinates, so the labels go into Mag BIN of a new volume layer at OFFSET * BIN, and
coarser mags are added so they still show when zoomed out.

Edit the settings below, then run:
    conda activate cdc26-proj4
    python wk_upload_seg.py

Start with DRY_RUN = True: it builds everything but uploads nothing. Then set DRY_RUN = False
to upload. Check BIN and OFFSET carefully: nothing checks that the labels line up with the data.

webknossos does not let a script overwrite an annotation: the upload creates a NEW annotation on
the same dataset (keeping the original's skeleton, if any) and prints its link. The original
annotation is not changed.
"""
import time
import warnings
from pathlib import Path

import numpy as np
import tifffile

warnings.filterwarnings("ignore", message=r"\[(WARNING|INFO)\]")  # harmless webknossos notices
import webknossos as wk  # noqa: E402

# ---------------- settings ----------------
ANNOTATION_ID = "6af5cd8daca1d2b048af48a8"    # annotation whose dataset the labels belong to (sample 2A)
LABELS_TIF = Path("/nemo/project/proj-datachallenge/2026/proj4-ariza/appletl/binned/webknossos/2A_crop_gc_labels.tif")

LAYER_NAME = "gc_labels"          # name of the new volume (segmentation) layer in webknossos
ANNOTATION_NAME = None            # name of the new annotation; None = "<original name>_<LAYER_NAME>"

BIN = 8                           # binning factor of the labels in every axis
OFFSET = (0, 0, 225)              # x, y, z of the TIFF's first voxel in the BINNED volume
                                  # (here: binned slices 225-324)
COARSEST_MAG = 64                 # also build coarser mags up to this one; set to BIN for none

DRY_RUN = True                    # True = check and build only; False = upload
SAVE_ZIP = None                   # e.g. Path("2A_labels.zip") to also keep a local copy; None = don't

TOKEN = "tv7UfWv7vvSursCpWWeW9A"  # your personal webknossos token (changes; paste the new one here)
RAW_LAYER = "xray"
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


def read_zyx(path):
    """Read a 3-D TIFF as (Z, Y, X). ImageJ files sometimes label Z as channels; that is fine."""
    arr = np.squeeze(tifffile.imread(path))
    if arr.ndim != 3:
        raise SystemExit(f"{path} has shape {arr.shape}; expected a 3-D Z x Y x X stack.")
    return arr


def main():
    labels_zyx = read_zyx(LABELS_TIF)
    nz, ny, nx = labels_zyx.shape
    largest_id = int(labels_zyx.max())
    n_ids = np.count_nonzero(np.unique(labels_zyx))
    print(f"labels: {LABELS_TIF.name} | Z,Y,X {labels_zyx.shape} | {labels_zyx.dtype} | "
          f"{n_ids} non-zero IDs, largest {largest_id}")
    labels_xyz = np.ascontiguousarray(np.transpose(labels_zyx, (2, 1, 0)).astype(np.uint32))

    offset_mag1 = tuple(o * BIN for o in OFFSET)
    size_mag1 = (nx * BIN, ny * BIN, nz * BIN)
    bbox = wk.BoundingBox(offset_mag1, size_mag1)
    print(f"binned offset {OFFSET} x {BIN} -> Mag-1 offset {offset_mag1}, size {size_mag1}")

    with wk.webknossos_context(url=WK_URL, token=TOKEN):
        ann = retry(lambda: wk.Annotation.download(ANNOTATION_ID, skip_volume_data=True))
        base = wk.RemoteDataset.open(
            dataset_name_or_url=ann.dataset_name,
            organization_id=ann.organization_id,
            webknossos_url=WK_URL,
        )
        raw_layer = base.get_layer(RAW_LAYER)
        print(f"annotation {ann.name!r} | dataset {ann.dataset_name} | voxel size {base.voxel_size_with_unit}")
        print(f"{RAW_LAYER} bbox {raw_layer.bounding_box} | mags {[m.to_layer_name() for m in raw_layer.mags]}")

        if not raw_layer.bounding_box.contains_bbox(bbox):
            print(f"WARNING: the labels reach outside the dataset {raw_layer.bounding_box}; check BIN and OFFSET.")

        # Fresh volume layer: drop the downloaded copy's own volume layers so the new annotation
        # holds only these labels (plus the original skeleton, if any).
        for name in list(ann.get_volume_layer_names()):
            print(f"dropping volume layer {name!r} from the copy (the original is untouched)")
            ann.delete_volume_layer(name)
        ann.name = ANNOTATION_NAME or f"{ann.name}_{LAYER_NAME}"
        ann.annotation_id = None
        vol = ann.add_volume_layer(LAYER_NAME, dtype=np.uint32)

        with vol.edit() as seg:
            seg.bounding_box = bbox
            seg.add_mag(wk.Mag(BIN)).write(labels_xyz, absolute_offset=offset_mag1)
            if COARSEST_MAG > BIN:
                seg.downsample(from_mag=wk.Mag(BIN), coarsest_mag=wk.Mag(COARSEST_MAG),
                               sampling_mode="isotropic")
            print(f"volume layer {LAYER_NAME!r}: mags {[m.to_layer_name() for m in seg.mags]}")
        vol.largest_segment_id = largest_id

        if SAVE_ZIP is not None:
            ann.save(SAVE_ZIP)
            print(f"saved {SAVE_ZIP}")

        if DRY_RUN:
            print("\nDRY_RUN = True: nothing uploaded. Set DRY_RUN = False to upload.")
            return

        url = retry(ann.upload)
        centre = tuple(o + s // 2 for o, s in zip(offset_mag1, size_mag1))
        print(f"\nuploaded {ann.name!r}: {url}")
        print(f"centre of the labels (Mag 1): {centre}")


if __name__ == "__main__":
    main()
