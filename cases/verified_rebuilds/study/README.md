# Evidence behind the adoption decisions

Local paired-control study, 2026-11-27: 227 distinct published Figure 1s (369 ranked candidates; reserves, unavailable PDFs and ambiguous detections were not treated as test failures). Twenty-five conference/year groups across nine venues, 2019–2026. These were not sampled solely from award winners. The unit is a paper figure, not an attractive layout, an independently redrawn figure or a replication of the paper's scientific results. Only 12 had additional individually written semantic tests.

`ledger.csv` contains an audit row, source URL, page and original PDF SHA-256 for each retained paper. Empty text fields mean ineligible, not success. No paper, raster, font or page preview is shipped.

| Observed result | Decision for FigureFlow |
|---|---|
| +8% stretch: 227/227 detected; uniform scaling plus translation: 0/227 falsely flagged. 317/1,773 image placements in the published sources already exceeded 2% absolute anisotropy. | Compare the candidate to the source transform. An author may deliberately display square image samples as wide cells. |
| In 66/66 eligible image pairs, a swap preserved the unordered set, but changed both role-bound positions. | Use registered visual content and actual PDF placement per named evidence slot. |
| With 138 eligible native-text anchors, clip-aware extraction omitted all 138 clipped words but still returned all 138 words painted over in white. | Require searchability in the right region **and** visible rendered ink. |
| Of the 134 pairs where the upstream FigMirror panel cue had a usable output, 82 returned identical diagnostics after a local white cover. Both outputs were unavailable on the other 93. | Report review regions only as hints. The remaining 52 changed diagnostics are not detections of a semantic error. This does not measure the performance of their model Reviewer. |
| All 227 print-only flattened exports matched at the tested pixel grid; all 166 originally containing native words lost them. Lossless PDF rewrites preserved 227/227 renderings at both 85 mm and 178 mm (150 dpi). | Separate print and editable acceptance. Check actual output at both widths and retain a benign rewrite control. The new three-case suite uses 240 dpi, not 150. |

Sources of the adopted ideas:

- [Make My Figure #1](https://github.com/surPoudel/make-my-figure/pull/1/files): preserve panel geometry. Implemented here with reference-relative transforms, not an upstream builder dependency.
- [PyMuPDF #5262](https://github.com/pymupdf/PyMuPDF/pull/5262/files): respect clipping when querying printed text. FigureFlow explicitly uses the released TextPage flag and adds a rendered check. No unreleased patch installed.
- [FigMirror #9](https://github.com/VILA-Lab/FigMirror/pull/9/files): review at region level and retain the declared reference components. The 227-paper experiment exercised the pinned upstream pure diagnostic; the shipping hints are independently implemented and advisory only.
- [CadFlow #13](https://github.com/yhz5613813/CadFlow/pull/13/files): reviewed presentation assets and documentation as a workflow precedent. FigureFlow delivers the print proof separately from the editable layout and evidence.

The 227-paper evidence informs the rules; the three recipes in the parent directory actually use them. No third-party PR code was vendored, no upstream paper figures were automatically accepted, and no external repository change is required to run these checks.
