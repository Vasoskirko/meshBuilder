"""Batch editor helpers: patch changed fields, never copy an entire anchor block."""
from dataclasses import asdict,replace
from PySide6.QtCore import Qt,QSignalBlocker,Signal
from meshbuilder.bundle.bundle_local_core import DEFAULTS

CORE_WIDGETS=dict(local_core_growth='core_growth',local_core_size='core_max_size',
                  local_core_limit='core_max_cells',local_core_layers='core_layers',
                  local_core_transition='core_transition')


def targets(panel):
    if panel.scope_mode!='block':return []
    ids=targets_for_tree(panel)
    return ids or ([panel.combo_blocks.currentData()] if panel.combo_blocks.currentData() is not None else [])


def display_targets(panel):
    if panel.scope_mode == 'all':
        return sorted(panel.parent_window.instances_lookup)
    if panel.scope_mode == 'template':
        tid = panel.combo_templates.currentData()
        return sorted(gid for gid, inst in panel.parent_window.instances_lookup.items() if inst.template_id == tid)
    return targets(panel)


def effective(panel,gid):
    w=panel.parent_window
    return w.block_custom_configs.get(gid,w.template_configs.get(w.get_template_for_block(gid),w.base_params))


def effective_core(panel,gid):
    w=panel.parent_window
    for p in (w.block_custom_configs.get(gid),w.template_configs.get(w.get_template_for_block(gid)),w.base_params):
        if p is not None and p.local_core_mode!='inherit':return {k:getattr(p,k) for k in DEFAULTS}
    return dict(getattr(panel,'_global_core_state',core_state(panel)))


def pending_mixed_fields(panel):
    return {name for name in getattr(panel,'_mixed_anchors',{})
            if (panel.fields[name] if hasattr(panel.fields[name],'model') else panel.fields[name].lineEdit()).text()!='Разные значения'}


def save(panel,explicit=()):
    mapping={'layers':'nj','layer_cells':'wall_layers','growth_limit':'shape'}
    explicit=set(explicit)|{mapping.get(k,k) for k in pending_mixed_fields(panel)}
    p=panel.read_params();panel.sync_global_axial(p);w=panel.parent_window
    baseline=getattr(panel,'_display_params',p)
    changed={k:v for k,v in asdict(p).items() if v!=getattr(baseline,k) or k in explicit}
    # Height edits are global, even when a subchannel or block is selected.
    for key in ('z_len','nz'):changed.pop(key,None)
    if panel.scope_mode=='all':
        w.base_params=replace(w.base_params,**changed)
        for mapping in (w.template_configs,w.block_custom_configs):
            for key,old in list(mapping.items()):mapping[key]=replace(old,**changed)
        # Global editing/building should not retain false individual markers
        # for snapshots that are exactly equal to their inherited settings.
        for tid,value in list(w.template_configs.items()):
            if value==w.base_params:del w.template_configs[tid]
        for gid,value in list(w.block_custom_configs.items()):
            if value==w.template_configs.get(w.get_template_for_block(gid),w.base_params):
                del w.block_custom_configs[gid]
    elif panel.scope_mode=='template':
        tid=panel.combo_templates.currentData()
        if tid is not None and (changed or tid in w.template_configs):
            w.template_configs[tid]=replace(w.template_configs.get(tid,w.base_params),**changed)
            for gid in display_targets(panel):
                if gid in w.block_custom_configs:w.block_custom_configs[gid]=replace(w.block_custom_configs[gid],**changed)
    else:
        for gid in targets(panel):
            old=effective(panel,gid)
            # Single and batch edits both patch only intentional changes. In
            # particular, committing a core edit must not normalize wall data.
            value=replace(old,**changed)
            if changed or gid in w.block_custom_configs:w.block_custom_configs[gid]=value
    panel._display_params=p
    ids=display_targets(panel)
    panel._loaded_params=effective(panel,ids[0]) if ids else w.base_params


def core_state(panel):
    mode=panel.combo_core_mode.currentData()
    active={'core_layers','core_transition'} if mode=='fixed_count' else {'core_growth','core_max_size','core_max_cells','core_transition'}
    data={}
    for k,v in CORE_WIDGETS.items():
        w=panel.fields[v];edit=w if hasattr(w,'model') else w.lineEdit()
        if v in active and not hasattr(w,'model') and edit.text()!='Разные значения':
            if not w.hasAcceptableInput():raise ValueError(f'{v}: проверьте число слоёв ядра')
            with QSignalBlocker(w):w.interpretText()
        data[k]=w.model.raw if hasattr(w,'model') and (v not in active or edit.text()=='Разные значения') else w.value()
    data.update(local_core_mode=panel.combo_core_mode.currentData(),local_core_hermite=bool(panel.combo_core_lines.currentData()))
    return data


