"""Single peripheral channel GUI using the existing mesh canvas and STAR dialog."""
from copy import deepcopy
from dataclasses import replace
import numpy as np
from PySide6.QtCore import QSignalBlocker
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QGroupBox,QLabel,QSpinBox,QCheckBox,QPushButton,QMessageBox,QScrollArea
from decimal_spinbox import DecimalSpinBox

from bundle_peripheral_settings import DEFAULTS,RANGES,validate_settings


class CompactDecimalSpinBox(DecimalSpinBox):
    def textFromValue(self,value):
        text=super().textFromValue(value);mark=self.locale().decimalPoint()
        return text.rstrip('0').rstrip(mark) if mark in text else text


def build_single(model,sid,base,data,progress):
    from meshbuilder.geometry.peripheral_six import build_six_peripheral
    from mesh_subchannel import _candidate_face_pairs
    from mesh_interface_diagnostics import face_nodes
    from mesh_core import BlockInterface
    from mesh_composite_export import prepare_composite_export
    from starccm_physical_boundaries import with_physical_boundaries
    from starccm_prepared_mesh import as_star_mesh
    data=validate_settings(data);progress(5,'Построение слоёв и ядра')
    blocks,diagnostics=build_six_peripheral(model,sid,data['ni'],data['nj'],rod_thickness=data['rod_thickness']*1e-3,
        rod_cells=data['rod_cells'],rod_growth=data['rod_growth'],shell_thickness=data['shell_thickness']*1e-3,
        shell_cells=data['shell_cells'],shell_growth=data['shell_growth'],alignment=data['clustering'],progress=progress)
    progress(55,'Проверка стыков')
    faces=[(bid,face,face_nodes(block,face)) for bid,block in enumerate(blocks) for face in ('i_min','i_max','j_min','j_max')]
    interfaces=[]
    for i,j in _candidate_face_pairs(faces,1e-12):
        a,fa,u=faces[i];b,fb,v=faces[j]
        if a==b or u.shape!=v.shape:continue
        if np.allclose(u,v,rtol=0,atol=1e-12):interfaces.append(BlockInterface(a,fa,b,fb))
        elif np.allclose(u,v[::-1],rtol=0,atol=1e-12):interfaces.append(BlockInterface(a,fa,b,fb,True))
    if len(interfaces)!=6:raise ValueError('Не удалось подтвердить все 6 стыков периферийной сетки.')
    plan=prepare_composite_export(blocks,interfaces,())
    plan=with_physical_boundaries(plan,model,[sid]*len(blocks))
    params=replace(base,ni=data['ni'],nj=data['nj'],nz=data['nz'],z_len=data['height']*1e-3,law='uniform',mode='shape_count')
    result=as_star_mesh(plan,params,model)
    widths=[np.hypot(np.diff(x,axis=1),np.diff(y,axis=1)) for x,y in result.blocks]
    from mesh_subchannel import BlockMetricsInfo
    metrics=[]
    for i,((x,y),w) in enumerate(zip(result.blocks,widths)):
        physical=next(f for f in plan.physical_faces if f.block==i and f.kind in ('rod','shell'))
        role='Стержень → ядро' if physical.kind=='rod' else 'Оболочка → ядро'
        rod=model.rods[physical.entity_id] if physical.kind=='rod' else None
        ds=float(np.hypot(np.diff(x[:,0]),np.diff(y[:,0])).mean())
        metrics.append(BlockMetricsInfo(i+1,sid,i+1,0,'uniform',role,role+(f' R{rod.rod_id}' if rod else ''),
            rod.diameter if rod else 0.,x.shape[0],x.shape[1],params.nz,float(w[:,0].mean()*1e6),float(w[:,-1].mean()*1e6),
            ds*1e6,float(np.hypot(np.diff(x[:,-1]),np.diff(y[:,-1])).mean()*1e6),1.,ds/float(w[:,0].mean()),role))
    return replace(result,all_block_widths=widths,block_metrics=metrics,diagnostics=dict(result.diagnostics,peripheral=diagnostics))


