"""Offline native rebuild and verified side-by-side proof. Network access only under 'fetch'."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(ROOT/"skill"/"design-research-figures"/"scripts"))
sys.path.insert(0,str(ROOT/"cases"/"paper_rebuilds"))
from fetch_sources import fetch_one
from verify_evidence_pair import verify, digest
import pymupdf as pdf

EDITIONS=json.loads((HERE/"editions.json").read_text())


def make_book(folder, results):
    paper=(1,1,1); green=(.055,.34,.28); ink=(.10,.15,.16); muted=(.27,.34,.35); line=(.74,.80,.78)
    fonts={"CN":pdf.Font("cjk"),"Latin":pdf.Font("helv"),"Bold":pdf.Font("hebo")}
    with pdf.open() as book:
        for index,(slug,rec) in enumerate(EDITIONS.items(),1):
            path=folder/slug
            with pdf.open(path/"reference.pdf") as l,pdf.open(path/"candidate.pdf") as r:
                w,h=l[0].rect.width,l[0].rect.height
                W=1060; H=math.ceil(254+h); page=book.new_page(width=W,height=H)
                for name,font in fonts.items():page.insert_font(fontname=name,fontbuffer=font.buffer)
                def txt(x,y,s,size=12,face="CN",color=ink):
                    page.insert_text((x,y),s,fontsize=size,fontname=face,color=color)
                page.draw_rect(page.rect,fill=paper,color=None)
                txt(32,26,"FIGUREFLOW   /   FIELD RECONSTRUCTIONS",10,"Bold",green)
                txt(762,26,f"{rec['venue']}   /   FIGURE 1   /   0{index} OF 03",10,"Bold",green)
                txt(32,60,rec["headline"],23);txt(32,82,rec["title"],13,"Latin",muted)
                txt(32,104,rec["story"],11.5)
                page.draw_line((32,117),(W-32,117),color=line,width=.75)
                for cx,tag,doc in [(W*.25,"01   /   REFERENCE    ·    原论文",l),(W*.75,"02   /   REBUILD    ·    独立重建",r)]:
                    txt(cx-w/2,138,tag,11,"CN",green)
                    mount=pdf.Rect(cx-w/2,150,cx+w/2,150+h)
                    page.show_pdf_page(mount,doc,0,keep_proportion=True)
                page.draw_line((W/2,127),(W/2,151+h),color=line,width=.55)
                y=167+h;page.draw_line((32,y),(W-32,y),color=line,width=.75)
                txt(32,y+21,"检查对象",10,"CN",green);txt(101,y+21,rec["preserve"],11)
                txt(32,y+39,"解释边界",10,"CN",green);txt(101,y+39,rec["boundary"],11)
                counts=results[slug]
                txt(32,H-13,f"{len(counts['slots'])} SOURCE-BOUND SLOTS     /     {len(counts['labels'])} LABEL REGIONS     /     PRINT CHECKS: 85 + 178 mm",9,"Bold",muted)
                dest=rec["url"]+"#page="+str(rec["page"])
                txt(W-192,H-13,f"OPEN PAPER  /  PDF p.{rec['page']}",9,"Bold",green)
                page.insert_link({"kind":pdf.LINK_URI,"from":pdf.Rect(W-198,H-28,W-35,H-5),"uri":dest})
        book.set_metadata({"title":"FigureFlow | Three evidence-bound Figure 1 reconstructions","author":"FigureFlow"})
        book.save(folder/"figureflow-case-comparison.pdf",deflate=True,garbage=4)


def run(source_dir,output):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"{output} exists; select a fresh proof directory")
    output.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent,prefix=".verified-") as temp:
        folder=Path(temp)/"proof";folder.mkdir();results={}
        for slug,rec in EDITIONS.items():
            src=source_dir/(slug+".pdf")
            if digest(src)!=rec["sha256"]:raise ValueError(f"{slug}: wrong source PDF")
            dst=folder/slug;dst.mkdir()
            subprocess.run([sys.executable,str(HERE/slug/"build.py"),"--source",str(src),"--out",str(dst)],check=True)
            c=json.loads((dst/"contract.json").read_text())
            if (c["id"],c["source_sha256"],c["source_page"],list(c["source_crop"]),len(c["slots"]))!=(
                slug,rec["sha256"],rec["page"],rec["crop"],rec["expected_slots"]
            ):raise ValueError(f"{slug}: reconstruction does not match independent edition / layout record")
            results[slug]=verify(dst/"reference.pdf",dst/"candidate.pdf",c,src)
            if not results[slug]["passed"]:raise ValueError(f"{slug}: {results[slug]['failures']}")
            if slug=="desigen":
                specialist=json.loads((dst/"mask-check.json").read_text())
                if not specialist["passed"]:raise ValueError("desigen: published case / layout annotation mismatch")
                results[slug]["case_specific"]=specialist
            from challenges import run_challenges
            challenges=run_challenges(src,dst,c)
            if not challenges["passed"]:raise ValueError(f"{slug}: controlled fault or benign control failed: {challenges}")
            results[slug]["challenges"]=challenges
        make_book(folder,results)
        with pdf.open(folder/"figureflow-case-comparison.pdf") as book:
            for page,(slug,rec) in zip(book,EDITIONS.items(),strict=True):
                boxes=rec["crop"];w,h=boxes[2]-boxes[0],boxes[3]-boxes[1]
                # Inspect the saved report, not just standalone figures. Reconstruct its actual
                # mounted pixels at paper width, including any accidental foreground overpaint.
                from verify_evidence_pair import compare_rgb
                from PIL import Image
                printed={}
                for cx,fn in [(265,"reference"),(795,"candidate")]:
                    mount=pdf.Rect(cx-w/2,150,cx+w/2,150+h)
                    with pdf.open(folder/slug/(fn+".pdf")) as doc, pdf.open() as expectation:
                        blank=expectation.new_page(width=page.rect.width,height=page.rect.height)
                        blank.show_pdf_page(mount,doc,0)
                        def img(p):
                            px=p.get_pixmap(matrix=pdf.Matrix(240/72,240/72),clip=mount,alpha=False)
                            return Image.frombytes("RGB",(px.width,px.height),px.samples)
                        m=compare_rgb(img(blank),img(page));printed[fn]=m
                        if m["mae_255"]>.2 or m["over_24_pct"]>.2:raise ValueError(f"{slug}: altered proof panel {fn}: {m}")
                results[slug]["printed_page_240dpi"]=printed
                page.get_pixmap(matrix=pdf.Matrix(240/72,240/72),alpha=False).save(folder/(slug+"-page.png"))
        (folder/"acceptance.json").write_text(json.dumps(results,ensure_ascii=False,indent=2)+"\n")
        folder.rename(output)
    return output/"figureflow-case-comparison.pdf"


def main():
    ap=argparse.ArgumentParser(description=__doc__);sub=ap.add_subparsers(dest="mode",required=True)
    for mode in ("fetch","build"):
        p=sub.add_parser(mode);p.add_argument("--source-dir",required=True,type=Path)
        if mode=="build":p.add_argument("--out",required=True,type=Path)
    a=ap.parse_args()
    if a.mode=="fetch":
        for slug,r in EDITIONS.items():print(slug,fetch_one(slug,(r["url"],r["sha256"]),a.source_dir))
    else:print(run(a.source_dir.resolve(),a.out.resolve()))


if __name__=="__main__":main()
