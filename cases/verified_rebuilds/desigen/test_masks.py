"""Redistributable fault fixtures: never download or embed the original paper in CI."""
import importlib.util
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import pymupdf as pdf

_spec=importlib.util.spec_from_file_location("desigen_mask_qa",Path(__file__).with_name("masks.py"))
_module=importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_module)
_type_spec=importlib.util.spec_from_file_location("desigen_text_qa",Path(__file__).with_name("typecheck.py"))
_type_module=importlib.util.module_from_spec(_type_spec)
_type_spec.loader.exec_module(_type_module)


def fixture(path, fault=None):
    slots=[]
    with pdf.open() as doc:
        page=doc.new_page(width=412,height=65)
        for i in range(4):
            x=4+102*i
            box=pdf.Rect(x,3,x+97,61)
            slots.append(dict(id=f"scene-{i}",ref=list(box),candidate=list(box)))
            page.draw_rect(box,color=None,fill=(.16,.34,.46))
            for j in range(2):
                if fault=="omission" and i==2 and j==0:
                    continue
                b=pdf.Rect(x+9,9+j*22,x+70,18+j*22)
                page.draw_rect(b,color=(1.,1.,1.),width=.65,dashes="[2 .6] 0")
                if fault=="occlusion" and i==2 and j==0:
                    # The native path still exists but is not printed.
                    page.draw_rect(b+(-1,-1,1,1),color=None,fill=(.16,.34,.46))
        doc.save(path)
    return slots


class MaskTests(unittest.TestCase):
    def test_checks_layout_boxes_per_column_including_visible_ink(self):
        with TemporaryDirectory() as td:
            tmp_path=Path(td)
            reference=tmp_path/"source.pdf"
            slots=fixture(reference)
            for fault in (None,"omission","occlusion"):
                candidate=tmp_path/f"{fault}.pdf"
                fixture(candidate,fault)
                result=_module.compare_masks(reference,candidate,slots)
                self.assertEqual(result["passed"],fault is None)
                self.assertEqual([r["id"] for r in result["columns"] if not r["passed"]],
                                 [] if fault is None else ["scene-2"])

    def test_hidden_and_reordered_words_cannot_pass(self):
        def text_fixture(dst, fault=None):
            slots=[]
            with pdf.open() as d:
                p=d.new_page(width=420,height=120)
                for i in range(4):
                    x=4+i*103;box=[x,3,x+98,58];slots.append(dict(id=f"scene-{i}",ref=box,candidate=box))
                    for j,original in enumerate(["Content: red leaf","large bright sky","exactly two words","Layout: fixed"]):
                        line="bright large sky" if fault=="word-order" and (i,j)==(1,1) else original
                        p.insert_text((x+3,69+j*13),line,fontsize=8)
                    if fault=="hidden" and i==1:
                        b=p.search_for("bright",clip=pdf.Rect(x,58,x+98,119))[0]
                        p.draw_rect(b,color=None,fill=(1,1,1))
                d.save(dst)
            return slots
        with TemporaryDirectory() as td:
            tmp=Path(td);ref=tmp/"reference.pdf";slots=text_fixture(ref)
            for fault in (None,"word-order","hidden"):
                dst=tmp/f"{fault}.pdf";text_fixture(dst,fault)
                result=_type_module.pair_text(ref,dst,slots)
                self.assertEqual(result["passed"],fault is None)
                self.assertEqual(result["columns"][1]["native_order_passed"],fault!="word-order")
                self.assertEqual([r["id"] for r in result["columns"] if not r["passed"]],
                                 [] if fault is None else ["scene-1"])


if __name__=="__main__":
    unittest.main()
