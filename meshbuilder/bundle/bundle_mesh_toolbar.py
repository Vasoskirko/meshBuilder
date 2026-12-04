"""Mesh view tools grouped by purpose; numerical settings remain untouched."""
from types import SimpleNamespace
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QHBoxLayout,QVBoxLayout,QFormLayout,
    QPushButton,QToolButton,QComboBox,QCheckBox,QLabel,QSizePolicy)
from meshbuilder.ui.decimal_spinbox import DecimalSpinBox
from meshbuilder.meshing.mesh_visual_diagnostics import METRICS


METRIC_HELP={
    'jacobian':'Искажение формы ячейки: ближе к 1 — лучше. Выделяются значения ниже границы.',
    'angle':'Отклонение углов от прямого: 0° — лучше. Выделяются значения выше границы.',
    'aspect':'Отношение большего поперечного размера к меньшему: 1 — квадрат. Выделяются значения выше границы; вытянутые пристеночные ячейки могут быть намеренными.',
    'transition':'Отношение объёмов соседних ячеек внутри блока: ближе к 1 — плавнее. Выделяются значения выше границы. Стыки блоков оцениваются отдельно.',
}


def install(owner,layout):
    bar=QHBoxLayout();bar.setSpacing(5)
    owner.btn_mesh_fit=QPushButton('Вписать сетку')
    def fit():
        owner.ax_mesh.autoscale(enable=True)
        owner.canvas_mesh.draw_idle()
    owner.btn_mesh_fit.clicked.connect(fit);bar.addWidget(owner.btn_mesh_fit)
    for text,direction in (('−','down'),('+','up')):
        button=QPushButton(text);button.setFixedWidth(30)
        button.setToolTip('Уменьшить масштаб' if direction=='down' else 'Увеличить масштаб')
        def zoom(checked=False,direction=direction):
            ax=owner.ax_mesh
            owner.on_mesh_scroll(SimpleNamespace(inaxes=ax,xdata=sum(ax.get_xlim())/2,
                ydata=sum(ax.get_ylim())/2,button=direction))
        button.clicked.connect(zoom);bar.addWidget(button)
    owner.btn_ruler=QPushButton('Линейка ячеек');owner.btn_ruler.setCheckable(True)
    owner.btn_ruler.setToolTip('Выберите две точки на сетке. Повторное нажатие выключает линейку.')
    owner.btn_ruler.setStyleSheet('QPushButton:checked { background-color: #ffcc80; font-weight: bold; }')
    owner.btn_ruler.toggled.connect(owner.on_toggle_ruler);bar.addWidget(owner.btn_ruler)
    bar.addStretch()
    owner.mesh_tool_panels=QWidget()
    panels_layout=QVBoxLayout(owner.mesh_tool_panels);panels_layout.setContentsMargins(0,0,0,0)
    owner.mesh_tool_pages=[]
    owner.mesh_tool_panels.setSizePolicy(QSizePolicy.Expanding,QSizePolicy.Maximum)
    owner.mesh_tool_buttons={}
    for title in ('Отображение','Качество','Сравнение'):
        button=QToolButton();button.setText(title);button.setCheckable(True)
        button.setToolButtonStyle(Qt.ToolButtonTextBesideIcon);button.setArrowType(Qt.DownArrow)
        owner.mesh_tool_buttons[title]=button;bar.addWidget(button)
        panel=QWidget();panel.setStyleSheet('QWidget { background: #f3f6fa; }')
        panels_layout.addWidget(panel);panel.hide();owner.mesh_tool_pages.append(panel)
        def toggle(checked,index=len(owner.mesh_tool_pages)-1,active=button):
            if checked:
                for other in owner.mesh_tool_buttons.values():
                    if other is not active:other.setChecked(False)
                owner.mesh_tool_pages[index].show()
            else:owner.mesh_tool_pages[index].hide()
            owner.mesh_tool_panels.setVisible(any(b.isChecked() for b in owner.mesh_tool_buttons.values()))
        button.toggled.connect(toggle)
    layout.addLayout(bar);layout.addWidget(owner.mesh_tool_panels)
    owner.mesh_tool_panels.hide()

    display=QVBoxLayout(owner.mesh_tool_pages[0]);form=QFormLayout()
    owner.combo_detail=QComboBox()
    for title,stride in (('Все линии',1),('Каждую вторую',2),('Каждую четвёртую',4),('Каждую десятую',10)):
        owner.combo_detail.addItem(title,stride)
    owner.combo_detail.currentIndexChanged.connect(owner.redraw_mesh_views)
    form.addRow('Показывать линии:',owner.combo_detail);display.addLayout(form)
    owner.chk_mesh_block_labels=QCheckBox('Показывать номера блоков');owner.chk_mesh_block_labels.setChecked(True)
    owner.chk_mesh_block_labels.toggled.connect(owner.redraw_mesh_views);display.addWidget(owner.chk_mesh_block_labels)
    note=QLabel('Влияет только на рисунок. При больших сетках линии дополнительно прореживаются автоматически; экспорт всегда полный.')
    note.setWordWrap(True);display.addWidget(note)
    save=QPushButton('Сохранить изображение…');save.clicked.connect(owner.toolbar_mesh.save_figure);display.addWidget(save)

    quality=QVBoxLayout(owner.mesh_tool_pages[1]);form=QFormLayout()
    owner.combo_mesh_diagnostic=QComboBox()
    for key,spec in METRICS.items():owner.combo_mesh_diagnostic.addItem(spec['title'],key)
    form.addRow('Показатель качества:',owner.combo_mesh_diagnostic)
    owner.spin_diagnostic_threshold=DecimalSpinBox(owner);owner.spin_diagnostic_threshold.setDecimals(3)
    form.addRow('Граница плохого качества:',owner.spin_diagnostic_threshold);quality.addLayout(form)
    owner.lbl_mesh_metric_help=QLabel();owner.lbl_mesh_metric_help.setWordWrap(True);quality.addWidget(owner.lbl_mesh_metric_help)
    note=QLabel('Невалидные ячейки выделяются всегда. Поиск показывает худшие ячейки; нажмите на выделенную ячейку, чтобы увидеть подробности.')
    note.setWordWrap(True);quality.addWidget(note)
    row=QHBoxLayout()
    owner.btn_mesh_diagnostic=QPushButton('Найти плохие ячейки');owner.btn_mesh_diagnostic.setEnabled(False)
    owner.btn_mesh_diagnostic.clicked.connect(owner.on_mesh_diagnostic);row.addWidget(owner.btn_mesh_diagnostic)
    owner.chk_mesh_diagnostic=QCheckBox('Выделить плохие ячейки');row.addWidget(owner.chk_mesh_diagnostic)
    owner.chk_mesh_diagnostic.toggled.connect(owner.redraw_mesh_views);quality.addLayout(row)
    owner.combo_mesh_diagnostic.currentIndexChanged.connect(owner.on_diagnostic_metric_changed)
    owner.spin_diagnostic_threshold.valueChanged.connect(owner.clear_mesh_diagnostics)
    owner.on_diagnostic_metric_changed()

    comparison=QVBoxLayout(owner.mesh_tool_pages[2])
    for name,title,callback in (
        ('btn_mesh_remember','Запомнить текущую сетку для сравнения',owner.remember_mesh_variant),
        ('btn_mesh_compare','Сравнить показатели с сохранённой сеткой',owner.compare_mesh_variant),
        ('btn_mesh_forget','Удалить сохранённую сетку',owner.clear_mesh_variant)):
        button=QPushButton(title);button.clicked.connect(callback);setattr(owner,name,button);comparison.addWidget(button)
    owner.btn_mesh_compare.setEnabled(False);owner.btn_mesh_forget.setEnabled(False)
    owner.chk_mesh_variant_a=QCheckBox('Показать сохранённую сетку серым');owner.chk_mesh_variant_a.setEnabled(False)
    owner.chk_mesh_variant_a.toggled.connect(owner.redraw_mesh_views);comparison.addWidget(owner.chk_mesh_variant_a)
    note=QLabel('Сохраняется одна сетка в памяти до закрытия программы. Наложение доступно при совпадении геометрии; удаление освобождает память.')
    note.setWordWrap(True);comparison.addWidget(note)
