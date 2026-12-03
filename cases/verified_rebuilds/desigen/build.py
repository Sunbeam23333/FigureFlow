"""Recompose Desigen Figure 1 on a blank page: four images, eight paths, native type."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pymupdf as fitz
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ContentStream, DecodedStreamObject, DictionaryObject, IndirectObject, NameObject
from masks import compare_masks
from typecheck import pair_text

HERE = Path(__file__).resolve().parent
FONT = {"TimesNewRomanPS-BoldMT": "/TT2", "TimesNewRomanPSMT": "/TT4", "DengXian": "/TT5"}
EDITION = "ecefef879afafd141cbacea171d3ba7db53e5fee833214318e7f333363ee7b57"
# Review truth is independent of image digests, offsets and ordering in --layout.
AUTHOR_ROLES = ("from-scratch.gundam","from-scratch.tent","fixed-mask.sunset","fixed-mask.flowers")


def f(v):
    return f"{v:.7f}".rstrip("0").rstrip(".") or "0"


def local(rect, crop):
    return [round(x - d, 6) for x, d in zip(rect, [crop.x0, crop.y0] * 2)]


def read_type(page, crop):
    blocks = page.get_text("rawdict", clip=crop, flags=fitz.TEXT_PRESERVE_WHITESPACE)["blocks"]
    return [line for block in blocks for line in block.get("lines", [])]


def glyph_bytes(font, ch):
    if font != "/TT5":
        return ch.encode("cp1252")
    # Sole glyph in this source font's locked ToUnicode map: <7064> -> <00D7>.
    if ch != "×":
        raise ValueError(f"unrecognized glyph in the source multiplication-sign font: {ch}")
    return bytes.fromhex("7064")


def typeset(line, ops, crop, height, dx, dy):
    """Author text operators afresh with original glyph metrics and kerning, not a source form."""
    for span in line["spans"]:
        font = FONT[span["font"]]
        ops.append(f"BT {font} {f(span['size'])} Tf")
        for item in span["chars"]:
            if item.get("synthetic"):
                continue  # producer-created spacing is already in the measured glyph origins
            x, y = item["origin"]
            glyph = glyph_bytes(font, item["c"]).hex()
            ops.append(f"1 0 0 1 {f(x-crop.x0+dx)} {f(height-y+crop.y0-dy)} Tm <{glyph}> Tj")
        ops.append("ET")


def draw_mask(ops, box, height, style):
    x, y, r, b = box
    # The producer's dash starts in the upper left, travelling right (not PDF 're' order).
    rgb = " ".join(f(c) for c in style["RGB"])
    dash = " ".join(f(c) for c in style["dash_pt"])
    ops.append(f"q {rgb} RG 0 J 0 j {f(style['width_pt'])} w [{dash}] 0 d "
               f"{f(x)} {f(height-y)} m {f(r)} {f(height-y)} l "
               f"{f(r)} {f(height-b)} l {f(x)} {f(height-b)} l h S Q")


def mount_original_form(reader, page_number, crop, out):
    """Place the author's original Figure 1 form, excluding unrelated title/footer font resources."""
    source_page=reader.pages[page_number]
    form_name=NameObject("/Im1")
    active=[]
    saved=[]
    matches=[]
    for args,op in ContentStream(source_page.get_contents(),reader).operations:
        if op==b"q":
            saved.append(active.copy())
        elif op==b"Q":
            active=saved.pop()
        elif op==b"cm":
            active.append(" ".join(str(n) for n in args)+" cm")
        elif op==b"Do" and args==[form_name]:
            matches.append(active.copy())
    if len(matches)!=1:
        raise ValueError("Expected exactly one use of the published standalone figure form.")
    w=PdfWriter()
    page=w.add_blank_page(width=crop.width,height=crop.height)
    original=source_page["/Resources"]["/XObject"].raw_get(form_name)
    page[NameObject("/Resources")]=DictionaryObject({NameObject("/XObject"):
        DictionaryObject({NameObject("/PublicationFigure"):original.clone(w)})})
    commands=["q",f"1 0 0 1 {f(-crop.x0)} {f(crop.y1-float(source_page.mediabox.top))} cm",
              *matches[0],"/PublicationFigure Do","Q"]
    stream=DecodedStreamObject()
    stream.set_data(("\n".join(commands)+"\n").encode("ascii"))
    page[NameObject("/Contents")]=w._add_object(stream)
    w.write(out)


