"""Reproducible Qt offscreen section-render benchmark; does not build CFD cells."""
import argparse
import json
import os
from pathlib import Path
import statistics
import sys
import time

os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from PySide6.QtWidgets import QApplication
from meshbuilder.bundle.bundle_subchannel_builder import BundleBuilderWindow


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--size',type=float,default=235.1,help='Размер под ключ, мм')
    parser.add_argument('--frames',type=int,default=5)
    parser.add_argument('--output',type=Path,help='JSON с результатом измерения')
    args=parser.parse_args()
    if not 15<=args.size<=300 or not 1<=args.frames<=1000:parser.error('size: 15…300 мм; frames: 1…1000')
    app=QApplication.instance() or QApplication([])
    window=BundleBuilderWindow();window.resize(1500,1050);window.show();app.processEvents()
    try:
        window.s_flat_spin.setValue(args.size)
        start=time.perf_counter();window.on_rebuild_geometry(silent=True);app.processEvents()
        rebuild=time.perf_counter()-start
        window.canvas.draw();frames=[]
        for _ in range(args.frames):
            x0,x1=window.ax.get_xlim();window.ax.set_xlim(x0+.5,x1+.5)
            start=time.perf_counter();window.canvas.draw();frames.append(time.perf_counter()-start)
        result=dict(size_mm=args.size,rods=len(window.model.rods),subchannels=len(window.model.subchannels),
            canvas_pixels=[window.canvas.width(),window.canvas.height()],
            patches=len(window.ax.patches),collections=len(window.ax.collections),
            texts=len(window.ax.texts),visible_texts=sum(t.get_visible() for t in window.ax.texts),
            rebuild_s=rebuild,draw_median_s=statistics.median(frames),draws_s=frames)
        text=json.dumps(result,ensure_ascii=False,indent=2)
        print(text)
        if args.output:args.output.write_text(text+'\n',encoding='utf-8')
    finally:window.close()


if __name__=='__main__':main()
