"""Geometry-only block boundaries; no mesh cells or normal distributions."""
import numpy as np
from meshbuilder.meshing.mesh_subchannel import order_ccw,find_equi_clearance_point,_unwrap_angle
from meshbuilder.geometry.peripheral_common import wall_layout,sample_row


def outlines(model,center_method):
    result=[]
    for sid in sorted(model.selected_subchannels):
        sub=model.subchannels[sid]
        if sub.sub_type in ('peripheral','corner'):
            rows=[sample_row(row,49) for row in wall_layout(model,sid)[0]]
        else:
            rods=[model.rods[rid] for rid in sub.rod_ids]
            if len(rods)!=3:continue
            data=[]
            for rod in rods:data.extend((np.array([rod.x,rod.y])*1e-3,rod.diameter*.5e-3))
            a,ra,b,rb,c,rc=order_ccw(*data)
            center=(a+b+c)/3 if center_method=='centroid' else find_equi_clearance_point(a,ra,b,rb,c,rc)
            rows=[]
            for p,r,q,s in ((a,ra,b,rb),(b,rb,a,ra),(b,rb,c,rc),(c,rc,b,rb),(c,rc,a,ra),(a,ra,c,rc)):
                delta=q-p;distance=np.linalg.norm(delta);gap=distance-r-s
                if gap<=1e-6:raise ValueError(f'Стержни пересекаются: зазор {gap*1e3:.2f} мм')
                midpoint=p+delta/distance*(r+gap/2)
                lo,hi=_unwrap_angle(np.arctan2(*(center-p)[::-1]),np.arctan2(*delta[::-1]))
                theta=np.linspace(lo,hi,49)
                arc=p+r*np.column_stack((np.cos(theta),np.sin(theta)))
                opposite=center+np.linspace(0,1,49)[:,None]*(midpoint-center)
                rows.append((arc,opposite))
        result.append((sid,rows))
    return result
