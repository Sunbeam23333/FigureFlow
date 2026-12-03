"""Compose the controlled, four-panel FreePose teaser on a new blank PDF page."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pymupdf as pdf

TEMPLATE = Path(__file__).with_name("template.json")


def named_font(page, resource):
    matches = [font for font in page.get_fonts() if font[4] == resource]
    if len(matches) != 1:
        raise ValueError(f"Required native font resource missing/ambiguous: {resource}")
    return matches[0]


def number(value):
    return f"{value:.7f}".rstrip("0").rstrip(".")


def positioned_text(panel, style):
    """Ordinary editable label -> TJ array using the few original typographic kerns."""
    chunks, current = [], []
    adjustments = panel.get("kerning_after", {})

    def flush():
        if current:
            value = "".join(current)
            chunks.append("(" + value.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")")
            current.clear()

    for index, c in enumerate(panel["label"]):
        if c == " ":
            flush()
            chunks.append(str(-style["word_space_1000em"]))
        else:
            current.append(c)
        if str(index) in adjustments:
            flush()
            chunks.append(str(adjustments[str(index)]))
    flush()
    return "[" + " ".join(chunks) + "] TJ"


def source_images(page, box):
    results = {}
    for image in page.get_image_info(xrefs=True):
        if box.contains(pdf.Rect(image["bbox"])):
            key = image["digest"].hex()
            if key in results:
                raise ValueError(f"Repeated image placement: {key}")
            results[key] = image
    return results


def label_boxes(page, boundary):
    result = {}
    for block in page.get_text("dict", clip=boundary, flags=pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES)["blocks"]:
        for line in block.get("lines", ()):
            for span in line["spans"]:
                result[span["text"]] = pdf.Rect(span["bbox"])
    return result


def save(doc, path):
    doc.save(path, garbage=4, deflate=True, no_new_id=True)


def compose(source, out, spec):
    """The caller has already validated the full paper's immutable SHA-256."""
    crop = pdf.Rect(spec["source_crop"])
    page_index = spec["source_page"] - 1
    page = source[page_index]
    images = source_images(page, crop)
    expected = {p["source_pixel_md5"] for p in spec["panels"]}
    if set(images) != expected:
        raise ValueError("Figure is not composed of the four registered photographic/rendered assets.")
    style = spec["label_style"]
    font = named_font(page, style["source_font_resource"])
    if font[3].split("+")[-1] != style["source_font"]:
        raise ValueError(f"Unexpected source font: {font}")
    labels = label_boxes(page, crop)
    if set(labels) != {p["label"] for p in spec["panels"]}:
        raise ValueError("Original native panel labels changed.")
    out.mkdir(parents=True, exist_ok=True)
    with pdf.open() as ref:
        standalone = ref.new_page(width=crop.width, height=crop.height)
        standalone.show_pdf_page(standalone.rect, source, page_index, clip=crop)
        save(ref, out / "reference.pdf")

    # Use a temporary donor page solely to graft the four original image streams
    # and embedded font in memory. It is deleted BEFORE serialization; garbage
    # collection drops its content stream, unused fonts and other page resources.
    with pdf.open() as dest:
        dest.insert_pdf(source, from_page=page_index, to_page=page_index, links=False, annots=False)
        donor = dest[0]
        assets = source_images(donor, crop)
        font_xref = named_font(donor, style["source_font_resource"])[0]
        canvas = dest.new_page(width=crop.width, height=crop.height)
        names, ops = [], []
        for p in spec["panels"]:
            info = assets[p["source_pixel_md5"]]
            if list((info["width"], info["height"])) != p["source_pixels"]:
                raise ValueError(f"Unexpected raster size: {p['id']}")
            x0, y0, x1, y1 = p["dest"]
            name = p["pdf_name"]
            names.append(f"/{name} {info['xref']} 0 R")
            matrix = " ".join(map(number, [x1-x0, 0, 0, y1-y0, x0, crop.height-y1]))
            ops.append(f"q {matrix} cm /{name} Do Q")
        for p in spec["panels"]:
            ops.append(f"BT /PanelLabel {number(style['font_size_pt'])} Tf "
                       f"1 0 0 1 {number(p['label_x'])} {number(crop.height-style['baseline_y'])} Tm "
                       f"{positioned_text(p, style)} ET")
        resources = "<< /XObject << " + " ".join(names) + f" >> /Font << /PanelLabel {font_xref} 0 R >> >>"
        dest.xref_set_key(canvas.xref, "Resources", resources)
        stream = dest.get_new_xref()
        dest.update_object(stream, "<< >>")
        dest.update_stream(stream, ("\n".join(ops) + "\n").encode("ascii"))
        canvas.set_contents(stream)
        dest.delete_page(0)
        save(dest, out / "candidate.pdf")

    shift = pdf.Matrix(1,0,0,1,-crop.x0,-crop.y0)
    # Contract boxes come from both actual documents; template coordinates
    # alone cannot prove that the submitted figure really paints the objects.
    with pdf.open(out / "candidate.pdf") as built:
        candidate = built[0]
        candidate_images = source_images(candidate, candidate.rect)
        candidate_labels = label_boxes(candidate, candidate.rect)
        if (set(candidate_images) != expected or len(candidate.get_fonts()) != 1
                or set(candidate_labels) != set(labels) or len(candidate.get_xobjects()) != 0):
            raise ValueError("Candidate retained unapproved components or lost a label.")
        contract = {k:spec[k] for k in ("id","source_sha256","source_url","source_page","source_crop","evidence_scope")}
        contract["slots"] = []
        contract["labels"] = []
        for p in spec["panels"]:
            key = p["source_pixel_md5"]
            source_image = images[key]
            rgb_sha = hashlib.sha256(pdf.Pixmap(source, source_image["xref"]).samples).hexdigest()
            contract["slots"].append({"id":p["id"],"ref":list(pdf.Rect(source_image["bbox"])*shift),
                "candidate":list(candidate_images[key]["bbox"]),"source_pixels":p["source_pixels"],
                "decoded_pixel_sha256":rgb_sha,"evidence":p["evidence"]})
            # Slight padding respects text extraction's baseline/ascender boxes.
            pad = (-.35,-.35,.35,.35)
            contract["labels"].append({"text":p["label"],"ref":list((labels[p["label"]]*shift)+pad),
                                       "candidate":list(candidate_labels[p["label"]]+pad)})
        (out/"contract.json").write_text(json.dumps(contract, indent=2, ensure_ascii=False)+"\n")


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source",type=Path,required=True)
    ap.add_argument("--out",type=Path,required=True)
    args=ap.parse_args()
    spec=json.loads(TEMPLATE.read_text())
    data=args.source.read_bytes()
    if hashlib.sha256(data).hexdigest()!=spec["source_sha256"]:
        raise SystemExit("Wrong or incomplete paper: expected SHA-256 "+spec["source_sha256"])
    with pdf.open(stream=data,filetype="pdf") as source:
        compose(source,args.out,spec)


if __name__=="__main__":
    main()
