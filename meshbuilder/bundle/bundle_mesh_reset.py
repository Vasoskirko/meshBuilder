"""Explicit mesh removal and factory reset; incomplete meshes cannot export."""
from dataclasses import replace
import numpy as np
from matplotlib.collections import LineCollection
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog,QDialogButtonBox,QLabel,QRadioButton,QVBoxLayout,QMessageBox
from meshbuilder.bundle.bundle_block_editor import effective,effective_core,display_targets
from meshbuilder.bundle.bundle_mesh_selection import selected_objects


def geometry_key(owner):
    p=owner.mesh_subpanel
    return (owner.model.s_flat,tuple(sorted(owner.model.selected_subchannels)),
            tuple((gid,r.x,r.y,r.diameter,r.rod_type) for gid,r in sorted(owner.model.rods.items())),
            tuple(sorted(owner.model.wall_topology.items())),
            p.combo_center_method.currentData(),p.combo_mesh_lines.currentData())


def parameters(owner,gid):
    from meshbuilder.bundle.bundle_local_core import wall_params
    p=owner.mesh_subpanel
    value=effective(p,gid)
    return wall_params(value),dict(effective_core(p,gid)) if value.law=='wall_core' else None


def remove_mesh(owner,gids=None):
    if getattr(owner,'_mesh_thread',None) is not None or getattr(owner,'_export_job',None) is not None:
        raise ValueError('Дождитесь завершения построения или экспорта.')
    result=owner.current_mesh_result or owner.current_layer_result
    remaining=dict(enumerate(result.blocks,1)) if result is not None else dict(owner._mesh_fragments)
    count=len(remaining)
    if gids is None:remaining.clear()
    else:
        for gid in gids:remaining.pop(gid,None)
    owner.current_mesh_result=None;owner.current_layer_result=None;owner.current_quality_report=None
    owner._mesh_inputs=None;owner._layer_inputs=None
    owner._mesh_fragments=remaining
    owner._mesh_fragment_geometry=geometry_key(owner)
    owner._mesh_fragment_parameters={gid:parameters(owner,gid) for gid in remaining}
    owner.clear_ruler();owner.clear_mesh_diagnostics();owner.clear_mesh_variant()
    owner.table_blocks.setRowCount(0);owner.ax_layers.clear();owner.canvas_layers.draw_idle()
    for button in (owner.mesh_subpanel.btn_export,owner.mesh_subpanel.btn_export_star,
                   owner.mesh_subpanel.btn_quality,owner.mesh_subpanel.btn_fill_core):button.setEnabled(False)
    owner._mesh_drawn=bool(remaining)
    owner.redraw_mesh_views()
    owner.append_mesh_message(f'Удалено блоков сетки: {count-len(remaining)}. Осталось: {len(remaining)}. '
                              'Геометрия и настройки сохранены. Для экспорта перестройте полную сетку модели.')


def validate_fragments(owner):
    if not getattr(owner,'_mesh_fragments',None):return
    if owner._mesh_fragment_geometry!=geometry_key(owner):
        removed=set(owner._mesh_fragments)
    else:
        removed={gid for gid in owner._mesh_fragments
                 if gid not in owner.instances_lookup or owner._mesh_fragment_parameters.get(gid)!=parameters(owner,gid)}
    if not removed:return
    for gid in removed:
        owner._mesh_fragments.pop(gid,None);owner._mesh_fragment_parameters.pop(gid,None)
    owner.append_mesh_message(f'Изменены параметры или геометрия: удалены устаревшие части сетки ({len(removed)} блоков).')
    draw_fragments(owner)


def draw_fragments(owner):
    ax=owner.ax_mesh
    limits=(ax.get_xlim(),ax.get_ylim()) if owner._mesh_drawn else None
    ax.clear();owner.configure_mesh_axes()
    blocks=getattr(owner,'_mesh_fragments',{})
    total=sum(x.size for x,y in blocks.values())
    stride=max(owner.combo_detail.currentData() or 1,int(np.ceil(np.sqrt(total/250000))))
    selected=set(owner.mesh_subpanel.selected_block_ids())
    colors=['#1f77b4','#ff7f0e','#2ca02c','#d62728','#9467bd','#8c564b']
    for gid,(x,y) in blocks.items():
        v=np.stack((x*1000,y*1000),axis=-1)
        ii=np.unique(np.r_[np.arange(0,x.shape[0],stride),x.shape[0]-1])
        jj=np.unique(np.r_[np.arange(0,x.shape[1],stride),x.shape[1]-1])
        ax.add_collection(LineCollection([v[i,jj] for i in ii]+[v[ii,j] for j in jj],
                                        colors=colors[(gid-1)%len(colors)],linewidths=.5))
        ax.text(float(x.mean()*1000),float(y.mean()*1000),f'Б{gid}',ha='center',va='center',fontsize=7.5,
                visible=owner.chk_mesh_block_labels.isChecked(),
                color='white' if gid in selected else '#111',
                bbox=dict(boxstyle='round,pad=.2',facecolor='#087ac1' if gid in selected else 'white',edgecolor='#555'))
    if limits and blocks:ax.set_xlim(limits[0]);ax.set_ylim(limits[1])
    elif blocks:ax.autoscale_view()
    owner._mesh_drawn=bool(blocks)
    owner.canvas_mesh.draw_idle()


