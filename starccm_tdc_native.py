"""Setup-only TDC using native FieldMeanMonitor windows; no Action runner.

Scalar report signals are uniform fields averaged on a single existing rod
boundary. This preserves instantaneous products/ratios while avoiding one copy
of each scalar signal per cell of the complete CFD volume.
"""
import json,re,hashlib
from starccm_native_averages import SUPPORT as MEANS_SUPPORT,emit,windows,selected_fields
from starccm_tdc_statistics import SCHEMA,scalar_signals
from starccm_tdc_physics import measured_heating,guarded,component_results,SUPPORT as PHYSICS_SUPPORT


def render_native_controller(plan,options):
    from starccm_tdc_export import render_legacy_template,replace_method
    from copy import deepcopy
    from starccm_export_contract import GENERATOR_ID,LEGACY_CONTROLS
    plan=deepcopy(plan);options=deepcopy(options)
    source=render_legacy_template(plan,options)
    source=measured_heating(source,plan,options['inter_fuse'])
    source=source.replace('        UserFieldFunction fluxZ=', '        sensibleEnergyField=energy;\n        UserFieldFunction fluxZ=',1)
    # Keep ordinary curve monitoring separate from the small set of scalar means.
    signals=scalar_signals(plan,options['inter_fuse'])
    source='\n'.join(line for line in source.split('\n')
        if 'for(Object o:objects(sim.getReportManager())) if(o instanceof Report)' not in line)
    source=replace_method(source,'sample','''    private void sample(Report r) {
        if(!scalarSignals.contains(r.getPresentationName()))return;
        sampled.put(r.getPresentationName(),r);mark(r,OWNER+".Sample");
    }''')
    source=source.replace('    private final LinkedHashMap<String,Report> sampled=',
        '    private final Set<String> scalarSignals=new LinkedHashSet<>(Arrays.asList('+','.join(json.dumps('TDC_'+n) for n in signals)+'));\n    private final LinkedHashMap<String,Report> sampled=')
    from starccm_tdc_flux import emit_flux_reports
    from starccm_tdc_components import emit_target_components,emit_gap_mass_diagnostics
    def logical(text):return text.replace('"Sub1_','"A_').replace('"Sub2_','"B_')
    old_flux,_=emit_flux_reports(plan,options['inter_fuse'])
    new_flux,_=emit_flux_reports(plan,options['inter_fuse'],compact=True)
    old_block=logical('\n'.join(old_flux))
    if old_block not in source:raise ValueError('TDC lateral report template changed')
    source=source.replace(old_block,logical('\n'.join(new_flux)),1)
    if plan['settings']['target_components']:
        old_block='\n'.join(emit_target_components(plan,options['inter_fuse']))
        if old_block not in source:raise ValueError('TDC target report template changed')
        source=source.replace(old_block,'\n'.join(emit_target_components(plan,options['inter_fuse'],compact=True)),1)
    source=source.replace('        createMonitors();', '\n'.join(emit_gap_mass_diagnostics(plan,options['inter_fuse']))+'\n        createMonitors();',1)
    source=source.replace('for(Report r:sampled.values()) {','for(Report r:new ArrayList<>(reportCache.values())) {')
    source=source.replace('if(name.contains("Mean_")', 'if(name.contains("CFL"))return "Numerics";\n        if(name.contains("Mean_")',1)
    source=source[:source.index('    // Pure Java numerical kernel,')]+ '\n}'
    remove=('execute','setup','defaults','requireSetup','bindReports','manifestReportNames','phase','startSeries','collectBlocks','runUntil','exportSummary','derived','derivedKeys','appendBlock','publish','createFieldMeans','status','fingerprint','writeManifest','writeUnits','seriesDirectory','ensureContinuation','pauseFieldMeans','enableFieldMeans','setEnergyFrozen','setTimeStep','validateConstants','validateSample','loadTotal','writeCumulative','cumulativePlot','parameterOr','setValue','param','value','integer')
    for name in remove:
        if re.search(r'    private [^\n]*\b'+name+r'\(',source):source=replace_method(source,name,'')
    start=source.index('    @Override public void execute()')
    end=source.index('\n    private ',start)
    source=source[:start]+source[end:]
    # Courant diagnostics are part of transient monitoring, not mesh-quality reports.
    source=source.replace('        createMonitors();','''        try {
            FieldFunction cfl=field("ConvectiveCourantNumber");
            MaxReport maximum=report("CFL_Max",MaxReport.class);maximum.setFieldFunction(cfl);maximum.getParts().setQuery(null);maximum.getParts().setObjects(modelRegions);sample(maximum);
            average("CFL_VolumeMean",modelRegions,cfl,true,true);
        }catch(Exception e){sim.println("[TDC OPTIONAL] Courant diagnostics unavailable: "+e.getMessage());}
        createMonitors();''',1)
    # The configured report set is reused; setup builds its entire native schedule.
    support=MEANS_SUPPORT.replace('own(sim,','own(')
    source=source[:-1]+support+SUPPORT+PHYSICS_SUPPORT+'\n}'
    count=options['workflow']['blocks_per_run'];periods=windows(plan['time'],count,options['time_step'],plan['settings']['blocks'])
    signature=hashlib.sha256(json.dumps(dict(statistics_schema=SCHEMA,options=options,area=plan['area'],a=plan['a'],b=plan['b'],height=plan['height'],paths=plan['paths']),sort_keys=True,default=str).encode()).hexdigest()
    setup=[]
    for line in emit(options,plan['time']):
        setup.append(line.replace('subchannelRegions','modelRegions').replace('allRods','meanWalls'))
        if 'LogicUpdateEvent window_AllTime=' in line:
            setup.append('        mark(window_AllTime,OWNER+".NativeSchedule");mark(window_AllTime,OWNER+".NativeHash.'+signature+'");')
    setup.append('        createParam(sim,meanParameters,null,"t_finalize",0,"s",Dimensions.Builder().time(1).build(),"${t_end}+${timeStep}");')
    execute=['    @Override public void execute() {','        sim=getActiveSimulation();',
        '        sim.println("[meshBuilder '+GENERATOR_ID+'] Native export; blocks='+str(count)+'. No Action controller.");',
        '        for(Object p:objects(sim.get(GlobalParameterManager.class)))if(p instanceof NamedObject && Arrays.asList(new String[]{'+','.join(json.dumps('TDC_'+name) for name in sorted(LEGACY_CONTROLS))+'}).contains(((NamedObject)p).getPresentationName()))throw new IllegalStateException("Existing legacy controls found. This native macro did not create them. Use a new test simulation; existing data were retained.");',
        '        if(time()!=0.)throw new IllegalStateException("Install native means before advancing physical time. Existing statistics are not reset.");',
        '        for(Object e:objects(sim.getUpdateEventManager()))if(e instanceof LogicUpdateEvent && tagged((NamedObject)e,OWNER+".NativeSchedule") && !tagged((NamedObject)e,OWNER+".NativeHash.'+signature+'"))throw new IllegalStateException("Native schedule changed; use a new simulation. No existing statistics were deleted.");',
        '        preflightGeometry();configureReports();auditGeometry();',
        '        for(Region r:modelRegions)r.getConditions().get(EnergyUserVolumeSourceOption.class).setSelected(EnergyUserVolumeSourceOption.Type.VOLUMETRIC_HEAT_SOURCE);',
        '        configureSource();',
        '        List<NamedObject> meanWalls=new ArrayList<>();for(List<Boundary> row:walls)for(Boundary b:row)if(!meanWalls.contains(b))meanWalls.add(b);',
        '        if(meanWalls.isEmpty())throw new IllegalStateException("Native scalar means require a nonempty rod boundary");',
        '        List<NamedObject> carrier=Collections.singletonList(meanWalls.get(0));']+setup
    # Single-sample scalar energy snapshots at each boundary, shared by adjacent blocks.
    indices=range(1,count+1) if plan['settings']['blocks'] else [count]
    bounds=([('Start','${t_statistic}')]+[(f'End{i}', '${t_block'+str(i)+'}') for i in indices]) if plan['settings']['blocks'] else [('Start','${t_statistic}'),('End','${t_end}')]
    for label,definition in bounds:
        execute.append(f'        LogicUpdateEvent snapshot{label}=averagingWindow(sim,meanClock,"Energy_{label}",{json.dumps(definition+"-0.25*${timeStep}")},{json.dumps(definition+"+0.25*${timeStep}")});')
        for side in 'AB':execute.append(f'        scalarMean("Energy_{label}_{side}",(Report)required(sim.getReportManager(),P+"{side}_SensibleEnergy",Report.class),carrier,snapshot{label});')
    for period in periods:
        key=period['name'];index=0 if key=='AllTime' else int(key.split('_')[1]);first='Start' if index in (0,1) else 'End'+str(index-1);last='End'+str(count if index==0 else index)
        if not plan['settings']['blocks']:last='End'
        start='${t_statistic}' if index in (0,1) else '${t_block'+str(index-1)+'}'
        stop='${t_end}' if index==0 else '${t_block'+str(index)+'}'
        ready=f'$Time>={stop}+0.5*${{timeStep}}'
        execute.append(f'        for(Report signal:new ArrayList<>(sampled.values()))scalarMean("{key}_"+(signal.getPresentationName().startsWith(P)?signal.getPresentationName().substring(P.length()):signal.getPresentationName()),signal,carrier,window_{key});')
        def rr(name):return '${TDC_'+name+'Report}'
        # Preserve readable window names without averaging fixed reference values
        # or known-zero sides. These aliases are expressions, not FieldMean chains.
        for name in ('MassFluxRef','A_OtherOut','B_OtherOut'):
            if name not in signals:
                dims='dim(1,-2,-1,0)' if name=='MassFluxRef' else 'dim(1,2,-3,0)'
                execute.append(f'        expression("{key}_{name}",{json.dumps(rr(name))},{dims},false);')
        duration=f'({stop}-{start})'
        for side in 'AB':
            # B candidate is oriented A -> B, as in the original balance.
            expr=rr(key+'_'+side+'_Exchange_NoStorage')+'-'+rr(key+'_'+side+'_OtherOut')+'-('+rr('Energy_'+last+'_'+side)+'-'+rr('Energy_'+first+'_'+side)+')/'+duration
            if side=='B':expr='-('+expr+')'
            execute.append(f'        expression("{key}_Exchange_{side}_W",{json.dumps(guarded(expr,ready))},dim(1,2,-3,0),false);')
        qa,qb=rr(key+'_Exchange_A_W'),rr(key+'_Exchange_B_W');delta=rr(key+'_DeltaT_BulkLength');g=rr(key+'_MassFluxRef')
        rel='abs('+qa+'-'+qb+')/max(max(abs('+qa+'),abs('+qb+')),1e-30)'
        execute.append(f'        expression("{key}_BalanceRelative",{json.dumps(rel)},dim(),false);')
        from starccm_tdc_flux import emit_flux_reports
        _,pair_expr=emit_flux_reports(plan,options['inter_fuse'])
        # Reuse its algebra; translate window.mean calls into native mean report references.
        def mean_ref(match):return rr(key+'_'+match.group(1))
        pair_expr=re.sub(r'w.mean\("([^\"]+)"\)',mean_ref,pair_expr.replace('Sub1_','A_').replace('Sub2_','B_'))
        pair_expr=pair_expr.replace('Math.abs','abs').replace('Math.max','max')
        execute.append(f'        expression("{key}_SidePairRelative",{json.dumps(pair_expr)},dim(),false);')
        mass=[]
        for side,number in (('A',plan['a']),('B',plan['b'])):
            area=plan['catalog']['nominal_sections'][number][0]
            mass.append(f'abs({rr(key+"_"+side+"_MassResidual")})/max(abs({g})*{area:.17g},1e-30)')
        mass_expr='max('+','.join(mass)+')'
        execute.append(f'        expression("{key}_MassBalanceRelative",{json.dumps(guarded(mass_expr,ready))},dim(),false);')
        target_check=''
        if plan['settings']['target_components']:
            closures=[]
            for side,q in (('A',qa),('B',qb)):
                input_side='A' if options['inter_fuse'] else side
                sign='-' if not options['inter_fuse'] and side=='B' else ''
                direct=sign+'('+rr(key+'_Target_'+input_side+'_Advective')+'+'+rr(key+'_Target_'+input_side+'_Diffusive')+')'
                closures.append(f'abs({q}-({direct}))/max(max(abs({q}),abs({direct})),1e-30)')
            expr='max('+','.join(closures)+')'
            execute.append(f'        expression("{key}_TargetClosureRelative",{json.dumps(guarded(expr,ready))},dim(),false);')
            target_check=f' && {rr(key+"_TargetClosureRelative")}<={plan["settings"]["balance_tolerance"]:.17g}'
        valid=f'({ready} && abs({delta})>={plan["settings"]["min_delta_t"]:.17g} && {qa}*{delta}>0 && {g}>0 && {rr(key+"_MassBalanceRelative")}<={plan["settings"]["balance_tolerance"]:.17g} && {rr(key+"_BalanceRelative")}<={plan["settings"]["balance_tolerance"]:.17g} && {rr(key+"_SidePairRelative")}<={plan["settings"]["balance_tolerance"]:.17g}{target_check}) ? 1 : 0'
        execute.append(f'        expression("{key}_ResultValid",{json.dumps(valid)},dim(),false);')
        ratio=f'{qa}/({plan["area"]:.17g}*${{Cp}}*{g}*{delta})'
        execute.append(f'        expression("{key}_TDC_TotalHeatExchange",{json.dumps(guarded(ratio,rr(key+"_ResultValid")+">=1"))},dim(),false);')
        execute.append(f'        expression("{key}_EnergyClosure_W",{json.dumps(guarded(qa+"-"+qb,ready))},dim(1,2,-3,0),false);')
        if plan['settings']['target_components']:
            execute.extend(component_results(key,options['inter_fuse'],ready))
            denominator=f'({plan["area"]:.17g}*${{Cp}}*{g}*{delta})'
            for effect in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder'):
                expr=rr(key+'_Target_'+effect+'_A_W')+'/'+denominator
                execute.append(f'        expression("{key}_TDC_{effect}",{json.dumps(guarded(expr,rr(key+"_ResultValid")+">=1"))},dim(),false);')
        execute.append(f'        LogicUpdateEvent result_{key}=averagingWindow(sim,meanClock,"Result_{key}",{json.dumps(stop+"+0.75*${timeStep}")},{json.dumps(stop+"+1.25*${timeStep}")});')
        for name in ('Exchange_A_W','EnergyClosure_W','MassBalanceRelative','BalanceRelative','SidePairRelative','ResultValid'):
            execute.append(f'        scheduledReportMonitor("{key}_{name}",result_{key});')
        if plan['settings']['target_components']:
            execute.append(f'        scheduledReportMonitor("{key}_TargetClosureRelative",result_{key});')
            for effect in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder'):
                execute.append(f'        scheduledReportMonitor("{key}_TDC_{effect}",result_{key});')
        if plan['settings']['target_components']:
            mixing=rr(key+'_TDC_Resolved')+' + '+rr(key+'_TDC_Modeled')
            execute.append(f'        expression("{key}_TDC_FluctuatingMixing",{json.dumps(mixing)},dim(),false);')
            execute.append(f'        scheduledReportMonitor("{key}_TDC_FluctuatingMixing",result_{key});')
        execute.append(f'        acceptedCandidateMonitor("{key}_TDC_TotalHeatExchange","{key}_ResultValid",result_{key});')
    # Running total uses current E, so it is available during the collection,
    # while final window results use the stored end snapshots.
    start='${t_statistic}';elapsed='($Time-'+start+')'
    for side in 'AB':
        expr='${TDC_AllTime_'+side+'_Exchange_NoStorageReport}-${TDC_AllTime_'+side+'_OtherOutReport}-(${TDC_'+side+'_SensibleEnergyReport}-${TDC_Energy_Start_'+side+'Report})/'+elapsed
        if side=='B':expr='-('+expr+')'
        execute.append(f'        expression("Live_Exchange_{side}_W",{json.dumps(guarded(expr,"$Time>=${t_statistic}+0.5*${timeStep}"))},dim(1,2,-3,0),false);')
    qa='${TDC_Live_Exchange_A_WReport}';qb='${TDC_Live_Exchange_B_WReport}';delta='${TDC_AllTime_DeltaT_BulkLengthReport}';g='${TDC_AllTime_MassFluxRefReport}'
    expr='abs('+qa+'-'+qb+')/max(max(abs('+qa+'),abs('+qb+')),1e-30)'
    execute.append(f'        expression("Live_BalanceRelative",{json.dumps(expr)},dim(),false);')
    expr=f'{qa}/({plan["area"]:.17g}*${{Cp}}*{g}*{delta})'
    valid=f'($Time>=${{t_statistic}}+0.5*${{timeStep}} && $Time<=${{t_end}}+0.25*${{timeStep}} && abs({delta})>={plan["settings"]["min_delta_t"]:.17g} && {qa}*{delta}>0 && {g}>0 && ${{TDC_Live_BalanceRelativeReport}}<={plan["settings"]["balance_tolerance"]:.17g} && ${{TDC_AllTime_SidePairRelativeReport}}<={plan["settings"]["balance_tolerance"]:.17g}) ? 1 : 0'
    execute.append(f'        expression("Live_BalanceReady",{json.dumps(valid)},dim(),false);')
    execute.append(f'        expression("Live_TDC_Provisional",{json.dumps(guarded(expr,rr("Live_BalanceReady")+">=1"))},dim(),false);')
    for name in ('Live_Exchange_A_W','Live_BalanceRelative','Live_BalanceReady','Live_TDC_Provisional'):
        execute.append(f'        scheduledReportMonitor("{name}",window_AllTime);')
    execute+=['        PhysicalTimeStoppingCriterion stop=(PhysicalTimeStoppingCriterion)sim.getSolverStoppingCriterionManager().getSolverStoppingCriterion("Maximum Physical Time");stop.getMaximumTime().setDefinition("${t_finalize}");stop.setIsUsed(true);',
        '        groupManaged();groupNativeMeans();',
        '        sim.println("[TDC] Native AllTime/block means and energy snapshots prepared. No initialization or solver steps. Initialize and Run normally; keep timeStep constant. Accept each candidate only with ResultValid=1.");','    }']
    source=source.replace('\n    private ', '\n'+'\n'.join(execute)+'\n    private ',1)
    # Cut unused manually controlled scalar fields, not just the user parameters.
    source=source.replace('    private int actionSteps=0;','').replace('    private WeightedWindow cumulative;','')
    source=source.replace('if(!name.startsWith(P)){Report original=sampled.get(name);return original.getUnits()==null?dim():original.getUnits().getDimensions();}', 'if(!name.startsWith(P)){Report original=sampled.get(name);if(original!=null && original.getUnits()!=null)return original.getUnits().getDimensions();}')
    source=source.replace('if(name.contains("CFL")||name.contains("Reynolds"))', 'if(name.contains("CFL")||name.contains("Reynolds")||name.contains("Darcy")||name.contains("Cf")||name.contains("Imbalance"))')
    source=source.replace('NamedObject n=(NamedObject)o;all.add(n);','if(o instanceof FieldMeanMonitor || parameters && !((NamedObject)o).getPresentationName().startsWith(P))continue;NamedObject n=(NamedObject)o;all.add(n);')
    source=source.replace('name.contains("Action")||','').replace('name.contains("Series")||','').replace('name.contains("Ready")||','')
    from starccm_tdc_cleanup import install
    source=install(source,plan,replace_method)
    return '// meshBuilder generator: '+GENERATOR_ID+'\n'+source


