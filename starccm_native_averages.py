"""Native STAR 2602 FieldMeanMonitor windows, based on the user's recording.

Physical time events sample after runup through each window's final step.
All windows are prepared before the solver is started; no Action controller.
"""
import math,json,hashlib

FIELDS = dict(temperature=('Temperature','T','K'),pressure=('Pressure','p','Pa'),
    enthalpy=('TotalEnthalpy','h0','J/kg'),density=('Density','rho','kg/m3'),
    viscosity=('DynamicViscosity','mu','Pa s'),wall_heat_flux=('BoundaryHeatFlux','qw','W/m2'))
for prefix,native,symbol,units in [('velocity','Velocity','U','m/s'),('wall_shear','WallShearStress','tauw','Pa')]:
    for axis in 'ijk':FIELDS[prefix+'_'+axis]=(native+'_'+axis,symbol+'_'+axis,units)


def schedule_signature(options,plan):
    return hashlib.sha256(json.dumps(dict(options=options,time=plan),sort_keys=True,default=str).encode()).hexdigest()

def windows(plan):
    """The single absolute physical-time interval shared by all statistics."""
    if not 0<=plan['warmup']<plan['end']:raise ValueError('Неверные границы усреднения')
    return [dict(name='AllTime',start=plan['warmup'],stop=plan['end'])]


def selected_fields(options):
    chosen=set(options.get('time_mean_fields',[]))
    if not options.get('enable_thermal',True) and not options.get('use_iapws'):chosen.difference_update(('temperature','enthalpy','wall_heat_flux'))
    if not options.get('use_iapws'):chosen.difference_update(('density','viscosity'))
    if 'velocity' in chosen:chosen.update('velocity_'+x for x in 'ijk')
    if 'wall_shear' in chosen:chosen.update('wall_shear_'+x for x in 'ijk')
    return [FIELDS[k][0] for k in FIELDS if k in chosen]


SUPPORT=r'''
    private void requireNativeMeanConfig(Simulation sim,String signature) {
        for(Object e:objects(sim.getUpdateEventManager()))if(e instanceof LogicUpdateEvent && tagged((NamedObject)e,OWNER+".NativeGeneralSchedule") && !tagged((NamedObject)e,OWNER+".NativeGeneralHash."+signature))throw new IllegalStateException("Native averaging settings changed; use a new simulation. Existing means were retained.");
    }
    private void requireNativeMeanTimeZero(Simulation sim) {
        try {double t=((Number)sim.getSolution().getClass().getMethod("getPhysicalTime").invoke(sim.getSolution())).doubleValue();
            if(t!=0.)throw new IllegalStateException("Install native means before advancing physical time; existing statistics are not reset");
        }catch(ReflectiveOperationException e){throw new IllegalStateException("Physical time API unavailable",e);}
    }
    private PhysicalTimeMonitor averagingClock(Simulation sim) {
        for(Object o:objects(sim.getMonitorManager()))if(o instanceof PhysicalTimeMonitor)return (PhysicalTimeMonitor)o;
        throw new IllegalStateException("Physical Time monitor required for scheduled means");
    }
    private LogicUpdateEvent averagingWindow(Simulation sim,PhysicalTimeMonitor clock,String name,String start,String stop) {
        LogicUpdateEvent event=findOwned(sim,sim.getUpdateEventManager(),name,LogicUpdateEvent.class);
        if(event==null){event=sim.getUpdateEventManager().createUpdateEvent(LogicUpdateEvent.class);event.setPresentationName(name);own(sim,event);}
        RangeMonitorUpdateEvent lower=findOwned(sim,event.getUpdateEventManager(),"Start",RangeMonitorUpdateEvent.class);
        if(lower==null){lower=event.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);lower.setPresentationName("Start");own(sim,lower);}
        lower.setMonitor(clock);lower.getRangeOption().setSelected(UpdateEventRangeOption.Type.GREATER_THAN_OR_EQUALS);
        lower.getRangeQuantity().setDefinition(start);
        RangeMonitorUpdateEvent upper=findOwned(sim,event.getUpdateEventManager(),"Stop",RangeMonitorUpdateEvent.class);
        if(upper==null){upper=event.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);upper.setPresentationName("Stop");own(sim,upper);}
        upper.setMonitor(clock);upper.getRangeOption().setSelected(UpdateEventRangeOption.Type.LESS_THAN_OR_EQUALS);
        upper.getRangeQuantity().setDefinition(stop);
        return event;
    }
    private FieldMeanMonitor scheduledMean(Simulation sim,String name,FieldFunction field,List<? extends NamedObject> parts,LogicUpdateEvent event) {
        FieldMeanMonitor mean=findOwned(sim,sim.getMonitorManager(),name,FieldMeanMonitor.class);
        if(mean==null){mean=(FieldMeanMonitor)sim.getMonitorManager().create("star.base.report.FieldMeanMonitor");mean.setPresentationName(name);own(sim,mean);}
        mean.getParts().setQuery(null);mean.getParts().setObjects(parts);mean.setFieldFunction(field);
        StarUpdate update=mean.getStarUpdateStageable().getStarUpdate();
        update.getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);update.getEventUpdateFrequency().setUpdateEvent(event);
        return mean;
    }
'''


