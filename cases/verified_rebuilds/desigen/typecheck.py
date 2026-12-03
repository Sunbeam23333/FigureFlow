"""Complete native line order and actual printed ink for every published word."""
import re

import numpy as np
import pymupdf as pdf


def pair_text(reference, candidate, slots):
    rows = []
    with pdf.open(reference) as a, pdf.open(candidate) as b:
        ref, cand = a[0], b[0]
        scale = 178.0 / 25.4 * 240.0 / ref.rect.width
        def raster(p):
            pm = p.get_pixmap(matrix=pdf.Matrix(scale,scale),colorspace=pdf.csGRAY,alpha=False)
            return np.frombuffer(pm.samples,dtype=np.uint8).reshape(pm.height,pm.width)
        images = [raster(p) for p in (ref,cand)]
        def lines(p, box):
            blocks = p.get_text("dict",clip=box,flags=pdf.TEXT_MEDIABOX_CLIP)["blocks"]
            spans = [line for block in blocks for line in block.get("lines",[])]
            return [re.sub(r"\s+"," ","".join(s["text"] for s in line["spans"])).strip()
                    for line in sorted(spans,key=lambda l:(l["bbox"][1],l["bbox"][0]))]
        for slot in slots:
            left,_,right,bottom = slot["ref"] # fixed source bounds, never the edited template
            region = pdf.Rect(left-.4,bottom,right+.4,ref.rect.height)
            src_text, cand_text = [lines(p,region) for p in (ref,cand)]
            printed = []
            for x0,y0,x1,y1,word,*_ in ref.get_text("words",clip=region,flags=pdf.TEXT_MEDIABOX_CLIP):
                x,y = int(np.floor(scale*x0)),int(np.floor(scale*y0))
                r,s = int(np.ceil(scale*x1)),int(np.ceil(scale*y1))
                ma,mb = [v[y:s,x:r] < 170 for v in images]
                na,nb = int(ma.sum()),int(mb.sum())
                # Same fixed print grid; the locked native composition is close enough for exact
                # spatial overlap rather than a broad dark-pixel count or approximate OCR.
                recall = float((ma & mb).sum()) / max(1,na)
                precision = float((ma & mb).sum()) / max(1,nb)
                printed.append({"text":word,"ref_ink":na,"candidate_ink":nb,
                                "recall":round(recall,5),"precision":round(precision,5),
                                "passed":na>=4 and recall>=.85 and precision>=.85})
            order_ok = (len(src_text)==4 and src_text==cand_text)
            rows.append({"id":slot["id"],"source_lines":src_text,"candidate_lines":cand_text,
                         "native_order_passed":order_ok,"words":printed,
                         "passed":bool(order_ok and printed and all(w["passed"] for w in printed))})
    return {"passed":len(rows)==4 and all(r["passed"] for r in rows),"columns":rows,"width_mm":178,"dpi":240}