def save_core(panel,explicit=()):
    pending=pending_mixed_fields(panel)
    explicit=set(explicit)|{key for key,widget in CORE_WIDGETS.items() if widget in pending}
    data=core_state(panel);w=panel.parent_window
    if panel.scope_mode!='all' and not explicit and data==getattr(panel,'_display_core',data):return
    previous=getattr(panel,'_display_core',data)
    patch={k:v for k,v in data.items() if v!=previous.get(k) or k in explicit}
    if panel.scope_mode=='all':
        state=dict(getattr(panel,'_global_core_state',data));state.update(patch)
        panel._global_core_state=state
        for mapping in (w.template_configs,w.block_custom_configs):
            for key,old in list(mapping.items()):
                if old.local_core_mode!='inherit':mapping[key]=replace(old,**patch)
    elif panel.scope_mode=='template':
        tid=panel.combo_templates.currentData()
        if tid is not None:
            old=w.template_configs.get(tid,w.base_params)
            inherited=effective_core(panel,display_targets(panel)[0]) if display_targets(panel) else data
            settings={k:getattr(old,k) for k in DEFAULTS} if old.local_core_mode!='inherit' else dict(inherited)
            settings.update(patch)
            w.template_configs[tid]=replace(old,**settings)
            for gid in display_targets(panel):
                if gid in w.block_custom_configs and w.block_custom_configs[gid].local_core_mode!='inherit':
                    w.block_custom_configs[gid]=replace(w.block_custom_configs[gid],**patch)
    else:
        previous=getattr(panel,'_display_core',data)
        patch={k:v for k,v in data.items() if v!=previous.get(k) or k in explicit}
        for gid in targets(panel):
            old=effective(panel,gid)
            inherited=asdict(old) if old.local_core_mode!='inherit' else effective_core(panel,gid)
            settings={k:inherited[k] for k in DEFAULTS};settings.update(patch)
            if patch:w.block_custom_configs[gid]=replace(old,**settings)
    panel._display_core=data
    ids=display_targets(panel)
    panel._loaded_params=effective(panel,ids[0]) if ids else w.base_params
    if hasattr(panel,'_display_params'):
        panel._display_params=replace(panel._display_params,**{k:getattr(panel._loaded_params,k) for k in DEFAULTS})


def load_core(panel,p):
    if not hasattr(panel,'_global_core_state'):panel._global_core_state=core_state(panel)
    ids=display_targets(panel)
    data=effective_core(panel,ids[0]) if ids else panel._global_core_state if p.local_core_mode=='inherit' else {k:getattr(p,k) for k in DEFAULTS}
    before=panel.updating;panel.updating=True
    try:
        for k,v in CORE_WIDGETS.items():panel.fields[v].setValue(data[k])
        panel.combo_core_mode.setCurrentIndex(panel.combo_core_mode.findData(data['local_core_mode']))
        panel.combo_core_lines.setCurrentIndex(panel.combo_core_lines.findData(data['local_core_hermite']))
    finally:panel.updating=before
    panel._display_core=dict(data)


def selected(panel):
    from meshbuilder.bundle.bundle_mesh_selection import select_tree
    select_tree(panel)


def targets_for_tree(panel):
    from meshbuilder.bundle.bundle_mesh_selection import selected_ids
    return selected_ids(panel)


def mixed_description(panel):
    ids=targets(panel)
    if len(ids)<2:return ''
    values=[asdict(effective(panel,gid)) for gid in ids]
    names=dict(ni='ni',nj='число ячеек по нормали',h1='первый шаг',hmax='предельный шаг',law='закон',mode='способ задания',shape='параметр роста',wall_layers='слои призмы',layer_thickness='толщина слоя',layer_growth='рост слоя',local_core_mode='режим ядра',local_core_layers='слои ядра',local_core_transition='переход в ядро',local_core_growth='рост ядра',local_core_size='шаг ядра')
    names.update(azimuth_law='азимутальный закон',azimuth_focus='направление сгущения',azimuth_strength='азимутальный параметр')
    mixed=[label for k,label in names.items() if any(v[k]!=values[0][k] for v in values[1:])]
    return f'Выбрано блоков: {len(ids)}. Меняются только отредактированные поля. '+('Разные значения: '+', '.join(mixed) if mixed else 'Значения одинаковы.')


