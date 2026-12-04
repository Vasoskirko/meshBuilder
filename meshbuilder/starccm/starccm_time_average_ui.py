"""Compact transient averaging controls, with physical-time based default start."""
import math
from PySide6.QtCore import QSignalBlocker,Qt
from PySide6.QtWidgets import QWidget,QVBoxLayout,QFormLayout,QCheckBox,QLabel,QGridLayout,QSpinBox,QComboBox,QHBoxLayout,QPushButton
from meshbuilder.starccm.starccm_compact_ui import box,label_help
from meshbuilder.starccm.starccm_time_schedule import schedule
from meshbuilder.ui.number_field import NumberField


def install(d):
    page=d.tabs.widget(4).widget();layout=page.layout();d._mean_stash=QWidget(d);d._mean_stash.hide()
    def stash(content):
        while content.count():
            item=content.takeAt(0)
            if item.widget():item.widget().setParent(d._mean_stash)
            elif item.layout():stash(item.layout())
    stash(layout)
    page.setMaximumWidth(860);layout.setSpacing(8)
    d.tabs.widget(4).setAlignment(Qt.AlignLeft|Qt.AlignTop)
    d.tabs.setTabText(4,'5. Среднее по времени');d.tabs.setTabText(5,'6. Качество сетки')
    d.averaging_tab=d.tabs.widget(4)
    settings,sl=box('Время и итерации');layout.addWidget(settings)
    timing=QHBoxLayout();timing.setSpacing(20);sl.addLayout(timing)
    solver_form=QFormLayout();timing.addLayout(solver_form)
    form=solver_form
    form.addRow(label_help('Δt, с','Постоянный шаг времени; параметр ${timeStep}. Выбирайте по разрешению характерных временных масштабов и контролю CFL, затем проверьте независимость результата от Δt.'),d.field_time_step)
    d.inner_iterations.setMaximumWidth(145);d.blocks_per_run.setRange(1,1);d.blocks_per_run.hide()
    form.addRow('Число внутренних итераций',d.inner_iterations)
    form=QFormLayout();timing.addLayout(form,1)
    for compact_form in (solver_form,form):
        compact_form.setFieldGrowthPolicy(QFormLayout.FieldsStayAtSizeHint)
        compact_form.setVerticalSpacing(6);compact_form.setHorizontalSpacing(8)
    for field in (d.field_time_step,d.inner_iterations,d.warmup_duration,d.block_duration):field.setMaximumWidth(110)
    d.time_input_mode=QComboBox();d.time_input_mode.addItem('Числом пролётов','passes');d.time_input_mode.addItem('Секундами · совместимость профиля','seconds');form.addRow('Задание времени',d.time_input_mode)
    d.time_input_mode.setMaximumWidth(260)
    d.runup_passes=QSpinBox();d.block_passes=QSpinBox()
    for spin,value in ((d.runup_passes,10),(d.block_passes,15)):spin.setRange(1,1000000000);spin.setValue(value);spin.setMaximumWidth(110)
    d.runup_seconds_hint=QLabel();d.block_seconds_hint=QLabel()
    d.runup_time_row=QWidget();runup=QHBoxLayout(d.runup_time_row);runup.setContentsMargins(0,0,0,0);runup.addWidget(d.runup_passes);runup.addWidget(d.warmup_duration);runup.addWidget(d.runup_seconds_hint);runup.addStretch()
    d.block_time_row=QWidget();block=QHBoxLayout(d.block_time_row);block.setContentsMargins(0,0,0,0);block.addWidget(d.block_passes);block.addWidget(d.block_duration);block.addWidget(d.block_seconds_hint);block.addStretch()
    form.addRow(label_help('Разгон · пролёты','t_f=L/U_b, T_runup=N_runup·t_f. Для начального планирования можно взять 10–20 пролётов. Продолжайте до отсутствия дрейфа расхода, перепада давления, температур и балансов; число пролётов не доказывает стационарность.'),d.runup_time_row)
    form.addRow(label_help('Окончание статистики','Абсолютный момент от начала расчёта: N_prolet_stat пролётов или время в секундах. Сбор идёт от N_prolet_start до N_prolet_stat. Случайные колебания среднего уменьшаются при увеличении длительности; отсутствие дрейфа проверяйте отдельно.'),d.block_time_row)
    d.end_time_auto=QCheckBox('По числу пролётов');d.end_time_auto.setChecked(True);d.end_time_auto.hide()
    d.end_time=NumberField(1.,minimum=1e-15);d.end_time.setMaximumWidth(145)
    end_row=QWidget();el=QHBoxLayout(end_row);el.setContentsMargins(0,0,0,0);el.addWidget(d.end_time);el.addWidget(d.end_time_auto);el.addStretch()
    form.addRow(label_help('Окончание, с','t_end=N_prolet_stat*t_prolet. Окончание должно быть позже разгона. Единственное общее окно заканчивается в t_end. В режиме TDC остановка на один шаг после округлённого вверх конца окна: дополнительный шаг нужен для итогов и не входит в средние. После начала сбора временные параметры и Δt менять нельзя.'),end_row)
    # The computed end is already shown beside the absolute end count and in the summary.
    form.setRowVisible(end_row,False)
    d.time_minimum_hint=QLabel();sl.addWidget(d.time_minimum_hint)
    d.flight_time_hint=QLabel();sl.addWidget(d.flight_time_hint)
    for hint in (d.time_minimum_hint,d.flight_time_hint):hint.setWordWrap(True)
    d.mean_group.setTitle('Усредняемые поля');layout.addWidget(d.mean_group)
    d.mean_group.setToolTip('Используются встроенные функции поля STAR-CCM+ и их компоненты. Для выбранных величин создаются только средние по времени, без копий исходных функций.')
    d.native_mean_required=QLabel('TDC: рекомендуемый набор полей выбран по умолчанию. Выбор можно изменить; скалярные средние баланса создаются независимо.');d.native_mean_required.setWordWrap(True);sl.addWidget(d.native_mean_required)
    # Reparent fields to remove the old start-step row and all legacy explanations.
    old=d.mean_group.layout()
    stash(old)
    old.setSpacing(6)
    fields=QGridLayout();fields.setHorizontalSpacing(20);fields.setVerticalSpacing(4);old.addLayout(fields);fields.addWidget(QLabel('<b>В объёме</b>'),0,0);fields.addWidget(QLabel('<b>На стенках</b>'),0,1)
    rows=[1,1]
    for key,cb in d.mean_checkboxes.items():
        if key in ('velocity','wall_shear'):cb.hide();continue
        column=1 if key.startswith('wall_') else 0
        fields.addWidget(cb,rows[column],column);rows[column]+=1;cb.show()
    advanced,al=box('Начало усреднения');layout.addWidget(advanced);advanced.hide()
    d.mean_start_auto=QCheckBox('После отрезка разгона');d.mean_start_auto.setChecked(True);al.addWidget(d.mean_start_auto)
    al.addWidget(label_help('Начало по времени','Для нового расчёта N_start=ceil(T_runup/Δt)+1: первый отсчёт после разгона. При продолжении существующей симуляции выберите абсолютный шаг вручную. Повторный импорт сохраняет уже накопленные средние.'))
    d.manual_mean_start_row=QWidget();manual=QFormLayout(d.manual_mean_start_row);manual.setContentsMargins(0,0,0,0);manual.addRow('Абсолютный номер шага',d.spin_mean_start);d.spin_mean_start.setMaximumWidth(145);al.addWidget(d.manual_mean_start_row)
    d.spin_mean_start.setToolTip('Ручной абсолютный номер отсчёта Physical Time Monitor. Требуется только для продолжения расчёта или специального окна.')
    d._workflow['mean_start_auto']=True
    initial_mode='passes' if d._surface_catalog.get('endcaps') else 'seconds'
    if initial_mode=='seconds':d.block_duration.setValue(2*d.warmup_duration.value())
    d._workflow['time_input_mode']=initial_mode;d.time_input_mode.setCurrentIndex(d.time_input_mode.findData(initial_mode))
    layout.addStretch()
    recommended=QPushButton('Рекомендуемый набор');old.addWidget(recommended,0,Qt.AlignLeft)
    def recommend():
        from meshbuilder.starccm.starccm_native_averages import FIELDS
        for key,cb in d.mean_checkboxes.items():
            if key in FIELDS and cb.isEnabled():cb.setChecked(True)
    recommended.clicked.connect(recommend)
    forced=[False];drafts={};tdc_drafts={}
    def refresh():
        unsteady=d.simulation_mode.currentData()=='unsteady';iapws=d.rb_eos_iapws.isChecked();thermal=d.chk_thermal.isChecked()
        d.tabs.setTabEnabled(d.tabs.indexOf(d.averaging_tab),unsteady)
        d.averaging_tab.setEnabled(unsteady)
        d.mean_group.setEnabled(unsteady)
        for key,cb in d.mean_checkboxes.items():
            if key in ('density','viscosity'):cb.setEnabled(iapws);cb.setVisible(iapws)
            if key in ('enthalpy','temperature','wall_heat_flux'):cb.setEnabled(thermal)
        tdc=d.tdc_enabled.isChecked()
        if tdc and not forced[0]:
            drafts.update({key:cb.isChecked() for key,cb in d.mean_checkboxes.items()})
            if not tdc_drafts:recommend()
            else:
                for key,value in tdc_drafts.items():
                    blocker=QSignalBlocker(d.mean_checkboxes[key]);d.mean_checkboxes[key].setChecked(value);del blocker
        if not tdc and forced[0]:
            tdc_drafts.update({key:cb.isChecked() for key,cb in d.mean_checkboxes.items()})
            for key,value in drafts.items():
                blocker=QSignalBlocker(d.mean_checkboxes[key]);d.mean_checkboxes[key].setChecked(value);del blocker
        forced[0]=tdc
        d.native_mean_required.setVisible(tdc)
        d.mean_start_auto.setEnabled(False)
        d.mean_start_auto.setText('Автоматически: по времени t_statistic после разгона')
        d.manual_mean_start_row.hide()
        passes=d.time_input_mode.currentData()=='passes'
        for w in (d.runup_passes,d.block_passes):w.setVisible(passes)
        for w in (d.warmup_duration,d.block_duration):w.setVisible(not passes)
        try:
            values=current_values(parse_end=False)
            plan=schedule(values,d._surface_catalog,d.read_fluid(),d.yplus_data,d.lz_m,d.field_time_step.value())
            d.flight_time_hint.setText('Один пролёт L/U_b = '+(f'{plan["flight"]:.6g} с' if plan['flight'] else 'нет геометрии'))
            d.runup_seconds_hint.setText(f'≈ {plan["warmup"]:.6g} с' if passes else '')
            d.block_seconds_hint.setText(f'≈ {plan["end"]:.6g} с' if passes else '')
            d.time_minimum_hint.setText(f'Сбор статистики: {plan["end"]-plan["warmup"]:.6g} с; окончание: {plan["end"]:.6g} с')
            d.end_time.setLimits(plan['minimum'],1e12)
            d.end_time.setValue(plan['end'])
        except (ValueError,KeyError,StopIteration):d.time_minimum_hint.setText('Проверьте время, Re, свойства и геометрию')
        tdc=d.tdc_enabled.isChecked()
        d.end_time_auto.setEnabled(False)
        d.end_time.setEnabled(False)
        d.end_time.setToolTip('Окончание не меньше разгона и планируемого сбора.')
    def current_values(parse_end=True):
        return dict(d._workflow,statistics_absolute_end=True,tdc_enabled=d.tdc_enabled.isChecked(),time_input_mode=d.time_input_mode.currentData(),runup_passes=d.runup_passes.value(),block_passes=d.block_passes.value(),warmup_duration=d.warmup_duration.value(),block_duration=d.block_duration.value(),blocks_per_run=d.blocks_per_run.value(),end_time=0.)
    def read():
        automatic=True
        active=d.simulation_mode.currentData()=='unsteady'
        result=dict(statistics_absolute_end=True,blocks_per_run=1,mean_start_auto=automatic,time_input_mode=d.time_input_mode.currentData(),runup_passes=d.runup_passes.value(),block_passes=d.block_passes.value(),end_time=0.)
        if active:
            values=current_values();plan=schedule(values,d._surface_catalog,d.read_fluid(),d.yplus_data,d.lz_m,d.field_time_step.value())
            result.update(warmup_duration=plan['warmup'],block_duration=plan['end'],end_time=values['end_time'])
            if automatic:
                step=math.ceil(plan['warmup']/d.field_time_step.value()-1e-12)+1
                if not 1<=step<=1000000000:raise ValueError('Начало усреднения вне допустимого диапазона шагов')
                d.spin_mean_start.setValue(step)
        return result
    def apply(values):
        # Decode legacy duration/count profiles once. No blocks are generated.
        values=dict(values)
        if not values.get('statistics_absolute_end'):
            if values['time_input_mode']=='passes' and not values.get('end_time'):
                values['block_passes']=values['runup_passes']+values['block_passes']*values['blocks_per_run']
            else:
                if values.get('end_time'):values['time_input_mode']='seconds'
                values['block_duration']=values['end_time'] or values['warmup_duration']+values['block_duration']*values['blocks_per_run']
            values['statistics_absolute_end']=True
            values['blocks_per_run']=1
        d.blocks_per_run.setValue(1)
        d.warmup_duration.setValue(values['warmup_duration']);d.block_duration.setValue(values['block_duration'])
        d.end_time.setLimits(1e-15,1e12)
        d.time_input_mode.setCurrentIndex(d.time_input_mode.findData(values.get('time_input_mode','seconds')))
        d.runup_passes.setValue(values.get('runup_passes',10));d.block_passes.setValue(values.get('block_passes',5));d.end_time_auto.setChecked(True)
        d.mean_start_auto.setChecked(True);refresh()
    d.mean_start_auto.toggled.connect(refresh)
    d.time_input_mode.currentIndexChanged.connect(refresh);d.end_time_auto.toggled.connect(refresh)
    for spin in (d.runup_passes,d.block_passes,d.blocks_per_run):spin.valueChanged.connect(refresh)
    for field in (d.field_time_step,d.warmup_duration,d.block_duration):field.editingFinished.connect(refresh)
    for field in d.fluid_fields.values():field.editingFinished.connect(refresh)
    d._time_mean_refresh=refresh;d._time_mean_read=read;d._time_mean_apply=apply
    refresh()
