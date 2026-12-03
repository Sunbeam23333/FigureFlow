"""Check source-bound evidence and live labels in two PDF figures; no aesthetic score."""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import re
import unicodedata
from pathlib import Path

import numpy as np
import pymupdf as pdf
from PIL import Image, ImageFilter

WIDTHS_MM = (85, 178)
DPI = 240


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def relative_stretch(reference, candidate):
    """Scale- and rotation-invariant singular-value ratio relative to authored placement."""
    relative = np.array(candidate) @ np.linalg.inv(reference)
    singular = np.linalg.svd(relative, compute_uv=False)
    return float(singular[0] / singular[-1]) if singular[-1] > 0 else math.inf


def canvas(page, mm):
    scale = mm * DPI / 25.4 / page.rect.width
    p = page.get_pixmap(matrix=pdf.Matrix(scale, scale), colorspace=pdf.csRGB, alpha=False)
    return Image.frombytes("RGB", (p.width, p.height), p.samples)


def region(box, page):
    if len(box) != 4 or not all(math.isfinite(i) for i in box):
        raise ValueError("invalid evidence bounds")
    r = pdf.Rect(box)
    if r.is_empty or not (page.rect + (-.05, -.05, .05, .05)).contains(r):
        raise ValueError(f"bounds outside standalone page: {box}")
    return r


def crop(img, page, r):
    # Same pixel grid for both files when page dimensions agree.
    x, y = img.width / page.rect.width, img.height / page.rect.height
    return img.crop((math.floor(r.x0*x), math.floor(r.y0*y), math.ceil(r.x1*x), math.ceil(r.y1*y)))


def compare_rgb(a, b):
    if a.size != b.size:
        b = b.resize(a.size, Image.Resampling.LANCZOS)
    va = np.asarray(a).astype(np.int16)
    diff = np.abs(va - np.asarray(b, dtype=np.int16))
    return {"mae_255": round(float(diff.mean()), 6),
            "changed_pixels_pct": round(float(np.any(diff, axis=2).mean()*100), 6),
            "over_24_pct": round(float((diff.max(axis=2)>24).mean()*100), 6)}


