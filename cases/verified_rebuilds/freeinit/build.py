"""Rebuild FreeInit Fig. 1 on a blank page using disjoint evidence/font resources."""
import argparse
import hashlib
import json
import re
from pathlib import Path

import pymupdf as pdf

HERE = Path(__file__).resolve().parent


def digest(blob):
    return hashlib.sha256(blob).hexdigest()


def need(condition, reason):
    if not condition:
        raise ValueError(reason)


def n(x):
    return f"{x:.8f}".rstrip("0").rstrip(".") or "0"


def rect_local(rect, crop):
    return [v - (crop.x0 if i % 2 == 0 else crop.y0) for i, v in enumerate(rect)]


class Leaves:
    """Graft only named, typed PDF leaves (including their required font/ICC streams).

    In particular, the author page, figure Form XObject and its drawing operators
    are never imported into the candidate document.
    """
    def __init__(self, source, target):
        self.src = pdf._as_pdf_document(source)
        self.mapping = pdf.Graftmap(target)

    def graft(self, xref):
        m = pdf.mupdf
        src = m.pdf_new_indirect(self.src, xref, 0)
        return m.pdf_to_num(m.pdf_graft_mapped_object(self.mapping.this, src))


def literal(ch):
    return "(" + ch.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)") + ")"


def typeset(row, height, first, widths):
    # TJ advances are rebuilt from template text and measured, editable kerning.
    word, size = row["label"], row["size_pt"]
    positions = row["advances_pt"]
    need(len(positions) == len(word), f"Need a position for each glyph of {word}")
    x, top = row["baseline_pt"]
    ops = []
    for i, ch in enumerate(word):
        code = ord(ch)
        need(0 <= code-first < len(widths) and widths[code-first] > 0, "Glyph absent from source font")
        ops.append(literal(ch))
        if i + 1 < len(word):
            delta = widths[code-first] - (positions[i+1]-positions[i]) * 1000 / size
            ops.append(n(delta))
    return (f"/ICC cs 0 0 0 sc BT /Label {n(size)} Tf 1 0 0 1 {n(x)} {n(height-top)} Tm "
            f"[{' '.join(ops)}] TJ ET")


def build(source, out):
    spec = json.loads((HERE / "template.json").read_text())
    need(digest(source.read_bytes()) == spec["source_sha256"], "Official ECCV PDF SHA-256 mismatch")
    crop = pdf.Rect(spec["crop_pt"])
    out.mkdir(parents=True, exist_ok=True)
    localpage = pdf.Rect(0, 0, crop.width, crop.height)
    contract = {"id": spec["id"], "source_sha256": spec["source_sha256"], "slots": [], "labels": [],
                "source_page": spec["page"], "source_crop": spec["crop_pt"],
                "evidence_status": spec["evidence_status"], "source_url": spec["source_url"]}
    with pdf.open(source) as src, pdf.open() as ref, pdf.open() as candidate:
        paper = src[spec["page"]-1]
        p = ref.new_page(width=crop.width, height=crop.height)
        p.show_pdf_page(p.rect, src, spec["page"]-1, clip=crop)
        ref.save(out / "reference.pdf", garbage=4, deflate=True)
        target = candidate.new_page(width=crop.width, height=crop.height)
        leaves = Leaves(src, candidate)
        font_id = spec["font"]["xref"]
        need(src.xref_get_key(font_id, "Type") == ("name", "/Font"), "Expected author font subset")
        font = leaves.graft(font_id)
        icc = leaves.graft(spec["font"]["color_space_xref"])
        first = int(src.xref_get_key(font_id, "FirstChar")[1])
        widths = list(map(float, re.findall(r"-?[\d.]+", src.xref_get_key(font_id, "Widths")[1])))
        objects, commands = [], []
        source_frames = {im["xref"]: im for im in paper.get_image_info(xrefs=True)}
        spans = [s for b in paper.get_text("dict", clip=crop, flags=0)["blocks"]
                 for line in b["lines"] for s in line["spans"]]
        need(len(spans) == len(spec["strips"]) == 8, "Expected eight separate native source captions")
        for strip in spec["strips"]:
            key = strip["case"] + "/" + strip["condition"]
            for frame in strip["frames"]:
                xref = frame["xref"]
                need(src.xref_get_key(xref, "Subtype") == ("name", "/Image")
                     and digest(src.xref_stream_raw(xref)) == frame["raw_sha256"],
                     f"Image digest mismatch at {key}/{frame['ordinal']}")
                dst = leaves.graft(xref)
                alias = f"Frame{len(objects)+1}"
                objects.append(f"/{alias} {dst} 0 R")
                x, y, right, bottom = frame["place_pt"]
                w, h = right-x, bottom-y
                geom = [n(v) for v in (x, crop.height-bottom, w, h)]
                commands.append(f"q {' '.join(geom)} re W n /Perceptual ri "
                                f"{geom[2]} 0 0 {geom[3]} {geom[0]} {geom[1]} cm /{alias} Do Q")
                contract["slots"].append({
                    "id": f"{key}/display-{frame['ordinal']}", "asset_sha256": frame["raw_sha256"],
                    "role": strip["method"] + (" + FreeInit" if strip["condition"] == "freeinit" else ""),
                    "ref": rect_local(source_frames[xref]["bbox"], crop), "candidate": frame["place_pt"]})
            # Select the immutable source label by content and observed baseline.
            src_label = min((s for s in spans if s["text"] == strip["label"]),
                            key=lambda s: abs(s["origin"][1] - crop.y0 - strip["baseline_pt"][1]))
            commands.append(typeset(strip, crop.height, first, widths))
            box = localpage & pdf.Rect(rect_local(src_label["bbox"], crop))
            contract["labels"].append({"id": key + "/caption", "text": strip["label"],
                                       "ref": list(box), "candidate": list(box)})
        for line in spec["dividers"]:
            a, b = line["start"], line["end"]
            shade = n(line["gray_in_source_icc"]); dash = " ".join(map(n, line["dash"]))
            commands.append(f"q /ICC CS {shade} {shade} {shade} SC {n(line['width'])} w [{dash}] 0 d "
                            f"{n(a[0])} {n(crop.height-a[1])} m {n(b[0])} {n(crop.height-b[1])} l S Q")
        candidate.xref_set_key(target.xref, "Resources",
                               f"<< /Font << /Label {font} 0 R >> /ColorSpace << /ICC {icc} 0 R >> "
                               f"/XObject << {' '.join(objects)} >> >>")
        stream = candidate.get_new_xref()
        candidate.update_object(stream, "<<>>")
        candidate.update_stream(stream, "\n".join(commands).encode("ascii"))
        target.set_contents(stream)
        candidate.set_metadata({"title": "FreeInit — Figure 1 reconstruction", "creator": "FigureFlow"})
        candidate.save(out / "candidate.pdf", garbage=4, deflate=True)
    with pdf.open(out / "candidate.pdf") as doc:
        page = doc[0]
        need(len(page.get_image_info(xrefs=True)) == 32 and not page.get_xobjects(),
             "Candidate must paint 32 individual author images and no figure form")
        words = page.get_text()
        need(all(words.count(row["label"]) >= 1 for row in spec["strips"]), "Unsearchable label")
        need(len(page.get_fonts()) == 1, "Candidate should carry only its one native label font")
    (out / "contract.json").write_text(json.dumps(contract, indent=2) + "\n")


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--source", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    build(args.source, args.out)