class PeripheralPanel(QWidget):
    def __init__(self,owner):
        super().__init__(owner);self.owner=owner;self.fields={}
        layout=QVBoxLayout(self)
        title=QLabel('Периферийный подканал · одна стенка');title.setWordWrap(True);layout.addWidget(title)
        note=QLabel('Отдельный режим для одного подканала. Углы и смешанная выборка пока недоступны.');note.setWordWrap(True);layout.addWidget(note)
        groups=[('Сетка', [('ni','Узлы по дуге'),('nj','Узлы ядра по j'),('nz','Ячейки по высоте'),('height','Высота, мм')]),
                ('Слой стержней',[('rod_thickness','Толщина, мм'),('rod_cells','Ячейки'),('rod_growth','Рост')]),
                ('Слой оболочки',[('shell_thickness','Толщина, мм'),('shell_cells','Ячейки'),('shell_growth','Рост')]),
                ('Ядро',[('clustering','Выравнивание по дуге (макс.)')])]
        for name,rows in groups:
            group=QGroupBox(name);form=QFormLayout(group)
            for key,label in rows:
                widget=QSpinBox() if type(DEFAULTS[key]) is int else CompactDecimalSpinBox()
                if isinstance(widget,DecimalSpinBox):widget.setDecimals(6)
                widget.setRange(*RANGES[key]);widget.setValue(DEFAULTS[key]);widget.setMaximumWidth(160)
                self.fields[key]=widget;form.addRow(label,widget)
            layout.addWidget(group)
        self.hermite=QCheckBox('Нормальный выход от стенок');self.hermite.setChecked(True);self.hermite.setEnabled(False);layout.addWidget(self.hermite)
        self.build_button=QPushButton('Собрать полную сетку');layout.addWidget(self.build_button);self.build_button.clicked.connect(self.build)
        self.quality_button=QPushButton('Контроль качества…');layout.addWidget(self.quality_button);self.quality_button.clicked.connect(owner.on_check_quality)
        self.star_button=QPushButton('Экспорт для STAR-CCM+…');layout.addWidget(self.star_button);self.star_button.clicked.connect(owner.on_export_starccm_dialog)
        self.plot_button=QPushButton('Экспорт Plot3D…');layout.addWidget(self.plot_button);self.plot_button.clicked.connect(owner.on_export_plot3d)
        yplus=QPushButton('Калькулятор y+ и свойства…');layout.addWidget(yplus);yplus.clicked.connect(self.open_yplus)
        yplus.setToolTip('Применение h1 изменяет толщину слоя стержней. Слой оболочки настраивается отдельно.')
        self.reset_button=QPushButton('Сбросить прежние локальные настройки');layout.addWidget(self.reset_button);self.reset_button.clicked.connect(self.reset_previous)
        self.reset_button.setToolTip('Удаляет локальные настройки внутренних блоков прежней геометрии. Параметры этой периферийной сетки сохраняются.')
        back=QPushButton('← Геометрия и выборка');layout.addWidget(back);back.clicked.connect(owner.switch_to_geometry_mode)
        layout.addStretch();self.set_export_enabled(False)
        for widget in self.fields.values():widget.lineEdit().textChanged.connect(self.edited)
        self.hermite.toggled.connect(self.edited)
        self.apply(getattr(owner,'_peripheral_settings',None) or DEFAULTS)

    def state(self):
        values={}
        for key,w in self.fields.items():
            if not w.hasAcceptableInput():raise ValueError('Проверьте ввод периферийной сетки: '+key)
            with QSignalBlocker(w):w.interpretText()
            values[key]=w.value()
        return validate_settings(dict(values,hermite=self.hermite.isChecked()))

    def apply(self,data):
        data=validate_settings(data);blockers=[QSignalBlocker(w) for w in [self.hermite,*self.fields.values()]]
        for key,w in self.fields.items():w.setValue(data[key])
        self.hermite.setChecked(data['hermite']);del blockers

    def inputs(self):
        from bundle_project import geometry
        return ('peripheral',deepcopy(geometry(self.owner.model)),tuple(w.value() for w in self.owner.geometry_controls()),self.state()),None

    def set_export_enabled(self,enabled):
        self.star_button.setEnabled(enabled);self.plot_button.setEnabled(enabled);self.quality_button.setEnabled(enabled)

    def edited(self,*args):
        if getattr(self.owner,'_peripheral_mode',False):self.owner.validate_mesh_inputs()

    def reset_previous(self):
        owner=self.owner
        owner.mesh_subpanel.radio_all.setChecked(True)
        owner.template_configs.clear();owner.block_custom_configs.clear()
        owner.mesh_subpanel.update_tree_status();self.reset_button.hide()
        owner.append_mesh_message('Прежние локальные настройки внутренних блоков сброшены. Периферийные параметры сохранены.')

    def open_yplus(self):
        from yplus_dialog import YPlusDialog
        from PySide6.QtWidgets import QDialog
        owner=self.owner;panel=owner.mesh_subpanel;summary=owner.model.get_selection_summary()
        class Target:
            value=None
            def setValue(self,value):self.value=value
        target=Target()
        dialog=YPlusDialog(self,d_hyd_mm=summary['total_d_h_mm'],a_fluid_mm2=summary['total_a_fluid_mm2'],
            target_field=target,state_dict=panel.yplus_saved_state)
        accepted=dialog.exec()==QDialog.Accepted
        for name in ('current_fluid_props','last_yplus_result'):setattr(panel,name,getattr(dialog,name,None) or {})
        if accepted and target.value is not None:
            data=self.state();thickness=target.value*1e3*sum(data['rod_growth']**k for k in range(data['rod_cells']))
            if not RANGES['rod_thickness'][0]<=thickness<=RANGES['rod_thickness'][1]:
                QMessageBox.warning(owner,'Слой стержней','Расчётная толщина выходит за допустимый диапазон. Измените число слоёв или рост.')
            else:self.fields['rod_thickness'].setValue(thickness)
        owner.report_viscous_units();dialog.deleteLater()

    def build(self):
        owner=self.owner
        try:
            if len(owner.model.selected_subchannels)!=1:raise ValueError('Выберите один периферийный подканал.')
            sid=next(iter(owner.model.selected_subchannels))
            if owner.model.subchannels[sid].sub_type!='peripheral':raise ValueError('Выбран другой тип подканала. Вернитесь к геометрии.')
            if tuple(w.value() for w in owner.geometry_controls())!=(owner.model.s_flat,owner.model.pitch,owner.model.d_fuel,owner.model.d_guide,owner.model.d_instrument):
                raise ValueError('Сначала примените параметры геометрии на первой вкладке.')
            data=self.state();model=deepcopy(owner.model);base=deepcopy(owner.base_params)
            def compute(progress):
                from bundle_mesh_jobs import analyse_subchannel_result
                result=build_single(model,sid,base,data,progress)
                report=analyse_subchannel_result(result,progress)
                return result,report
            def completed(payload):
                owner.current_mesh_result,owner.current_quality_report=payload
                owner.accept_mesh_inputs(owner.current_mesh_result)
                owner._mesh_drawn=False;owner.instances_lookup={};owner.highlighted_block_id=None
                owner.clear_mesh_diagnostics();owner.populate_blocks_table();owner.redraw_mesh_views()
                self.set_export_enabled(True);owner.report_viscous_units()
                owner.append_mesh_message('Периферийная сетка построена: 6 общих блоков, 6 проверенных стыков. Экспорт доступен; реальный STAR-CCM+ ещё требует проверки.')
            owner._run_mesh_task('Периферийная сетка',compute,completed,'Построение периферийной сетки')
        except Exception as error:
            owner.validate_mesh_inputs();QMessageBox.warning(owner,'Периферийная сетка',str(error))


def activate(owner):
    if not hasattr(owner,'peripheral_panel'):
        owner.peripheral_panel=PeripheralPanel(owner)
        scroll=QScrollArea()
        scroll.setWidgetResizable(True);scroll.setWidget(owner.peripheral_panel)
        owner._peripheral_page=owner.left_stack.addWidget(scroll)
    owner.peripheral_panel.reset_button.setVisible(bool(owner.template_configs or owner.block_custom_configs))
    owner._peripheral_mode=True;owner.validate_mesh_inputs()
    owner.left_stack.setCurrentIndex(owner._peripheral_page);owner.tabs.setCurrentIndex(1)
