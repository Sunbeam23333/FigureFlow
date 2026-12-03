# Desigen — four prompt-bound template examples

Source: Haohan Weng et al., [CVPR 2024, Figure 1, p. 1](https://openaccess.thecvf.com/content/CVPR2024/html/Weng_Desigen_A_Pipeline_for_Controllable_Design_Template_Generation_CVPR_2024_paper.html). The four scenes are the authors' **generated design templates**, not photographs taken for this replay. The first two specify the number of text boxes; the last two supply a fixed layout. Keep each content instruction and layout constraint directly under its example, including the wider central break between the two groups.

From the FigureFlow root, using the exact source PDF listed in `layout.json`:

```sh
python3 cases/verified_rebuilds/desigen/build.py \
  --source demo/output/verified-rebuilds/sources/desigen.pdf \
  --out demo/output/verified-rebuilds/desigen
```

The candidate starts with a blank 469 × 125 pt page. It imports the **four original image objects independently** (each 512 × 512), draws **eight new dashed paths**, and typesets **sixteen lines of searchable text** on their measured baselines using the original paper's embedded font subsets. The source uses rectangular display placements for square assets; “correcting” those placements to squares would change the evidence. The candidate imports no composite figure or reference-page form. The reference PDF is cropped solely for side-by-side comparison.

Edit `layout.json` to change a display box or mask, dash weight/pattern, or column's type offset; make a local variant via `--layout`. Text is re-read from the locked edition at build time to preserve the typography and avoid shipping copies of the original fonts. This recipe is for the published labels, not an unrestricted character set in the embedded subsets.

`contract.json` names four semantic slots and eight caption anchors; pass it to the shared evidence-pair verifier. Source edition, crop and left-to-right semantic roles are pinned **separately from the candidate recipe**: swapping a target binding cannot move its expected source slot. `mask-check.json` independently checks the two masks **per column**, including their actual outlines, stroke widths, dash patterns, and rendered perimeter pixels. Its `type_check` covers every one of the 16 lines (including exact word order and punctuation) and the visible printed ink of all 69 words, within the original columns, not just the eight short anchors. Both the shared and per-case reports must pass for a faithful rendition. For example, removing one box from a copied recipe must fail the mask check even though all four background assets, labels and positions are still present. Run `python3 cases/verified_rebuilds/desigen/test_masks.py` for self-contained omission/occlusion/clean-control tests.

Only the reconstruction recipe and Python code are distributed here. The paper, model outputs, embedded fonts, and local review PDFs are not relicensed or redistributed by this directory. This is a reconstruction of published evidence, not a new run of the Desigen model.
