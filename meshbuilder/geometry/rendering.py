"""Batched section drawing and viewport-dependent labels; never edits the model."""
from collections import defaultdict
import numpy as np
from matplotlib.collections import PatchCollection


class SectionScene:
    def __init__(self,axes):
        self.axes=axes
        self.patches=[]
        self.labels=[]
        self.connections=[]

    def patch(self,patch):
        # Keep patches out of Axes until batching: their transforms are data-local.
        self.patches.append(patch)

    def label(self,x,y,text,*,span_mm,min_pixels=36,**style):
        artist=self.axes.text(x,y,text,clip_on=True,**style)
        self.labels.append((artist,float(x),float(y),float(span_mm),float(min_pixels)))
        return artist

    def finish(self):
        groups=defaultdict(list)
        for patch in self.patches:groups[patch.get_zorder()].append(patch)
        for zorder,patches in groups.items():
            self.axes.add_collection(PatchCollection(patches,match_original=True,zorder=zorder))
        self.patches.clear()
        self.positions=np.array([(x,y,span,threshold) for _,x,y,span,threshold in self.labels],dtype=float).reshape(-1,4)
        for signal in ('xlim_changed','ylim_changed'):
            self.connections.append(self.axes.callbacks.connect(signal,self.update_labels))
        self.update_labels()

    def update_labels(self,*_):
        if not self.labels:return
        x0,x1=sorted(self.axes.get_xlim());y0,y1=sorted(self.axes.get_ylim())
        if x1<=x0 or y1<=y0:return
        box=self.axes.get_window_extent()
        scale=min(box.width/(x1-x0),box.height/(y1-y0))/(self.axes.figure.dpi/100.)
        x,y,span,threshold=self.positions.T
        visible=(x>=x0)&(x<=x1)&(y>=y0)&(y<=y1)&(span*scale>=threshold)
        for (artist,*_),show in zip(self.labels,visible):
            if artist.get_visible()!=bool(show):artist.set_visible(bool(show))

    def disconnect(self):
        for connection in self.connections:self.axes.callbacks.disconnect(connection)
        self.connections.clear()
