# Real evidence in a published figure

Use this route when both PDFs describe the **same** figure and must retain the author's original examples. Do not apply its pixel tolerances to a redesign or to a new dataset.

1. Pin the edition (official URL + SHA-256), one-based page and source crop. Make the **left** PDF from that region. Build the **right** PDF on a blank page, from distinct evidence images plus editable text/graphics. Do not put a copy of the source figure behind the reconstruction.
2. Give every printed example a stable role, e.g. `birthday-candles/AnimateDiff/baseline/frame-01` or `pose-overlay`. Use the printed frame ordinal, not an invented timestamp. Describe exactly which geometry or trajectory is already baked into an author's bitmap. Keep published colors, scale and framing unless the request is a redesign.
3. Record a contract in standalone page coordinates (PDF points, origin at top left): `id`, `source_sha256`, `source_page`, `source_crop` (this one is in the original page), `slots` entries with unique `id`, `ref`, `candidate` boxes, and `labels` entries with `text`, `ref`, `candidate`. Draw label boxes tightly around actual text. A source-only raster label may declare `reference_raster: true`; this does not waive native, visible candidate text.
4. Run the evidence check on the actual PDFs, not on a screenshot of a viewer:

   ```sh
   python3 scripts/compare_replication.py reference.pdf candidate.pdf --output comparison.png \
     --contract contract.json --source official-paper.pdf
   ```

   The PNG is a review aid. Read `comparison.evidence.json` (nonzero exit on a failed gate). Both source-relative aspect and slot content must agree. The full/native image-transform test uses singular values relative to the author's placement where both images can be uniquely matched; `native_stretch: null` means **not applicable**, not a pass. Retain any inherited non-square display aspect. Check both the clip-aware text and the actual printed ink: hidden PDF text can remain searchable. Review the final two-column/one-column renderings at 178/85 mm, then inspect the actual mounted proof pages.
5. For each new grammar add a negative control that targets the paper's meaning (swap a method/frame pair, turn a link, move a bounding box, change a legend binding). Keep an innocuous rewrite as a control. If you flatten an export for display, deliver and test the editable master separately. Coarse panel/balance hints are advisory, never a pass gate. No global similarity or aesthetics number is a substitute for inspecting case roles.

**Limits.** The implementation is for rectangular case slots and mostly dark labels on a light field. Translucent overlapping cases, rotated text, white-on-black labels, or strongly colored labels may need a separate, explicit case-specific check instead of relaxing all thresholds. Registered image similarity is not a scientific judgement or an OCR system. A repeated label must be checked at **each** required location.

The FigureFlow repository includes `cases/verified_rebuilds/` with three end-to-end examples, locked paper sources and synthetic fault controls. A standalone skill installation can use the script with its own source and contract; the external PRs are not required dependencies.