def build(source, out, recipe):
    if (hashlib.sha256(source.read_bytes()).hexdigest()!=EDITION or recipe["source_sha256"]!=EDITION
            or recipe["source_page"]!=1 or recipe["source_crop"]!=[63,216,532,341]):
        raise ValueError("Different edition of the paper; refusing to guess bindings.")
    if sorted(c["id"] for c in recipe["columns"])!=sorted(AUTHOR_ROLES):
        raise ValueError("Expected exactly the four author-published semantic roles.")
    out.mkdir(parents=True, exist_ok=True)
    crop = fitz.Rect(recipe["source_crop"])
    height = crop.height
    pn = recipe["source_page"] - 1
    pdf = PdfReader(source)
    writer = PdfWriter()
    candidate = writer.add_blank_page(width=crop.width, height=height)
    images = DictionaryObject()
    fonts = DictionaryObject()
    # Clone ONLY the three font subsets and individually requested image objects, never a form.
    form = pdf.pages[pn]["/Resources"]["/XObject"]["/Im1"]
    for key in FONT.values():
        font = form["/Resources"]["/Font"].raw_get(NameObject(key))
        fonts[NameObject(key)] = font.clone(writer)
    candidate[NameObject("/Resources")] = DictionaryObject({
        NameObject("/XObject"): images, NameObject("/Font"): fonts})
    ops = []
    contract = {k: recipe[k] for k in ("id", "source_sha256", "source_page", "source_crop", "claim")}
    contract.update(evidence_status="implemented", evidence="recomposition of published qualitative outputs; not new model inference",
                    slots=[], labels=[], vector_mask_count=0)
    with fitz.open(source) as paper:
        page = paper[pn]
        bindings = {i["digest"].hex(): i for i in page.get_image_info(xrefs=True) if crop.contains(fitz.Rect(i["bbox"]))}
        source_roles = dict(zip(AUTHOR_ROLES, sorted(bindings.values(),key=lambda i:i["bbox"][0]), strict=True))
        lines = read_type(page, crop)
        mount_original_form(pdf,pn,crop,out/"reference.pdf")
        for number, col in enumerate(recipe["columns"]):
            im = bindings[col["image_md5"]]
            x, y, right, bottom = col["image"]
            name = f"/Evidence{number}"
            images[NameObject(name)] = IndirectObject(im["xref"], 0, pdf).clone(writer)
            w, h = right-x, bottom-y
            # Keep the author's per-image clip as well as its transform. At some paper widths
            # a resampler otherwise paints one extra row at a fractional edge.
            ops.append(f"q {f(x)} {f(height-bottom)} {f(w)} {f(h)} re W n "
                       f"{f(w)} 0 0 {f(h)} {f(x)} {f(height-bottom)} cm {name} Do Q")
            for box in col["boxes"]:
                draw_mask(ops, box, height, recipe["mask_style"])
                contract["vector_mask_count"] += 1
            authored = source_roles[col["id"]]
            contract["slots"].append({"id": col["id"], "ref": local(authored["bbox"],crop), "candidate": col["image"]})
            # Read each text group below its OWN source image. Moving a target asset must not silently
            # redefine its expected location or the source column to which the caption belongs.
            source_box = fitz.Rect(authored["bbox"])
            column = fitz.Rect(source_box.x0 - .5, source_box.y1, source_box.x1 + .5, crop.y1)
            group = [ln for ln in lines if column.contains(fitz.Point(ln["bbox"][:2]))]
            if len(group) != 4:
                raise ValueError(f"{col['id']}: expected three content lines and one layout line, got {len(group)}")
            dx, dy = col["type_offset"]
            for line in group:
                typeset(line, ops, crop, height, dx, dy)
            for label in col["anchors"]:
                hit = page.search_for(label, clip=column)
                if len(hit) != 1:
                    raise ValueError(f"{col['id']}: ambiguous or missing phrase {label!r}")
                b = local((hit[0] + (-.2,-.2,.2,.2)) & crop,crop)
                contract["labels"].append({"text":label,"role":col["id"],"ref":b,
                                           "candidate":[k+d for k,d in zip(b,[dx,dy]*2)]})
    stream = DecodedStreamObject()
    stream.set_data(("\n".join(ops)+"\n").encode("ascii"))
    candidate[NameObject("/Contents")] = writer._add_object(stream)
    writer.add_metadata({"/Title": "Desigen: independent reconstruction of Figure 1",
                         "/Subject":"Source-bound composition; model outputs by the original authors."})
    writer.write(out/"candidate.pdf")
    (out/"contract.json").write_text(json.dumps(contract, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    masks = compare_masks(out/"reference.pdf",out/"candidate.pdf",contract["slots"])
    masks["layout_masks_passed"] = masks["passed"]
    masks["type_check"] = pair_text(out/"reference.pdf",out/"candidate.pdf",contract["slots"])
    masks["passed"] = masks["layout_masks_passed"] and masks["type_check"]["passed"]
    (out/"mask-check.json").write_text(json.dumps(masks,indent=2)+"\n",encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", required=True, type=Path)
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--layout", type=Path, default=HERE/"layout.json")
    args = parser.parse_args()
    build(args.source,args.out,json.loads(args.layout.read_text(encoding="utf-8")))
