# Tool guides

Short, practical guides to tools the team has used during the hackathon,
written by team members for each other. Each one says how to start the tool
(on NEMO, where that's the usual place), what to watch out for, and where to
learn more.

| Tool | What it's for | Guide |
| --- | --- | --- |
| [ilastik](https://www.ilastik.org/) | Interactive machine learning: train a pixel or object classifier by painting a few labels | [ilastik.md](ilastik.md) |
| ilastik, headless | Applying a trained ilastik classifier to many volumes as a Slurm batch job | [ilastik-headless.md](ilastik-headless.md) |
| [napari-DINOSim](https://github.com/AAitorG/napari-dinoSim) | Segmenting from a few clicks in napari, with no training: click on examples and it finds what looks similar | [napari-dinosim.md](napari-dinosim.md) (installation checked; not yet used on our data) |
| [AI OnDemand](https://franciscrickinstitute.github.io/aiod_docs/) | Running pretrained segmentation models on NEMO from napari | [ai-ondemand.md](ai-ondemand.md) (stub) |

## Adding a guide

Used a tool and worked out how to get it going? Write it down here so the
next person doesn't have to.

1. Copy the layout of [ilastik.md](ilastik.md): what the tool is for,
   **Running it** (the exact commands), **Things to know** (gotchas, file
   formats, limits), and **Learning it** (links to good beginner tutorials).
2. Name the file after the tool, in lower case with hyphens
   (`cellpose.md`, `webknossos.md`), and add a row to the table above.
3. Keep it short. Link to the tool's own documentation rather than copying
   it, and say which version you used, since tools change.
4. No screenshots of real data, access tokens or private links: this
   repository is visible to the whole Crick organisation.
5. If it runs on NEMO, say how to get onto a **compute node** (a desktop
   session, or a Slurm job with `sbatch`) and never tell readers to run the
   tool on a login node, which everyone shares. Give the module names and
   how to list versions (`ml spider <tool>`), and for batch jobs, ask for
   modest resources: [ilastik-headless.md](ilastik-headless.md)
   has an example.

A stub (a heading and a link to the official docs) is fine to start with:
mark it *(stub)* in the table, and fill it in once someone has used the tool.
