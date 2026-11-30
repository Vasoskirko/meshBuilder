"""Global shell topology controls; topology edits never silently rebind overrides."""
from copy import deepcopy
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QComboBox,QSpinBox,QPushButton,QLabel,QMessageBox
from meshbuilder.geometry.wall_curvilinear import topology
from block_classifier import classify_subchannel_blocks


def install(panel,layout):
    panel.combo_wall_partition=QComboBox(panel)
    panel.combo_wall_partition.addItem('Текущее','current')
    panel.combo_wall_partition.addItem('Криволинейное','curved')
    panel.combo_wall_partition.setToolTip('Для всех выбранных периферийных и угловых подканалов. Внутренние треугольные не изменяются. Геометрия блоков не зависит от толщины слоя.')
    panel.row(layout,'Разбиение у оболочки:',panel.combo_wall_partition)
    panel.spin_corner_divisions=QSpinBox(panel);panel.spin_corner_divisions.setRange(1,4)
    panel.spin_corner_divisions.setPrefix('×');panel.spin_corner_divisions.setEnabled(False)
    panel.spin_corner_divisions.setToolTip('Делит участки стержень–оболочка углового подканала. Каждый новый блок получает заданное ni: число ячеек увеличивается. Стыки с соседями и слой сохраняются. Больше блоков не гарантирует лучшее качество.')
    panel.row(layout,'Дробление угловых блоков:',panel.spin_corner_divisions)
    panel.lbl_wall_topology=QLabel(panel);panel.lbl_wall_topology.setWordWrap(True);layout.addWidget(panel.lbl_wall_topology)
    panel.btn_wall_preview=QPushButton('Предпросмотр разбиения у оболочки',panel)
    panel.btn_wall_preview.clicked.connect(lambda:preview(panel));layout.addWidget(panel.btn_wall_preview)
    panel.combo_wall_partition.currentIndexChanged.connect(lambda:change(panel))
    panel.spin_corner_divisions.valueChanged.connect(lambda:change(panel))
    sync(panel)


def sync(panel):
    cfg=topology(panel.parent_window.model)
    with QSignalBlocker(panel.combo_wall_partition),QSignalBlocker(panel.spin_corner_divisions):
        panel.combo_wall_partition.setCurrentIndex(panel.combo_wall_partition.findData(cfg['partition']))
        panel.spin_corner_divisions.setValue(cfg['corner_divisions'])
    kinds={panel.parent_window.model.subchannels[sid].sub_type for sid in panel.parent_window.model.selected_subchannels}
    panel.combo_wall_partition.setEnabled(bool(kinds.intersection(('peripheral','corner'))))
    panel.spin_corner_divisions.setEnabled(cfg['partition']=='curved' and 'corner' in kinds)
    panel.btn_wall_preview.setEnabled(bool(kinds.intersection(('peripheral','corner'))))
    panel.lbl_wall_topology.setText('Общая настройка для подканалов у оболочки. ×1: угловой 8/10 блоков; ×2: 14/18; ×3: 20/26; ×4: 26/34. Центральный блок не создаётся.' if cfg['partition']=='curved' else 'Текущее разбиение: периферийный 6 блоков, угловой 8 или 10.')


