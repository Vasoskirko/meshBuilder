"""Tangential edge ranges from the same boundary samplers as the mesh builder."""
import math
import numpy as np
from meshbuilder.meshing.mesh_azimuth import nodes
from meshbuilder.bundle.bundle_block_editor import display_targets,effective

LABELS={'fuel':'ТВЭЛ','guide':'НК','instrument':'ИК','shell':'На стенке канала'}


def ranges(panel):
    owner=panel.parent_window;model=owner.model
    result={};walls={};centers={};fractions={}
    for gid in display_targets(panel):
        inst=owner.instances_lookup[gid];p=effective(panel,gid)
        sub=model.subchannels[inst.subchannel_id]
        if sub.sub_type in ('peripheral','corner'):
            from meshbuilder.geometry.peripheral_common import wall_layout,sample_row
            if inst.subchannel_id not in walls:walls[inst.subchannel_id]=wall_layout(model,inst.subchannel_id)[0]
            row=walls[inst.subchannel_id][inst.block_index]
            arc,_=sample_row(row,p.ni,p)
            widths=np.linalg.norm(np.diff(arc,axis=0),axis=1)
            key=model.rods[row['rod_id']].rod_type if row['rod_id']>=0 else 'shell'
            lo,hi=float(widths.min()),float(widths.max())
        else:
            from meshbuilder.meshing.mesh_subchannel import find_equi_clearance_point
            if inst.subchannel_id not in centers:
                rods=[model.rods[r] for r in sub.rod_ids]
                c=[np.array([r.x,r.y])*1e-3 for r in rods]
                centers[inst.subchannel_id]=sum(c)/3 if panel.combo_center_method.currentData()=='centroid' else find_equi_clearance_point(c[0],rods[0].diameter*.5e-3,c[1],rods[1].diameter*.5e-3,c[2],rods[2].diameter*.5e-3)
            center=centers[inst.subchannel_id]
            rod,neighbor=model.rods[inst.rod_id],model.rods[inst.neighbor_rod_id]
            start=math.atan2(center[1]-rod.y*1e-3,center[0]-rod.x*1e-3)
            end=math.atan2(neighbor.y-rod.y,neighbor.x-rod.x)
            angle=abs((end-start+math.pi)%(2*math.pi)-math.pi)
            signature=(p.ni,p.azimuth_law,p.azimuth_focus,p.azimuth_strength)
            if signature not in fractions:
                steps=np.diff(nodes(p));fractions[signature]=(float(steps.min()),float(steps.max()))
            a,b=fractions[signature]
            lo,hi=rod.diameter*1e-3*math.sin(angle*a/2),rod.diameter*1e-3*math.sin(angle*b/2)
            key=rod.rod_type
        if key in result:lo,hi=min(lo,result[key][0]),max(hi,result[key][1])
        result[key]=(lo,hi)
    return result


def update(panel):
    try:
        values=ranges(panel)
    except ValueError as error:
        panel.lbl_azimuth_step.setText('💡 Шаг по азимуту/стенке: проверьте параметры.')
        panel.lbl_azimuth_step.setToolTip(str(error));return
    lines=[f'{LABELS[key]}: от {values[key][0]*1e6:.4g} до {values[key][1]*1e6:.4g} мкм'
           for key in LABELS if key in values]
    panel.lbl_azimuth_step.setText('💡 Шаг по азимуту/стенке:\n'+'\n'.join(lines) if lines else '💡 Шаг по азимуту/стенке: —')
    panel.lbl_azimuth_step.setToolTip('Длины рёбер между соседними узлами на исходной дуге или стенке выбранных блоков. Рассчитаны по геометрии и заданному закону, включая сгущение; это не средний шаг.')
