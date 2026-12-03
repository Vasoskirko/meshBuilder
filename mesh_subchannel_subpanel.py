# -*- coding: utf-8 -*-
"""Подпанель параметров сеточной модели на базе ядра 0.6.6 (Версия 3.13.2) с IAPWS-97, Ideal Gas и строгой точкой."""
import math, sys, traceback
from pathlib import Path
import numpy as np

try:
    from PySide6.QtCore import Qt, QObject, QThread, Signal, Slot, QSignalBlocker
    from PySide6.QtWidgets import (
        QWidget, QVBoxLayout, QHBoxLayout, QFormLayout, QGroupBox, QLineEdit,
        QSpinBox, QComboBox, QCheckBox, QPushButton, QLabel, QFileDialog,
        QMessageBox, QSplitter, QScrollArea, QPlainTextEdit, QTreeWidget,
        QTreeWidgetItem, QRadioButton, QButtonGroup, QDialog, QDoubleSpinBox,
        QTabWidget, QAbstractItemView
    )
    from PySide6.QtGui import QFontDatabase
    HAS_QT = True
except ImportError:
    HAS_QT = False

import mesh_core as mc
import mesh_quality as mq
from mesh_core import (
    CoreParams, GeometryParams, WallLayerParams, MeshWorkflow, MeshParams,
    UNITS, LAWS, MODES, available_modes, shape_bounds,
    generate_mesh, save_mesh, fill_core
)
from mesh_ui import NumberValue, compact, length_text
from mesh_advisor import evaluate_mesh_hints, evaluate_azimuth_hint_for_assembly, format_friendly_error
from yplus_calculator import calculate_yplus_and_step, FLUID_MODES
from fluid_properties import water_iapws97, gas_properties, GAS_PRESETS
from starccm_export_dialog import StarCcmExportDialog
from yplus_dialog import YPlusDialog
from number_field import NumberField

FILTERED_UI_LAWS = {
    "geometric": "Геометрическое",
    "hyperbolic": "Гиперболическое (tanh/sinh)",
    "power": "Степенное",
    "uniform": "Равномерное",
    "wall_core": "Пристеночный слой"
}


