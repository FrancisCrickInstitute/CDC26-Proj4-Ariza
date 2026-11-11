# Installing with conda

The [main installation instructions](../README.md#installation) use a
`.venv` and `pip`, and that's the route to use if you'll change the project's
code. If you already use conda and would rather keep to it for running the
notebooks, that works too, with one rule:

**conda provides Python; `pip` installs everything else.** The project's
packages are listed once, in [`pyproject.toml`](../pyproject.toml), and `pip`
installs them from there, inside your conda environment. Don't
`conda install` packages the project already uses (such as `numpy`, `dask`
or `zarr`) into the same environment: conda would replace the versions `pip`
installed, and the mix breaks in ways that are hard to track down.

## Get conda

If you don't have conda yet, install
[Miniforge](https://github.com/conda-forge/miniforge). It's a small conda
that gets packages from conda-forge, the free community channel.

The full Anaconda distribution and its `defaults` channel may need a paid
licence at an organisation the size of the Crick, so check with IT before
using them. The commands below ask for conda-forge explicitly, so they work
whichever conda you have.

## Make the environment

Do this once. From a terminal (on Windows, the *Miniforge Prompt*):

```bash
conda create -n cdc26-proj4 -c conda-forge --override-channels python=3.12 pip
conda activate cdc26-proj4
git clone https://github.com/FrancisCrickInstitute/CDC26-Proj4-Ariza.git
cd CDC26-Proj4-Ariza
python -m pip install -e ".[notebooks]"
```

Check that it worked:

```bash
python -c "import sys; print(sys.prefix)"   # should end in envs/cdc26-proj4
cdc26-proj4 --version
```

If `sys.prefix` doesn't end in `envs/cdc26-proj4`, the environment isn't
active: run `conda activate cdc26-proj4` and install again.

## Use it

In each new terminal:

```bash
conda activate cdc26-proj4
cd CDC26-Proj4-Ariza
jupyter lab
```

then open a notebook, for example `notebooks/view_and_crop.ipynb`.

If you start Jupyter from a different environment (for example `base`, or
Jupyter on NEMO), register this one as a *kernel* once, then choose
**CDC26 Proj4 (conda)** in each notebook (*Kernel → Change Kernel*):

```bash
conda activate cdc26-proj4
python -m ipykernel install --user --name cdc26-proj4-conda --display-name "CDC26 Proj4 (conda)"
```

If a notebook says `ModuleNotFoundError: No module named 'cdc26_proj4'`, it
is using a different kernel or environment.

## Keep it up to date

After pulling changes that add packages (they're listed in the
[CHANGELOG](../CHANGELOG.md)), install again from the repository folder:

```bash
conda activate cdc26-proj4
git pull
python -m pip install -e ".[notebooks]"
```

To try an extra package just for yourself, `python -m pip install` it into
this environment. If others will need it, it goes in `pyproject.toml`, in a
pull request. If you need a tool that's only available from conda, put it in
a separate conda environment rather than this one.

## On NEMO

Conda environments and conda's package cache can grow to several GB, more
with deep learning libraries, and home directories have small quotas. So
make the environment in your lab's working space, by path rather than by
name, and keep the caches there too. Replace the path with your own working
folder:

```bash
cd /path/to/your/working/space
export CONDA_PKGS_DIRS=$PWD/.conda-pkgs PIP_CACHE_DIR=$PWD/.pip-cache
conda create -p $PWD/envs/cdc26-proj4 -c conda-forge --override-channels python=3.12 pip
conda activate $PWD/envs/cdc26-proj4
```

Then clone and install as above, and register the kernel so NEMO's Jupyter
can see it. Ask NEMO support how they recommend getting conda there. The
[NEMO route in the README](../README.md#on-nemo), with NEMO's Python module
and a `.venv`, needs no conda at all.

## Start again

If the environment gets into a muddle, delete it and make it again. Your
code and results are in the repository folder, not in the environment.

```bash
conda deactivate
conda env remove -n cdc26-proj4
```
