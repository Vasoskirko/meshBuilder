"""Compact manual tangential controls shared by the two mesh editors."""
from PySide6.QtCore import Signal,QSignalBlocker
from PySide6.QtWidgets import QComboBox,QFormLayout,QGroupBox,QLabel
from mesh_azimuth import LAWS,FOCI
from number_field import NumberField


class AzimuthControls(QGroupBox):
    changed=Signal(str)
    def __init__(self,parent=None,*,mixed=False):
        super().__init__('Распределение вдоль дуги / стенки',parent)
        form=QFormLayout(self);form.setContentsMargins(6,6,6,6)
        if mixed:
            from bundle_block_editor import MixedComboBox,MixedNumberField
            combo,number=MixedComboBox,MixedNumberField
        else:combo,number=QComboBox,NumberField
        self.law=combo();self.focus=combo();self.strength=number(1.05,minimum=1.,maximum=100.)
        for key,label in LAWS.items():self.law.addItem(label,key)
        for key,label in FOCI.items():self.focus.addItem(label,key)
        self.parameter_label=QLabel()
        form.addRow('Закон:',self.law);form.addRow('Сгущение:',self.focus);form.addRow(self.parameter_label,self.strength)
        hint=QLabel('ni задаёт число узлов. Размеры по нормали настраиваются отдельно. Общие грани требуют согласованных настроек.')
        hint.setWordWrap(True);form.addRow(hint)
        self.law.currentIndexChanged.connect(self._law_changed)
        self.focus.currentIndexChanged.connect(lambda *_:self.changed.emit('azimuth_focus'))
        self.strength.edited.connect(lambda *_:self.changed.emit('azimuth_strength'))
        self.strength.editingFinished.connect(lambda:self.changed.emit('azimuth_strength'))
        self._refresh()

    def _refresh(self):
        law=self.law.currentData();active=law!='uniform'
        self.focus.setEnabled(active);self.strength.setEnabled(active)
        lo,hi=(0,20) if law in ('tanh','sinh') else (1,100)
        self.strength.setLimits(lo,hi)
        if not lo<=self.strength.model.raw<=hi:self.strength.setValue(min(hi,max(lo,self.strength.model.raw)))
        self.parameter_label.setText('Коэффициент q:' if law=='geometric' else 'Степень p:' if law=='power' else 'Параметр β:' if law in ('tanh','sinh') else 'Параметр:')
        self.strength.setToolTip('q = 1,05 — рост шагов параметра на 5% от мелкой стороны к крупной. На круговой дуге это угловые шаги; фактические размеры ячеек проверяйте после построения.' if law=='geometric' else 'Параметр формы закона; это не коэффициент роста соседних ячеек.')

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