def emit_parameters(options,plan):
    """Only the import macro owns the common physical-time parameters."""
    w=options['workflow'];flight=plan['flight']
    if flight is None:raise ValueError('Для параметров времени нужна номинальная скорость и геометрия')
    start=plan['warmup']/flight;end=plan['end']/flight
    if w.get('statistics_absolute_end') and w['time_input_mode']=='passes':start=w['runup_passes'];end=w['block_passes']
    def param(name,value,unit,dimension,definition='null'):
        return f'        createParam(sim,meanParameters,null,"{name}",{value:.17g},"{unit}",{dimension},{definition});'
    return ['        GlobalParameterManager meanParameters=sim.get(GlobalParameterManager.class);',
        param('N_prolet_start',start,'','null'),param('N_prolet_stat',end,'','null'),
        param('t_prolet',flight,'s','Dimensions.Builder().time(1).build()',json.dumps('${ExportHeight}/${U_b}')),
        param('t_statistic',plan['warmup'],'s','Dimensions.Builder().time(1).build()',json.dumps('${N_prolet_start}*${t_prolet}')),
        param('t_end',plan['end'],'s','Dimensions.Builder().time(1).build()',json.dumps('${N_prolet_stat}*${t_prolet}'))]


def emit(options,plan):
    fields=selected_fields(options)
    periods=windows(plan)
    lines=[] if options.get('export_mode')=='tdc' else emit_parameters(options,plan)
    if not fields and options.get('export_mode')!='tdc':return lines
    lines+=['        // One AllTime window, installed before Run.',
           '        PhysicalTimeMonitor meanClock=averagingClock(sim);']
    lines.extend(['        List<NamedObject> meanVolumeParts=new ArrayList<>();',
                  '        for(Region r:subchannelRegions){meanVolumeParts.add(r);for(Object b:objects(r.getBoundaryManager()))if(b instanceof Boundary)meanVolumeParts.add((Boundary)b);}'])
    for native in fields:
        for base in ('Velocity','WallShearStress'):
            if native.startswith(base+'_'):
                axis='ijk'.index(native[-1]);dim='Dimensions.Builder().length(1).time(-1).build()' if base=='Velocity' else 'Dimensions.Builder().mass(1).length(-1).time(-2).build()'
                lines.append(f'        getOrCreateFF(sim,"{native}","$${{{base}}}[{axis}]").setDimensions({dim});')
    for period in periods:
        name=period['name'];start='${t_statistic}'
        stop='${t_end}'
        lines.append(f'        LogicUpdateEvent window_{name}=averagingWindow(sim,meanClock,"Mean_{name}",{json.dumps(start+"+1e-8*${timeStep}")},{json.dumps(stop+"+1e-8*${timeStep}")});')
        if name=='AllTime' and options.get('export_mode')!='tdc':
            lines.append('        mark(sim,window_AllTime,OWNER+".NativeGeneralSchedule");mark(sim,window_AllTime,OWNER+".NativeGeneralHash.'+schedule_signature(options,plan)+'");')
        for native in fields:
            parts='allRods' if native.startswith('WallShearStress') or native=='BoundaryHeatFlux' else 'meanVolumeParts'
            lines.append(f'        scheduledMean(sim,"Mean_{name}_{native}",sim.getFieldFunctionManager().getFunction("{native}"),{parts},window_{name});')
    lines.append('        sim.println("Native field means prepared: AllTime only; use the shared Time parameters.");')
    return lines
