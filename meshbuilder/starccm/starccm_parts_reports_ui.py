"""Separate derived geometry from instantaneous report configuration."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGroupBox,
    QListWidget,QListWidgetItem,QComboBox,QSpinBox,QScrollArea,QLabel,QAbstractItemView,QCheckBox,QPushButton,QTableWidget,QHeaderView,QGridLayout)
from meshbuilder.starccm.starccm_compact_ui import label_help,box,help_button
from meshbuilder.ui.number_field import NumberField


def fit_list(widget,maximum):
    # Native styles, font size and display scaling determine the actual row height.
    widget.ensurePolished()
    row=max(widget.fontMetrics().height()+6,widget.sizeHintForRow(0))
    widget.setFixedHeight(min(maximum,2*widget.frameWidth()+row*widget.count()+4))


def install(d):
    d._parts_stash=QWidget(d);d._parts_stash.hide()
    page=d.tabs.widget(2).widget();layout=page.layout()
    page.setMaximumWidth(620);layout.setSpacing(6)
    while layout.count():
        item=layout.takeAt(0)
        if item.widget():item.widget().setParent(d._parts_stash)
    d.grp_sources.setParent(page);d.grp_sources.hide()
    d.tabs.setTabText(2,'3. Производные части')
    report_page=QWidget();reports=QVBoxLayout(report_page);scroll=QScrollArea();scroll.setWidgetResizable(True);scroll.setWidget(report_page)
    d.tabs.insertTab(3,scroll,'4. Отчёты (Репорты)')
    for index,name in enumerate(('Статистика','Качество','TDC','Итог'),4):d.tabs.setTabText(index,f'{index+1}. {name}')
    targets,tl=box('Области построения');layout.addWidget(targets)
    tl.addWidget(label_help('Для чего создавать плоскости','Отметьте нужные области. Вся модель — единое сечение всех подканалов; выбранные подканалы — отдельные сечения. После Fuse их исходные области выделяются автоматически.'))
    d.parts_targets=QListWidget();d.parts_targets.setSelectionMode(QAbstractItemView.NoSelection);d.parts_targets.setMaximumHeight(200);tl.addWidget(d.parts_targets)
    for number,name in [(0,'Вся модель')]+[(n,f'Подканал {n}') for n in range(1,d.sub_count+1)]:
        item=QListWidgetItem(name,d.parts_targets);item.setData(Qt.UserRole,number);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Unchecked)
    fit_list(d.parts_targets,200)
    planes,pl=box('Поперечные плоскости');layout.addWidget(planes);form=QFormLayout();pl.addLayout(form)
    form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint);form.setVerticalSpacing(5);form.setHorizontalSpacing(8)
    d.plane_scheme=QComboBox()
    for text,key in (('Не создавать','none'),('Вход и выход · 2 плоскости','ends'),('Вход, середина, выход · 3 плоскости','three'),('Равномерно по высоте · N плоскостей','uniform')):d.plane_scheme.addItem(text,key)
    d.plane_scheme.setMaximumWidth(310)
    d.plane_count=QSpinBox();d.plane_count.setRange(2,100);d.plane_count.setMaximumWidth(80)
    form.addRow(label_help('Расположение','Плоскости перпендикулярны Z. Равномерная серия включает Z=0 и Z=L; число N — точное количество, без дополнительных плоскостей в середине. Технические сечения входа/выхода могут понадобиться выбранным отчётам независимо от этого списка.'),d.plane_scheme)
    count_label=QLabel('Количество N');form.addRow(count_label,d.plane_count)
    d.plane_spacing=QLabel();d.plane_spacing.hide();pl.addWidget(d.plane_spacing)
    other,ol=box('Зазоры и зонды');layout.addWidget(other)
    d.chk_gap_sections.setText('Плоскости зазоров между подканалами');gap_row=QHBoxLayout();gap_row.addWidget(d.chk_gap_sections)
    gap_row.addWidget(help_button('Одна продольная измерительная поверхность на каждую соседнюю пару. Она не создаёт стенку или интерфейс. В этом экспорте доступны для Fuse. Площадь измеряется отчётом в STAR, а не задаётся здесь.'));gap_row.addStretch();ol.addLayout(gap_row)
    d.gap_list=QListWidget();d.gap_list.setSelectionMode(QAbstractItemView.NoSelection);d.gap_list.setMaximumHeight(100);ol.addWidget(d.gap_list)
    for i in range(d.gap_table.rowCount()):
        name=d.gap_table.item(i,0).text();item=QListWidgetItem(name.replace('Gap_Sub','Подканал ').replace('_Sub',' ↔ Подканал '),d.gap_list);item.setToolTip(name)
    if not d.gap_list.count():QListWidgetItem('Соседних зазоров нет',d.gap_list)
    fit_list(d.gap_list,120)
    d.chk_axis_probes.setText('Осевые зонды выбранных подканалов');axis_row=QHBoxLayout();axis_row.addWidget(d.chk_axis_probes)
    axis_row.addWidget(help_button('Линия вдоль Z в центре живого сечения каждого выбранного подканала. Вся модель отдельно не создаёт дополнительный осевой зонд.'));axis_row.addStretch();ol.addLayout(axis_row)
    points,pt=box('Точечные зонды');layout.addWidget(points)
    d.gap_points=QCheckBox('Три точки в центре каждого зазора · Z/L = ¼, ½, ¾');pt.addWidget(d.gap_points)
    pt.addWidget(label_help('Дополнительные точки XYZ, мм','Автоматические точки расположены в центре живого зазора, без входа и выхода. Кнопка + добавляет отдельную точку с абсолютными координатами. После импорта проверьте, что точка лежит в жидкости.'))
    d.point_table=QTableWidget(0,3);d.point_table.setHorizontalHeaderLabels(['X, мм','Y, мм','Z, мм']);d.point_table.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch);d.point_table.setMaximumWidth(500);pt.addWidget(d.point_table)
    buttons=QHBoxLayout();pt.addLayout(buttons);add_point=QPushButton('+');add_point.setFixedWidth(32);add_point.setToolTip('Добавить точку XYZ');buttons.addWidget(add_point)
    remove_point=QPushButton('Удалить выбранную точку');remove_point.setMaximumWidth(210);buttons.addWidget(remove_point);buttons.addStretch()
    def fit_points():
        header=max(24,d.point_table.horizontalHeader().height())
        row=d.point_table.verticalHeader().defaultSectionSize()
        d.point_table.setFixedHeight(min(150,header+row*d.point_table.rowCount()+4))
    fit_points()
    def append_point(xyz):
        row=d.point_table.rowCount();d.point_table.insertRow(row)
        for axis,value in enumerate(xyz):d.point_table.setCellWidget(row,axis,NumberField(value*1000,minimum=-1e9))
        fit_points()
    add_point.clicked.connect(lambda:append_point([0.,0.,d.lz_m/2]))
    remove_point.clicked.connect(lambda:(d.point_table.removeRow(d.point_table.currentRow()),fit_points()))
    d._add_custom_point=append_point
    d.tabs.widget(3).widget().setMaximumWidth(620)
    reports.setSpacing(6)
    reports.addWidget(label_help('Отчёты по мгновенным значениям · не средним по времени','Все отчёты этой вкладки используют текущие поля решения. В Hybrid это мгновенные значения; в стационарном расчёте — значения текущей итерации. Средние поля по времени включаются во вкладке «Статистика» и не подставляются в мгновенные балансы.'))
    d.chk_reports.setChecked(False);d.chk_reports.setParent(d._parts_stash);d.chk_reports.hide()
    sources,sl=box('Области построения отчётов');reports.addWidget(sources)
    d.report_targets=QListWidget();d.report_targets.setSelectionMode(QAbstractItemView.NoSelection)
    for n in range(d.sub_count+1):
        item=QListWidgetItem('Вся модель' if n==0 else f'Подканал {n}',d.report_targets)
        item.setData(Qt.UserRole,n);item.setFlags(item.flags()|Qt.ItemIsUserCheckable);item.setCheckState(Qt.Unchecked)
    fit_list(d.report_targets,200);sl.addWidget(d.report_targets)
    groups,gl=box('Какие отчёты создавать');reports.addWidget(groups)
    d.chk_flow_monitors=QCheckBox('Мониторы');d.chk_thermal_monitors=QCheckBox('Мониторы');d.chk_balance_monitors=QCheckBox('Мониторы')
    titles={'geometry':'Геометрия','hydraulics':'Гидравлика и трение Darcy','thermal':'Тепло','balance_mass':'Баланс массы','balance_energy':'Баланс энергии'}
    choices=QGridLayout();choices.setHorizontalSpacing(20);choices.setVerticalSpacing(6)
    for row,key in enumerate(('geometry','hydraulics','thermal')):
        cb=d.report_checkboxes[key];cb.setText(titles[key]);choices.addWidget(cb,row,0)
        if key!='geometry':choices.addWidget(d.chk_flow_monitors if key=='hydraulics' else d.chk_thermal_monitors,row,1,Qt.AlignLeft)
    choices.setColumnStretch(2,1);gl.addLayout(choices)
    d.report_checkboxes['wall'].hide()
    balance,bl=box('Балансы');gl.addWidget(balance)
    balance_choices=QGridLayout();balance_choices.setHorizontalSpacing(20);balance_choices.setVerticalSpacing(6)
    balance_choices.addWidget(d.report_checkboxes['balance_mass'],0,0)
    balance_choices.addWidget(d.report_checkboxes['balance_energy'],1,0)
    balance_choices.addWidget(d.chk_balance_monitors,0,1,2,1,Qt.AlignLeft|Qt.AlignVCenter)
    balance_choices.setColumnMinimumWidth(0,d.report_checkboxes['hydraulics'].sizeHint().width()-20)
    balance_choices.setColumnStretch(2,1);bl.addLayout(balance_choices)
    gl.addWidget(label_help('Зависимости','Гидравлика создаёт необходимую геометрию, расходы, средние по площади осевые скорости, давления, Re и Darcy по Force/SHEAR. При постоянных свойствах используются Parameters. Балансы переиспользуют расходы и мощности; если они не выбраны отдельно, создаются только нужные зависимости.'))
    gl.addWidget(label_help('Тепло и энергия','Доступны только при включённом уравнении энергии и назначенном ненулевом Heat Flux на ТВЭЛ. Мощности измеряются по BoundaryHeatFlux, а не вычисляются как q*S. Остатки по входу/выходу не включают накопление и боковой перенос через зазоры подканала; это потоковая диагностика, не полный нестационарный баланс.'))
    def report_gates():
        thermal=(d.chk_thermal.isChecked() or d.rb_eos_iapws.isChecked()) and d.heat_enabled.isChecked() and any(f.model.raw>0 for f in d._heat_fields.values())
        for key in ('thermal','balance_energy'):d.report_checkboxes[key].setEnabled(thermal)
        d.chk_thermal_monitors.setEnabled(thermal)
        d.chk_flow_monitors.setEnabled(d.report_checkboxes['hydraulics'].isChecked())
        d.chk_balance_monitors.setEnabled(d.report_checkboxes['balance_mass'].isChecked() or thermal and d.report_checkboxes['balance_energy'].isChecked())
    d._report_gates=report_gates
    for w in (d.chk_thermal,d.rb_eos_iapws,d.heat_enabled,*d.report_checkboxes.values()):w.toggled.connect(lambda *_:report_gates())
    report_gates()
    layout.addStretch();reports.addStretch();busy=[False]
    def checked(widget):return [widget.item(i).data(Qt.UserRole) for i in range(widget.count()) if widget.item(i).checkState()==Qt.Checked]
    def update():
        if busy[0]:return
        busy[0]=True
        try:
            targets=checked(d.parts_targets);scheme=d.plane_scheme.currentData();d._parts_saved_scheme=scheme;active=scheme!='none'
            n=2 if scheme=='ends' else 3 if scheme=='three' else d.plane_count.value()
            for i,cb in enumerate(d.sub_checkboxes,1):cb.setChecked(i in targets)
            d.chk_sub_planes.setChecked(active and any(n>0 for n in targets));d.chk_sub_n_planes.setChecked(active)
            d.chk_g_n_planes.setChecked(active and 0 in targets);d.chk_g_key_planes.setChecked(False)
            d.spin_n_planes.setValue(n);d.spin_sub_n_planes.setValue(n)
            d.plane_count.setEnabled(scheme=='uniform');d.plane_count.setVisible(scheme=='uniform');count_label.setVisible(scheme=='uniform');d.plane_spacing.setText('' if not active else f'Шаг по Z: {d.lz_m/(n-1)*1000:g} мм');d.plane_spacing.setVisible(active)
        finally:busy[0]=False
    def apply(values):
        busy[0]=True
        try:
            d.gap_points.setChecked(values.get('gap_points',True));d.point_table.setRowCount(0);fit_points()
            for xyz in values.get('custom_points',[]):append_point(xyz)
            scheme=values.get('plane_scheme','legacy');d._parts_saved_scheme=scheme
            if scheme=='legacy':
                scheme='uniform' if d.chk_sub_planes.isChecked() or d.chk_g_n_planes.isChecked() or d.chk_g_key_planes.isChecked() else 'none'
                if (d.chk_sub_planes.isChecked() and not d.chk_sub_n_planes.isChecked()) or (d.chk_g_key_planes.isChecked() and not d.chk_g_n_planes.isChecked()):scheme='three'
            d.plane_scheme.setCurrentIndex(d.plane_scheme.findData(scheme));d.plane_count.setValue(d.spin_sub_n_planes.value())
            for i in range(d.parts_targets.count()):
                item=d.parts_targets.item(i);n=item.data(Qt.UserRole)
                selected=(d.chk_g_n_planes.isChecked() or d.chk_g_key_planes.isChecked()) if n==0 else d.sub_checkboxes[n-1].isChecked()
                item.setCheckState(Qt.Checked if selected else Qt.Unchecked)
            report_ids=values.get('report_subchannels',[-1]);report_ids=checked(d.parts_targets) if report_ids==[-1] else report_ids
            for i in range(d.report_targets.count()):d.report_targets.item(i).setCheckState(Qt.Checked if d.report_targets.item(i).data(Qt.UserRole) in report_ids else Qt.Unchecked)
            d.plane_count.setEnabled(scheme=='uniform');d.plane_count.setVisible(scheme=='uniform');count_label.setVisible(scheme=='uniform');d.plane_spacing.setText('');d.plane_spacing.hide()
        finally:busy[0]=False
    d.parts_targets.itemChanged.connect(lambda *_:update());d.plane_scheme.currentIndexChanged.connect(lambda *_:update());d.plane_count.valueChanged.connect(lambda *_:update())
    d._parts_workflow=lambda:dict(report_subchannels=checked(d.report_targets),plane_scheme=d._parts_saved_scheme,gap_points=d.gap_points.isChecked(),custom_points=[[d.point_table.cellWidget(row,axis).value()/1000 for axis in range(3)] for row in range(d.point_table.rowCount())])
    d._apply_parts_workflow=apply
    apply(d._workflow)
