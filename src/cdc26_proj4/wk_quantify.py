"""
Measure every segment of a webknossos volume annotation, streaming it straight from webknossos
(nothing is downloaded to disk). Rerun after editing in webknossos to get updated numbers.

Edit the settings below, then run it as a job (not on the login node):
    sbatch --partition=ncpu --mem=8G --time=01:00:00 \
        --wrap "~/.conda/envs/cdc26-proj4/bin/python wk_quantify.py"
MAG and REGION can also be given on the command line: wk_quantify.py 4 "Bounding box 1"

The whole region is read into memory at MAG, so it prints its size first and stops if it is
bigger than MAX_GB. The full volume at MAG 8 is ~0.2-0.6 GB; MAG 4 is 8x that, MAG 2 64x.

Output (in OUT_DIR), one row per segment, sizes in micrometres:
    quant_<layer>_<region>_mag<M>.csv            volume, centroid, bounding box, shape, neighbours
    quant_<layer>_<region>_mag<M>_groups.csv     totals per segment group (e.g. tumour)
    quant_<layer>_<region>_mag<M>_distances.csv  centroid-to-centroid distances between segments
    quant_<layer>_<region>_mag<M>.json           settings used

Coarse MAG caveats: webknossos downsamples labels by majority vote, so at MAG 8 volumes are
approximate, segments thinner than ~8 voxels can shrink or vanish (flagged in the "note"
column), and thin gaps can close (overstating touching neighbours). Surface area and sphericity
depend on resolution: compare them only between runs at the same MAG.
"""
import csv
import io
import json
import sys
import time
import urllib.request
import warnings
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import numpy as np
from scipy import ndimage
from skimage import measure

warnings.filterwarnings("ignore", message=r"\[(WARNING|INFO)\]")  # harmless webknossos notices
import webknossos as wk  # noqa: E402

# ---------------- settings ----------------
ANNOTATION = "6af47152aca1d2b048af46a0"  # annotation ID or its full webknossos URL
OUT_DIR = Path("/nemo/project/proj-datachallenge/2026/proj4-ariza/11a_labels")
REGION = "Bounding box 1"  # "full" for the whole volume, or the name of a bounding box
MAG = 8                    # 1 = full resolution, 2, 4, 8 ... (8 = 512x fewer voxels)
LAYER = None               # volume layer name; None = the annotation's first volume layer
MAX_GB = 8                 # stop rather than read more than this into memory

TOKEN = "tv7UfWv7vvSursCpWWeW9A"  # your personal webknossos token (changes; paste the new one here)
WK_URL = "https://webknossos.embl-hamburg.de"
CHUNK_Z = 64               # Z slices streamed per request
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


def segment_table(annotation_id):
    """Segment info per volume layer from the annotation's NML: {layer: {id: info}}.
    (The webknossos library leaves out segment groups, e.g. "tumour", so read them directly.)"""
    url = f"{WK_URL}/api/annotations/{annotation_id}/download?skipVolumeData=true"
    request = urllib.request.Request(url, headers={"X-Auth-Token": TOKEN})
    raw = retry(lambda: urllib.request.urlopen(request, timeout=60).read())
    if raw[:2] == b"PK":  # a zip holding the .nml
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            raw = z.read(next(n for n in z.namelist() if n.endswith(".nml")))
    tables = {}
    for volume in ET.fromstring(raw).iter("volume"):
        groups = {}  # group id -> "parent/child" path, for nested folders

        def walk(element, path):
            for g in element.findall("group"):
                groups[g.get("id")] = path + g.get("name", "")
                walk(g, groups[g.get("id")] + "/")

        walk(volume.find("groups") if volume.find("groups") is not None else ET.Element("x"), "")
        table = {}
        for seg in volume.iter("segment"):
            anchor = [seg.get(f"anchorPosition{c}") for c in "XYZ"]
            table[int(seg.get("id"))] = {
                "group": groups.get(seg.get("groupId"), ""),
                "name": seg.get("name", ""),
                "anchor": None if None in anchor else [int(float(a)) for a in anchor],
            }
        tables[volume.get("name")] = table
    return tables


