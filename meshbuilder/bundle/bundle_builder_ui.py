# -*- coding: utf-8 -*-
"""UI construction mixin; mechanically extracted without behaviour changes."""
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
from matplotlib.figure import Figure
from PySide6.QtCore import Qt
from PySide6.QtGui import QFontDatabase
from PySide6.QtWidgets import QMenu, QToolButton, QCheckBox, QPlainTextEdit, QComboBox, QGroupBox, QHBoxLayout, QHeaderView, QLabel, QPushButton, QScrollArea, QSplitter, QStackedWidget, QTableWidget, QTabWidget, QVBoxLayout, QWidget
from meshbuilder.ui.decimal_spinbox import DecimalSpinBox
from meshbuilder.bundle.mesh_subchannel_subpanel import MeshSubpanel


class BundleBuilderUiMixin:
    def init_ui(self):
        self.workspace_splitter = QSplitter(Qt.Vertical, self)
        splitter = QSplitter(Qt.Horizontal, self)
        self.workspace_splitter.addWidget(splitter)
        self.setCentralWidget(self.workspace_splitter)

        from meshbuilder.bundle.bundle_geometry_ui import controls as geometry_controls
        left_widget,geometry_actions,geometry_details=geometry_controls(self)

        self.left_stack = QStackedWidget(self)

        self.scroll_geom = QScrollArea()
        self.scroll_geom.setWidgetResizable(True)
        self.scroll_geom.setWidget(left_widget)
        geometry_settings=QWidget();geometry_layout=QVBoxLayout(geometry_settings)
        geometry_layout.setContentsMargins(0,0,0,0);geometry_layout.setSpacing(0)
        geometry_layout.addWidget(self.scroll_geom,1);geometry_layout.addWidget(geometry_actions)
        self.geometry_action_panel=geometry_actions
        self.left_stack.addWidget(geometry_settings)

        self.mesh_subpanel = MeshSubpanel(self)
        self.scroll_mesh = QScrollArea()
        self.scroll_mesh.setWidgetResizable(True)
        self.scroll_mesh.setWidget(self.mesh_subpanel)
        mesh_settings_widget = QWidget()
        mesh_settings_layout = QVBoxLayout(mesh_settings_widget)
        mesh_settings_layout.setContentsMargins(0, 0, 0, 0)
        mesh_settings_layout.addWidget(self.scroll_mesh, 1)
        mesh_settings_layout.addWidget(self.mesh_subpanel.action_panel)
        self.left_stack.addWidget(mesh_settings_widget)

        splitter.addWidget(self.left_stack)

        self.tabs = QTabWidget(self)

        tab_geom = QWidget()
        lay_geom = QVBoxLayout(tab_geom)
        lay_geom.setContentsMargins(2, 2, 2, 2)
        self.fig = Figure(facecolor="#fcfcfc")
        self.canvas = FigureCanvasQTAgg(self.fig)
        self.ax = self.fig.add_axes([0.005, 0.005, 0.99, 0.99])
        self.ax.set_aspect("equal", adjustable="datalim")
        self.toolbar = NavigationToolbar2QT(self.canvas, self)
        self.toolbar.hide()
        from meshbuilder.bundle.bundle_geometry_ui import toolbar as geometry_toolbar
        geometry_toolbar(self,lay_geom)
        lay_geom.addWidget(self.canvas, 1)
        self.tabs.addTab(tab_geom, "1. Геометрия сечения и выборка")

        tab_mesh = QWidget()
        lay_mesh = QVBoxLayout(tab_mesh)
        lay_mesh.setContentsMargins(2, 2, 2, 2)

        self.mesh_splitter = QSplitter(Qt.Horizontal, self)

        left_canvas_widget = QWidget()
        lay_canvas = QVBoxLayout(left_canvas_widget)
        lay_canvas.setContentsMargins(0, 0, 0, 0)

        self.fig_mesh = Figure(facecolor="#fcfcfc")
        self.canvas_mesh = FigureCanvasQTAgg(self.fig_mesh)
        self.ax_mesh = self.fig_mesh.add_axes([0.005, 0.005, 0.99, 0.99])
        self.configure_mesh_axes()
        self.canvas_mesh.setToolTip('Колёсико — масштаб к курсору; зажатая средняя или правая кнопка — перемещение. Размеры в миллиметрах; для измерений используйте линейку.')
        self.toolbar_mesh = NavigationToolbar2QT(self.canvas_mesh, self)
        self.toolbar_mesh.hide()
        from meshbuilder.bundle.bundle_mesh_toolbar import install as install_mesh_toolbar
        install_mesh_toolbar(self,lay_canvas)
        from meshbuilder.bundle.bundle_mesh_navigation import MeshNavigation
        self.mesh_navigation=MeshNavigation(self)
        self.canvas_mesh.mpl_connect('button_press_event',self.on_diagnostic_click)
        self.canvas_mesh.mpl_connect('button_press_event',self.on_select_mesh_block)


        lay_canvas.addWidget(self.canvas_mesh, 1)
        output_widget=QWidget(self)
        output_layout=QVBoxLayout(output_widget)
        output_layout.setContentsMargins(0,0,0,0)
        output_bar=QHBoxLayout()
        output_bar.addWidget(QLabel('Консоль построения сетки',self),1)
        clear_output=QPushButton('Очистить',self)
        clear_output.setMaximumWidth(100)
        output_bar.addWidget(clear_output)
        output_layout.addLayout(output_bar)
        self.mesh_console=QPlainTextEdit(self)
        self.mesh_console.setReadOnly(True)
        self.mesh_console.setFont(QFontDatabase.systemFont(QFontDatabase.FixedFont))
        self.mesh_console.setStyleSheet('QPlainTextEdit { font-family: "Consolas", "DejaVu Sans Mono", monospace; font-size: 9pt; }')
        self.mesh_console.setLineWrapMode(QPlainTextEdit.NoWrap)
        self.mesh_console.setMaximumBlockCount(600)
        self.mesh_console.setMinimumHeight(95)
        self.mesh_console.setPlaceholderText('Здесь появятся сообщения построения и размеры Δφ+, Δz+, Δn+. Для вязких единиц откройте калькулятор y+.')
        clear_output.clicked.connect(self.mesh_console.clear)
        output_layout.addWidget(self.mesh_console)
        self.mesh_console_panel = output_widget
        self.mesh_splitter.addWidget(left_canvas_widget)

        right_table_widget = QWidget()
        lay_tbl = QVBoxLayout(right_table_widget)
        lay_tbl.setContentsMargins(0, 0, 0, 0)

        lbl_tbl_hdr = QLabel("Параметры построенных блоков сетки (кликните строку для подсветки и графика):", self)
        lbl_tbl_hdr.setStyleSheet("font-weight: bold; padding: 4px; font-size: 11px; color: #1a237e;")
        lay_tbl.addWidget(lbl_tbl_hdr)

        self.table_blocks = QTableWidget(self)
        self.table_blocks.setColumnCount(10)
        self.table_blocks.setHorizontalHeaderLabels([
            "№ Блока и сектор",
            "Закон сгущения",
            "Опорный стержень",
            "Шаг у стенки h1 (мкм)",
            "Слоёв по нормали",
            "Ячеек по дуге",
            "Шаг по дуге Δφ (мкм)",
            "Параметр закона",
            "Шаг в ядре (мкм)",
            "Вытянутость AR",
        ])
        self.table_blocks.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table_blocks.setSelectionBehavior(QTableWidget.SelectRows)
        self.table_blocks.setAlternatingRowColors(True)
        self.table_blocks.itemSelectionChanged.connect(self.on_table_block_selected)
        lay_tbl.addWidget(self.table_blocks, 1)

        # Block table belongs with the normal-step plots on tab 3.
        self.mesh_splitter.setStretchFactor(0, 6)
        self.mesh_splitter.setStretchFactor(1, 4)
        self.mesh_splitter.setSizes([600, 420])

        lay_mesh.addWidget(self.mesh_splitter, 1)
        self.tabs.addTab(tab_mesh, "2. Сетка в сечении")

        self.canvas_mesh.mpl_connect("button_press_event", self.on_ruler_click)
        self.canvas_mesh.mpl_connect("motion_notify_event", self.on_ruler_motion)
        self.canvas_mesh.mpl_connect("scroll_event", self.on_mesh_scroll)
        self.canvas_mesh.mpl_connect("button_press_event", self.on_mesh_pan_press)
        self.canvas_mesh.mpl_connect("motion_notify_event", self.on_mesh_pan_motion)
        self.canvas_mesh.mpl_connect("button_release_event", self.on_mesh_pan_release)

        tab_layers = QWidget()
        lay_layers = QVBoxLayout(tab_layers)
        lay_layers.setContentsMargins(2, 2, 2, 2)
        self.fig_layers = Figure(facecolor="#fcfcfc", layout="constrained")
        self.canvas_layers = FigureCanvasQTAgg(self.fig_layers)
        self.ax_layers = self.fig_layers.add_subplot(111)
        self.toolbar_layers = NavigationToolbar2QT(self.canvas_layers, self)
        layer_plot_widget = QWidget()
        layer_plot_layout = QVBoxLayout(layer_plot_widget)
        layer_plot_layout.setContentsMargins(0,0,0,0)
        plot_bar=QHBoxLayout()
        plot_bar.addWidget(self.toolbar_layers,1)
        plot_bar.addWidget(QLabel('Шкала размеров:'))
        self.combo_layer_scale=QComboBox()
        self.combo_layer_scale.addItem('Линейная','linear')
        self.combo_layer_scale.addItem('Логарифмическая','log')
        self.combo_layer_scale.currentIndexChanged.connect(lambda:self.redraw_layer_plot_for_block(self.active_plot_block_idx))
        plot_bar.addWidget(self.combo_layer_scale)
        layer_plot_layout.addLayout(plot_bar)
        layer_plot_layout.addWidget(self.canvas_layers, 1)
        self.layers_splitter = QSplitter(Qt.Vertical, self)
        self.layers_splitter.addWidget(layer_plot_widget)
        self.btn_block_table=QToolButton()
        self.btn_block_table.setText('Параметры построенных блоков')
        self.btn_block_table.setCheckable(True)
        self.btn_block_table.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_block_table.setArrowType(Qt.RightArrow)
        table_panel=QWidget();table_layout=QVBoxLayout(table_panel)
        table_layout.setContentsMargins(0,0,0,0);table_layout.addWidget(self.btn_block_table)
        table_layout.addWidget(right_table_widget);right_table_widget.hide()
        self.btn_block_table.toggled.connect(right_table_widget.setVisible)
        def toggle_table(checked):
            self.btn_block_table.setArrowType(Qt.DownArrow if checked else Qt.RightArrow)
            if checked:self.layers_splitter.setSizes([550,220])
        self.btn_block_table.toggled.connect(toggle_table)
        self.layers_splitter.addWidget(table_panel)
        self.layers_splitter.setStretchFactor(0,1)
        self.layers_splitter.setStretchFactor(1,0)
        lay_layers.addWidget(self.layers_splitter,1)
        self.tabs.addTab(tab_layers, "3. Шаги по нормали к стенке")

        splitter.addWidget(self.tabs)
        self.mesh_object_panel = QWidget()
        object_layout = QVBoxLayout(self.mesh_object_panel)
        object_layout.setContentsMargins(0,0,0,0)
        object_layout.addWidget(self.mesh_subpanel.selection_panel)
        self.btn_partition_settings = QToolButton()
        self.btn_partition_settings.setText('Разбиение подканалов')
        self.btn_partition_settings.setToolButtonStyle(Qt.ToolButtonTextBesideIcon)
        self.btn_partition_settings.setArrowType(Qt.RightArrow)
        self.btn_partition_settings.setCheckable(True)
        object_layout.addWidget(self.btn_partition_settings)
        self.mesh_subpanel.partition_group.setTitle('Общие настройки модели')
        object_layout.addWidget(self.mesh_subpanel.partition_group)
        self.btn_partition_settings.toggled.connect(self.mesh_subpanel.partition_group.setVisible)
        self.btn_partition_settings.toggled.connect(lambda checked:self.btn_partition_settings.setArrowType(Qt.DownArrow if checked else Qt.RightArrow))
        object_layout.addWidget(self.mesh_subpanel.block_tree_group,1)
        self.geometry_details_scroll=QScrollArea();self.geometry_details_scroll.setWidgetResizable(True)
        self.geometry_details_scroll.setWidget(geometry_details)
        self.right_stack=QStackedWidget()
        self.right_stack.addWidget(self.geometry_details_scroll);self.right_stack.addWidget(self.mesh_object_panel)
        self.right_stack.setMinimumWidth(280)
        splitter.addWidget(self.right_stack)
        self.mesh_object_panel.setMinimumWidth(240)
        splitter.setStretchFactor(0, 0)
        splitter.setStretchFactor(1, 1)
        splitter.setStretchFactor(2, 0)
        splitter.setSizes([330, 770, 340])
        self.workspace_splitter.addWidget(output_widget)
        self.workspace_splitter.setStretchFactor(0, 1)
        self.workspace_splitter.setStretchFactor(1, 0)
        self.workspace_splitter.setSizes([720, 150])
        output_widget.hide()
        self.tabs.currentChanged.connect(self.on_workspace_tab_changed)

        self.canvas.mpl_connect("button_press_event", self.on_mouse_press)
        self.canvas.mpl_connect("button_release_event", self.on_mouse_release)
        self.canvas.mpl_connect("motion_notify_event", self.on_mouse_motion)
        self.canvas.mpl_connect("scroll_event", self.on_mouse_scroll)
        self.canvas.mpl_connect("resize_event", self.on_canvas_resize)

    def add_double_spin(self, layout, label, val, min_val, max_val, step):
        row = QHBoxLayout()
        row.addWidget(QLabel(label))
        spin = DecimalSpinBox()
        spin.setRange(min_val, max_val)
        spin.setSingleStep(step)
        spin.setValue(val)
        row.addWidget(spin)
        layout.addLayout(row)
        return spin
