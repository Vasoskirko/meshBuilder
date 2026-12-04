"""Compact manual tangential controls shared by the two mesh editors."""
from PySide6.QtCore import Signal,QSignalBlocker,Qt
from PySide6.QtWidgets import QComboBox,QFormLayout,QGroupBox,QLabel
from meshbuilder.meshing.mesh_azimuth import LAWS,FOCI
from meshbuilder.ui.number_field import NumberField


class AzimuthControls(QGroupBox):
    changed=Signal(str)
    def __init__(self,parent=None,*,mixed=False,compact=False,cells=None):
        super().__init__('Распределение вдоль дуги / стенки',parent)
        self.compact=compact
        if compact:
            self.setTitle('')
            self.setStyleSheet('QGroupBox { border: none; margin-top: 0; padding-top: 0; }')
        form=QFormLayout(self)
        if compact:form.setContentsMargins(0,0,0,0)
        else:form.setContentsMargins(6,6,6,6)
        if compact:
            form.setVerticalSpacing(4);form.setHorizontalSpacing(6)
            form.setLabelAlignment(Qt.AlignLeft|Qt.AlignVCenter)
            form.setFieldGrowthPolicy(QFormLayout.AllNonFixedFieldsGrow)
        if mixed:
            from meshbuilder.bundle.bundle_block_editor import MixedComboBox,MixedNumberField
            combo,number=MixedComboBox,MixedNumberField
        else:combo,number=QComboBox,NumberField
        self.law=combo();self.focus=combo();self.strength=number(1.05,minimum=1.,maximum=100.)
        if compact:
            self.focus.setStyleSheet('QComboBox:disabled { color: #94a3b8; background: #f1f5f9; }')
            self.strength.setStyleSheet('QLineEdit:disabled { color: #94a3b8; background: #f1f5f9; }')
        names={'uniform':'Равномерный','geometric':'Геометрический','tanh':'Гиперболический tanh','sinh':'Гиперболический sinh','power':'Степенной'}
        for key,label in LAWS.items():self.law.addItem(names[key] if compact else label,key)
        for key,label in FOCI.items():self.focus.addItem('К середине дуги (с ростом к краям)' if compact and key=='middle' else label,key)
        self.focus.setToolTip('К центру подканала — сгущение к одному концу дуги. К середине дуги — уменьшение шага к середине, затем увеличение к другому краю.')
        self.parameter_label=QLabel()
        form.addRow('Закон распределения:' if compact else 'Закон:',self.law);form.addRow('Сгущение:',self.focus)
        if cells is not None:form.addRow('Количество ячеек:',cells)
        form.addRow(self.parameter_label,self.strength)
        hint=QLabel('ni задаёт число узлов. Размеры по нормали настраиваются отдельно. Общие грани требуют согласованных настроек.')
        hint.setWordWrap(True)
        if not compact:form.addRow(hint)
        self.law.currentIndexChanged.connect(self._law_changed)
        self.focus.currentIndexChanged.connect(lambda *_:self.changed.emit('azimuth_focus'))
        self.strength.edited.connect(lambda *_:self.changed.emit('azimuth_strength'))
        self.strength.editingFinished.connect(lambda:self.changed.emit('azimuth_strength'))
        self._refresh()

    def align_labels(self,width):
        form=self.layout()
        for row in range(form.rowCount()):
            item=form.itemAt(row,QFormLayout.LabelRole)
            if item and item.widget():
                item.widget().setFixedWidth(width)
                item.widget().setWordWrap(True)

    def _refresh(self):
        if self.compact:self.strength.setValue(self.strength.model.raw)
        law=self.law.currentData();active=law!='uniform'
        self.focus.setEnabled(active);self.strength.setEnabled(active)
        lo,hi=(0,20) if law in ('tanh','sinh') else (1,100)
        self.strength.setLimits(lo,hi)
        if not lo<=self.strength.model.raw<=hi:self.strength.setValue(min(hi,max(lo,self.strength.model.raw)))
        self.parameter_label.setText(('Коэффициент роста:' if self.compact else 'Коэффициент q:') if law=='geometric' or self.compact and law=='uniform' else 'Степень p:' if law=='power' else 'Параметр β:' if law in ('tanh','sinh') else 'Параметр:')
        self.strength.setToolTip('q = 1,05 — рост шагов параметра на 5% от мелкой стороны к крупной. На круговой дуге это угловые шаги; фактические размеры ячеек проверяйте после построения.' if law=='geometric' else 'Параметр формы закона; это не коэффициент роста соседних ячеек.')
        if self.compact and law=='uniform':
            self.strength.setText('1')
            self.strength.setToolTip('Для равномерного закона коэффициент роста равен 1. Для его изменения выберите геометрический закон.')

    def _law_changed(self,*_):
        with QSignalBlocker(self):self._refresh()
        self.changed.emit('azimuth_law')

    def values(self,validate=True):
        value=self.strength.value() if validate and self.strength.isEnabled() else self.strength.model.raw
        return dict(azimuth_law=self.law.currentData(),azimuth_focus=self.focus.currentData(),azimuth_strength=value)

    def load(self,p):
        with QSignalBlocker(self):
            self.law.setCurrentIndex(self.law.findData(p.azimuth_law));self.focus.setCurrentIndex(self.focus.findData(p.azimuth_focus))
            self._refresh();self.strength.setValue(p.azimuth_strength)
            if self.compact and p.azimuth_law=='uniform':self.strength.setText('1')
