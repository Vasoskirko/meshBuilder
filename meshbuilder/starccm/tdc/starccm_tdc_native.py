"""Setup-only TDC using native FieldMeanMonitor windows; no Action runner.

Scalar measurements use native StatisticsReport means of ReportMonitor histories.
A one-step start event excludes warmup; the source stops at the interval end.
FieldMeanMonitor remains only for real spatial fields, not scalar carriers.
"""
import json,re,hashlib
from meshbuilder.starccm.starccm_native_averages import SUPPORT as MEANS_SUPPORT,emit,windows,selected_fields
from meshbuilder.starccm.tdc.starccm_tdc_statistics import SCHEMA,scalar_signals
from meshbuilder.starccm.tdc.starccm_tdc_report_statistics import SUPPORT as REPORT_STATS_SUPPORT,replace_temperature_chain
from meshbuilder.starccm.tdc.starccm_tdc_physics import measured_heating,guarded,component_results,SUPPORT as PHYSICS_SUPPORT


def render_native_controller(plan,options):
    from meshbuilder.starccm.tdc.starccm_tdc_export import render_legacy_template,replace_method
    from copy import deepcopy
    from meshbuilder.starccm.starccm_export_contract import GENERATOR_ID,LEGACY_CONTROLS
    plan=deepcopy(plan);options=deepcopy(options)
    plan['settings']['blocks']=False;options['workflow']['tdc_settings']['blocks']=False
    source=render_legacy_template(plan,options)
    source='\n'.join(line for line in source.split('\n') if not any('volume("'+side+'_SensibleEnergy"' in line for side in 'AB'))
    source=measured_heating(source,plan,options['inter_fuse'])
    source=replace_temperature_chain(source,plan)
    source='\n'.join(line for line in source.split('\n') if 'expression("qvSource",' not in line)
    for index,side in enumerate('AB'):
        old=next(line for line in source.split('\n') if f'expression("{side}_VolumeSource",' in line)
        source=source.replace(old,f'        volume("{side}_VolumeSource",Collections.singletonList(domains.get({index})),field("UserSpecifiedEnergySource"),false);')
    source=source.replace('|| name.equals(P+"DeltaT_BulkLength")','|| name.endsWith("_TemperatureBulkLength") || name.equals(P+"DeltaT_BulkLength")',1)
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
    from meshbuilder.starccm.tdc.starccm_tdc_flux import emit_flux_reports
    from meshbuilder.starccm.tdc.starccm_tdc_components import emit_target_components,emit_gap_mass_diagnostics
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
    remove=('execute','setup','defaults','configureSource','verifyUniformSource','requireSetup','bindReports','manifestReportNames','phase','startSeries','collectBlocks','runUntil','exportSummary','derived','derivedKeys','appendBlock','publish','createFieldMeans','status','fingerprint','writeManifest','writeUnits','seriesDirectory','ensureContinuation','pauseFieldMeans','enableFieldMeans','setEnergyFrozen','setTimeStep','validateConstants','validateSample','loadTotal','writeCumulative','cumulativePlot','parameterOr','setValue','param','value','integer')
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
    source=source[:-1]+support+SUPPORT+REPORT_STATS_SUPPORT+PHYSICS_SUPPORT+'\n}'
    periods=windows(plan['time'])
    signature=hashlib.sha256(json.dumps(dict(statistics_schema=SCHEMA,options=options,area=plan['area'],a=plan['a'],b=plan['b'],height=plan['height'],paths=plan['paths']),sort_keys=True,default=str).encode()).hexdigest()
    setup=[]
    for line in emit(options,plan['time']):
        setup.append(line.replace('subchannelRegions','modelRegions').replace('allRods','meanWalls'))
        if 'LogicUpdateEvent window_AllTime=' in line:
            setup.append('        mark(window_AllTime,OWNER+".StatisticsConfig.'+signature+'");')
    execute=['    @Override public void execute() {','        sim=getActiveSimulation();',
        '        sim.println("[meshBuilder '+GENERATOR_ID+'] Native export; AllTime only; storage correction disabled (stationary mean assumed). No Action controller.");',
        '        for(Object p:objects(sim.get(GlobalParameterManager.class)))if(p instanceof NamedObject && Arrays.asList(new String[]{'+','.join(json.dumps('TDC_'+name) for name in sorted(LEGACY_CONTROLS))+'}).contains(((NamedObject)p).getPresentationName()))throw new IllegalStateException("Existing legacy controls found. This native macro did not create them. Use a new test simulation; existing data were retained.");',
        '        if(time()!=0.)throw new IllegalStateException("Install native means before advancing physical time. Existing statistics are not reset.");',
        '        for(Object e:objects(sim.getUpdateEventManager()))if(e instanceof LogicUpdateEvent && tagged((NamedObject)e,OWNER) && ((NamedObject)e).getPresentationName().equals(publicObjectName("Mean_AllTime")) && !tagged((NamedObject)e,OWNER+".StatisticsConfig.'+signature+'"))throw new IllegalStateException("Native schedule changed; use a new simulation. No existing statistics were deleted.");',
        '        for(String name:new String[]{"N_prolet_start","N_prolet_stat","t_prolet","t_statistic","t_end"})required(sim.get(GlobalParameterManager.class),name,ScalarGlobalParameter.class);',
        '        preflightGeometry();configureReports();auditGeometry();',
        '        List<NamedObject> meanWalls=new ArrayList<>();for(List<Boundary> row:walls)for(Boundary b:row)if(!meanWalls.contains(b))meanWalls.add(b);',
        ]+setup
    for period in periods:
        key=period['name'];stop='${t_end}'
        execute.append(f'        LogicUpdateEvent history_{key}=averagingWindow(sim,meanClock,"ReportHistory_{key}","0","${{t_end}}+1e-8*${{timeStep}}");')
        first='ceil((${t_statistic}+1e-8*${timeStep})/${timeStep})*${timeStep}'
        execute.append(f'        LogicUpdateEvent first_{key}=averagingWindow(sim,meanClock,"StatisticsStart_{key}",{json.dumps("("+first+")-0.25*${timeStep}")},{json.dumps("("+first+")+0.25*${timeStep}")});')
        execute.append(f'        for(Report curve:new ArrayList<>(reportCache.values()))if(importantCurve(privateObjectName(curve.getPresentationName())))scheduledReportMonitor(privateObjectName(curve.getPresentationName()).substring(P.length()),history_{key});')
        execute.append(f'        for(Report signal:new ArrayList<>(sampled.values()))scalarMean("{key}_"+signal.getPresentationName().substring(P.length()),signal,history_{key},first_{key});')
        def rr(name):return '${TDC_'+name+'Report}'
        for side in 'AB':
            # B candidate is oriented A -> B, as in the original balance.
            expr=rr(key+'_'+side+'_Exchange_NoStorage')
            if side+'_OtherOut' in signals:expr+='-'+rr(key+'_'+side+'_OtherOut')
            if side=='B':expr='-('+expr+')'
            execute.append(f'        expression("{key}_Exchange_{side}_W",{json.dumps(expr)},dim(1,2,-3,0),false);')
        qa,qb=rr(key+'_Exchange_A_W'),rr(key+'_Exchange_B_W');delta=rr(key+'_DeltaT_BulkLength');g=rr(key+'_MassFluxRef')
        # Mathematical definedness only: imbalance is an observable, not a gate.
        normalization=f'({plan["area"]:.17g}*${{Cp}}*{g}*{delta})'
        defined=f'({plan["area"]:.17g}>0 && ${{Cp}}>0 && {g}>0 && abs({normalization})>0 && abs({normalization})<1.7976931348623157e308) ? 1 : 0'
        execute.append(f'        expression("{key}_CoefficientDefined",{json.dumps(defined)},dim(),false);')
        ratio=f'{qa}/({plan["area"]:.17g}*${{Cp}}*{g}*{delta})'
        execute.append(f'        expression("{key}_TDC_TotalHeatExchange",{json.dumps(guarded(ratio,rr(key+"_CoefficientDefined")+">=1"))},dim(),false);')
        execute.append(f'        expression("{key}_EnergyClosure_W",{json.dumps(qa+"-"+qb)},dim(1,2,-3,0),false);')
        if plan['settings']['target_components']:
            execute.extend(component_results(key,options['inter_fuse']))
            denominator=f'({plan["area"]:.17g}*${{Cp}}*{g}*{delta})'
            for effect in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder'):
                expr=rr(key+'_Target_'+effect+'_A_W')+'/'+denominator
                execute.append(f'        expression("{key}_TDC_{effect}",{json.dumps(guarded(expr,rr(key+"_CoefficientDefined")+">=1"))},dim(),false);')
        execute.append(f'        LogicUpdateEvent result_{key}=averagingWindow(sim,meanClock,"Result_{key}",{json.dumps("${t_statistic}+1e-8*${timeStep}")},{json.dumps("(ceil("+stop+"/${timeStep})+1.25)*${timeStep}")});')
        for name in ('Exchange_A_W','EnergyClosure_W','CoefficientDefined'):
            execute.append(f'        scheduledReportMonitor("{key}_{name}",result_{key});')
        if plan['settings']['target_components']:
            for effect in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder'):
                execute.append(f'        scheduledReportMonitor("{key}_TDC_{effect}",result_{key});')
        if plan['settings']['target_components']:
            mixing=rr(key+'_TDC_Resolved')+' + '+rr(key+'_TDC_Modeled')
            execute.append(f'        expression("{key}_TDC_FluctuatingMixing",{json.dumps(mixing)},dim(),false);')
            execute.append(f'        scheduledReportMonitor("{key}_TDC_FluctuatingMixing",result_{key});')
        execute.append(f'        scheduledReportMonitor("{key}_TDC_TotalHeatExchange",result_{key});')
    execute+=['        PhysicalTimeStoppingCriterion stop=(PhysicalTimeStoppingCriterion)sim.getSolverStoppingCriterionManager().getSolverStoppingCriterion("Maximum Physical Time");stop.getMaximumTime().setDefinition("(ceil(${t_end}/${timeStep})+1)*${timeStep}");stop.setIsUsed(true);',
        '        groupManaged();groupNativeMeans();',
        '        sim.println("[TDC] AllTime means prepared; stationary mean assumed, no storage correction. No initialization or solver steps. Initialize and Run normally; keep timeStep constant. CoefficientDefined indicates nonzero finite normalization only; balance residuals do not suppress coefficients.");','    }']
    source=source.replace('\n    private ', '\n'+'\n'.join(execute)+'\n    private ',1)
    # Cut unused manually controlled scalar fields, not just the user parameters.
    source=source.replace('    private int actionSteps=0;','').replace('    private WeightedWindow cumulative;','')
    source=source.replace('if(!name.startsWith(P)){Report original=sampled.get(name);return original.getUnits()==null?dim():original.getUnits().getDimensions();}', 'if(!name.startsWith(P)){Report original=sampled.get(name);if(original!=null && original.getUnits()!=null)return original.getUnits().getDimensions();}')
    source=source.replace('if(name.contains("CFL")||name.contains("Reynolds"))', 'if(name.contains("CFL")||name.contains("Reynolds")||name.contains("Darcy")||name.contains("Cf")||name.contains("Imbalance"))')
    source=source.replace('NamedObject n=(NamedObject)o;all.add(n);','if(o instanceof FieldMeanMonitor || parameters && !((NamedObject)o).getPresentationName().startsWith(P))continue;NamedObject n=(NamedObject)o;all.add(n);')
    source=source.replace('name.contains("Action")||','').replace('name.contains("Series")||','').replace('name.contains("Ready")||','')
    source=replace_method(source,'createMonitors','')
    source=source.replace('        createMonitors();','')
    from meshbuilder.starccm.tdc.starccm_tdc_cleanup import install
    source=install(source,plan,replace_method)
    from meshbuilder.starccm.tdc.starccm_tdc_names import install as install_names
    source=install_names(source,plan,options,replace_method)
    from meshbuilder.starccm.starccm_folder_layout import install_native
    source=install_native(source,plan,replace_method)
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
    private ReportMonitor scheduledReportMonitor(String name,Object event) {
        Report report=(Report)required(sim.getReportManager(),P+name,Report.class);
        ReportMonitor monitor=null;
        for(Object o:objects(sim.getMonitorManager()))if(o instanceof ReportMonitor && ((ReportMonitor)o).getReport()==report && tagged((NamedObject)o,OWNER))monitor=(ReportMonitor)o;
        if(monitor==null){
            if(find(sim.getMonitorManager(),P+name+"_Monitor")!=null)throw new IllegalStateException("Monitor name belongs to another object: "+name);
            monitor=report.createMonitor();monitor.setPresentationName(P+name+"_Monitor");own(monitor);
        }
        monitor.getStarUpdate().getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);
        if(event instanceof LogicUpdateEvent)monitor.getStarUpdate().getEventUpdateFrequency().setUpdateEvent((LogicUpdateEvent)event);
        else monitor.getStarUpdate().getEventUpdateFrequency().setUpdateEvent((RangeMonitorUpdateEvent)event);
        return monitor;
    }
    private void groupNativeMeans() {
        try {
            Object groups=call(sim.getMonitorManager(),"getGroupsManager");Object root=nativeFolder(groups,"Mean");
            Map<String,List<NamedObject>> buckets=new TreeMap<>();
            for(Object o:objects(sim.getMonitorManager()))if(o instanceof FieldMeanMonitor && tagged((NamedObject)o,OWNER)) {
                String name=((NamedObject)o).getPresentationName();String key="AllTime";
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
