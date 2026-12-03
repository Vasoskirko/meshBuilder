"""Physical mesh tree and selection adapters for the existing override editor."""
from collections import Counter
import math
from PySide6.QtCore import Qt, QSignalBlocker
from PySide6.QtWidgets import QTreeWidgetItem


def items(panel):
    return panel.tree_blocks.findItems('', Qt.MatchContains | Qt.MatchRecursive, 0)


def subchannel_name(model, sid):
    sub = model.subchannels[sid]
    counts = Counter(model.rods[r].rod_type for r in sub.rod_ids)
    labels = {'fuel': 'ТВЭЛ', 'guide': 'НК', 'instrument': 'ИК'}
    if sub.sub_type in ('peripheral', 'corner'):
        name = 'Периферийный' if sub.sub_type == 'peripheral' else 'Угловой'
        special = [labels[k] for k in ('guide', 'instrument') if counts[k]]
        return name + ('–' + '/'.join(special) if special else '')
    if counts['fuel'] == len(sub.rod_ids):
        return 'Регулярный'
    if counts['fuel'] == 2 and counts['guide'] == 1:
        return 'ТВЭЛ–НК'
    if counts['fuel'] == 2 and counts['instrument'] == 1:
        return 'ТВЭЛ–ИК'
    return ' / '.join(f'{labels.get(k, k)} ×{count}' for k, count in sorted(counts.items()))


def populate(panel, templates, instances):
    panel._block_templates = templates
    panel._block_instances = {inst.global_block_id: inst for inst in instances}
    with QSignalBlocker(panel.tree_blocks):
        panel.tree_blocks.clear()
        root = QTreeWidgetItem(panel.tree_blocks, ['Вся модель', 'Общие'])
        root.setData(0, Qt.UserRole, ('all', None))
        channels = {}
        for inst in instances:
            sid = inst.subchannel_id
            if sid not in channels:
                name = subchannel_name(panel.parent_window.model, sid)
                parent = QTreeWidgetItem(root, [f'Подканал {sid} · {name}', ''])
                parent.setToolTip(0, parent.text(0))
                parent.setData(0, Qt.UserRole, ('subchannel', sid))
                channels[sid] = parent
            block = QTreeWidgetItem(channels[sid], [f'Блок {inst.global_block_id}', ''])
            block.setData(0, Qt.UserRole, ('block', inst.global_block_id))
            description = templates[inst.template_id].name.replace('Шаблон', 'Вид')
            block.setToolTip(0, f'Сектор {inst.block_index + 1}. {description}')
        panel.tree_blocks.expandToDepth(1)
    restore_selection(panel)


def selected_ids(panel):
    result = set()
    for item in panel.tree_blocks.selectedItems():
        data = item.data(0, Qt.UserRole)
        if not data:
            continue
        if data[0] == 'block':
            result.add(data[1])
        elif data[0] == 'subchannel':
            result.update(item.child(i).data(0, Qt.UserRole)[1] for i in range(item.childCount()))
    return sorted(result)


def restore_selection(panel):
    """Restore legacy project scopes without changing the saved project format."""
    panel._edit_selection = False
    panel._kind_selection = panel.scope_mode == 'template'
    with QSignalBlocker(panel.tree_blocks):
        panel.tree_blocks.clearSelection()
        for item in items(panel):
            data = item.data(0, Qt.UserRole)
            selected = data == ('all', None) if panel.scope_mode == 'all' else (
                data and data[0] == 'block' and (
                    panel.parent_window.get_template_for_block(data[1]) == panel.combo_templates.currentData()
                    if panel.scope_mode == 'template' else data[1] == panel.combo_blocks.currentData()))
            item.setSelected(bool(selected))


def select_tree(panel):
    if panel.updating:
        return
    ids = selected_ids(panel)
    selected = panel.tree_blocks.selectedItems()
    if not ids and not any(item.data(0, Qt.UserRole) == ('all', None) for item in selected):
        return
    panel._edit_selection = False
    panel._kind_selection = False
    # A model row mixed with blocks must not silently turn a local edit global.
    if ids:
        with QSignalBlocker(panel.tree_blocks):
            for item in selected:
                if item.data(0, Qt.UserRole) == ('all', None):
                    item.setSelected(False)
    with QSignalBlocker(panel.radio_block), QSignalBlocker(panel.radio_all), QSignalBlocker(panel.radio_template), QSignalBlocker(panel.combo_blocks):
        panel.scope_mode = 'block' if ids else 'all'
        (panel.radio_block if ids else panel.radio_all).setChecked(True)
        if ids:
            panel.combo_blocks.setCurrentIndex(panel.combo_blocks.findData(ids[0]))
    panel.load_active_scope_to_ui()
    panel.parent_window.highlight_mesh_block(ids[0] if ids else None)


def kind_key(panel, inst):
    """Refine legacy rounded template signatures before selecting equal blocks."""
    owner = panel.parent_window
    model = owner.model
    sub = model.subchannels[inst.subchannel_id]
    if sub.sub_type in ('peripheral', 'corner'):
        return panel._block_templates[inst.template_id].signature
    rod, other = model.rods[inst.rod_id], model.rods[inst.neighbor_rod_id]
    center = sub.fluid_center
    if not center or center == (0., 0.):
        center = tuple(sum(getattr(model.rods[r], axis) for r in sub.rod_ids) / 3 for axis in ('x', 'y'))
    distance = math.hypot(rod.x - other.x, rod.y - other.y)
    return ('rod', rod.rod_type, other.rod_type, round(rod.diameter, 8),
            round(other.diameter, 8), round(distance, 8),
            round(math.hypot(rod.x - center[0], rod.y - center[1]), 8),
            round(math.hypot(other.x - center[0], other.y - center[1]), 8))