SUPPORT=r'''
    private <T extends NamedObject>T findOwned(Simulation ignored,Object manager,String name,Class<T> type) {
        Object found=find(manager,name);if(found==null)return null;
        if(!type.isInstance(found))throw new IllegalStateException("Object type collision: "+name);
        requireOwned((NamedObject)found);return type.cast(found);
    }
    private void createParam(Simulation ignored,GlobalParameterManager manager,Object group,String name,double value,String units,Dimensions dimensions,String definition) {
        ScalarGlobalParameter p=findOwned(sim,manager,name,ScalarGlobalParameter.class);
        if(p==null){p=manager.createGlobalParameter(ScalarGlobalParameter.class,"Scalar");p.setPresentationName(name);own(p);}
        if(dimensions!=null)p.setDimensions(dimensions);
        if(definition!=null)p.getQuantity().setDefinition(definition);
        else if(units.isEmpty())p.getQuantity().setValue(value);
        else p.getQuantity().setValueAndUnits(value,sim.getUnitsManager().getObject(units));
    }
    private UserFieldFunction getOrCreateFF(Simulation ignored,String name,String definition) {
        Object previous=find(sim.getFieldFunctionManager(),name);
        if(previous!=null){if(!(previous instanceof UserFieldFunction)||!managed((NamedObject)previous)||!normalized(((UserFieldFunction)previous).getDefinition()).equals(normalized(definition)))throw new IllegalStateException("Field collision: "+name);return (UserFieldFunction)previous;}
        UserFieldFunction f=sim.getFieldFunctionManager().createFieldFunction();f.setPresentationName(name);f.setFunctionName(name);f.setSyncName(true);f.setDefinition(definition);own(f);return f;
    }
    private void scalarMean(String name,Report input,List<NamedObject> carrier,LogicUpdateEvent event) {
        Dimensions dimensions=sampleDimensions(input.getPresentationName());
        UserFieldFunction signal=ff("ReportSignal_"+input.getPresentationName(),"${"+input.getPresentationName()+"Report}",dimensions);
        String monitorName="Mean_"+P+name;
        scheduledMean(sim,monitorName,signal,carrier,event);
        AreaAverageReport result=report(name,AreaAverageReport.class);result.setFieldFunction(field(monitorName+"Monitor"));
        result.getParts().setQuery(null);result.getParts().setObjects(carrier);
    }
    private ReportMonitor scheduledReportMonitor(String name,Object event) {
        Report report=(Report)required(sim.getReportManager(),P+name,Report.class);
        ReportMonitor monitor=null;
        for(Object o:objects(sim.getMonitorManager()))if(o instanceof ReportMonitor && ((ReportMonitor)o).getReport()==report)monitor=(ReportMonitor)o;
        if(monitor==null){monitor=report.createMonitor();monitor.setPresentationName(P+name+"_Monitor");own(monitor);}
        monitor.getStarUpdate().getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);
        if(event instanceof LogicUpdateEvent)monitor.getStarUpdate().getEventUpdateFrequency().setUpdateEvent((LogicUpdateEvent)event);
        else monitor.getStarUpdate().getEventUpdateFrequency().setUpdateEvent((RangeMonitorUpdateEvent)event);
        return monitor;
    }
    private void acceptedCandidateMonitor(String candidate,String status,LogicUpdateEvent window) {
        // Candidate expression reads the validity report directly. No dependency
        // on which ReportMonitor happened to update first on this same event.
        scheduledReportMonitor(status,window);
        scheduledReportMonitor(candidate,window);
    }
    private void groupNativeMeans() {
        try {
            Object groups=call(sim.getMonitorManager(),"getGroupsManager");Object root=nativeFolder(groups,"Mean");
            Map<String,List<NamedObject>> buckets=new TreeMap<>();
            for(Object o:objects(sim.getMonitorManager()))if(o instanceof FieldMeanMonitor && tagged((NamedObject)o,OWNER)) {
                String name=((NamedObject)o).getPresentationName();String key=name.contains("Block_")?name.substring(name.indexOf("Block_"),name.indexOf("Block_")+8):name.contains("Energy_")?"EnergySnapshots":"AllTime";
                buckets.computeIfAbsent(key,k->new ArrayList<>()).add((NamedObject)o);
            }
            List<NamedObject> all=new ArrayList<>();for(List<NamedObject> members:buckets.values())all.addAll(members);moveGroup(root,"Mean",all);
            for(Map.Entry<String,List<NamedObject>> e:buckets.entrySet())moveGroup(nativeFolder(call(root,"getGroupsManager"),e.getKey()),e.getKey(),e.getValue());
            Object parameterGroups=call(sim.get(GlobalParameterManager.class),"getGroupsManager");List<NamedObject> timeParameters=new ArrayList<>();
            for(Object o:objects(sim.get(GlobalParameterManager.class)))if(o instanceof NamedObject && tagged((NamedObject)o,OWNER) && !((NamedObject)o).getPresentationName().startsWith(P))timeParameters.add((NamedObject)o);
            if(!timeParameters.isEmpty())moveGroup(nativeFolder(parameterGroups,"Time"),"Time",timeParameters);
        }catch(Exception e){sim.println("[TDC OPTIONAL] Native mean folders: "+e.getMessage());}
    }
'''