class MeshSubpanel(QWidget if HAS_QT else object):
    def __init__(self, parent_window):
        if not HAS_QT:
            return
        super().__init__()
        self.parent_window = parent_window
        self.fields = {}
        self.workflow = MeshWorkflow()
        self.geometry_unit = "мм"
        self.cell_unit = "мкм"
        self.updating = True

        self.scope_mode = "all"
        self.selected_target_id = None
        self.yplus_saved_state = {}

        self.init_ui()
        self.apply_params(MeshParams(law="geometric", mode="first_count", h1=2.5e-6, nj=100))
        self.updating = False

    def init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(8)

        top_bar = QHBoxLayout()
        self.btn_back = QPushButton("← Назад к сечению ТВС", self)
        self.btn_back.clicked.connect(self.parent_window.switch_to_geometry_mode)
        top_bar.addWidget(self.btn_back)
        layout.addLayout(top_bar)

        # -------------------------------------------------------------
        # ГРУППА 1: Область применения параметров
        # -------------------------------------------------------------
        grp_scope = QGroupBox("1. Область применения параметров", self)
        b_scope = QVBoxLayout(grp_scope)
        b_scope.setSpacing(6)

        lay_scope_radios = QHBoxLayout()
        self.radio_all = QRadioButton("Ко всем блокам", self)
        self.radio_all.setChecked(True)
        self.radio_all.toggled.connect(self.on_scope_changed)
        lay_scope_radios.addWidget(self.radio_all)

        self.radio_template = QRadioButton("По шаблону", self)
        self.radio_template.toggled.connect(self.on_scope_changed)
        lay_scope_radios.addWidget(self.radio_template)

        self.radio_block = QRadioButton("Для блоков", self)
        self.radio_block.toggled.connect(self.on_scope_changed)
        lay_scope_radios.addWidget(self.radio_block)
        b_scope.addLayout(lay_scope_radios)

        self.combo_templates = QComboBox(self)
        self.combo_templates.currentIndexChanged.connect(self.on_template_combo_changed)
        b_scope.addWidget(self.combo_templates)

        self.combo_blocks = QComboBox(self)
        self.combo_blocks.currentIndexChanged.connect(self.on_block_combo_changed)
        b_scope.addWidget(self.combo_blocks)
        self.lbl_parameter_origin=QLabel(self)
        self.lbl_parameter_origin.setWordWrap(True)
        self.lbl_parameter_origin.setStyleSheet('padding: 5px; background: #edf5fc; color: #263b53;')
        b_scope.addWidget(self.lbl_parameter_origin)


        row_reset = QHBoxLayout()
        self.btn_reset_override = QPushButton("Сбросить переопределения", self)
        self.btn_reset_override.setToolTip('Вернуть выбранной области параметры по умолчанию.')
        self.btn_reset_override.clicked.connect(self.on_reset_override)
        row_reset.addWidget(self.btn_reset_override)
        b_scope.addLayout(row_reset)

        layout.addWidget(grp_scope)

        # Состав сетки
        grp_tree = QGroupBox("Шаблоны и блоки", self)
        self.block_tree_group = grp_tree
        b_tree = QVBoxLayout(grp_tree)

        self.tree_blocks = QTreeWidget(self)
        self.tree_blocks.setColumnWidth(0, 185)
        self.tree_blocks.setHeaderLabels(["Элемент сетки", "Статус назначения"])
        self.tree_blocks.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree_blocks.itemClicked.connect(self.on_tree_item_clicked)
        self.tree_blocks.itemSelectionChanged.connect(lambda: __import__('bundle_block_editor').selected(self))
        b_tree.addWidget(self.tree_blocks)

        # Mounted to the right of the mesh view by BundleBuilderUiMixin.

        # -------------------------------------------------------------
        # ГРУППА 2: Параметры сетки по высоте (Z) и узлы
        # -------------------------------------------------------------
        grp_geom = QGroupBox("2. Параметры сетки по высоте (Z) и узлы", self)
        b_geom = QVBoxLayout(grp_geom)
        b_geom.setSpacing(6)

        self.lbl_assembly_info = QLabel("Геометрия пучка берётся автоматически из сечения ТВС.", self)
        self.lbl_assembly_info.setWordWrap(True)
        b_geom.addWidget(self.lbl_assembly_info)

        row_z = QHBoxLayout()
        lbl_z = QLabel("Z (мм):")
        lbl_z.setToolTip("Общая высота всей сетки; не переопределяется шаблоном или блоком.")
        w_z = self.number("z_len", 0.05, 1e-3, 1e-18, 1000.0, onchange=self.on_field_changed)
        lbl_nz = QLabel("nz (слоёв):")
        lbl_nz.setToolTip("Общее число осевых ячеек для всех блоков.")
        w_nz = self.integer("nz", 10, 1, 1000000, onchange=self.on_field_changed)
        row_z.addWidget(lbl_z)
        row_z.addWidget(w_z, 1)
        row_z.addWidget(lbl_nz)
        row_z.addWidget(w_nz, 1)
        b_geom.addLayout(row_z)

        self.lbl_z_step = QLabel(self)
        self.lbl_z_step.setWordWrap(True)
        b_geom.addWidget(self.lbl_z_step)

        row_ni = QHBoxLayout()
        lbl_ni = QLabel("Узлов по дуге (ni):")
        w_ni = self.integer("ni", 120, 2, onchange=self.on_field_changed)
        row_ni.addWidget(lbl_ni)
        row_ni.addWidget(w_ni, 1)
        b_geom.addLayout(row_ni)

        self.lbl_azimuth_step = QLabel(self)
        self.lbl_azimuth_step.setWordWrap(True)
        b_geom.addWidget(self.lbl_azimuth_step)
        from mesh_azimuth_ui import AzimuthControls
        self.azimuth=AzimuthControls(self)
        self.azimuth.changed.connect(self.on_field_changed)
        b_geom.addWidget(self.azimuth)

        layout.addWidget(grp_geom)

        # -------------------------------------------------------------
        # ГРУППА 3: Распределение ячеек по нормали
        # -------------------------------------------------------------
        grp_dist = QGroupBox("3. Распределение ячеек по нормали", self)
        b_dist = QVBoxLayout(grp_dist)
        b_dist.setSpacing(6)

        row_unit_law = QHBoxLayout()
        lbl_cu = QLabel("Единицы:")
        self.cu = QComboBox(self)
        self.cu.addItems(list(UNITS))
        self.cu.setCurrentText("мкм")
        self.cu.currentTextChanged.connect(self.change_cell_unit)
        row_unit_law.addWidget(lbl_cu)
        row_unit_law.addWidget(self.cu, 1)
        b_dist.addLayout(row_unit_law)

        row_law = QHBoxLayout()
        lbl_law = QLabel("Закон:")
        self.law = QComboBox(self)
        for key, label in FILTERED_UI_LAWS.items():
            self.law.addItem(label, key)
        self.law.currentIndexChanged.connect(self.law_changed)
        row_law.addWidget(lbl_law)
        row_law.addWidget(self.law, 1)
        b_dist.addLayout(row_law)

        self.hyper_func = QComboBox(self)
        self.hyper_func.addItem("tanh (двусторонний)", "tanh")
        self.hyper_func.addItem("sinh (от стенки)", "sinh")
        self.hyper_func.currentIndexChanged.connect(self.hyperbolic_changed)
        self.hyper_row = self.row(b_dist, "Функция гиперболы:", self.hyper_func)

        self.goal = QComboBox(self)
        self.goal.currentIndexChanged.connect(self.goal_changed)
        self.goal_row = self.row(b_dist, "Способ задания:", self.goal)

        row_h1_container = QWidget()
        lay_h1 = QHBoxLayout(row_h1_container)
        lay_h1.setContentsMargins(0, 0, 0, 0)
        lbl_h1 = QLabel("Размер h1:")
        lay_h1.addWidget(lbl_h1)

        self.w_h1 = self.number("h1", 2.5e-6, 1e-6, 1e-18, 1000.0, onchange=self.on_field_changed)
        lay_h1.addWidget(self.w_h1, 1)

        self.btn_yplus = QPushButton("🧮 y⁺…", self)
        self.btn_yplus.setToolTip("Рассчитать необходимый h1 из термодинамики IAPWS-97 / газа и числа Re")
        self.btn_yplus.clicked.connect(self.open_yplus_calculator)
        lay_h1.addWidget(self.btn_yplus)
        b_dist.addWidget(row_h1_container)
        self.h1_row = row_h1_container

        self.count_row = self.row(b_dist, "Число слоёв (nj):", self.integer("layers", 99, 2, onchange=self.on_field_changed))
        self.max_row = self.row(b_dist, "Предельный размер:", self.number("hmax", 30e-6, 1e-6, 1e-18, 1000.0, onchange=self.on_field_changed))
        self.growth_row = self.row(b_dist, "Коэффициент q:", self.number("growth_limit", 1.02, minimum=1.0, maximum=100.0, onchange=self.on_field_changed))

        self.layer_count_row = self.row(b_dist, "Слоёв в слое:", self.integer("layer_cells", 40, 2, 5000, onchange=self.on_field_changed))
        self.layer_thick_row = self.row(b_dist, "Толщина слоя:", self.number("layer_thickness", 0.35e-3, 1e-6, 1e-18, 1000.0, onchange=self.on_field_changed))
        self.layer_growth_row = self.row(b_dist, "Рост в слое q:", self.number("layer_growth", 1.05, minimum=1.0, maximum=100.0, onchange=self.on_field_changed))

        self.lbl_advisor_hint = QLabel(self)
        self.lbl_advisor_hint.setWordWrap(True)
        b_dist.addWidget(self.lbl_advisor_hint)

        self.btn_build_layer = QPushButton("Построить пристеночный слой", self)
        self.btn_build_layer.clicked.connect(self.parent_window.on_build_layer_only)
        self.btn_build_layer.setVisible(False)
        b_dist.addWidget(self.btn_build_layer)

        layout.addWidget(grp_dist)

        # -------------------------------------------------------------
        # ГРУППА 4: Выбор метода центрального узла в подканале
        # -------------------------------------------------------------
        grp_center = QGroupBox("4. Разбиение подканалов", self)
        b_center = QVBoxLayout(grp_center)
        b_center.setSpacing(6)

        row_cm = QHBoxLayout()
        lbl_cm = QLabel("Центральная точка:")
        lbl_cm.setStyleSheet("font-weight: 500;")
        self.combo_center_method = QComboBox(self)
        self.combo_center_method.addItem("Точка равного зазора", "equi_clearance")
        self.combo_center_method.addItem("Центроид треугольника", "centroid")
        self.combo_center_method.setToolTip("Центральная точка внутренних треугольных подканалов. Для подканалов у оболочки действует отдельный выбор разбиения ниже.")
        self.combo_center_method.currentIndexChanged.connect(self.on_field_changed)
        row_cm.addWidget(lbl_cm)
        row_cm.addWidget(self.combo_center_method, 1)
        b_center.addLayout(row_cm)

        self.lbl_center_desc = QLabel(
            "✓ <b>Точка равного зазора (Аполлоний):</b> выравнивает толщину секторов у разнокалиберных стержней (НК/ИК и ТВЭЛ), устраняя сплющивание ячеек и скачки Volume Change в STAR-CCM+.",
            self
        )
        self.lbl_center_desc.setWordWrap(True)
        self.combo_mesh_lines = QComboBox(self)
        self.combo_mesh_lines.addItem('Прямые', False)
        self.combo_mesh_lines.addItem('Плавное сопряжение (Hermite)', True)
        self.combo_mesh_lines.setCurrentIndex(1)
        self.combo_mesh_lines.currentIndexChanged.connect(self.on_field_changed)
        self.mesh_lines_row=self.row(b_center,'Форма линий сетки:',self.combo_mesh_lines)
        b_center.addWidget(self.lbl_center_desc)

        from bundle_wall_topology import install as install_wall_topology
        install_wall_topology(self,b_center)
        layout.addWidget(grp_center)

        # -------------------------------------------------------------
        # ГРУППА 5: Заполнение ядра подканала
        # -------------------------------------------------------------
        self.core_group = QGroupBox("5. Заполнение ядра подканала", self)
        b_core = QVBoxLayout(self.core_group); b_core.setSpacing(6)

        self.combo_core_mode = QComboBox(self)
        self.combo_core_mode.addItem('Плавный рост от пристеночного слоя', 'controlled_growth')
        self.combo_core_mode.addItem('Ячейки ядра около 1:1 — экспериментальный', 'aspect_alignment')
        self.combo_core_mode.addItem('Заданное число слоёв', 'fixed_count')
        self.combo_core_mode.currentIndexChanged.connect(self.on_core_mode_changed)
        self.row(b_core, 'Способ заполнения ядра:', self.combo_core_mode)
        self.combo_core_lines=QComboBox(self)
        self.combo_core_lines.addItem('Прямые',False)
        self.combo_core_lines.addItem('Плавное сопряжение (Hermite)',True)
        self.combo_core_lines.currentIndexChanged.connect(self.on_core_field_changed)
        self.core_lines_row=self.row(b_core,'Форма линий ядра:',self.combo_core_lines)
        self.lbl_core_lines=QLabel('Прямые линии сохраняют ограничения нормальных шагов. Hermite доступен в способе «Заданное число слоёв».',self)
        self.lbl_core_lines.setWordWrap(True)
        b_core.addWidget(self.lbl_core_lines)

        self.core_transition_row = self.row(
            b_core, "Переход r = первый шаг ядра / последний шаг слоя:",
            self.number("core_transition", 1.1, minimum=0.1, maximum=10.0, onchange=self.on_core_field_changed)
        )
        self.core_growth_row = self.row(
            b_core, "Рост шагов до плато (q):",
            self.number("core_growth", 1.1, minimum=1.0, maximum=100.0, onchange=self.on_core_field_changed)
        )

        core_size_w = QWidget(self)
        core_size_l = QHBoxLayout(core_size_w); core_size_l.setContentsMargins(0, 0, 0, 0)
        self.w_core_max_size = self.number("core_max_size", 120e-6, 1e-6, 1e-18, 1000.0, onchange=self.on_core_field_changed)
        self.lbl_core_size_unit = QLabel(self.cell_unit, self)
        self.lbl_core_size_unit.setStyleSheet("color: #37474f; font-weight: bold;")
        core_size_l.addWidget(self.w_core_max_size, 1)
        core_size_l.addWidget(self.lbl_core_size_unit)
        self.core_maxsize_row = self.row(b_core, "Целевой размер в ядре:", core_size_w)

        self.core_layers_row = self.row(
            b_core, "Число слоёв ядра (слои):",
            self.integer("core_layers", 20, 1, 500, onchange=self.on_core_field_changed)
        )
        self.core_limit_row = self.row(b_core, "Не более слоёв ядра:",
            self.integer("core_max_cells",5000,1,100000,onchange=self.on_core_field_changed))
        self.core_help = QLabel("r задаёт скачок на стыке; q — рост соседних шагов; целевой размер — плато. В строгом режиме ограничения не превышаются: при несовместимости настройте r/q/размер. Общее число слоёв сохраняет конформность блоков.",self)
        self.core_help.setWordWrap(True); b_core.addWidget(self.core_help)

        self.lbl_core_preview = QLabel(self)
        self.lbl_core_preview.setWordWrap(True)
        self.lbl_core_preview.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #e8f5e9; color: #1b5e20; border: 1px solid #c8e6c9;")
        b_core.addWidget(self.lbl_core_preview)

        self.btn_fill_core = QPushButton("Заполнить ядро сетки", self)
        self.btn_fill_core.setEnabled(False)
        self.btn_fill_core.clicked.connect(self.parent_window.on_fill_core_clicked)
        b_core.addWidget(self.btn_fill_core)
        self.core_group.setVisible(False)
        layout.addWidget(self.core_group)

        # -------------------------------------------------------------
        # Кнопки действия и статус
        # -------------------------------------------------------------
        self.action_panel = QWidget(self)
        action_layout = QVBoxLayout(self.action_panel)
        action_layout.setContentsMargins(6, 4, 6, 4)
        self.btn_estimate_mesh=QPushButton('Размер и память…',self)
        self.btn_estimate_mesh.setToolTip('Оценить размер сетки и потребление памяти.')
        self.btn_estimate_mesh.clicked.connect(self.parent_window.on_estimate_mesh)
        action_tools = QHBoxLayout()
        action_tools.addWidget(self.btn_estimate_mesh)
        action_layout.addLayout(action_tools)
        self.btn_build = QPushButton("Собрать полную 3D сетку", self)
        self.btn_build.setToolTip("Строит всю выбранную сетку. Для независимого слоя выполняет оба этапа: пристеночный слой и ядро с общими/локальными настройками.")
        self.btn_build.setProperty("btnClass", "primary")
        self.btn_build.setMinimumHeight(32)
        self.btn_build.clicked.connect(self.parent_window.on_build_multiblock_mesh)
        action_layout.addWidget(self.btn_build)

        row_act = QHBoxLayout()
        self.btn_quality = QPushButton("Контроль качества", self)
        self.btn_quality.setEnabled(False)
        self.btn_quality.clicked.connect(self.parent_window.on_check_quality)
        action_tools.addWidget(self.btn_quality)

        self.btn_export = QPushButton("Экспорт Plot3D…", self)
        self.btn_export.setProperty("btnClass", "export")
        self.btn_export.setEnabled(False)
        self.btn_export.clicked.connect(self.parent_window.on_export_plot3d)
        row_act.addWidget(self.btn_export)

        self.btn_export_star = QPushButton("Экспорт STAR-CCM+…", self)
        self.btn_export_star.setEnabled(False)
        self.btn_export_star.setProperty("btnClass", "export")
        self.btn_export_star.clicked.connect(self.parent_window.on_export_starccm_dialog)
        row_act.addWidget(self.btn_export_star)
        action_layout.addLayout(row_act)

        self.lbl_status = QLabel("Настройте параметры и нажмите кнопку построения.")
        self.lbl_status.setWordWrap(True)
        self.lbl_status.hide()  # Detailed status is displayed once, in the mesh journal.

        self.law.activated.connect(self.on_field_changed)
        self.goal.activated.connect(self.on_field_changed)
        self.combo_core_mode.activated.connect(self.on_core_field_changed)
        # Long option names must not force a horizontal scrollbar in the
        # settings pane; the popup still shows their full text.
        for combo in self.findChildren(QComboBox):
            combo.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(12)
        layout.addStretch()

    def number(self, key, val, factor=1.0, minimum=0.0, maximum=1e12, onchange=None):
        from bundle_block_editor import MixedNumberField
        w = MixedNumberField(val, factor, minimum, maximum)
        w.edited.connect(self.on_field_changed if onchange is None else onchange)
        self.fields[key] = w
        return w

    def integer(self, key, val, minimum=0, maximum=5000, onchange=None):
        from bundle_block_editor import MixedSpinBox
        w = MixedSpinBox()
        w.setRange(minimum, maximum)
        w.setValue(val)
        w.setKeyboardTracking(False)
        w.edited.connect(self.on_field_changed if onchange is None else onchange)
        self.fields[key] = w
        return w

    def row(self, layout, label, widget):
        container = QWidget()
        r = QHBoxLayout(container)
        r.setContentsMargins(0, 0, 0, 0)
        lbl = QLabel(label)
        lbl.setWordWrap(True)
        r.addWidget(lbl, 1)
        r.addWidget(widget, 1)
        layout.addWidget(container)
        return container

    def current_law(self):
        k = self.law.currentData()
        return self.hyper_func.currentData() or "tanh" if k == "hyperbolic" else k

    def hyperbolic_changed(self):
        if not self.updating:
            self.law_changed()

    def set_modes(self, preferred):
        law = self.current_law()
        self.goal.blockSignals(True)
        self.goal.clear()
        for k, lbl in available_modes(law).items():
            self.goal.addItem(lbl, k)
        self.goal.setCurrentIndex(max(0, self.goal.findData(preferred)))
        self.goal.blockSignals(False)
        self.refresh_controls()

    def refresh_controls(self):
        law, mode = self.current_law(), self.goal.currentData()
        if mode is None:
            return
        geometric = (law == "geometric")
        hyper = law in ("tanh", "sinh")
        power = (law == "power")
        uniform = (law == "uniform")
        layer = (law == "wall_core")

        self.core_group.setVisible(layer)
        self.mesh_lines_row.setVisible(not layer)
        self.hyper_row.setVisible(hyper)
        self.btn_build_layer.setVisible(layer)

        self.h1_row.setVisible(not uniform and mode != "shape_count" and not (layer and mode == "layer_growth"))
        self.count_row.setVisible(mode in ("first_count", "shape_count"))
        self.max_row.setVisible(mode == "first_max")
        self.growth_row.setVisible(geometric and mode == "first_growth")

        self.layer_count_row.setVisible(layer)
        self.layer_thick_row.setVisible(layer and mode in ("layer_thickness", "layer_growth"))
        self.layer_growth_row.setVisible(layer and mode in ("layer_growth", "layer_first_growth"))
        if hasattr(self, "combo_core_mode"):
            cmode = self.combo_core_mode.currentData()
            self.core_growth_row.setVisible(cmode in ("controlled_growth", "aspect_alignment"))
            self.core_maxsize_row.setVisible(cmode in ("controlled_growth","aspect_alignment"))
            self.core_limit_row.setVisible(cmode in ("controlled_growth","aspect_alignment"))
            self.core_maxsize_row.layout().itemAt(0).widget().setText(
                'Максимальный допустимый шаг ядра:' if cmode in ('controlled_growth','aspect_alignment') else 'Целевой размер в ядре:')
            self.w_core_max_size.setToolTip('В строгом режиме это верхняя граница. Плато на разных лучах может быть меньше для сохранения общего числа слоёв.')
            self.core_layers_row.setVisible(cmode == "fixed_count")
            self.core_lines_row.setVisible(True)
            self.combo_core_lines.setEnabled(cmode == 'fixed_count')
            previous=getattr(self,'_last_core_line_mode',None)
            if previous == 'fixed_count' and cmode != 'fixed_count':
                self._fixed_core_line_index=self.combo_core_lines.currentIndex()
            if cmode != 'fixed_count' or previous != 'fixed_count':
                with QSignalBlocker(self.combo_core_lines):
                    self.combo_core_lines.setCurrentIndex(getattr(self,'_fixed_core_line_index',0) if cmode=='fixed_count' else 0)
            self._last_core_line_mode=cmode
            self.lbl_core_lines.setVisible(cmode != 'fixed_count')
            self.core_help.setText(
                'Задайте число слоёв и переход r. Ограничения q и максимального размера в этом режиме не применяются.'
                if cmode == 'fixed_count' else
                'r — первый шаг ядра / последний шаг слоя; q — максимальный рост соседних шагов. Размер — строгий верхний предел. При несовместимых ограничениях построение остановится с пояснением.')
            self.update_core_preview()
        self.update_parameter_origin()
        self.update_live_advisor_hint()

    def law_changed(self):
        if self.updating:
            return
        law = self.current_law()
        if law == "geometric":
            self.fields["growth_limit"].setValue(1.02)
        self.set_modes(self.goal.currentData())
        self.on_field_changed()

    def goal_changed(self):
        if not self.updating:
            self.refresh_controls()
            self.on_field_changed()

    def on_core_mode_changed(self):
        if not self.updating:
            self.refresh_controls()
            self.on_core_field_changed()

    def on_core_field_changed(self):
        if self.updating:
            return
        from bundle_block_editor import save_core,CORE_WIDGETS
        sender=self.sender()
        explicit={key for key,widget in CORE_WIDGETS.items() if self.fields[widget] is sender}
        if sender is self.combo_core_mode:explicit.add('local_core_mode')
        if sender is self.combo_core_lines:explicit.add('local_core_hermite')
        try:save_core(self,explicit)
        except ValueError as exc:
            self.parent_window.validate_mesh_inputs()
            self.lbl_status.setText(f'Проверьте ввод ядра: {exc}')
            return
        self.update_tree_status()
        self.parent_window.validate_mesh_inputs()
        self.update_core_preview()

    def update_core_preview(self):
        if not hasattr(self, "lbl_core_preview"): return
        try:
            cmode = self.combo_core_mode.currentData()
            q_trans = self.fields["core_transition"].value()
            q_core = self.fields["core_growth"].value() if cmode!='fixed_count' else 1.1
            h_target = self.fields["core_max_size"].value() if cmode!='fixed_count' else .00012
            n_layers = self.fields["core_layers"].value() if cmode=='fixed_count' else 20
            max_cells = self.fields["core_max_cells"].value() if cmode!='fixed_count' else 5000
            if cmode == 'aspect_alignment':
                self.lbl_core_preview.setStyleSheet('padding: 6px; background: #e8f5e9; color: #1b5e20;')
                self.lbl_core_preview.setText('Подбирается общее число слоёв под местный поперечный шаг. Цель — пропорции около 1:1 во внешней половине ядра; пристеночный слой сохранён. Ограничения: r, q, максимальный размер и лимит слоёв. Используются прямые линии. Точный результат — после заполнения; 1:1 не гарантируется.')
                return
            p_curr = self.read_params()

            if p_curr.law == "wall_core":
                w_wall, _ = mc.layer_distribution(p_curr)
                h_last = float(w_wall[-1])
                delta_new = float(np.sum(w_wall))
            else:
                h_last = float(self.fields["h1"].value())
                delta_new = None

            h_core1 = h_last * q_trans
            vol_change = max(q_trans, 1.0 / max(q_trans, 1e-9))
            unit_lbl = self.cell_unit
            scale = 1.0 / UNITS[unit_lbl]
            nd = {"мкм": 2, "мм": 4, "м": 6}.get(unit_lbl, 3)

            est_lines = []
            warn = None
            pw = self.parent_window
            layer_res = getattr(pw, "current_layer_result", None)
            if layer_res is None:
                cmr = getattr(pw, "current_mesh_result", None)
                if cmr is not None and not getattr(cmr, "complete", True):
                    layer_res = cmr
            if layer_res is not None and getattr(layer_res, "geom_data", None) and delta_new is not None:
                try:
                    rems = []
                    for g in layer_res.geom_data:
                        rems.append(g["lengths"] - g["layer_thickness"])
                    rem = np.concatenate(rems)
                    delta_built = float(np.sum(layer_res.layer_widths[0])) if getattr(layer_res, "layer_widths", None) is not None else delta_new
                    if cmode != "controlled_growth": rem = rem + (delta_built - delta_new)
                    h0v = np.full(rem.shape, h_last, dtype=float)
                    if cmode == 'controlled_growth' and layer_res.all_block_widths:
                        h0v=np.concatenate([w[:,-1] for w in layer_res.all_block_widths])
                    if rem.size*min(max_cells,max(1,int(np.min(rem/np.maximum(h0v*q_trans,1e-30)))))>200000:
                        raise ValueError('Подробный прогноз большой сетки отложен до построения в фоне; параметры не изменены.')
                    eff_max = max(h_target, h_core1 * 1.01)
                    if cmode == 'controlled_growth':
                        dist=mc.controlled_distribution(rem,h0v,q_core,h_target,max_cells,transition_ratio=q_trans)
                    elif cmode == "fixed_count":
                        dist = mc.fixed_count_distribution(rem, h0v, n_layers, transition_ratio=q_trans)
                    else:
                        dist = mc.capped_distribution(rem, h0v, q_core, eff_max, max_cells, transition_ratio=q_trans)
                    plat_min = float(dist.plateau.min())
                    plat_max = float(dist.plateau.max())
                    lmin_disp = float(rem.min()) * scale
                    est_lines.append(f"Общее число слоёв N = {dist.count}; длина узкого луча {lmin_disp:.{nd}f} {unit_lbl}. "
                                     f"(одинаково для всех блоков)")
                    est_lines.append(f"последняя ячейка: зазор ≈ {plat_min*scale:.{nd}f} … центр ≈ {plat_max*scale:.{nd}f} {unit_lbl}")
                    if cmode == "controlled_growth" and q_core <= 1.0 + 1e-12:
                        est_lines.append("режим: равномерное ядро (все ячейки ≈ h₁)")
                    opp_steps = [float(g["ds_opp"]) for g in layer_res.geom_data if "ds_opp" in g]
                    if opp_steps:
                        ds_min = min(opp_steps)
                        ar_center = plat_max / max(ds_min, 1e-12)
                        est_lines.append(f"аспект ячейки в центре ≈ {ar_center:.1f} : 1 "
                                         f"(шаг по лучу {plat_max*scale:.{nd}f} / поперёк {ds_min*scale:.{nd}f} {unit_lbl})")
                        if self.azimuth.law.currentData()!='uniform':
                            est_lines.append('Для неравномерного азимута это оценка по среднему поперечному шагу.')
                        if ar_center > 1.6:
                            warn = (f"ячейки в центре вытянуты (≈{ar_center:.1f}:1). Чтобы приблизить к 1:1 — "
                                    + ("увеличьте заданное число слоёв или скорректируйте поперечное разбиение." if cmode == "fixed_count" else
                                       "уменьшите максимальный размер или скорректируйте переход r и поперечное разбиение."))
                except Exception as exc:
                    warn = str(exc)

            hl = h_last * scale
            hc = h_core1 * scale
            ht = h_target * scale
            lines = []
            lines.append(f"▪ Призма (посл. слой): h_призм = {hl:.{nd}f} {unit_lbl}")
            if cmode == 'controlled_growth':
                lines.append(f'▪ Первый шаг ядра: {hc:.{nd}f} {unit_lbl}; r = {q_trans:.2f}')
                lines.append(f'▪ Максимальный рост q = {q_core:.2f}; максимальный шаг {ht:.{nd}f} {unit_lbl}')
            else:
                lines.append(f"▪ Ядро: h₁ = q_пер × h_призм = {q_trans:.2f} × {hl:.{nd}f} = {hc:.{nd}f} {unit_lbl}")
                lines.append(f"▪ Задано слоёв: {n_layers}")
            lines.append(f"▪ Перепад на стыке призма→ядро: {vol_change:.2f} ×")
            lines.extend(est_lines)
            txt = "\n".join(lines)
            if warn:
                txt += f"\n⚠ {warn}"
                self.lbl_core_preview.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #fffde7; color: #f57f17; border: 1px solid #ffe082;")
            elif est_lines and cmode != "fixed_count" and q_core > 1.0 + 1e-12 and plat_max > eff_max * 1.02:
                txt += (f"\n⚠ узкий зазор ограничил N: в центре ячейки крупнее цели ({eff_max*scale:.0f} {unit_lbl})")
                self.lbl_core_preview.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #fffde7; color: #f57f17; border: 1px solid #ffe082;")
            else:
                self.lbl_core_preview.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #e8f5e9; color: #1b5e20; border: 1px solid #c8e6c9;")
            self.lbl_core_preview.setText(txt)
        except Exception:
            pass

    def on_field_changed(self, azimuth_key=None):
        if self.updating:
            return
        self.update_live_advisor_hint()
        self.update_core_preview()
        try:
            sender=self.sender()
            mapping={'layers':'nj','layer_cells':'wall_layers','growth_limit':'shape'}
            explicit={mapping.get(key,key) for key,widget in self.fields.items() if widget is sender}
            if sender is self.law or sender is self.hyper_func:explicit.add('law')
            if sender is self.goal:explicit.add('mode')
            if isinstance(azimuth_key,str) and azimuth_key.startswith('azimuth_'):explicit.add(azimuth_key)
            self.save_current_ui_to_active_scope(explicit)
        except ValueError as exc:
            self.parent_window.validate_mesh_inputs()
            self.lbl_status.setText(f"Проверьте ввод: {exc}")
            self.parent_window.append_mesh_message(f"Проверьте ввод: {exc}")
            return
        self.parent_window.validate_mesh_inputs()
        self.update_tree_status()

    def update_live_advisor_hint(self):
        try:
            z_val = self.fields["z_len"].value()
            nz_val = max(1, self.fields["nz"].value())
            dz_mm = (z_val * 1e3) / nz_val
            self.lbl_z_step.setText(f"💡 Шаг по высоте: Δz = {dz_mm:.2f} мм ({nz_val} слоёв)")
        except Exception:
            pass

        try:
            ni_val = self.fields["ni"].value()
            m = getattr(self.parent_window, "model", None)
            rods_d = m.rods if m else None
            if m and any(m.subchannels[sid].sub_type in ('peripheral','corner') for sid in m.selected_subchannels):
                from meshbuilder.geometry.peripheral_common import wall_layout
                arcs=[];walls=[]
                for sid in m.selected_subchannels:
                    if m.subchannels[sid].sub_type not in ('peripheral','corner'):continue
                    rows,_=wall_layout(m,sid)
                    for row in rows:
                        step=float(np.linalg.norm(np.diff(row['sample'](129),axis=0),axis=1).sum())/max(1,ni_val-1)/UNITS[self.cell_unit]
                        (walls if row['rod_id']<0 else arcs).append(step)
                self.lbl_azimuth_step.setText(f'Стеночные блоки при ni={ni_val}: Δφ ≈ {min(arcs):.2f}–{max(arcs):.2f} {self.cell_unit}; вдоль оболочки ≈ {min(walls):.2f}–{max(walls):.2f} {self.cell_unit}.')
            else:
                self.lbl_azimuth_step.setText(
                    evaluate_azimuth_hint_for_assembly(ni_val, rods_d, unit=self.cell_unit, uscale=1.0 / UNITS[self.cell_unit])
                )
            if self.azimuth.law.currentData()!='uniform':
                self.lbl_azimuth_step.setText('Средний шаг: '+self.lbl_azimuth_step.text()+'\nПри сгущении размеры неодинаковы; проверяйте их на построенной сетке.')
        except Exception:
            pass

        law = self.current_law()
        mode = self.goal.currentData() or "first_count"

        if law == "wall_core" and mode == "layer_first_growth":
            h1_val = self.fields["h1"].value()
            n_val = self.fields["layer_cells"].value()
            q_val = self.fields["layer_growth"].value()
            if abs(q_val - 1.0) < 1e-12:
                delta_m = h1_val * n_val
                h_last_m = h1_val
            else:
                delta_m = h1_val * (q_val ** n_val - 1.0) / (q_val - 1.0)
                h_last_m = h1_val * (q_val ** (n_val - 1))
            u = self.cell_unit
            sc = 1.0 / UNITS[u]
            txt = (f"✓ Слой CFD: толщина δ = {delta_m*1e3:.3f} мм, "
                   f"последняя ячейка h_призм = {h_last_m*sc:.2f} {u} (q = {q_val:.2f})")
            self.lbl_advisor_hint.setVisible(True)
            self.lbl_advisor_hint.setText(txt)
            self.lbl_advisor_hint.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #e8f5e9; color: #1b5e20; border: 1px solid #c8e6c9;")
            return

        min_gap = 0.95
        if hasattr(self.parent_window, "instances_lookup") and self.parent_window.instances_lookup:
            min_gap = min(inst.length_gap_mm * 2.0 for inst in self.parent_window.instances_lookup.values())

        status, text = evaluate_mesh_hints(law, mode, self.fields, min_gap_mm=min_gap,
                                           unit=self.cell_unit, uscale=1.0 / UNITS[self.cell_unit])
        if not text:
            self.lbl_advisor_hint.setVisible(False)
            return

        self.lbl_advisor_hint.setVisible(True)
        self.lbl_advisor_hint.setText(text)
        if status == "ok":
            self.lbl_advisor_hint.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #e8f5e9; color: #1b5e20;")
        elif status == "warning":
            self.lbl_advisor_hint.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #fffde7; color: #f57f17; border: 1px solid #ffe082;")
        else:
            self.lbl_advisor_hint.setStyleSheet("padding: 6px; border-radius: 4px; font-size: 11px; background: #ffebee; color: #b71c1c; border: 1px solid #ffcdd2;")

    def open_yplus_calculator(self):
        m = getattr(self.parent_window, "model", None)
        dh = 14.0
        af = 100.0
        if m:
            s = None
            if m.selected_subchannels and hasattr(m, "get_selection_summary"):
                s = m.get_selection_summary()
            elif hasattr(m, "get_total_assembly_summary"):
                s = m.get_total_assembly_summary()
            if s:
                dh = s.get("total_d_h_mm", s.get("total_dh_mm", 14.0))
                af = s.get("total_a_fluid_mm2", 100.0)

        dlg = YPlusDialog(self, d_hyd_mm=dh, a_fluid_mm2=af, target_field=self.fields["h1"], state_dict=self.yplus_saved_state)
        dlg.exec()
        for _attr in ("current_fluid_props", "last_yplus_result"):
            setattr(self, _attr, getattr(dlg, _attr, None) or {})
        self.on_field_changed()
        self.parent_window.report_viscous_units()

    def change_cell_unit(self, u):
        if self.updating:
            return
        keys = ("h1", "hmax", "layer_thickness", "core_max_size")
        try:
            for k in keys:
                if k in self.fields:
                    self.fields[k].setFactor(UNITS[u])
            self.cell_unit = u
            if hasattr(self, "lbl_core_size_unit"):
                self.lbl_core_size_unit.setText(u)
        except Exception:
            pass

    def read_params(self):
        from bundle_local_core import DEFAULTS
        restore=[]
        for name,value in getattr(self,'_mixed_anchors',{}).items():
            w=self.fields[name];edit=w if hasattr(w,'model') else w.lineEdit()
            if edit.text()=='Разные значения':
                with QSignalBlocker(w):w.setValue(value)
                restore.append((w,edit))
        try:
            p=mc.replace(self._read_wall_params(),**self.azimuth.values())
            source=getattr(self,'_loaded_params',self.parent_window.base_params)
            return mc.replace(p,**{k:getattr(source,k) for k in DEFAULTS})
        finally:
            for w,edit in restore:
                with QSignalBlocker(w):
                    if hasattr(w,'setMixed'):w.setMixed()
                    else:edit.setText('Разные значения')

    def _read_wall_params(self):
        f = self.fields
        law = self.current_law()
        mode = self.goal.currentData() or "first_count"
        integers=['ni','nz']+(['layer_cells'] if law=='wall_core' else ['layers'] if mode in ('first_count','shape_count') else [])
        for name in integers:
            if not f[name].hasAcceptableInput():raise ValueError(f'{name}: проверьте целое число узлов/слоёв')
            with QSignalBlocker(f[name]):f[name].interpretText()

        pitch_val = self.parent_window.model.pitch * 1e-3 if hasattr(self.parent_window, "model") else 0.01275
        dfuel_val = getattr(self.parent_window.model, "d_fuel", getattr(self.parent_window.model, "dfuel", 9.1)) * 1e-3 if hasattr(self.parent_window, "model") else 0.0091

        if law == "wall_core":
            h1_val = f["h1"].value() if mode in ("layer_thickness", "layer_first_growth") else f["h1"].model.raw
            growth_val = f["layer_growth"].value() if mode in ("layer_growth", "layer_first_growth") else f["layer_growth"].model.raw
            if mode == "layer_first_growth":
                n_cells = f["layer_cells"].value()
                q_val = growth_val
                if abs(q_val - 1.0) < 1e-12:
                    thick_val = float(h1_val * n_cells)
                else:
                    thick_val = float(h1_val * (q_val ** n_cells - 1.0) / (q_val - 1.0))
            else:
                thick_val = f["layer_thickness"].value()

            return MeshParams(
                d_rod=dfuel_val, pitch=pitch_val, z_len=f["z_len"].value(),
                ni=f["ni"].value(), nz=f["nz"].value(), full=True, law=law, mode=mode,
                wall_layers=f["layer_cells"].value(), layer_thickness=thick_val,
                h1=h1_val,
                layer_growth=growth_val
            )

        if law == "geometric":
            shape = f["growth_limit"].value() if mode == "first_growth" else 1.02
        elif law in ("tanh", "sinh", "power"):
            shape = 2.0
        else:
            shape = 1.0

        return MeshParams(
            d_rod=dfuel_val, pitch=pitch_val, z_len=f["z_len"].value(),
            ni=f["ni"].value(), nj=f["layers"].value() + 1, nz=f["nz"].value(),
            h1=f["h1"].value() if law != "uniform" and mode != "shape_count" else f["h1"].model.raw,
            hmax=f["hmax"].value() if mode == "first_max" else f["hmax"].model.raw,
            full=True, law=law, mode=mode, shape=shape,
            wall_layers=f["layer_cells"].value(),
            transition_layers=0,
            smoothing="none",
            smoothing_percent=0.5,
            max_transition_layers=64,
            max_auto_cells=5000
        )

    def apply_params(self, p):
        self.updating = True
        try:
            self.azimuth.load(p)
            self.fields["z_len"].setValue(p.z_len)
            self.fields["ni"].setValue(p.ni)
            self.fields["nz"].setValue(p.nz)
            self.fields["layer_cells"].setValue(p.wall_layers)
            self.fields["layer_thickness"].setValue(p.layer_thickness)
            self.fields["layer_growth"].setValue(p.layer_growth)
            if "layers" in self.fields:
                self.fields["layers"].setValue(p.nj - 1)
            self.law.setCurrentIndex(max(0, self.law.findData("hyperbolic" if p.law in ("tanh", "sinh") else p.law)))
            if p.law in ("tanh", "sinh"):
                self.hyper_func.setCurrentIndex(max(0, self.hyper_func.findData(p.law)))
            self.set_modes(p.mode)
            if p.law != "uniform" and p.mode != "shape_count":
                self.fields["h1"].setValue(p.h1)
            if p.mode == "first_max":
                self.fields["hmax"].setValue(p.hmax)
            if p.law == "geometric" and p.mode == "first_growth":
                self.fields["growth_limit"].setValue(p.shape)
        finally:
            self.updating = False
        self.refresh_controls()

    def sync_global_axial(self, p):
        owner=self.parent_window
        common=dict(z_len=p.z_len,nz=p.nz)
        owner.base_params=mc.replace(owner.base_params,**common)
        for mapping in (owner.template_configs,owner.block_custom_configs):
            for key,value in list(mapping.items()):
                if (value.z_len,value.nz)!=(p.z_len,p.nz):mapping[key]=mc.replace(value,**common)

    def selected_block_ids(self):
        from bundle_block_editor import targets
        return targets(self)

    def save_current_ui_to_active_scope(self,explicit=()):
        from bundle_block_editor import save
        save(self,explicit)

    def load_active_scope_to_ui(self):
        if self.scope_mode == "all":
            p = self.parent_window.base_params
        elif self.scope_mode == "template":
            tid = self.combo_templates.currentData()
            p = self.parent_window.template_configs.get(tid, self.parent_window.base_params)
        elif self.scope_mode == "block":
            gid = self.combo_blocks.currentData()
            tid = self.parent_window.get_template_for_block(gid)
            fallback = self.parent_window.template_configs.get(tid, self.parent_window.base_params)
            p = self.parent_window.block_custom_configs.get(gid, fallback)
        else:
            p = self.parent_window.base_params

        p=mc.replace(p,z_len=self.parent_window.base_params.z_len,nz=self.parent_window.base_params.nz)
        self._mixed_anchors={}
        self._loaded_params=p
        self.apply_params(p)
        from bundle_block_editor import load_core
        load_core(self,p)
        self._display_params=self.read_params()
        self.refresh_controls()
        self.update_parameter_origin()

    def on_scope_changed(self):
        if self.radio_all.isChecked():
            self.scope_mode = "all"
        elif self.radio_template.isChecked():
            self.scope_mode = "template"
        elif self.radio_block.isChecked():
            self.scope_mode = "block"
        self.load_active_scope_to_ui()

    def on_template_combo_changed(self, idx):
        if self.radio_template.isChecked():
            self.load_active_scope_to_ui()

    def on_block_combo_changed(self, idx):
        if self.radio_block.isChecked():
            gid = self.combo_blocks.currentData()
            if gid is not None:
                with QSignalBlocker(self.tree_blocks):
                    self.tree_blocks.clearSelection()
                    for item in self.tree_blocks.findItems('',Qt.MatchContains|Qt.MatchRecursive,0):
                        if item.data(0,Qt.UserRole)==('block',gid):item.setSelected(True)
                self.load_active_scope_to_ui()
                self.parent_window.highlight_mesh_block(gid)

    def on_reset_override(self):
        if self.scope_mode == "all":
            self.parent_window.template_configs.clear()
            self.parent_window.block_custom_configs.clear()
        elif self.scope_mode == "template":
            tid = self.combo_templates.currentData()
            self.parent_window.template_configs.pop(tid, None)
        elif self.scope_mode == "block":
            for gid in self.selected_block_ids():self.parent_window.block_custom_configs.pop(gid, None)
        self.load_active_scope_to_ui()
        self.parent_window.validate_mesh_inputs()
        self.update_tree_status()
        self.parent_window.redraw_mesh_views()

    def populate_scope_and_tree(self, templates, instances):
        self.tree_blocks.clear()
        self.combo_templates.clear()
        self.combo_blocks.clear()

        if hasattr(self.parent_window, "model"):
            m = self.parent_window.model
            df_val = getattr(m, "d_fuel", getattr(m, "dfuel", 9.1))
            dg_val = getattr(m, "d_guide", getattr(m, "dguide", 12.0))
            txt = f"Геометрия ТВС: Шаг P = {m.pitch:.2f} мм | ТВЭЛ D = {df_val:.2f} мм | НК D = {dg_val:.2f} мм"
            self.lbl_assembly_info.setText(txt)

        for tid, tmpl in templates.items():
            self.combo_templates.addItem(f"Шаблон {tid}: {tmpl.name} ({tmpl.blocks_count} бл.)", tid)

        for inst in instances:
            lbl = f"Блок {inst.global_block_id} (Подканал S{inst.subchannel_id}, сектор {inst.block_index+1})"
            self.combo_blocks.addItem(lbl, inst.global_block_id)

        tmpl_items = {}
        for tid, tmpl in templates.items():
            t_item = QTreeWidgetItem(self.tree_blocks, [f"Шаблон {tid}", f"{tmpl.blocks_count} бл."])
            t_item.setToolTip(0, tmpl.name)
            t_item.setData(0, Qt.UserRole, ("template", tid))
            tmpl_items[tid] = t_item

        for inst in instances:
            t_item = tmpl_items.get(inst.template_id)
            if t_item:
                b_name = f"Блок {inst.global_block_id} · S{inst.subchannel_id} / {inst.block_index+1}"
                b_item = QTreeWidgetItem(t_item, [b_name, "[По умолчанию]"])
                b_item.setToolTip(0, f'Подканал S{inst.subchannel_id}, сектор {inst.block_index+1}')
                b_item.setData(0, Qt.UserRole, ("block", inst.global_block_id))

        self.tree_blocks.expandAll()
        self.update_tree_status()
        self.update_live_advisor_hint()

    def update_parameter_origin(self):
        if not hasattr(self,'lbl_parameter_origin'):return
        owner=self.parent_window
        if self.scope_mode=='all':text='Источник: общие параметры для блоков без переопределений.'
        elif self.scope_mode=='template':
            tid=self.combo_templates.currentData()
            text=f'Шаблон T{tid}: '+('собственные параметры.' if tid in owner.template_configs else 'наследует общие параметры; редактирование создаст переопределение шаблона.')
        else:
            gid=self.combo_blocks.currentData();tid=owner.get_template_for_block(gid)
            source='собственное переопределение' if gid in owner.block_custom_configs else (f'шаблон T{tid}' if tid in owner.template_configs else 'общие параметры')
            text=f'Блок {gid}: источник — {source}. Редактирование создаёт/обновляет индивидуальное переопределение.'
        from bundle_block_editor import mixed_description
        self.lbl_parameter_origin.setText(text+'\nZ и nz общие. ni, нормаль и ядро можно менять локально.\nВыбор нескольких: Ctrl/Shift в дереве; Ctrl на рисунке.\n'+mixed_description(self))
        self.fields['ni'].setEnabled(True)
        from bundle_block_editor import show_mixed_fields
        show_mixed_fields(self)
        self.btn_reset_override.setText({
            'all':'Сбросить все переопределения шаблонов и блоков',
            'template':'Сбросить переопределение выбранного шаблона',
            'block':'Сбросить переопределения выбранных блоков',
        }[self.scope_mode])

    def update_tree_status(self):
        self.update_parameter_origin()
        for i in range(self.tree_blocks.topLevelItemCount()):
            t_item = self.tree_blocks.topLevelItem(i)
            tid = t_item.data(0, Qt.UserRole)[1]
            has_tmpl = (tid in self.parent_window.template_configs)
            tmpl_p = self.parent_window.template_configs.get(tid, self.parent_window.base_params)
            law_name = FILTERED_UI_LAWS.get(tmpl_p.law, tmpl_p.law)
            t_item.setText(1, f"[{law_name}]" if has_tmpl else "[По умолчанию]")

            for j in range(t_item.childCount()):
                b_item = t_item.child(j)
                gid = b_item.data(0, Qt.UserRole)[1]
                if gid in self.parent_window.block_custom_configs:
                    bp = self.parent_window.block_custom_configs[gid]
                    b_law = FILTERED_UI_LAWS.get(bp.law, bp.law)
                    b_item.setText(1, f"★ [{b_law}]")
                elif has_tmpl:
                    b_item.setText(1, f"[{law_name}]")
                else:
                    b_item.setText(1, "[По умолчанию]")

    def on_tree_item_clicked(self, item, col):
        data = item.data(0, Qt.UserRole)
        if not data:
            return
        kind, id_val = data
        if kind == "template":
            self.radio_template.setChecked(True)
            idx = self.combo_templates.findData(id_val)
            if idx >= 0:
                self.combo_templates.setCurrentIndex(idx)
        elif kind == "block":
            return  # itemSelectionChanged handles single and Ctrl/Shift selection