def change(panel):
    if panel.updating:return
    owner=panel.parent_window
    old=topology(owner.model)
    new=dict(partition=panel.combo_wall_partition.currentData(),corner_divisions=panel.spin_corner_divisions.value())
    if new==old:return
    try:
        panel.save_current_ui_to_active_scope()
        old_templates,old_instances=classify_subchannel_blocks(owner.model,sorted(owner.model.selected_subchannels))
        candidate=deepcopy(owner.model);candidate.wall_topology=new
        templates,instances=classify_subchannel_blocks(candidate,sorted(candidate.selected_subchannels))
    except ValueError as error:
        sync(panel);QMessageBox.warning(owner,'Разбиение у оболочки',str(error));return
    # Only unchanged internal blocks keep local bindings. Wall indices acquire a
    # different geometric meaning, even when the number of blocks is unchanged.
    old_blocks={(i.subchannel_id,i.block_index):owner.block_custom_configs[i.global_block_id]
                for i in old_instances if i.global_block_id in owner.block_custom_configs
                and owner.model.subchannels[i.subchannel_id].sub_type not in ('corner','peripheral')}
    old_configs={t.signature:owner.template_configs[k] for k,t in old_templates.items()
                 if k in owner.template_configs and t.signature[0] not in ('peripheral','wall_curved')}
    dropped=any(k in owner.template_configs and t.signature[0] in ('peripheral','wall_curved') for k,t in old_templates.items()) or any(i.global_block_id in owner.block_custom_configs and owner.model.subchannels[i.subchannel_id].sub_type in ('peripheral','corner') for i in old_instances)
    owner.model.wall_topology=new
    owner.validate_mesh_inputs()
    owner.template_configs={k:old_configs[t.signature] for k,t in templates.items() if t.signature in old_configs}
    owner.block_custom_configs={i.global_block_id:old_blocks[i.subchannel_id,i.block_index] for i in instances if (i.subchannel_id,i.block_index) in old_blocks}
    owner.instances_lookup={i.global_block_id:i for i in instances}
    panel.updating=True
    try:
        panel.scope_mode='all';panel.selected_target_id=None;panel.radio_all.setChecked(True)
        panel.populate_scope_and_tree(templates,instances);panel.load_active_scope_to_ui();sync(panel)
    finally:panel.updating=False
    owner.highlighted_block_id=None;owner.active_plot_block_idx=0;owner.clear_mesh_variant()
    panel.update_live_advisor_hint();panel.update_tree_status()
    if dropped:owner.append_mesh_message('Разбиение изменено: локальные переопределения стеночных блоков сброшены во избежание неверной привязки. Общие параметры и переопределения внутренних подканалов сохранены.')
    owner.table_blocks.setRowCount(0);owner.ax_layers.clear();owner.canvas_layers.draw_idle();owner.clear_ruler()
    preview(panel)


def preview(panel):
    owner=panel.parent_window
    # Do not replace an actual, current mesh with a geometry-only diagram.
    if owner.current_mesh_result is not None and owner.can_export_mesh():
        owner.append_mesh_message('Разбиение видно на актуальной построенной сетке.');return
    from meshbuilder.geometry.peripheral_common import wall_layout,sample_row
    try:
        layouts=[(sid,wall_layout(owner.model,sid)[0]) for sid in sorted(owner.model.selected_subchannels)
                 if owner.model.subchannels[sid].sub_type in ('peripheral','corner')]
    except ValueError as error:
        QMessageBox.warning(owner,'Предпросмотр разбиения',str(error));return
    ax=owner.ax_mesh;ax.clear();count=0
    for sid,rows in layouts:
        for row in rows:
            arc,mid=sample_row(row,49);arc=arc*1000;mid=mid*1000
            ax.plot(arc[:,0],arc[:,1],color='#126878',lw=1.3)
            ax.plot(mid[:,0],mid[:,1],color='#5c4b85',lw=1.)
            for k in (0,-1):ax.plot([arc[k,0],mid[k,0]],[arc[k,1],mid[k,1]],color='#49566a',lw=.8)
        count+=len(rows)
    ax.set_aspect('equal');ax.set_xlabel('X, мм');ax.set_ylabel('Y, мм')
    ax.set_title(f'Предпросмотр разбиения у оболочки: {count} блоков · без ячеек')
    owner._mesh_drawn=False;owner.canvas_mesh.draw_idle()
    panel.lbl_wall_topology.setText(panel.lbl_wall_topology.text().split('\nВыбрано:')[0]+f'\nВыбрано: {len(layouts)} стеночных подканалов, {count} блоков.')
