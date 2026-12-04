"""Geometry workspace: model settings, drawing tools and selection details."""
from types import SimpleNamespace
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QFormLayout,QGroupBox,
    QLabel,QPushButton,QToolButton,QComboBox,QMenu,QMessageBox)
from meshbuilder.ui.decimal_spinbox import DecimalSpinBox


def controls(owner):
    left=QWidget();layout=QVBoxLayout(left);layout.setContentsMargins(6,6,6,6);layout.setSpacing(7)
    owner.geometry_parameters=QGroupBox('Параметры сборки');form=QFormLayout(owner.geometry_parameters)
    form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow);form.setHorizontalSpacing(8);form.setVerticalSpacing(6)
    owner.lattice_combo=QComboBox()
    owner.lattice_combo.addItem('Треугольная','triangular');owner.lattice_combo.addItem('Квадратная · в разработке','square')
    owner.lattice_combo.model().item(1).setEnabled(False)
    owner.lattice_combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon);owner.lattice_combo.setMinimumContentsLength(10)
    form.addRow('Решётка:',owner.lattice_combo)
    for attr,label,value,lo,hi,step in (
        ('s_flat_spin','Размер под ключ, мм:',65.,15.,300.,.5),
        ('pitch_spin','Шаг решётки, мм:',12.75,5.,50.,.05),
        ('d_fuel_spin','Диаметр ТВЭЛ, мм:',9.1,2.,40.,.05),
        ('d_guide_spin','Диаметр НК, мм:',12.,2.,40.,.05),
        ('d_inst_spin','Диаметр ИК, мм:',10.3,2.,40.,.05)):
        field=DecimalSpinBox();field.setRange(lo,hi);field.setSingleStep(step);field.setValue(value)
        setattr(owner,attr,field);form.addRow(label,field)
    rebuild=QPushButton('Перестроить сборку')
    rebuild.clicked.connect(lambda:owner.on_rebuild_geometry(silent=False));form.addRow(rebuild)
    warning=QLabel('Перестроение сбрасывает индивидуальные изменения стержней.');warning.setWordWrap(True)
    warning.setStyleSheet('color: #895c19;');form.addRow(warning)
    owner.btn_restore_rods=QPushButton('Восстановить удалённые стержни')
    owner.btn_restore_rods.clicked.connect(owner.on_restore_deleted_rods);form.addRow(owner.btn_restore_rods)
    layout.addWidget(owner.geometry_parameters)

    owner.geometry_diagnostics_toggle=QToolButton();owner.geometry_diagnostics_toggle.setText('Проверка геометрии')
    owner.geometry_diagnostics_toggle.setCheckable(True);owner.geometry_diagnostics_toggle.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
    owner.geometry_diagnostics_toggle.setArrowType(Qt.RightArrow);layout.addWidget(owner.geometry_diagnostics_toggle)
    owner.geometry_diagnostics_content=QWidget();owner.geometry_diagnostics_layout=QVBoxLayout(owner.geometry_diagnostics_content)
    owner.geometry_diagnostics_layout.setContentsMargins(0,0,0,0);layout.addWidget(owner.geometry_diagnostics_content)
    owner.geometry_diagnostics_content.hide()
    owner.geometry_diagnostics_toggle.toggled.connect(owner.geometry_diagnostics_content.setVisible)
    owner.geometry_diagnostics_toggle.toggled.connect(lambda checked:owner.geometry_diagnostics_toggle.setArrowType(Qt.DownArrow if checked else Qt.RightArrow))
    overall=QGroupBox('Вся сборка');overall_layout=QVBoxLayout(overall)
    owner.summary_text=QLabel();owner.summary_text.setWordWrap(True);overall_layout.addWidget(owner.summary_text)
    layout.addWidget(overall);layout.addStretch()

    actions=QWidget();buttons=QVBoxLayout(actions);buttons.setContentsMargins(6,4,6,6);buttons.setSpacing(5)
    project=QHBoxLayout()
    owner.btn_geometry_open=QPushButton('Открыть проект…');owner.btn_geometry_save=QPushButton('Сохранить проект…')
    owner.btn_geometry_open.clicked.connect(owner.on_load_json);owner.btn_geometry_save.clicked.connect(owner.on_save_json)
    project.addWidget(owner.btn_geometry_open);project.addWidget(owner.btn_geometry_save);buttons.addLayout(project)
    owner.btn_goto_mesh=QPushButton('К построению сетки →')
    owner.btn_goto_mesh.setStyleSheet('background: #2e7d32; color: white; padding: 8px;')
    owner.btn_goto_mesh.clicked.connect(owner.switch_to_mesh_mode);buttons.addWidget(owner.btn_goto_mesh)

    details=QWidget();right=QVBoxLayout(details);right.setContentsMargins(6,6,6,6);right.setSpacing(7)
    owner.inspect_group=QGroupBox('Выбранный элемент');inspector=QVBoxLayout(owner.inspect_group)
    owner.inspect_label=QLabel('Выберите стержень или подканал на рисунке.');owner.inspect_label.setWordWrap(True)
    inspector.addWidget(owner.inspect_label)
    owner.rod_controls=QWidget();rod=QVBoxLayout(owner.rod_controls);rod.setContentsMargins(0,0,0,0)
    form=QFormLayout();owner.rod_type_combo=QComboBox()
    for label,key in (('ТВЭЛ','fuel'),('НК · направляющий','guide'),('ИК · измерительный','instrument')):owner.rod_type_combo.addItem(label,key)
    owner.rod_type_combo.currentIndexChanged.connect(owner.on_rod_type_changed);form.addRow('Тип:',owner.rod_type_combo)
    rod.addLayout(form);row=QHBoxLayout();row.addWidget(QLabel('Диаметр, мм:'))
    owner.rod_diam_spin=DecimalSpinBox();owner.rod_diam_spin.setRange(2.,80.);owner.rod_diam_spin.setValue(9.1)
    owner.rod_diam_spin.editingFinished.connect(owner.apply_custom_rod_diameter);row.addWidget(owner.rod_diam_spin,1)
    apply=QPushButton('Применить');apply.clicked.connect(owner.apply_custom_rod_diameter);row.addWidget(apply);rod.addLayout(row)
    row=QHBoxLayout();deselect=QPushButton('Снять выбор');deselect.clicked.connect(owner.on_deselect_rod);row.addWidget(deselect)
    owner.btn_del_rod=QPushButton('Удалить стержень');owner.btn_del_rod.setStyleSheet('color: #900C3F;')
    owner.btn_del_rod.clicked.connect(owner.on_delete_rod_manually);row.addWidget(owner.btn_del_rod);rod.addLayout(row)
    inspector.addWidget(owner.rod_controls);owner.rod_controls.hide();right.addWidget(owner.inspect_group)
    owner.geometry_selection_group=QGroupBox('Выбранные подканалы');selection=QVBoxLayout(owner.geometry_selection_group)
    owner.selection_summary=QLabel('Подканалы не выбраны.');owner.selection_summary.setWordWrap(True);selection.addWidget(owner.selection_summary)
    row=QHBoxLayout();all_button=QPushButton('Выбрать все');all_button.clicked.connect(owner.on_select_all_subchannels);row.addWidget(all_button)
    clear=QPushButton('Снять выбор');clear.clicked.connect(owner.on_clear_selection);row.addWidget(clear);selection.addLayout(row)
    table=QPushButton('Таблица характеристик…');table.clicked.connect(owner.open_hydraulics_table);selection.addWidget(table)
    right.addWidget(owner.geometry_selection_group);right.addStretch()
    return left,actions,details