def read_region(mag_view, box, mag):
    """Stream the box (mag 1 coordinates) in Z slabs into one (x, y, z) array at this mag."""
    size = box.size.to_tuple()
    sx, sy, sz = (s // m for s, m in zip(size, mag.to_list()))
    out = np.zeros((sx, sy, sz), dtype=mag_view.layer.dtype_per_channel)
    x0, y0, z0 = box.topleft.to_tuple()
    for k in range(0, sz, CHUNK_Z):
        dz = min(CHUNK_Z, sz - k)
        slab = wk.BoundingBox((x0, y0, z0 + k * mag.z), (sx * mag.x, sy * mag.y, dz * mag.z))
        out[:, :, k:k + dz] = retry(lambda: mag_view.read(absolute_bounding_box=slab)[0])
        print(f"  read z {k + dz}/{sz}", flush=True)
    return out


def surface_area(mask, spacing):
    """Surface area of a binary mask via marching cubes (padded so the surface is closed)."""
    padded = np.pad(mask, 1).astype(np.float32)
    verts, faces, _, _ = measure.marching_cubes(padded, level=0.5, spacing=spacing)
    return measure.mesh_surface_area(verts, faces)


def neighbours(labels, bbox, seg_id):
    """Labels touching seg_id (6-connected), looked up in its bounding box grown by 1 voxel."""
    lo = [max(b - 1, 0) for b in bbox[:3]]
    hi = [min(b + 1, n) for b, n in zip(bbox[3:], labels.shape)]
    crop = labels[lo[0]:hi[0], lo[1]:hi[1], lo[2]:hi[2]]
    mask = crop == seg_id
    ring = ndimage.binary_dilation(mask) & ~mask
    return sorted(set(np.unique(crop[ring]).tolist()) - {0, seg_id})


def safe(fn):
    try:
        return fn()
    except Exception:
        return float("nan")


def main():
    global MAG, REGION
    if len(sys.argv) > 1:  # optional overrides: python wk_quantify.py [MAG] [REGION]
        MAG = int(sys.argv[1])
    if len(sys.argv) > 2:
        REGION = sys.argv[2]
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    mag = wk.Mag(MAG)
    t_start = time.time()

    with wk.webknossos_context(url=WK_URL, token=TOKEN):
        ann = retry(lambda: wk.Annotation.download(ANNOTATION, skip_volume_data=True))
        ann_ds = retry(ann.get_remote_annotation_dataset)
        layer_names = list(ann.get_volume_layer_names())
        layer_name = LAYER or layer_names[0]
        layer = ann_ds.get_layer(layer_name)
        if mag not in layer.mags:
            raise SystemExit(f"Layer {layer_name!r} has no mag {MAG}. It has: "
                             f"{[str(m) for m in layer.mags]}")
        segments = segment_table(ann.annotation_id).get(layer_name, {})

        if REGION == "full":
            box = layer.bounding_box
        else:
            boxes = {b.name: wk.BoundingBox(b.topleft, b.size) for b in ann.user_bounding_boxes}
            if REGION not in boxes:
                raise SystemExit(f"No box {REGION!r}. Boxes: {list(boxes)}")
            box = boxes[REGION]
        box = box.align_with_mag(mag, ceil=True)
        offset = np.array(box.topleft.to_tuple())

        shape = [s // m for s, m in zip(box.size.to_tuple(), mag.to_list())]
        gb = np.prod(shape) * np.dtype(layer.dtype_per_channel).itemsize / 1e9
        print(f"{layer_name}, {REGION}, mag {MAG}: offset {offset.tolist()}, "
              f"array {shape} (x, y, z) = {gb:.2f} GB")
        if gb > MAX_GB:
            raise SystemExit(f"Bigger than MAX_GB={MAX_GB}: raise MAG, pick a box, or raise MAX_GB.")
        labels = read_region(layer.get_mag(mag), box, mag)

    voxel_um = np.array(ann_ds.voxel_size_with_unit.to_nanometer()) / 1000  # mag 1 voxel, um
    spacing = tuple(voxel_um * np.array(mag.to_list()))                    # this mag, um
    print(f"read in {time.time() - t_start:.0f} s; voxel at mag {MAG} = {spacing[0]:.3g} x "
          f"{spacing[1]:.3g} x {spacing[2]:.3g} um")

    # ---- per-segment measurements ----
    rows = []
    for r in measure.regionprops(labels, spacing=spacing):
        seg = segments.get(r.label, {})
        volume = r.area  # um^3, because spacing is in um
        area = safe(lambda: surface_area(r.image, spacing))
        anchor_ok = ""
        if seg.get("anchor"):
            a = (np.array(seg["anchor"]) - offset) // np.array(mag.to_list())
            if all(0 <= a[i] < labels.shape[i] for i in range(3)):
                anchor_ok = labels[tuple(a)] == r.label
        rows.append({
            "segment_id": r.label,
            "group": seg.get("group", ""),
            "name": seg.get("name", ""),
            "voxels": r.num_pixels,
            "volume_um3": volume,
            "surface_um2": area,
            "sphericity": np.pi ** (1 / 3) * (6 * volume) ** (2 / 3) / area,
            "major_axis_um": safe(lambda: r.axis_major_length),
            "minor_axis_um": safe(lambda: r.axis_minor_length),
            "solidity": safe(lambda: r.solidity),
            "extent": r.extent,
            "pieces": measure.label(r.image).max(),
            "euler_number": r.euler_number,
            # positions in webknossos (mag 1 voxel) coordinates, to find them in the viewer
            **{f"centroid_{c}": round(offset[i] + r.centroid[i] / voxel_um[i])
               for i, c in enumerate("xyz")},
            **{f"bbox_min_{c}": offset[i] + r.bbox[i] * MAG for i, c in enumerate("xyz")},
            **{f"bbox_max_{c}": offset[i] + r.bbox[i + 3] * MAG for i, c in enumerate("xyz")},
            "neighbours": " ".join(map(str, neighbours(labels, r.bbox, r.label))),
            "anchor_ok": anchor_ok,
            # cut off by the region's edge: volume/shape only cover the part inside the region
            "note": "clipped by region edge" if REGION != "full" and (
                min(r.bbox[:3]) == 0 or any(b == n for b, n in zip(r.bbox[3:], labels.shape))
            ) else "",
            "_centroid_um": np.array(r.centroid),
        })

    # segments listed in webknossos but not found here (anchor in the region -> lost at this mag)
    found = {row["segment_id"] for row in rows}
    for seg_id, seg in sorted(segments.items()):
        if seg_id in found or not seg.get("anchor"):
            continue
        a = (np.array(seg["anchor"]) - offset) // np.array(mag.to_list())
        if all(0 <= a[i] < labels.shape[i] for i in range(3)):
            rows.append({"segment_id": seg_id, "group": seg["group"], "name": seg["name"],
                         "voxels": 0, "note": f"not found at mag {MAG} (too small or empty?)"})

    # ---- nearest neighbour by centroid, and the distance matrix ----
    measured = [row for row in rows if "_centroid_um" in row]
    ids = [row["segment_id"] for row in measured]
    if measured:
        c = np.array([row["_centroid_um"] for row in measured])
        dist = np.sqrt(((c[:, None, :] - c[None, :, :]) ** 2).sum(-1))
        np.fill_diagonal(dist, np.inf)
        for i, row in enumerate(measured):
            if len(measured) > 1:
                j = int(dist[i].argmin())
                row["nearest_id"], row["nearest_um"] = ids[j], dist[i, j]
        np.fill_diagonal(dist, 0)

    # ---- write ----
    name = f"quant_{layer_name}_{REGION.replace(' ', '_')}_mag{MAG}"
    columns = [k for k in measured[0] if not k.startswith("_")] if measured else \
        ["segment_id", "group", "name", "voxels", "note"]
    rows.sort(key=lambda row: row["segment_id"])
    with open(OUT_DIR / f"{name}.csv", "w", newline="") as f:
        out = csv.DictWriter(f, columns, extrasaction="ignore")
        out.writeheader()
        for row in rows:
            out.writerow({k: (f"{v:.4g}" if isinstance(v, float) else v) for k, v in row.items()})

    if measured:
        with open(OUT_DIR / f"{name}_distances.csv", "w", newline="") as f:
            out = csv.writer(f)
            out.writerow(["segment_id"] + ids)
            for seg_id, d in zip(ids, dist):
                out.writerow([seg_id] + [f"{v:.4g}" for v in d])

    groups = {}
    for row in measured:
        groups.setdefault(row["group"], []).append(row)
    with open(OUT_DIR / f"{name}_groups.csv", "w", newline="") as f:
        out = csv.writer(f)
        out.writerow(["group", "segments", "total_volume_um3", "mean_volume_um3",
                      "median_volume_um3", "mean_sphericity"])
        for g, members in sorted(groups.items()):
            v = np.array([m["volume_um3"] for m in members])
            s = np.array([m["sphericity"] for m in members])
            out.writerow([g, len(members), f"{v.sum():.4g}", f"{v.mean():.4g}",
                          f"{np.median(v):.4g}", f"{np.nanmean(s):.4g}"])

    info = {"annotation": ANNOTATION, "annotation_id": ann.annotation_id,
            "dataset": ann.dataset_name, "layer": layer_name, "region": REGION,
            "offset_xyz": offset.tolist(), "size_xyz": list(box.size.to_tuple()), "mag": MAG,
            "voxel_size_um_mag1": voxel_um.tolist(),
            "run_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "seconds": round(time.time() - t_start)}
    (OUT_DIR / f"{name}.json").write_text(json.dumps(info, indent=2))

    n_lost = len(rows) - len(measured)
    print(f"{len(measured)} segments measured, {n_lost} listed but not found at mag {MAG}")
    for g, members in sorted(groups.items()):
        print(f"  {g or '(no group)'}: {len(members)}")
    print(f"Done in {time.time() - t_start:.0f} s -> {OUT_DIR}/{name}*.csv")


if __name__ == "__main__":
    main()