def show_mixed_fields(panel):
    ids=display_targets(panel)
    fields={'ni':'ni','nj':'layers','h1':'h1','hmax':'hmax','wall_layers':'layer_cells',
            'layer_thickness':'layer_thickness','layer_growth':'layer_growth'}
    fields.update(CORE_WIDGETS)
    fields.update(shape='growth_limit',azimuth_strength='azimuth_strength')
    configs=[]
    for gid in ids:
        p=effective(panel,gid);data=asdict(p)
        data.update(effective_core(panel,gid))
        configs.append(data)
    mixed={widget for attr,widget in fields.items() if len(configs)>1 and any(p[attr]!=configs[0][attr] for p in configs[1:])}
    anchors=getattr(panel,'_mixed_anchors',{})
    for name in set(anchors)-mixed:
        w=panel.fields[name];edit=w if hasattr(w,'model') else w.lineEdit()
        if edit.text()=='Разные значения':w.setValue(anchors[name])
    panel._mixed_anchors={}
    for name in mixed:
        if name not in panel.fields:continue
        w=panel.fields[name]
        value=w.model.raw if hasattr(w,'model') else w.value()
        panel._mixed_anchors[name]=value
        edit=w if hasattr(w,'model') else w.lineEdit()
        with QSignalBlocker(w):
            if hasattr(w,'setMixed'):w.setMixed()
            else:edit.setText('Разные значения')
    combos={panel.law:lambda p:'hyperbolic' if p['law'] in ('tanh','sinh') else p['law'],
            panel.hyper_func:lambda p:p['law'] if p['law'] in ('tanh','sinh') else panel.hyper_func.currentData(),
            panel.goal:lambda p:p['mode'],panel.azimuth.law:lambda p:p['azimuth_law'],
            panel.azimuth.focus:lambda p:p['azimuth_focus'],
            panel.combo_core_mode:lambda p:p['local_core_mode'],
            panel.combo_core_lines:lambda p:p['local_core_hermite']}
    for combo,value in combos.items():
        if not hasattr(combo,'setMixed'):continue
        values=[value(p) for p in configs]
        if len(values)>1 and any(v!=values[0] for v in values[1:]):combo.setMixed()
        else:combo.clearMixed()

# Mixed text is a valid display state, not an invalid numeric draft. The stored
# anchor value remains available until the user enters a replacement.
from PySide6.QtWidgets import QSpinBox,QComboBox
from PySide6.QtGui import QValidator
from meshbuilder.ui.number_field import NumberField

class MixedSpinBox(QSpinBox):
    edited=Signal()
    def __init__(self,*args):
        self._mixed=False;self._mixed_input=False
        super().__init__(*args)
        self.lineEdit().textEdited.connect(self._typed)
        self.valueChanged.connect(lambda *_:self.edited.emit())
        self.editingFinished.connect(self._finished)
    def _typed(self,*args):
        self._mixed_input=self._mixed_input or self._mixed
        self._mixed=False
    def _finished(self):
        if self._mixed_input and self.hasAcceptableInput():
            self._mixed_input=False
            self.edited.emit()
    def textFromValue(self,value):
        return 'Разные значения' if self._mixed else super().textFromValue(value)
    def valueFromText(self,text):
        return self.value() if text=='Разные значения' else super().valueFromText(text)
    def validate(self,text,pos):
        if text=='Разные значения':return QValidator.Acceptable,text,pos
        return super().validate(text,pos)
    def setValue(self,value):
        self._mixed=False
        super().setValue(value)
    def setMixed(self):
        self._mixed=True
        self.lineEdit().setText('Разные значения')

class MixedNumberField(NumberField):
    def value(self):
        return self.model.raw if self.text()=='Разные значения' else super().value()
    def _finish(self):
        if self.text()!='Разные значения':super()._finish()


class AzimuthCellCount(MixedSpinBox):
    """Display cells while keeping the legacy ni node-count API and projects."""
    def textFromValue(self,value):
        return 'Разные значения' if self._mixed else str(value-1)
    def valueFromText(self,text):
        if text=='Разные значения':return self.value()
        value,valid=self.locale().toInt(text)
        return value+1 if valid else self.value()
    def validate(self,text,pos):
        if text=='Разные значения':return QValidator.Acceptable,text,pos
        from PySide6.QtGui import QIntValidator
        validator=QIntValidator(self.minimum()-1,self.maximum()-1)
        validator.setLocale(self.locale())
        return validator.validate(text,pos)


class MixedComboBox(QComboBox):
    """Show a mixed value without exposing a fake value to the mesh engine."""
    marker='__mesh_mixed__'
    def setMixed(self):
        with QSignalBlocker(self):
            index=self.findData(self.marker)
            if self.currentIndex()!=index or index<0:self._mixed_anchor=super().currentData()
            if index<0:
                self.addItem('Разные значения',self.marker);index=self.count()-1
            self.setCurrentIndex(index)
    def currentData(self,role=Qt.UserRole):
        data=super().currentData(role)
        return getattr(self,'_mixed_anchor',None) if role==Qt.UserRole and data==self.marker else data
    def clearMixed(self):
        index=self.findData(self.marker)
        if index>=0:
            with QSignalBlocker(self):
                if self.currentIndex()==index:self.setCurrentIndex(self.findData(self._mixed_anchor))
                self.removeItem(index)


def core_build_options(panel):
    """Snapshot global defaults; local overrides are resolved against the result."""
    data=getattr(panel,'_global_core_state',None)
    if data is None:data=core_state(panel)
    return dict(core_mode=data['local_core_mode'],growth=data['local_core_growth'],
                max_size=data['local_core_size'],max_cells=data['local_core_limit'],
                core_layers=data['local_core_layers'],transition_ratio=data['local_core_transition'],
                hermite_tfi=data['local_core_mode']=='fixed_count' and data['local_core_hermite'],
                align_core=data['local_core_mode']=='aspect_alignment')
