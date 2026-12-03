# FreeInit · the four-case, method-by-frame layout

Tianxing Wu, Chenyang Si, Yuming Jiang, Ziqi Huang and Ziwei Liu, *FreeInit: Bridging Initialization Gap in Video Diffusion Models*, ECCV 2024, Figure 1, PDF page 2. [Proceedings entry](https://www.ecva.net/papers/eccv_2024/papers_ECCV/html/423_ECCV_2024_paper.php) · [locked PDF](https://www.ecva.net/papers/eccv_2024/papers_ECCV/papers/00423.pdf) · [authors’ project](https://tianxingwu.github.io/pages/FreeInit/).

The paper uses four generated-video examples to illustrate temporal consistency with and without FreeInit. The quadrants contain birthday candles (AnimateDiff), pouring wine (VideoCrafter), guitarists (AnimateDiff) and fencing (ModelScope). Each comparison has a baseline strip above the corresponding +FreeInit strip. Each strip has four **printed positions**, not verified video timestamps.

**Editable layers.** `template.json` gives each original JPEG an independent frame slot, compressed-stream SHA-256, editable placement in points, case, method, condition and display ordinal. Eight labels are typeset as live PDF text from the strings, baselines and glyph advances; two dashed rules are drawn separately. The builder starts with an empty page and copies **only** the individual image resources (including their original color profiles) and the paper’s embedded label-font subset for local use. It does not import the original page, original figure Form, flattened background or any pre-existing paint stream into the candidate. Original watermarks are retained.

From the repository root (Python with PyMuPDF, NumPy and Pillow):

```sh
python3 cases/verified_rebuilds/freeinit/build.py --source /path/to/00423.pdf --out demo/output/verified-rebuilds/freeinit
python3 skill/design-research-figures/scripts/verify_evidence_pair.py \
  --source /path/to/00423.pdf --reference demo/output/verified-rebuilds/freeinit/reference.pdf \
  --candidate demo/output/verified-rebuilds/freeinit/candidate.pdf \
  --contract demo/output/verified-rebuilds/freeinit/contract.json \
  --output demo/output/verified-rebuilds/freeinit/qa.json
```

Only the **reference** side is a crop of the original PDF. Byte identity is not the target: native fonts and assets are repackaged and the placement and text operators are newly authored; small antialiasing differences can remain. The comparison checks fidelity to a published qualitative example, not model performance or new video generation. Public source availability is not clearance to redistribute the frames, font or output PDFs. The repository retains instructions and numerical geometry, not those assets.