def toolbar(owner,layout):
    row=QHBoxLayout();fit=QPushButton('Вписать сечение');fit.clicked.connect(owner.on_fit_view);row.addWidget(fit)
    for title,direction in (('−','down'),('+','up')):
        button=QPushButton(title);button.setFixedWidth(30)
        button.setToolTip('Уменьшить масштаб' if direction=='down' else 'Увеличить масштаб')
        def zoom(checked=False,direction=direction):
            ax=owner.ax
            owner.on_mouse_scroll(SimpleNamespace(inaxes=ax,xdata=sum(ax.get_xlim())/2,ydata=sum(ax.get_ylim())/2,button=direction))
        button.clicked.connect(zoom);row.addWidget(button)
    row.addStretch();display=QToolButton();display.setText('Отображение');display.setPopupMode(QToolButton.InstantPopup)
    menu=QMenu(display)
    owner.geometry_rod_labels=menu.addAction('Подписи стержней')
    owner.geometry_sub_labels=menu.addAction('Названия типов подканалов')
    for action in (owner.geometry_rod_labels,owner.geometry_sub_labels):
        action.setCheckable(True);action.setChecked(True);action.toggled.connect(lambda _:owner.rebuild_view())
    menu.addSeparator();menu.addAction('Сохранить изображение…',owner.toolbar.save_figure)
    display.setMenu(menu);row.addWidget(display)
    help=QToolButton();help.setText('?');help.setToolTip('Как управлять сечением')
    help.clicked.connect(lambda:QMessageBox.information(owner,'Управление сечением',
        'Клик по стержню — выбрать его; повторный клик снимает выбор.\n'
        'Клик по жидкости или знакам +/− — выбрать подканал или снять его выбор.\n'
        'Клик по пустому фону — снять выбор со стержня.\n'
        'Колёсико — масштаб к курсору. Зажатое колёсико или правая кнопка — перемещение.'))
    row.addWidget(help);layout.addLayout(row)
