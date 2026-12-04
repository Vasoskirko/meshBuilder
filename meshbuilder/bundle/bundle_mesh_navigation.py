"""A bounded view-only mesh while dragging/zooming, restored after input stops."""
import math
import numpy as np
from matplotlib.collections import LineCollection
from PySide6.QtCore import QObject,QTimer


class MeshNavigation(QObject):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.originals=[];self.preview=None
        self.timer=QTimer(self);self.timer.setSingleShot(True);self.timer.setInterval(160)
        self.timer.timeout.connect(self.finish)

    def begin(self):
        result=self.owner.current_mesh_result
        if result is None:return
        if self.preview is not None:
            self.settle();return
        points=sum(x.size for x,y in result.blocks)
        if points<=40000:return
        stride=max(self.owner.combo_detail.currentData() or 1,math.ceil(math.sqrt(2*points/18000)))
        segments=[];colors=[];palette=('#1f77b4','#ff7f0e','#2ca02c','#d62728','#9467bd','#8c564b')
        for k,(x,y) in enumerate(result.blocks):
            ii=np.unique(np.r_[np.arange(0,x.shape[0],stride),x.shape[0]-1])
            jj=np.unique(np.r_[np.arange(0,x.shape[1],stride),x.shape[1]-1])
            index=np.ix_(ii,jj)
            v=np.stack((x[index],y[index]),axis=-1)*1000
            lines=[v[i] for i in range(len(ii))]+[v[:,j] for j in range(len(jj))]
            segments.extend(lines);colors.extend([palette[k%len(palette)]]*len(lines))
        ax=self.owner.ax_mesh
        artists=[a for a in ax.collections if isinstance(a,LineCollection)]
        artists.extend(t for t in ax.texts if t.get_gid()=='mesh-block-label')
        self.originals=[a for a in artists if a.get_visible()]
        for artist in self.originals:artist.set_visible(False)
        self.preview=LineCollection(segments,colors=colors,linewidths=.5,alpha=.85)
        self.preview.set_gid('mesh-navigation-preview');ax.add_collection(self.preview,autolim=False)
        self.settle()

    def settle(self):
        if self.preview is not None:self.timer.start()

    def finish(self,redraw=True):
        self.timer.stop()
        if self.preview is None:return
        if self.preview.axes is self.owner.ax_mesh:self.preview.remove()
        self.preview=None
        for artist in self.originals:
            if artist.axes is self.owner.ax_mesh:artist.set_visible(True)
        self.originals=[]
        if redraw:self.owner.canvas_mesh.draw_idle()