def review_hints(a,b):
    """Prioritize visible differences for a reader; this is not a gate or upstream FigMirror code."""
    if a.size!=b.size:
        b=b.resize(a.size, Image.Resampling.LANCZOS)
    out=[]
    for row in range(4):
        for col in range(6):
            box=(col*a.width//6,row*a.height//4,(col+1)*a.width//6,(row+1)*a.height//4)
            m=compare_rgb(a.crop(box),b.crop(box))
            if m["changed_pixels_pct"]>0:out.append({"row":row+1,"column":col+1,**m})
    return sorted(out,key=lambda x:x["mae_255"],reverse=True)[:3]


def words(page, box):
    # Materialize the clip-aware TextPage: default get_textbox may return clipped-away words.
    tp = page.get_textpage(flags=pdf.TEXT_MEDIABOX_CLIP)
    return page.get_textbox(box, textpage=tp)


def has_phrase(string, phrase):
    # Preserve punctuation and case. PDF splits can add artificial spaces inside words.
    norm = lambda s: re.sub(r"\s+", "", unicodedata.normalize("NFKC", s))
    return bool(norm(phrase)) and norm(phrase) in norm(string)


def ink_evidence(a, b):
    if a.size != b.size:
        b = b.resize(a.size, Image.Resampling.LANCZOS)
    # A bounded dark-ink witness, not OCR: always pair it with native phrase/ROI checks.
    ma = np.asarray(a.convert("L")) < 170
    mb = np.asarray(b.convert("L")) < 170
    def nearby(m):
        return np.asarray(Image.fromarray(m.astype("uint8")*255).filter(ImageFilter.MaxFilter(5))) > 0
    na, nb = int(ma.sum()), int(mb.sum())
    return {"ref_ink":na, "candidate_ink":nb, "ink_ratio":round(nb/max(1,na),5),
            "reference_ink_recalled":round(float((ma & nearby(mb)).sum())/max(1,na),5)}


def native_matrices(page, rect):
    # Only compare per-pixel native transforms when the whole image really fills the slot.
    matches=[]
    for image in page.get_image_info():
        bound=pdf.Rect(image["bbox"])
        if max(abs(x-y) for x,y in zip(bound,rect)) > max(.8, .012*min(rect.width,rect.height)):
            continue
        a,b,c,d,*_ = image["transform"]
        matrix=np.array([[a,c],[b,d]]) @ np.diag([1/image["width"],1/image["height"]])
        if abs(np.linalg.det(matrix))>1e-12:
            matches.append(matrix)
    return matches


def verify(reference, candidate, contract, source):
    if digest(source)!=contract["source_sha256"]:
        raise ValueError("source paper does not match locked edition")
    slots, labels = contract["slots"], contract["labels"]
    if not slots or not labels or len({s["id"] for s in slots})!=len(slots):
        raise ValueError("declare separate, uniquely named evidence slots and native labels")
    failures=[]
    def gate(test, tag):
        if not test: failures.append(tag)
    with pdf.open(reference) as ref, pdf.open(candidate) as cand, pdf.open(source) as original, pdf.open() as witness:
        if len(ref)!=1 or len(cand)!=1:
            raise ValueError("expected two single-page standalone PDF figures")
        p,q=ref[0],cand[0]
        pn=contract["source_page"]
        if type(pn)!=int or not 1<=pn<=len(original):
            raise ValueError("invalid one-based source page")
        source_box=region(contract["source_crop"],original[pn-1])
        independent=witness.new_page(width=source_box.width,height=source_box.height)
        independent.show_pdf_page(independent.rect,original,pn-1,clip=source_box,keep_proportion=False)
        gate(max(abs(v-w) for v,w in zip(independent.rect,p.rect))<=.10,"reference:source-page-size")
        frames={mm:(canvas(p,mm),canvas(q,mm)) for mm in WIDTHS_MM}
        witnesses={mm:compare_rgb(canvas(independent,mm),frames[mm][0]) for mm in WIDTHS_MM}
        gate(all(m["mae_255"]<=.4 and m["over_24_pct"]<=.5 for m in witnesses.values()),"reference:source-page-crop")
        metrics={mm:compare_rgb(*pair) for mm,pair in frames.items()}
        dims=relative_stretch(np.diag([p.rect.width,p.rect.height]),np.diag([q.rect.width,q.rect.height]))
        gate(dims<=1.02,"page:source-relative-aspect")
        # Explicit topology check prevents a solitary full-page image, even with a hidden text layer.
        image_bounds=[pdf.Rect(im["bbox"]) for im in q.get_image_info() if q.rect.intersects(pdf.Rect(im["bbox"]))]
        gate(not any((r & q.rect).get_area()>.93*q.rect.get_area() for r in image_bounds),"editability:flattened-page")
        report={"id":contract["id"],"source_sha256":contract["source_sha256"],"reference_sha256":digest(reference),
                "candidate_sha256":digest(candidate),"widths_mm":list(WIDTHS_MM),"dpi":DPI,"page_stretch":dims,
                "source_crop_witness":witnesses,"full_page_visual_diagnostics":metrics,
                "advisory_regions_4x6":review_hints(*frames[178]),"slots":[],"labels":[]}
        for s in slots:
            key=s["id"];a,b=region(s["ref"],p),region(s["candidate"],q)
            ra,rb=native_matrices(p,a),native_matrices(q,b)
            geometry=relative_stretch(np.diag([a.width,a.height]),np.diag([b.width,b.height]))
            native=relative_stretch(ra[0],rb[0]) if len(ra)==len(rb)==1 else None
            gate(geometry<=1.02 and (native is None or native<=1.02),f"{key}:source-relative-aspect")
            pos=max(abs(u/r-v/t) for u,v,r,t in zip(a,b,[p.rect.width,p.rect.height]*2,[q.rect.width,q.rect.height]*2))
            gate(pos<=.004,f"{key}:placement")
            # The candidate must actually paint an individually placed asset at this position.
            painted=any((r & b).get_area()>=.72*b.get_area() and (r & b).get_area()>=.70*r.get_area() for r in image_bounds)
            gate(painted,f"{key}:separate-asset")
            values={mm:compare_rgb(crop(x,p,a),crop(y,q,b)) for mm,(x,y) in frames.items()}
            gate(all(m["mae_255"]<=4 and m["over_24_pct"]<=6 for m in values.values()),f"{key}:evidence-at-position")
            report["slots"].append({"id":key,"box_stretch":geometry,"native_stretch":native,
                                    "placement_error_fraction":pos,"independent_image":painted,"rendered":values})
        for s in labels:
            text=s["text"];a,b=region(s["ref"],p),region(s["candidate"],q)
            if not s.get("reference_raster",False):
                gate(has_phrase(words(p,a),text),f"{text}:source-text")
            gate(has_phrase(words(q,b),text),f"{text}:native-candidate-text")
            pos=max(abs(u/r-v/t) for u,v,r,t in zip(a,b,[p.rect.width,p.rect.height]*2,[q.rect.width,q.rect.height]*2))
            gate(pos<=.004,f"{text}:label-placement")
            vals={mm:ink_evidence(crop(x,p,a),crop(y,q,b)) for mm,(x,y) in frames.items()}
            gate(all(m["ref_ink"]>=5 and .5<=m["ink_ratio"]<=1.8 and m["reference_ink_recalled"]>=.72
                     for m in vals.values()),f"{text}:visible-printed-label")
            report["labels"].append({"text":text,"source_is_raster":s.get("reference_raster",False),"rendered":vals})
    report["failures"]=failures
    report["passed"]=not failures
    return report


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    for key in ("reference","candidate","contract","source","output"):
        parser.add_argument("--"+key,type=Path,required=True)
    a=parser.parse_args(); result=verify(a.reference,a.candidate,json.loads(a.contract.read_text()),a.source)
    a.output.write_text(json.dumps(result,ensure_ascii=False,indent=2)+"\n")
    return 0 if result["passed"] else 1


if __name__=="__main__":
    raise SystemExit(main())
