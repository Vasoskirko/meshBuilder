"""Select one target and explicitly account for every other lateral energy path."""
from copy import deepcopy
import re
from pathlib import Path
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QComboBox,QLabel,QCheckBox,QPushButton,QTableWidget,QTableWidgetItem,QHeaderView,QAbstractItemView,QTextBrowser
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from meshbuilder.starccm.starccm_compact_ui import box,label_help
from meshbuilder.starccm.tdc.starccm_tdc_plan import TDC_DEFAULTS,validate_tdc
from meshbuilder.starccm.tdc.starccm_tdc_paths import side_paths,target_connections,channel_labels
from meshbuilder.starccm.tdc.starccm_tdc_connections_ui import KINDS,fill_overview




def install(d):
    page=d.tabs.widget(6).widget();layout=page.layout();stash=QWidget(d);stash.hide();d._tdc_stash=stash
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():item.widget().setParent(stash)
    d.tdc_parts_required=QLabel('TDC: сечения выбранных подканалов обязательны; внутренние плоскости общие, вход/выход — стороны интерфейса.')
    d.tdc_parts_required.setWordWrap(True);d.tabs.widget(2).widget().layout().insertWidget(0,d.tdc_parts_required)
    d.tdc_reports_required=QLabel('TDC использует нагрев, объёмный источник, осевые и боковые потоки для балансовой оценки. Совпадающие готовые отчёты переиспользуются.')
    d.tdc_reports_required.setWordWrap(True);d.tabs.widget(3).widget().layout().insertWidget(0,d.tdc_reports_required)
    layout.addWidget(d.tdc_enabled);d.tdc_enabled.setText('Создавать TDC выбранного соединения')
    d.tdc_equivalence.hide()  # Legacy profile key only; never a physical assumption.
    d.tdc_controls=QWidget();body=QVBoxLayout(d.tdc_controls);body.setContentsMargins(0,0,0,0);layout.addWidget(d.tdc_controls)
    group,gl=box('Между какими подканалами определять перемешивание');body.addWidget(group);form=QFormLayout();gl.addLayout(form)
    d.tdc_a=QComboBox();d.tdc_b=QComboBox()
    for n in range(1,d.sub_count+1):
        for combo in (d.tdc_a,d.tdc_b):combo.addItem(f'Sub{n}',n)
    for combo in (d.tdc_a,d.tdc_b):combo.setMaximumWidth(480)
    d.tdc_b.setCurrentIndex(min(1,d.sub_count-1));form.addRow(label_help('Откуда: подканал','Выберите подканал, от которого ожидается передача тепла. Направление задаёт знак; фактическую разность температур нужно проверить после разгона.'),d.tdc_a);form.addRow('Куда: подканал',d.tdc_b)
    d.tdc_composition=QLabel();d.tdc_composition.setWordWrap(True)
    composition_toggle=QCheckBox('Подробности: состав стержней и нагрев');gl.addWidget(composition_toggle)
    gl.addWidget(d.tdc_composition);d.tdc_composition.hide()
    composition_toggle.toggled.connect(d.tdc_composition.setVisible)
    d.tdc_target=QComboBox();form.addRow(label_help('Зазор между ними','Для него определяется остаток баланса. При нескольких соединениях A–B выбирается одно; остальные измеряются отдельно. Эквивалентность зазоров не предполагается.'),d.tdc_target)
    d.tdc_area_hint=QLabel();gl.addWidget(d.tdc_area_hint)
    preview=QPushButton('Показать целевой зазор в «Сетке»');gl.addWidget(preview)
    paths,pl=box('Другие пути теплообмена');body.addWidget(paths)
    d.tdc_mapping=QLabel();d.tdc_mapping.setWordWrap(True);pl.addWidget(d.tdc_mapping)
    d.tdc_connections=QTableWidget(0,3);d.tdc_connections.setHorizontalHeaderLabels(['Соединение','Где находится','Как учитывается'])
    d.tdc_connections.setSelectionBehavior(QAbstractItemView.SelectRows);d.tdc_connections.setSelectionMode(QAbstractItemView.SingleSelection);d.tdc_connections.setMaximumHeight(280);pl.addWidget(d.tdc_connections)
    d.tdc_connection_details=QLabel();d.tdc_connection_details.setWordWrap(True);d.tdc_connection_details.setTextFormat(Qt.PlainText)
    show_side=QPushButton('Показать выбранное соединение в «Сетке»');pl.addWidget(show_side)
    d.tdc_details_toggle=QCheckBox('Подробности: поверхности и способы измерения');pl.addWidget(d.tdc_details_toggle)
    d.tdc_details_panel=QWidget();details_layout=QVBoxLayout(d.tdc_details_panel);details_layout.setContentsMargins(0,0,0,0);pl.addWidget(d.tdc_details_panel);d.tdc_details_panel.hide()
    details_layout.addWidget(d.tdc_connection_details)
    d.tdc_details_toggle.toggled.connect(d.tdc_details_panel.setVisible)
    d.tdc_paths_table=QTableWidget(0,4);d.tdc_paths_table.setHorizontalHeaderLabels(['Подканал','Поверхность / сосед','Условие','Способ измерения'])
    d.tdc_paths_table.setEditTriggers(QAbstractItemView.NoEditTriggers)
    d.tdc_paths_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch);d.tdc_paths_table.setMaximumHeight(220);details_layout.addWidget(d.tdc_paths_table)
    d.tdc_components=QCheckBox('Разложение переноса через целевой зазор');d.tdc_components.setChecked(True)
    d.tdc_components.setToolTip('Средний переток: ∫mean(e)mean(u_n)dS; разрешённые пульсации: mean(∫e*u_n dS) минус средний переток. Молекулярный: −λ∫grad(T)·n dS; модельный: эффективная минус молекулярная диффузия. Незамыкание баланса отдельно. Два дополнительных средних поля на каждой независимой стороне зазора и каждом окне; требуется EffectiveConductivity.')
    method,ml=box('Определение и усреднение');body.addWidget(method);ml.addWidget(d.tdc_components);mf=QFormLayout();ml.addLayout(mf)
    d.tdc_delta_definition=QLabel()
    mf.addRow(label_help('Температурная разность','На шаге: T_b=∫ρu_zT/∫ρu_z, затем трапецеидальное усреднение по длине и среднее по времени. Более высокий q не гарантирует, что первый выбранный подканал горячее: проверь фактическую ΔT после разгона.'),d.tdc_delta_definition)
    d.tdc_sections_hint=QLabel();mf.addRow('Сечения',d.tdc_sections_hint)
    parts=QPushButton('Настроить сечения');parts.clicked.connect(lambda:d.tabs.setCurrentIndex(2));mf.addRow('',parts)
    d.tdc_g_ref=QLabel();mf.addRow(label_help('Опорный массовый поток','Общий номинальный массовый поток ρU_b по Re и исходной геометрии. Фактические скорости в подканалах измеряются отдельно.'),d.tdc_g_ref)
    d.tmc_fields['min_delta_t'].hide()  # Legacy profile key, no longer a UI threshold.
    d.tdc_blocks=QCheckBox('Создавать отдельные блочные средние');d.tdc_blocks.setChecked(False);d.tdc_blocks.setToolTip('Блочная статистика приостановлена; создаётся только AllTime.');d.tdc_blocks.hide()
    d.tdc_time_hint=QLabel('Время задаётся во вкладке «Среднее по времени». Предполагается установившийся средний тепловой режим; накопление энергии не учитывается. Коэффициенты — отношения средних. При нулевой разности температур коэффициент не определён.');d.tdc_time_hint.setWordWrap(True);ml.addWidget(d.tdc_time_hint)
    timing=QPushButton('Настроить средние поля и время');timing.clicked.connect(lambda:d.tabs.setCurrentIndex(4));ml.addWidget(timing)
    help_toggle=QCheckBox('Как определяется TDC: формулы, механизмы и необходимые измерения');body.addWidget(help_toggle)
    d.tdc_help=QTextBrowser();d.tdc_help.setOpenExternalLinks(False)
    d.tdc_help.setMarkdown(Path(__file__).resolve().parents[3].joinpath('docs').joinpath('tdc_measurements.md').read_text(encoding='utf-8'))
    d.tdc_help.setMinimumHeight(380);d.tdc_help.setMaximumHeight(560);body.addWidget(d.tdc_help);d.tdc_help.hide()
    help_toggle.toggled.connect(d.tdc_help.setVisible)
    d.tdc_status.setParent(None);body.addWidget(d.tdc_status);d.tdc_status.show();body.addStretch()
    d._tdc_rows=[];d._tdc_methods={};d._tdc_reports={};d._tdc_target_id='';d._tdc_busy=False
    def update_status():
        if d._tdc_rows:fill_overview(d,d._tdc_rows,d.tdc_a.currentData(),d.tdc_b.currentData(),d._tdc_target_id)
        d.tdc_status.setText('' if not getattr(d,'_tdc_legacy_notice',False) else 'Прежние ручные способы измерения заменены автоматическими; проверьте соединения.')
    def refresh():
        if d._tdc_busy:return
        d._tdc_busy=True
        try:
            d.tdc_parts_required.setVisible(d.tdc_enabled.isChecked());d.tdc_reports_required.setVisible(d.tdc_enabled.isChecked())
            if not hasattr(d,'_surface_catalog'):return
            cat=d._surface_catalog;a,b=d.tdc_a.currentData(),d.tdc_b.currentData()
            d.tdc_delta_definition.setText(f'ΔT = Tb(Sub{a}) − Tb(Sub{b}); потоковые, средние по длине')
            d.tdc_mapping.setText(f'Sub{a} → Sub{b}. Каждое боковое соединение учитывается отдельно. Вход и выход — в осевом балансе.')
            heat={k:f.model.raw for k,f in getattr(d,'_heat_fields',{}).items()}
            if d.mesh_result is not None and d.bundle_model is not None and hasattr(d.mesh_result,'instances_map'):
                info=channel_labels(d.mesh_result,d.bundle_model,cat,heat)
                for n,data in info.items():
                    for combo in (d.tdc_a,d.tdc_b):combo.setItemText(combo.findData(n),data['title'].replace(f'Подканал {n}',f'Sub{n}',1))
                d.tdc_composition.setText(f'Sub{a}: '+info.get(a,{}).get('details','')+f'\nSub{b}: '+info.get(b,{}).get('details',''))
            workflow=dict(d._workflow,boundary_pairs=getattr(d,'_pairs',[]),boundary_conditions=getattr(d,'_conditions',[]),disabled_internal_pairs=[k for k,c in getattr(d,'_internal_combos',{}).items() if c.currentData()=='wall'])
            allpaths=side_paths(cat,workflow);candidates=target_connections(allpaths,a,b)
            d.tdc_target.clear()
            for p in candidates:
                rods='–'.join('R'+n for n in re.findall(r'R(\d+)',p['id']))
                d.tdc_target.addItem(f'{KINDS[p["kind"]]} · Sub{a} ↔ Sub{b} · {rods}',p['connection'])
                d.tdc_target.setItemData(d.tdc_target.count()-1,p['connection'],Qt.ToolTipRole)
            index=d.tdc_target.findData(d._tdc_target_id);d.tdc_target.setCurrentIndex(index if index>=0 else (0 if candidates else -1));d._tdc_target_id=d.tdc_target.currentData() or ''
            chosen=next((p for p in candidates if p['connection']==d._tdc_target_id),None)
            d.tdc_area_hint.setText(f'Площадь целевого соединения: {chosen["area"]:.6g} м² · нормаль из Sub{a}' if chosen else 'Нет открытого соединения между выбранными подканалами')
            d.tdc_paths_table.clearContents()
            d._tdc_rows=[p for p in allpaths if p['source'] in (a,b)];d.tdc_paths_table.setRowCount(len(d._tdc_rows))
            d._tdc_methods={p['id']:'reconstruct' for p in d._tdc_rows if p['kind']=='fuse' and p['connection']!=d._tdc_target_id}
            d._tdc_reports={}
            for i,p in enumerate(d._tdc_rows):
                mode='target' if p['connection']==d._tdc_target_id else d._tdc_methods.get(p['id'],p['default'])
                text= 'Балансовая оценка и прямое измерение' if mode=='target' else 'Нулевой поток по условию' if mode=='zero' else 'По полям на сечении' if mode=='reconstruct' else 'На границе интерфейса' if mode=='boundary' else 'Измерение не поддерживается'
                for j,value in enumerate((f'Sub{p["source"]}',p['id']+(f' → Sub{p["neighbor"]}' if p['neighbor'] else ''),KINDS.get(p['kind'],p['kind']),text)):
                    item=QTableWidgetItem(value);item.setFlags(item.flags()&~Qt.ItemIsEditable);d.tdc_paths_table.setItem(i,j,item)
            d.tdc_paths_table.resizeColumnsToContents();d.tdc_paths_table.horizontalHeader().setSectionResizeMode(1,QHeaderView.Stretch)
            update_status()
            d.tdc_sections_hint.setText(f'{d.spin_sub_n_planes.value()} общих сечений на подканал; вход/выход — стороны интерфейса')
            try:
                from meshbuilder.starccm.starccm_flow_defaults import nominal_bulk_velocity
                fluid=d.read_fluid();g=fluid['density']*nominal_bulk_velocity(cat,fluid,d.yplus_data);d.tdc_g_ref.setText(f'ρU_b = {g:.6g} кг/(м²·с)')
            except (ValueError,KeyError,StopIteration):d.tdc_g_ref.setText('Проверь геометрию, Re и свойства')
        finally:d._tdc_busy=False
    def target_changed():
        if d._tdc_busy:return
        d._tdc_target_id=d.tdc_target.currentData() or '';refresh()
    def show_surfaces(selected):
        d.tabs.setCurrentIndex(0);view=d.surface_preview;cat=d._surface_catalog;view.set_view_mode('sides');view.draw_catalog(cat,d.rb_inter_fuse.isChecked())
        for r in cat['sides']:
            if r['id'] in selected and r['id'] not in view.items_by_id:view.add_surface(r,QColor('#d62728'),3.)
        view.highlight(selected);d.preview_selection.setText('Боковой обмен TDC: '+', '.join(selected))
    def show_exchange():
        show_surfaces([p['id'] for p in d._tdc_rows if p['connection']==d._tdc_target_id])
    def selected_details():
        row=d.tdc_connections.currentRow()
        item=d.tdc_connections.item(row,0)
        d.tdc_connection_details.setText(item.toolTip() if item else '')
    def show_selected():
        item=d.tdc_connections.item(d.tdc_connections.currentRow(),0)
        if item:show_surfaces(item.data(Qt.UserRole))
    d.tdc_connections.itemSelectionChanged.connect(selected_details);show_side.clicked.connect(show_selected)
    def read():
        return validate_tdc(dict(TDC_DEFAULTS,target_components=d.tdc_components.isChecked(),a=d.tdc_a.currentData(),b=d.tdc_b.currentData(),target=d._tdc_target_id,path_methods=deepcopy(d._tdc_methods),path_reports=deepcopy(d._tdc_reports),scalar_diffusion_confirmed=True,sections=d.spin_sub_n_planes.value(),blocks=False,min_delta_t=TDC_DEFAULTS['min_delta_t'],balance_tolerance=TDC_DEFAULTS['balance_tolerance']))
    def apply(v):
        v=validate_tdc(v);d._tdc_busy=True
        try:
            d._tdc_legacy_notice=bool(v['path_reports'] or any(m not in ('reconstruct',) for m in v['path_methods'].values()));d._tdc_rows=[];d._tdc_methods={};d._tdc_reports={};d._tdc_target_id=v['target'] or (v['gaps'][0] if v['gaps'] else '')
            for key,c in (('a',d.tdc_a),('b',d.tdc_b)):c.setCurrentIndex(c.findData(v[key]))
            d.tdc_components.setChecked(v['target_components']);d.tdc_blocks.setChecked(False)
            if d.tdc_enabled.isChecked():d.spin_sub_n_planes.setValue(v['sections'])
        finally:d._tdc_busy=False
        refresh()
    d._tdc_read=read;d._tdc_apply=apply;d._tdc_refresh=refresh;d._show_tdc_exchange=show_exchange
    for combo in (d.tdc_a,d.tdc_b):combo.currentIndexChanged.connect(refresh)
    d.tdc_target.currentIndexChanged.connect(target_changed);d.spin_sub_n_planes.valueChanged.connect(refresh);preview.clicked.connect(show_exchange);refresh()
