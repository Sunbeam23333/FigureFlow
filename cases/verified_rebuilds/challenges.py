"""Counterfactual tests of the installed FigureFlow evidence verifier on actual rebuilds.

Temporary files are the only mutation targets. A rejected PDF counts as a useful
test only if it fails the *specific* check corresponding to the injected fault.
"""
from __future__ import annotations

import argparse
from collections import Counter
import copy
import hashlib
import importlib.util
import itertools
import json
from pathlib import Path
import tempfile

import numpy as np
import pymupdf as pdf
from PIL import Image


def _load_verifier():
    src = Path(__file__).resolve().parents[2] / "skill/design-research-figures/scripts/verify_evidence_pair.py"
    spec = importlib.util.spec_from_file_location("figureflow_evidence_pair_qa", src)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


qa = _load_verifier()


def _summary(report, expected=(), **observed):
    failures = report["failures"]
    ok = (report["passed"] and not failures if not expected else
          (not report["passed"] and all(k in failures for k in expected)))
    return dict(passed=bool(ok), expected_tags=list(expected), actual_failures=failures, **observed)


def _stamps(page):
    return Counter((i["digest"].hex(), i["width"], i["height"]) for i in page.get_image_info(hashes=True))


def _paired_images(page, slots):
    images = page.get_image_info(xrefs=True)
    uses = Counter(i["xref"] for i in images)
    sels = []
    for s in slots:
        rect = pdf.Rect(s["candidate"])
        match = [im for im in images if max(abs(x-y) for x,y in zip(rect, im["bbox"])) < .85]
        im = match[0] if len(match) == 1 and match[0]["xref"] > 0 and uses[match[0]["xref"]] == 1 else None
        pic = page.get_pixmap(clip=rect, matrix=pdf.Matrix(1,1), colorspace=pdf.csRGB, alpha=False).pil_image()
        thumb = np.array(pic.resize((40,40), Image.Resampling.BILINEAR)).astype(np.int16)
        sels.append((s, rect, im, thumb))
    pairs = []
    for a,b in itertools.combinations(sels,2):
        if a[1].intersects(b[1]):
            continue
        shape_factor = max(max(l/r,r/l) for l,r in zip((a[1].width,a[1].height),(b[1].width,b[1].height)))
        if shape_factor > 1.18:
            continue
        contrast = float(np.abs(a[3]-b[3]).mean())
        genuine = bool(a[2] and b[2] and a[2]["xref"] != b[2]["xref"] and a[2]["digest"] != b[2]["digest"])
        # Avoid a meaningless positive: similar adjacent video frames may look identical.
        if contrast < 9:
            continue
        pairs.append((genuine,contrast,-shape_factor,a,b))
    if not pairs:
        raise ValueError("No visibly distinct, similarly sized nonoverlapping pair for this challenge")
    return max(pairs,key=lambda p:p[:3])


def _swap(candidate, path, slots):
    with pdf.open(candidate) as d:
        p = d[0]
        genuine, contrast, _, a, b = _paired_images(p, slots)
        before = _stamps(p)
        if genuine:
            # Replace the image dictionaries and streams at their existing resource xrefs.
            # Two untouched placements now refer to each other's original content.
            x,y = a[2]["xref"], b[2]["xref"]
            tmp = d.get_new_xref()
            d.update_object(tmp, "<<>>")
            d.xref_copy(x,tmp)
            d.xref_copy(y,x)
            d.xref_copy(tmp,y)
            mode = "exchange-native-image-resources"
        else:
            # No independently and uniquely addressable pair: keep this weaker case explicit.
            aa,bb = [p.get_pixmap(clip=s[1], matrix=pdf.Matrix(3,3), colorspace=pdf.csRGB, alpha=False)
                     for s in (a,b)]
            p.insert_image(a[1],stream=bb.tobytes("png"),keep_proportion=False)
            p.insert_image(b[1],stream=aa.tobytes("png"),keep_proportion=False)
            mode = "overlay-swapped-visible-crops"
        d.save(path,garbage=4,deflate=True)
    with pdf.open(path) as reopened:
        same = before == _stamps(reopened[0])
    return [a[0]["id"],b[0]["id"]], dict(mode=mode, image_multiset_unchanged=same,
                                         thumbnail_mean_abs_difference=round(contrast,4))


