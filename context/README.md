# Context

Papers that help with the analysis. Add a row per paper: citation with DOI,
and one line on why it helps. The PDFs sit in this folder on your own machine
only (git ignores them: many are over the 1 MB limit).

| Paper | Why it helps |
| --- | --- |
| Matskevych et al. 2022, *From shallow to deep: exploiting feature-based classifiers for domain adaptation in semantic segmentation*. [doi:10.3389/fcomp.2022.805166](https://doi.org/10.3389/fcomp.2022.805166) | Train a random forest from a few brushstrokes, then let a CNN correct its errors. A model for "classical first, then deep learning". |
| Seifi et al. 2025, *FeatureForest: the power of foundation models, the usability of random forests*. [doi:10.1038/s44303-025-00089-9](https://doi.org/10.1038/s44303-025-00089-9) | Random forest on SAM2 or DINOv2 features, trained from a few labels, with a napari plugin. Close to the models the team is considering. |
| Ferreira et al. 2026, *ReScale4DL: balancing pixel and contextual information for enhanced bioimage segmentation*. [doi:10.1038/s41467-026-77930-1](https://doi.org/10.1038/s41467-026-77930-1) | Segmenting downsampled images can match or beat full resolution, which matters for volumes this large. Tested on 2D light microscopy, not X-ray. |
