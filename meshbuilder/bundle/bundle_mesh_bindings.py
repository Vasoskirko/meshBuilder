"""Keep local settings attached to physical blocks when a selection is renumbered."""
from PySide6.QtCore import QSignalBlocker


def signatures(owner,instances):
    model=owner.model
    def rod(rid):
        if rid<0:return None
        r=model.rods[rid]
        return r.q,r.r,r.x,r.y,r.diameter,r.rod_type
    result={}
    for i in instances:
        sub=model.subchannels[i.subchannel_id]
        wall=None
        if sub.sub_type in ('peripheral','corner'):
            from meshbuilder.geometry.wall_curvilinear import topology
            cfg=topology(model)
            divisions=cfg['corner_divisions'] if sub.sub_type=='corner' and cfg['partition']=='curved' else 1
            wall=(model.s_flat,cfg['partition'],divisions)
        result[i.global_block_id]=(sub.sub_type,tuple(rod(r) for r in sub.rod_ids),
            i.block_index,rod(i.rod_id),rod(i.neighbor_rod_id),wall)
    return result


def remember(owner,templates,instances):
    owner._mesh_binding_signatures=signatures(owner,instances)
    owner._template_binding_signatures={tid:t.signature for tid,t in templates.items()}


def rebind(owner,templates,instances):
    previous=getattr(owner,'_mesh_binding_signatures',None)
    if previous is None:return False
    current=signatures(owner,instances)
    current_templates={tid:t.signature for tid,t in templates.items()}
    old_templates=getattr(owner,'_template_binding_signatures',{})
    if previous==current and old_templates==current_templates:return False
    blocks={previous[gid]:p for gid,p in owner.block_custom_configs.items() if gid in previous}
    kinds={old_templates[tid]:p for tid,p in owner.template_configs.items() if tid in old_templates}
    old_count=len(owner.block_custom_configs)+len(owner.template_configs)
    owner.block_custom_configs={gid:blocks[key] for gid,key in current.items() if key in blocks}
    owner.template_configs={tid:kinds[key] for tid,key in current_templates.items() if key in kinds}
    dropped=old_count-len(owner.block_custom_configs)-len(owner.template_configs)
    panel=owner.mesh_subpanel
    with QSignalBlocker(panel.radio_all),QSignalBlocker(panel.radio_block),QSignalBlocker(panel.radio_template):
        panel.scope_mode='all';panel.radio_all.setChecked(True)
    panel._edit_selection=False;panel._kind_selection=False
    if old_count:
        owner.append_mesh_message('Изменились геометрия или выборка: настройки сопоставлены по физическим блокам, а не по новым номерам. '
                                  f'Несовпавших назначений снято: {dropped}. Общие параметры сохранены.')
    return True


def synchronize(owner):
    from meshbuilder.bundle.block_classifier import classify_subchannel_blocks
    templates,instances=classify_subchannel_blocks(owner.model,selected_sub_ids=sorted(owner.model.selected_subchannels))
    changed=rebind(owner,templates,instances)
    if changed or getattr(owner,'_mesh_binding_signatures',None) is None:
        owner.instances_lookup={i.global_block_id:i for i in instances}
        panel=owner.mesh_subpanel
        panel.populate_scope_and_tree(templates,instances);panel.load_active_scope_to_ui()
        owner.highlighted_block_id=None;owner.active_plot_block_idx=0
    return templates,instances