def select_same_kind(panel):
    ids = selected_ids(panel)
    if not ids:
        return
    instances = panel._block_instances
    keys = {kind_key(panel, instances[gid]) for gid in ids}
    if len(keys) != 1:
        return
    key = keys.pop()
    matches = {gid for gid, inst in instances.items() if kind_key(panel, inst) == key}
    with QSignalBlocker(panel.tree_blocks):
        panel.tree_blocks.clearSelection()
        for item in items(panel):
            data = item.data(0, Qt.UserRole)
            item.setSelected(bool(data and data[0] == 'block' and data[1] in matches))
    select_tree(panel)
    tids = {instances[gid].template_id for gid in matches}
    # Reuse an existing shared kind only if it has exactly this geometric set.
    if len(tids) == 1:
        tid = next(iter(tids))
        legacy = {gid for gid, inst in instances.items() if inst.template_id == tid}
        if legacy == matches:
            with QSignalBlocker(panel.radio_all), QSignalBlocker(panel.radio_block), QSignalBlocker(panel.radio_template), QSignalBlocker(panel.combo_templates):
                panel.radio_template.setChecked(True)
                panel.combo_templates.setCurrentIndex(panel.combo_templates.findData(tid))
            panel.scope_mode = 'template'
    panel._kind_selection = True
    panel.load_active_scope_to_ui()
    panel.parent_window.redraw_mesh_views()


def enable_edit(panel):
    panel._edit_selection = True
    update_origin(panel)


def update_origin(panel):
    if not hasattr(panel, 'lbl_selection'):
        return
    owner = panel.parent_window
    ids = selected_ids(panel)
    if panel.scope_mode == 'all':
        title = 'Настройки всей модели'
        source = 'Общие параметры. Отдельные настройки видов и блоков сохраняются.'
        custom = True
    elif panel.scope_mode == 'template':
        tid = panel.combo_templates.currentData()
        count = sum(i.template_id == tid for i in owner.instances_lookup.values())
        title = f'Один вид блоков · {count} блоков'
        custom = tid in owner.template_configs
        local = sum(gid in owner.block_custom_configs for gid in ids)
        source = ('Собственные настройки вида.' if custom else 'Наследует общие настройки.')
        if local:
            source += f' Индивидуальные назначения сохранены: {local}.'
    else:
        ids = ids or ([panel.combo_blocks.currentData()] if panel.combo_blocks.currentData() is not None else [])
        channels = [i for i in panel.tree_blocks.selectedItems() if i.data(0, Qt.UserRole) and i.data(0, Qt.UserRole)[0] == 'subchannel']
        if len(channels) == 1 and len(ids) == channels[0].childCount():
            title = channels[0].text(0)
        elif len(ids) == 1:
            inst = owner.instances_lookup.get(ids[0])
            title = f'Блок {ids[0]}' + (f' · Подканал {inst.subchannel_id}' if inst else '')
        else:
            title = f'Выбрано блоков: {len(ids)}'
        if getattr(panel, '_kind_selection', False):
            title = f'Один вид блоков · {len(ids)} блоков'
        custom = any(gid in owner.block_custom_configs for gid in ids)
        sources = {'индивидуальные' if gid in owner.block_custom_configs else
                   'вид блока' if owner.get_template_for_block(gid) in owner.template_configs else 'общие' for gid in ids}
        source = 'Источник: ' + ', '.join(sorted(sources)) + '. Изменяются только отредактированные поля.'
    panel.lbl_selection.setText(title)
    panel.lbl_parameter_origin.setText(source)
    panel.btn_reset_override.setText('Сбросить все отдельные настройки' if panel.scope_mode == 'all' else
                                    'Вернуть общие настройки вида' if panel.scope_mode == 'template' else 'Вернуть наследуемые настройки')
    editable = custom or getattr(panel, '_edit_selection', False)
    panel.btn_enable_override.setVisible(not editable)
    panel.btn_enable_override.setText('Настроить этот вид блоков' if panel.scope_mode == 'template' else 'Настроить выбранные блоки')
    panel.btn_same_kind.setVisible(panel.scope_mode == 'block' and bool(ids))
    if ids and hasattr(panel, '_block_instances'):
        panel.btn_same_kind.setEnabled(len({kind_key(panel, panel._block_instances[gid]) for gid in ids}) == 1)
    for name in ('azimuth_group', 'normal_group', 'core_group'):
        if hasattr(panel, name):
            getattr(panel, name).setEnabled(editable)
    from bundle_block_editor import show_mixed_fields
    show_mixed_fields(panel)
    if panel.fields['ni'].lineEdit().text() == 'Разные значения':
        panel.lbl_azimuth_cells.setText('Ячеек вдоль дуги: разные значения')


def update_status(panel):
    update_origin(panel)
    owner = panel.parent_window
    for item in items(panel):
        kind, ident = item.data(0, Qt.UserRole)
        if kind == 'block':
            tid = owner.get_template_for_block(ident)
            item.setText(1, 'Индивидуально' if ident in owner.block_custom_configs else
                         'От вида' if tid in owner.template_configs else 'Общие')
        elif kind == 'subchannel':
            item.setText(1, f'{item.childCount()} блоков')
