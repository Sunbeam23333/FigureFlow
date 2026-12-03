# FreePose · ICLR 2025 · Figure 1

[Georgy Ponimatkin et al., *6D Object Pose Tracking in Internet Videos for Robotic Manipulation*](https://proceedings.iclr.cc/paper_files/paper/2025/hash/50e13537f46656a94a7acaf022921385-Abstract-Conference.html) · [official PDF, p. 1](https://proceedings.iclr.cc/paper_files/paper/2025/file/50e13537f46656a94a7acaf022921385-Paper-Conference.pdf#page=1) · [authors' project](https://ponimatkin.github.io/freepose/)

**Reading order:** the pouring demonstration → retrieved similar CAD mesh → estimated 6D pose trajectory → motion transferred to a seven-axis arm. These are four *roles in a pipeline*, not four numbered time steps. The wireframes and colored trajectory overlay are already baked into the authors' evidence for the third role. This reproduction does not claim to estimate any new poses or rerun the robot.

`template.json` describes a single row of four separately placeable evidence images, a caption baseline and four live text labels. The recipe includes the exact positions, original panel-specific proportions, source pixel identities and the few kerning adjustments for the second label. To adapt this grammar to your own paper, replace each source asset, role, placement, label and provenance together; a mesh rendering is not interchangeable with a photograph.

`build.py` requires the hash-pinned official PDF. The reference PDF is a crop of the publication. The candidate starts on a blank figure-sized page, has four individually addressable image resources and one embedded font, and does not import a figure-sized screenshot or page form. It reuses **only** the four individually embedded author images and the embedded source typeface for fidelity; all positions and label drawing commands are generated from the editable recipe. Private paper, fonts, image bytes and generated PDFs are not included in this directory.

```sh
python3 cases/verified_rebuilds/pose6d/build.py \
  --source demo/output/verified-rebuilds/sources/pose6d.pdf \
  --out demo/output/verified-rebuilds/pose6d
```

The output contains `reference.pdf`, `candidate.pdf` and `contract.json`. The contract reports the observed original and candidate panel bounds, embedded image fingerprints and independent label regions. The source project's license for its website is not assumed to license every depicted third-party video or the printed PDF artwork for redistribution. Rebuild locally from the publication.
