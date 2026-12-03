"""Paper-specific invariant: both printed layout boxes in EACH of the four content examples."""
from __future__ import annotations

import re
import numpy as np
import pymupdf as pdf


def rectangles(page, region):
    boxes = []
    for path in page.get_drawings():
        if path["type"] not in {"s","fs"} or path.get("color") != (1.,1.,1.):
            continue
        dash = tuple(map(float,re.findall(r"-?(?:\d+(?:\.\d*)?|\.\d+)",path["dashes"])))
        for item in path["items"]:
            if item[0] == "re" and region.contains(item[1]):
                boxes.append((item[1],path["width"],dash))
    return sorted(boxes,key=lambda x:(x[0].y0,x[0].x0))


def compare_masks(reference, candidate, slots):
    rows = []
    with pdf.open(reference) as a, pdf.open(candidate) as b:
        p,q = a[0],b[0]
        scale = 178 / 25.4 * 240 / p.rect.width
        def raster(page):
            pix = page.get_pixmap(matrix=pdf.Matrix(scale,scale),colorspace=pdf.csRGB,alpha=False)
            return np.frombuffer(pix.samples,dtype=np.uint8).reshape(pix.height,pix.width,3)
        px,qx = raster(p),raster(q)
        if px.shape != qx.shape:
            return {"passed":False,"reason":"page grid mismatch","columns":[]}
        for slot in slots:
            boxes = rectangles(p,pdf.Rect(slot["ref"]))
            candidates = rectangles(q,pdf.Rect(slot["candidate"]))
            valid = len(boxes) == len(candidates) == 2
            detail = []
            for (box,weight,dash),(other,new_weight,new_dash) in zip(boxes,candidates):
                delta = max(abs(i-j) for i,j in zip(box,other))
                same_style = abs(weight-new_weight)<.01 and len(dash)==len(new_dash) and all(abs(v-w)<.01 for v,w in zip(dash,new_dash))
                x,y,r,bottom = [round(v*scale) for v in box]
                roi = np.zeros(px.shape[:2], dtype=bool)
                halo = max(2,round(scale*.8))
                roi[y-halo:bottom+halo+1,x-halo:r+halo+1] = True
                roi[y+halo+1:bottom-halo,x+halo+1:r-halo] = False
                err = float(np.abs(px[roi].astype(float)-qx[roi].astype(float)).mean())
                detail.append({"max_edge_delta_pt":round(delta,5),"same_dash_and_weight":same_style,"printed_edge_mae_255":round(err,5)})
                valid = valid and delta<=.08 and same_style and err<1.5
            rows.append({"id":slot["id"],"expected":len(boxes),"observed":len(candidates),"boxes":detail,"passed":bool(valid)})
    return {"passed":len(rows)==4 and all(r["passed"] for r in rows),"columns":rows,"width_mm":178,"dpi":240}
