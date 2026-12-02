"""Native STAR 2602 FieldMeanMonitor windows, based on the user's recording.

Physical time events sample after runup through each window's final step.
All windows are prepared before the solver is started; no Action controller.
"""
import math,json,hashlib

MAX_NATIVE_BLOCKS=32

FIELDS = dict(temperature=('Temperature','T','K'),pressure=('Pressure','p','Pa'),
    enthalpy=('TotalEnthalpy','h0','J/kg'),density=('Density','rho','kg/m3'),
    viscosity=('DynamicViscosity','mu','Pa s'),wall_heat_flux=('BoundaryHeatFlux','qw','W/m2'))
for prefix,native,symbol,units in [('velocity','Velocity','U','m/s'),('wall_shear','WallShearStress','tauw','Pa')]:
    for axis in 'ijk':FIELDS[prefix+'_'+axis]=(native+'_'+axis,symbol+'_'+axis,units)


def schedule_signature(options,plan):
    return hashlib.sha256(json.dumps(dict(options=options,time=plan),sort_keys=True,default=str).encode()).hexdigest()

def windows(plan,count,dt,blocks=True):
    """Step-aligned absolute boundaries; no shared samples between adjacent blocks."""
    if type(count) is not int or not 1<=count<=MAX_NATIVE_BLOCKS:raise ValueError('Нативные окна: число блоков от 1 до 32')
    if not math.isfinite(dt) or dt<=0:raise ValueError('Неверный шаг времени')
    start=plan['warmup'];end=plan['end'];duration=plan['block']
    if not all(math.isfinite(t) for t in (start,end,duration)) or start<0 or duration<=0 or end<start+count*duration-dt*1e-8:
        raise ValueError('Окна усреднения не помещаются в расчётное время')
    for t in (start,end,duration):
        if abs(t/dt-round(t/dt))>1e-6:raise ValueError('Границы средних должны совпадать с шагами времени')
    result=[dict(name='AllTime',start=start,stop=end)]
    if blocks:
        for i in range(count):result.append(dict(name=f'Block_{i+1:02d}',start=start+i*duration,stop=end if i==count-1 else start+(i+1)*duration))
    return result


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


def emit(options,plan):
    fields=selected_fields(options)
    if not fields and options.get('export_mode')!='tdc':return []
    workflow=options['workflow'];dt=options['time_step'];count=workflow['blocks_per_run']
    block_enabled=options.get('export_mode')!='tdc' or workflow.get('tdc_settings',{}).get('blocks',True)
    periods=windows(plan,count,dt,block_enabled)
    import json
    lines=['        // Native mean windows are installed before Run; no solver steps here.',
           '        PhysicalTimeMonitor meanClock=averagingClock(sim);',
           '        GlobalParameterManager meanParameters=sim.get(GlobalParameterManager.class);']
    def param(name,value,definition=None,time=True):
        lines.append(f'        createParam(sim,meanParameters,null,"{name}",{value:.17g},{json.dumps("s" if time else "")},'+('Dimensions.Builder().time(1).build()' if time else 'null')+','+(json.dumps(definition) if definition else 'null')+');')
    param('t_prolet',plan['flight'] or 0,'${ExportHeight}/${U_b}')
    if block_enabled:param('numBlocks',count,time=False)
    if workflow['time_input_mode']=='passes':
        param('N_runup',workflow['runup_passes'],time=False)
        param('N_t_prolet_in_block',workflow['block_passes'],time=False)
        start_expression='ceil(${N_runup}*${t_prolet}/${timeStep})*${timeStep}'
        block_expression='ceil(${N_t_prolet_in_block}*${t_prolet}/${timeStep})*${timeStep}'
    else:
        param('warmup_seconds',plan['warmup'])
        param('block_seconds',plan['block'])
        start_expression='ceil(${warmup_seconds}/${timeStep})*${timeStep}'
        block_expression='ceil(${block_seconds}/${timeStep})*${timeStep}'
    param('t_statistic',plan['warmup'],start_expression)
    param('duration_block',plan['block'],block_expression)
    minimum='${t_statistic}+'+str(count)+'*${duration_block}'
    if workflow.get('end_time',0.):
        param('end_seconds',plan['end'])
        end_expression='max(ceil(${end_seconds}/${timeStep})*${timeStep},'+minimum+')'
    else:end_expression=minimum
    param('t_end',plan['end'],end_expression)
    for i in (range(1,count+1) if block_enabled else []):param(f't_block{i}',0,'${t_end}' if i==count else '${t_statistic}+'+str(i)+'*${duration_block}')
    lines.extend(['        List<NamedObject> meanVolumeParts=new ArrayList<>();',
                  '        for(Region r:subchannelRegions){meanVolumeParts.add(r);for(Object b:objects(r.getBoundaryManager()))if(b instanceof Boundary)meanVolumeParts.add((Boundary)b);}'])
    for native in fields:
        for base in ('Velocity','WallShearStress'):
            if native.startswith(base+'_'):
                axis='ijk'.index(native[-1]);dim='Dimensions.Builder().length(1).time(-1).build()' if base=='Velocity' else 'Dimensions.Builder().mass(1).length(-1).time(-2).build()'
                lines.append(f'        getOrCreateFF(sim,"{native}","$${{{base}}}[{axis}]").setDimensions({dim});')
    for period in periods:
        name=period['name'];start='${t_statistic}' if name in ('AllTime','Block_01') else '${t_block'+str(int(name.split('_')[1])-1)+'}'
        stop='${t_end}' if name=='AllTime' else '${t_block'+str(int(name.split('_')[1]))+'}'
        lines.append(f'        LogicUpdateEvent window_{name}=averagingWindow(sim,meanClock,"Mean_{name}",{json.dumps(start+"+0.5*${timeStep}")},{json.dumps(stop+"+0.25*${timeStep}")});')
        if name=='AllTime' and options.get('export_mode')!='tdc':
            lines.append('        mark(sim,window_AllTime,OWNER+".NativeGeneralSchedule");mark(sim,window_AllTime,OWNER+".NativeGeneralHash.'+schedule_signature(options,plan)+'");')
        for native in fields:
            parts='allRods' if native.startswith('WallShearStress') or native=='BoundaryHeatFlux' else 'meanVolumeParts'
            lines.append(f'        scheduledMean(sim,"Mean_{name}_{native}",sim.getFieldFunctionManager().getFunction("{native}"),{parts},window_{name});')
    scope='AllTime and separate blocks' if block_enabled else 'AllTime only'
    lines.append(f'        sim.println("Native field means prepared: {scope}. Sampling follows Physical Time events; start Run normally. Keep timeStep constant.");')
    if not block_enabled:
        lines=[line.replace('duration_block','collect_unit_duration').replace('block_seconds','collect_unit_seconds').replace('N_t_prolet_in_block','N_collect_unit') for line in lines]
    return lines


def energy_snapshots(plan,count,dt):
    """One physical-step sample at each boundary, for exact delta-E of the window.

    The native FieldMeanMonitor of sensible-energy density has one sample here;
    it is a stored field, not a temporal energy average. Integrate on A/B after
    the corresponding end snapshot has been collected.
    """
    rows=windows(plan,count,dt)
    boundaries=[rows[0]['start']]+[row['stop'] for row in rows[1:]]
    return [dict(name=f'EnergyAt_{i:02d}',time=t,start=t-.25*dt,stop=t+.25*dt)
            for i,t in enumerate(boundaries)]