def run_challenges(src, case_dir, contract):
    """Return a JSON-serializable record; never modify the original or rebuild."""
    source, folder = Path(src), Path(case_dir)
    if isinstance(contract,(str,Path)):
        contract = json.loads(Path(contract).read_text())
    ref,cand = folder/"reference.pdf", folder/"candidate.pdf"
    verify = lambda variant, spec=contract: qa.verify(ref,variant,spec,source)
    clean = verify(cand)
    if not clean["passed"]:
        raise ValueError(f"Clean candidate failed before counterfactuals: {clean['failures']}")
    checks = {}
    with tempfile.TemporaryDirectory(prefix="figureflow-counterfactuals-") as tmp:
        t = Path(tmp)
        with pdf.open(cand) as d:
            # Change nonprinting metadata as well, so this is never an identity/copy operation.
            d.set_metadata({"title":d.metadata.get("title",""),"keywords":"FigureFlow benign PDF repack"})
            d.save(t/"repacked.pdf",garbage=4,deflate=True,use_objstms=1)
        changed = hashlib.sha256(cand.read_bytes()).digest() != hashlib.sha256((t/"repacked.pdf").read_bytes()).digest()
        rec = _summary(verify(t/"repacked.pdf"), bytes_changed=changed)
        with pdf.open(cand) as before,pdf.open(t/"repacked.pdf") as after:
            equal = {str(mm):qa.canvas(before[0],mm).tobytes() == qa.canvas(after[0],mm).tobytes() for mm in qa.WIDTHS_MM}
        rec["between_control_and_candidate_equal_rgb"]=equal
        rec["passed"] &= changed and all(equal.values())
        checks["unchanged_repack"] = rec

        keys,details = _swap(cand,t/"swap.pdf",contract["slots"])
        rec = _summary(verify(t/"swap.pdf"), [k+":evidence-at-position" for k in keys], swapped_slots=keys, **details)
        if details["mode"] == "exchange-native-image-resources":
            rec["passed"] &= details["image_multiset_unchanged"]
        checks["slot_swap"] = rec

        # Remount using the actual PDF transformation (never a resized comparison screenshot).
        # Tell the verifier the variant's true slot boxes, so failure is not stale coordinates.
        factor=1.08
        altered = copy.deepcopy(contract)
        for s in altered["slots"]+altered["labels"]:
            s["candidate"] = [v*factor if i%2==0 else v for i,v in enumerate(s["candidate"])]
        with pdf.open(cand) as orig,pdf.open() as variant:
            b=orig[0].rect
            q=variant.new_page(width=b.width*factor,height=b.height)
            q.show_pdf_page(q.rect,orig,0,keep_proportion=False)
            variant.save(t/"stretch.pdf",deflate=True)
        outcome=verify(t/"stretch.pdf",altered)
        checks["horizontal_stretch"]=_summary(outcome, ["page:source-relative-aspect"] +
            [s["id"]+":source-relative-aspect" for s in contract["slots"]],
            observed_relative_stretch=outcome["page_stretch"])

        # An opaque overpaint preserves the text object; here a visual rejection is mandatory.
        counts=Counter(l["text"] for l in contract["labels"])
        label=min(contract["labels"],key=lambda s:(counts[s["text"]],-len(s["text"])))
        rect=pdf.Rect(label["candidate"])
        with pdf.open(cand) as d:
            p=d[0]
            p.draw_rect((rect+(-1,-1,1,1)) & p.rect,fill=(1,1,1),color=None,overlay=True)
            d.save(t/"cover.pdf",deflate=True)
        with pdf.open(t/"cover.pdf") as d:
            still_text=qa.has_phrase(qa.words(d[0],rect),label["text"])
            dark=max(np.asarray(qa.crop(qa.canvas(d[0],mm),d[0],rect).convert("L")).min() < 170 for mm in qa.WIDTHS_MM)
        rec=_summary(verify(t/"cover.pdf"),[label["text"]+":visible-printed-label"],
                     label=label["text"], text_still_extracts=still_text, any_visible_dark_pixel_after=bool(dark))
        rec["passed"] &= still_text and not dark and label["text"]+":native-candidate-text" not in rec["actual_failures"]
        checks["covered_label"]=rec

        with pdf.open(cand) as orig,pdf.open() as variant:
            b=orig[0].rect; q=variant.new_page(width=b.width,height=b.height)
            q.insert_image(q.rect,stream=orig[0].get_pixmap(matrix=pdf.Matrix(4,4),colorspace=pdf.csRGB,alpha=False).tobytes("png"),
                           keep_proportion=False)
            variant.save(t/"flat.pdf",deflate=True)
        final=verify(t/"flat.pdf")
        checks["flattened_candidate"]=_summary(final,
            ["editability:flattened-page",label["text"]+":native-candidate-text"],
            full_page_visual_diagnostics=final["full_page_visual_diagnostics"])
    return {"id":contract["id"],"passed":all(r["passed"] for r in checks.values()),"checks":checks}


if __name__ == "__main__":
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",required=True,type=Path)
    ap.add_argument("--case-dir",required=True,type=Path)
    ap.add_argument("--output",required=True,type=Path)
    a=ap.parse_args()
    output=run_challenges(a.source,a.case_dir,a.case_dir/"contract.json")
    a.output.write_text(json.dumps(output,ensure_ascii=False,indent=2)+"\n")
    raise SystemExit(0 if output["passed"] else 1)
