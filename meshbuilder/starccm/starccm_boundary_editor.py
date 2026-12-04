"""Readable boundary labels, assigned-condition dialogs and geometric heat sinks."""
from PySide6.QtWidgets import QDialog,QFormLayout,QComboBox,QCheckBox,QDialogButtonBox,QLabel
from meshbuilder.ui.number_field import NumberField

LABELS=dict(wall='Wall',heat_flux='Heat Flux',mass_flow_inlet='Mass Flow Inlet',
            pressure_outlet='Pressure Outlet',symmetry='Symmetry',internal='Internal',
            periodic='Internal + Periodic',periodic_translation='Internal + Periodic',
            fully_developed='Fully Developed + Periodic')


def heat_sink(d,first):
    """Positive Q/V of the owning fluid region, using exported wall geometry."""
    from meshbuilder.starccm.starccm_surface_catalog import surface_catalog
    from meshbuilder.starccm.starccm_export_geometry import surface_signature
    cap=next((r for r in d._surface_catalog.get('endcaps',[]) if r['id']==first),None)
    if cap is None or not d.chk_thermal.isChecked() or not d.heat_enabled.isChecked():return None
    # Geometry is fixed for the lifetime of an export dialog; avoid rebuilding
    # its complete mesh catalog on every editor selection or numeric change.
    if not hasattr(d,'_sink_sectors_catalog'):
        d._sink_sectors_catalog=surface_catalog(d.mesh_result,d.bundle_model,'sectors_60',False)
    catalog=d._sink_sectors_catalog
    selected=set(cap['sources']);power=0.
    for wall in catalog['rods']:
        if wall['kind']!='fuel' or not selected.intersection(wall['sources']):continue
        group=next((r for r in d._surface_catalog['rods'] if r['kind']=='fuel' and set(wall['sources'])<=set(r['sources']) and set(wall['rod_ids'])<=set(r['rod_ids'])),None)
        if group is not None:
            q=d._heat_fields[group['id']].value()
            power+=q*surface_signature(wall['lines'],d.lz_m)[0]*1e-6
    volume=cap['area']*d.lz_m
    return power/volume if power>0 and volume>0 else None


def edit_assignment(d,index):
    pair=index<len(d._pairs)
    row=dict(d._pairs[index] if pair else d._conditions[index-len(d._pairs)])
    dialog=QDialog(d);dialog.setWindowTitle('Назначенное условие');form=QFormLayout(dialog)
    form.addRow('Поверхность #1',QLabel(row['first'] if pair else row['surface']))
    form.addRow('Поверхность #2',QLabel(row['second'] if pair else '—'))
    kind=QComboBox()
    keys=('internal','periodic','fully_developed') if pair else ('wall','heat_flux','mass_flow_inlet','pressure_outlet','symmetry')
    for key in keys:kind.addItem(LABELS[key],key)
    kind.setCurrentIndex(kind.findData('periodic' if row['kind']=='periodic_translation' else row['kind']))
    form.addRow('Условие',kind)
    value=NumberField(row.get('mass_flow',row.get('value',0.)),minimum=-1e12)
    label=QLabel();form.addRow(label,value)
    automatic=QCheckBox('Номинальный расход');automatic.setChecked(row.get('mass_flow_auto',True));form.addRow(automatic)
    sink_on=QCheckBox('Объёмный тепловой сток');sink_on.setChecked('volume_sink' in row)
    sink_auto=QCheckBox('По мощности нагрева');sink_auto.setChecked(row.get('volume_sink_auto','volume_sink' not in row))
    sink=NumberField(row.get('volume_sink',0.),minimum=0.);sink_label=QLabel('Сток, Вт/м³');form.addRow(sink_on);form.addRow(sink_auto);form.addRow(sink_label,sink)
    last=[row['kind']]
    def refresh():
        k=kind.currentData();flow=k=='fully_developed'
        if k!=last[0]:value.setValue(10000. if k=='heat_flux' else 0. if k=='pressure_outlet' else 1.)
        last[0]=k
        label.setText('Heat Flux, Вт/м²' if k=='heat_flux' else 'Давление, Па' if k=='pressure_outlet' else 'Расход, кг/с')
        active=k in ('heat_flux','pressure_outlet','mass_flow_inlet','fully_developed')
        value.setVisible(active);label.setVisible(active);automatic.setVisible(flow);value.setEnabled(not flow or not automatic.isChecked())
        estimate=heat_sink(d,row['first']) if pair and flow else None
        sink_on.setVisible(flow);sink_auto.setVisible(flow and sink_on.isChecked());sink.setVisible(flow and sink_on.isChecked());sink_label.setVisible(flow and sink_on.isChecked())
        sink_on.setEnabled(estimate is not None);sink.setEnabled(estimate is not None and not sink_auto.isChecked())
        if estimate is not None and sink_auto.isChecked():sink.setValue(estimate)
    for control in (automatic,sink_on,sink_auto):control.toggled.connect(refresh)
    kind.currentIndexChanged.connect(refresh);refresh()
    status=QLabel();status.setWordWrap(True);form.addRow(status)
    buttons=QDialogButtonBox(QDialogButtonBox.Save|QDialogButtonBox.Cancel);form.addRow(buttons)
    buttons.button(QDialogButtonBox.Save).setText('Сохранить');buttons.button(QDialogButtonBox.Cancel).setText('Отмена')
    def save():
        # Reuse the same validation and assignment path as the main editor.
        d.surface_tree.clearSelection()
        d.boundary_selection_mode.setCurrentIndex(1 if pair else 0)
        d.surface_a.setCurrentIndex(d.surface_a.findData(row['first'] if pair else row['surface']))
        if pair:d.surface_b.setCurrentIndex(d.surface_b.findData(row['second']))
        d.surface_condition.setCurrentIndex(d.surface_condition.findData(kind.currentData()))
        try:
            d.boundary_value.setValue(value.value());d.boundary_flow_auto.setChecked(automatic.isChecked())
            d.boundary_sink_enabled.setChecked(sink_on.isChecked());d.boundary_sink_auto.setChecked(sink_auto.isChecked());d.boundary_sink.setValue(sink.value())
        except ValueError as exc:status.setText(str(exc));return
        d.add_surface_pair()
        if d.surface_status.text().startswith('Назначение сохранено'):dialog.accept()
        else:status.setText(d.surface_status.text())
    buttons.accepted.connect(save);buttons.rejected.connect(dialog.reject)
    dialog.exec()