def reset_defaults(panel):
    owner=panel.parent_window
    defaults=replace(owner._default_mesh_params,d_rod=owner.model.d_fuel*1e-3,pitch=owner.model.pitch*1e-3)
    core=dict(panel._default_core_state)
    if panel.scope_mode=='all':
        owner.base_params=defaults
        owner.template_configs.clear();owner.block_custom_configs.clear()
        panel._global_core_state=core
    else:
        # A local reset never changes the shared height or axial layer count.
        value=replace(defaults,z_len=owner.base_params.z_len,nz=owner.base_params.nz,**core)
        for gid in display_targets(panel):owner.block_custom_configs[gid]=value
    panel.load_active_scope_to_ui();owner.validate_mesh_inputs()
    panel.update_tree_status();owner.redraw_mesh_views()
    owner.append_mesh_message('В выбранной области восстановлены заводские настройки распределения сетки. Геометрия подканалов сохранена.')


def apply_action(panel,action):
    owner=panel.parent_window
    if getattr(owner,'_mesh_thread',None) is not None or getattr(owner,'_export_job',None) is not None:
        raise ValueError('Дождитесь завершения построения или экспорта.')
    objects=selected_objects(panel)
    if action=='all':remove_mesh(panel.parent_window)
    elif action=='blocks':
        ids={ident for kind,ident in objects if kind=='block'}
        if not ids:raise ValueError('Выберите блоки в дереве.')
        remove_mesh(panel.parent_window,ids)
    elif action=='subchannels':
        channels={ident for kind,ident in objects if kind=='subchannel'}
        if not channels:raise ValueError('Выберите подканалы в дереве.')
        ids={gid for gid,inst in panel.parent_window.instances_lookup.items() if inst.subchannel_id in channels}
        remove_mesh(panel.parent_window,ids)
    elif action=='defaults':reset_defaults(panel)
    else:raise ValueError('Неизвестный вариант сброса.')


class MeshResetDialog(QDialog):
    def __init__(self,panel):
        super().__init__(panel.parent_window)
        self.setWindowTitle('Сброс / удаление сетки')
        self.setMinimumWidth(440)
        layout=QVBoxLayout(self)
        layout.addWidget(QLabel('Выберите действие для текущей области:'))
        objects=selected_objects(panel)
        blocks=[ident for kind,ident in objects if kind=='block']
        channels=[ident for kind,ident in objects if kind=='subchannel']
        self.options={}
        for key,text,enabled in [
            ('all','Удалить всю построенную сетку',True),
            ('blocks',f'Удалить сетку с выбранных блоков ({len(blocks)})',bool(blocks)),
            ('subchannels',f'Удалить сетку с выбранных подканалов ({len(channels)})',bool(channels)),
            ('defaults','Сбросить выбранную область к заводским настройкам сетки',True)]:
            radio=QRadioButton(text);radio.setEnabled(enabled)
            self.options[key]=radio;layout.addWidget(radio)
        self.options['subchannels' if channels else 'blocks' if blocks else 'all'].setChecked(True)
        note=QLabel('Удаление сохраняет геометрию и параметры. Оставшиеся блоки доступны для просмотра; для экспорта нужно перестроить модель.\n\nСброс возвращает заводские параметры распределения. Высота меняется только для всей модели. Разбиение подканалов сохраняется.')
        note.setWordWrap(True);note.setAlignment(Qt.AlignLeft|Qt.AlignTop)
        note.ensurePolished()
        note.setMinimumHeight(note.heightForWidth(self.minimumWidth()-24)+8)
        self.note=note;layout.addWidget(note)
        buttons=QDialogButtonBox(QDialogButtonBox.Ok|QDialogButtonBox.Cancel)
        buttons.button(QDialogButtonBox.Ok).setText('Выполнить')
        buttons.button(QDialogButtonBox.Cancel).setText('Отмена')
        buttons.accepted.connect(self.accept);buttons.rejected.connect(self.reject);layout.addWidget(buttons)
    def action(self):
        return next(key for key,radio in self.options.items() if radio.isChecked())


def show_dialog(panel):
    dialog=MeshResetDialog(panel)
    try:
        if dialog.exec()==QDialog.Accepted:apply_action(panel,dialog.action())
    except ValueError as error:
        QMessageBox.warning(panel.parent_window,'Сброс сетки',str(error))
    finally:dialog.deleteLater()
