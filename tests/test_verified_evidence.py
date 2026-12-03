"""Offline scientific-figure QA tests; all imagery here is synthetic, not published."""
import copy
import hashlib
import io
from pathlib import Path
import tempfile
import unittest

try:
    import numpy as np
    import pymupdf as pdf
    from PIL import Image
    from cases.verified_rebuilds import challenges
except ModuleNotFoundError as e:
    if e.name not in {"numpy", "pymupdf", "PIL"}:
        raise
    challenges = None


@unittest.skipUnless(challenges, "requires the optional PDF reproduction dependencies")
class EvidenceContractTest(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory(prefix="ff-synthetic-pair-")
        self.addCleanup(temp.cleanup)
        self.folder=Path(temp.name)
        self.source=self.folder/"source.pdf"
        rects=[[12,8,62,48],[83,8,133,48]]
        with pdf.open() as doc:
            page=doc.new_page(width=145,height=66)
            for rgb,rect in zip(((203,0,35),(40,110,226)),rects):
                im=Image.new("RGB",(50,40),rgb)
                # Independent assets and same aspect; make within-panel details nonuniform.
                im.paste((255,250,243),(5,8,12,15))
                buf=io.BytesIO();im.save(buf,format="PNG")
                page.insert_image(pdf.Rect(rect),stream=buf.getvalue())
            page.insert_text((16,60),"Dataset",fontsize=8)
            page.insert_text((85,60),"Output",fontsize=8)
            words=page.get_text("words")
            doc.save(self.source)
        self.ref=self.folder/"reference.pdf";self.cand=self.folder/"candidate.pdf"
        # Synthetic control: both standalone pages are initially the same valid drawing.
        self.ref.write_bytes(self.source.read_bytes());self.cand.write_bytes(self.source.read_bytes())
        self.spec={"id":"synthetic-test","source_sha256":hashlib.sha256(self.source.read_bytes()).hexdigest(),
                   "source_page":1,"source_crop":[0,0,145,66],
                   "slots":[{"id":str(i),"ref":b,"candidate":b} for i,b in enumerate(rects)],
                   "labels":[{"text":w[4],"ref":list(w[:4]),"candidate":list(w[:4])} for w in words]}

    def test_mutations_and_lossless_control(self):
        result=challenges.run_challenges(self.source,self.folder,self.spec)
        self.assertTrue(result["passed"],result)
        self.assertEqual(set(result["checks"]),{"unchanged_repack","slot_swap","horizontal_stretch","covered_label","flattened_candidate"})
        swap=result["checks"]["slot_swap"]
        self.assertEqual(swap["mode"],"exchange-native-image-resources")
        self.assertTrue(swap["image_multiset_unchanged"])
        self.assertCountEqual(swap["actual_failures"],["0:evidence-at-position","1:evidence-at-position"])
        cover=result["checks"]["covered_label"]
        self.assertTrue(cover["text_still_extracts"])
        self.assertFalse(cover["any_visible_dark_pixel_after"])
        self.assertTrue(all(result["checks"]["unchanged_repack"]["between_control_and_candidate_equal_rgb"].values()))

    def test_native_clip_excludes_both_text_and_ink(self):
        # Crop off the label row physically while keeping the paper-size canvas and both assets.
        with pdf.open(self.cand) as src,pdf.open() as target:
            p=target.new_page(width=145,height=66)
            kept=pdf.Rect(0,0,145,49)
            p.show_pdf_page(kept,src,0,clip=kept)
            output=self.folder/"clipped.pdf";target.save(output)
        r=challenges.qa.verify(self.ref,output,self.spec,self.source)
        self.assertFalse(r["passed"])
        for label in self.spec["labels"]:
            self.assertIn(label["text"]+":native-candidate-text",r["failures"])
            self.assertIn(label["text"]+":visible-printed-label",r["failures"])
        self.assertFalse(any(x.endswith(":evidence-at-position") for x in r["failures"]))

    def test_uniform_mount_is_not_a_stretch(self):
        f=.8;spec=copy.deepcopy(self.spec)
        for s in spec["slots"]+spec["labels"]:
            s["candidate"]=[t*f for t in s["candidate"]]
        with pdf.open(self.cand) as src,pdf.open() as dest:
            p=dest.new_page(width=145*f,height=66*f)
            p.show_pdf_page(p.rect,src,0)
            output=self.folder/"uniform.pdf";dest.save(output)
        r=challenges.qa.verify(self.ref,output,spec,self.source)
        self.assertTrue(r["passed"],r["failures"])
        self.assertAlmostEqual(r["page_stretch"],1.,places=5)
        authored=np.array([[2.1,0.],[0.,.7]])
        rotation=np.array([[0.,-1.],[1.,0.]])
        self.assertAlmostEqual(challenges.qa.relative_stretch(authored,.8*rotation@authored),1.,places=8)

    def test_locked_source_must_match(self):
        bad=dict(self.spec,source_sha256="0"*64)
        with self.assertRaisesRegex(ValueError,"locked edition"):
            challenges.qa.verify(self.ref,self.cand,bad,self.source)


if __name__=="__main__":
    unittest.main()
