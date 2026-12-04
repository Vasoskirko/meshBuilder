"""Public mixing names are independent of private generator keys and selected roles."""
import json
import re


def public_names(source,plan,options):
    a,b=plan['a'],plan['b'];gap=f'Gap_Sub{a}_Sub{b}'
    names={}
    def add(old,new):names['TDC_'+old]=new
    # Actual sampled inputs go first: inverse lookup must prefer these over aliases.
    from meshbuilder.starccm.tdc.starccm_tdc_statistics import scalar_signals
    raw=set(re.findall(r'\b(?:surface|volume|expression|bulkTemperature|ff|vectorFF|staticIntegral|average|report)\("([^"]+)"',source))
    raw.update(scalar_signals(plan,options['inter_fuse']))
    raw.update('AllTime_'+n for n in scalar_signals(plan,options['inter_fuse']))
    suffixes=dict(Exchange_NoStorage='SidePowerBeforeOtherPaths',MassResidual='MassImbalance',
                  OtherOut='OtherSidePower',Volume='ControlVolume',VolumeSource='VolumeSourcePower',
                  WallHeating='WallHeatingPower',WallHeatSigned='OutwardWallPower',
                  InletSensibleFlow='InletThermalPower',OutletSensibleFlow='OutletThermalPower',
                  AxialDiffusiveOut='AxialDiffusivePower',TemperatureBulkLength='BulkTemperature')
    effects=dict(Advective='Advective',Diffusive='EffectiveDiffusive',Molecular='Molecular',
                 MeanFlow='MeanFlow',Resolved='Resolved',Modeled='Modeled',BalanceRemainder='ClosureResidual')
    for mean in (False,True):
        prefix='AllTime_' if mean else '';m='Mean' if mean else ''
        for role,number in (('A',a),('B',b)):
            for old,new in suffixes.items():add(prefix+role+'_'+old,f'Sub{number}_{m}{new}')
            for k in range(plan['settings']['sections']):
                z=1000*plan['height']*k/(plan['settings']['sections']-1)
                position=format(z,'.10g').replace('.','p')
                for old,new in (('TemperatureBulk','BulkTemperature'),('MassFlow','AxialMassFlow')):
                    add(prefix+role+f'_z{k}_'+old,f'Sub{number}_{m}{new}_Z{position}mm')
            for old,new in effects.items():
                add(prefix+'Target_'+role+'_'+old,f'{gap}_{m}{new}Power_OutOfSub{number}')
        for old,new in [('DeltaT_BulkLength','DeltaT'),('Target_MassFlow','MassFlow'),('Target_AbsMassFlow','AbsMassFlow')]:
            add(prefix+old,f'{gap}_{m}{new}')
        add(prefix+'MassFluxRef','ReferenceMassFlux')
    for side,number in (('A',a),('B',b)):
        for effect,new in effects.items():
            name=f'{gap}_{new}Power' if side=='A' else f'{gap}_{new}Power_FromSub{number}'
            add(f'AllTime_Target_{effect}_{side}_W',name)
        add(f'AllTime_Exchange_{side}_W',f'{gap}_BalancePower_FromSub{number}')
    for effect,new in [('MeanFlow','MeanFlowCoefficient'),('Resolved','ResolvedCoefficient'),
                       ('Modeled','ModeledCoefficient'),('Molecular','MolecularCoefficient'),
                       ('BalanceRemainder','ClosureResidualCoefficient'),('FluctuatingMixing','MixingCoefficient'),
                       ('TotalHeatExchange','TotalExchangeCoefficient')]:add('AllTime_TDC_'+effect,gap+'_'+new)
    for old,new in [('AllTime_EnergyClosure_W','BalanceDifference'),('AllTime_CoefficientDefined','CoefficientDefined'),
                    ('Live_TDC_Provisional','RunningTotalExchangeCoefficient')]:add(old,gap+'_'+new)
    for old,new in [('SensibleEnergyDensity','ThermalEnergyDensity'),('SensibleFluxZ','AxialThermalFlux'),
                    ('MassFluxZ','AxialMassFlux'),('One','GeometryOne'),('CFL_Max','CFL_Max'),
                    ('CFL_VolumeMean','CFL_VolumeMean'),('Heating_All','Heating_All_Theory'),('Volume_All','Volume_All')]:add(old,new)
    # The import macro's MassFlux uses the local Density field. Reconstruction
    # deliberately uses the rho parameter; do not conflate these definitions.
    add('Target_MassFlux',gap+'_MassFlux_ReferenceDensity')
    add('Target_AbsMassFlux',gap+'_AbsMassFlux_ReferenceDensity')
    for old in sorted(raw):
        if 'TDC_'+old in names:continue
        if old.startswith(gap+'_'):add(old,old)
        elif old.startswith('Path_Side_'):
            add(old,old.removeprefix('Path_').removesuffix('_MassFlowOut')+'_OutwardMassFlow' if old.endswith('_MassFlowOut') else old.removeprefix('Path_').removesuffix('_Out')+'_OutwardPower' if old.endswith('_Out') else old.removeprefix('Path_'))
        elif old.startswith('Target_'):add(old,gap+'_'+old.removeprefix('Target_').replace('A_',f'Sub{a}_').replace('B_',f'Sub{b}_'))
        else:add(old,gap+'_'+old)
    for path in plan['paths']:
        key=re.sub('[^A-Za-z0-9_]','_',path['id'])
        names['TDC_Normal_'+key]=key+'_NormalFrame'
    # Pointwise target means are real spatial data, not scalar report carriers.
    for side,number in (('A',a),('B',b)):
        for field in ('EnergyDensity','NormalVelocity'):
            names[f'Mean_TDC_AllTime_Target_{side}_{field}']=f'{gap}_Mean{field}_OnSub{number}'
        add(f'AllTime_Target_{side}_MeanFlowFlux',f'{gap}_MeanFlowHeatFlux_FromSub{number}')
    from meshbuilder.starccm.starccm_native_averages import selected_fields
    for field in selected_fields(options):names['Mean_AllTime_'+field]='Mean_'+field
    for old,new in [('Mean_AllTime','Statistics_Window'),('ReportHistory_AllTime','Statistics_History'),
                    ('StatisticsStart_AllTime','Statistics_Start'),('Result_AllTime','Statistics_Result')]:names[old]=gap+'_'+new
    add('ReportSteps',gap+'_ReportSteps')
    # Removed report wrappers resolve directly to the actual StatisticsReport.
    for effect in ('Advective','Diffusive','Molecular'):
        names['TDC_AllTime_Target_'+effect+'_A_W']=names['TDC_AllTime_Target_A_'+effect]
        if options['inter_fuse']:
            names['TDC_AllTime_Target_'+effect+'_B_W']=names['TDC_AllTime_Target_A_'+effect]
    if options['inter_fuse']:
        for effect in ('MeanFlow','Resolved','Modeled'):
            names['TDC_AllTime_Target_'+effect+'_B_W']=names['TDC_AllTime_Target_'+effect+'_A_W']
    return names


def install(source,plan,options,replace_method):
    names=public_names(source,plan,options)
    entries='\n'.join(f'        PUBLIC_NAMES.put({json.dumps(k)},{json.dumps(v)});' for k,v in names.items())
    support=SUPPORT.replace('NAME_ENTRIES',entries)
    source=source[:-1]+support+'\n}'
    # Canonicalize at object boundaries; private keys remain stable inside the generator.
    source=source.replace('private CartesianCoordinateSystem normalFrame(String name,double x,double y,double z,double nx,double ny,boolean shared) {','private CartesianCoordinateSystem normalFrame(String name,double x,double y,double z,double nx,double ny,boolean shared) {\n        name=publicObjectName(name);')
    source=source.replace('find(lab.getLocalCoordinateSystemManager(),"TDC")','find(lab.getLocalCoordinateSystemManager(),"Mixing")').replace('root.setPresentationName("TDC")','root.setPresentationName("Mixing")')
    source=source.replace('private Object find(Object manager,String name){','private Object find(Object manager,String name){name=publicObjectName(name);')
    source=source.replace('private FieldFunction field(String name){','private FieldFunction field(String name){name=publicObjectName(name);')
    source=source.replace('private <T extends Report>T reportExact(String name,Class<T> type) {','private <T extends Report>T reportExact(String name,Class<T> type) {\n        name=publicObjectName(name);')
    source=source.replace('return P+name;\n    }\n    private boolean borrowRodArea','return publicObjectName(P+name);\n    }\n    private boolean borrowRodArea')
    source=source.replace('private ExpressionReport expression(String name,String definition,Dimensions units,boolean monitor) {','private ExpressionReport expression(String name,String definition,Dimensions units,boolean monitor) {\n        definition=publicDefinition(definition);')
    source=source.replace('private UserFieldFunction sharedFF(String name,String definition,Dimensions units,FieldFunctionTypeOption.Type type) {','private UserFieldFunction sharedFF(String name,String definition,Dimensions units,FieldFunctionTypeOption.Type type) {\n        definition=publicDefinition(definition);')
    source=source.replace('setPresentationName(P+name)','setPresentationName(publicObjectName(P+name))').replace('setFunctionName(P+name)','setFunctionName(publicObjectName(P+name))')
    source=source.replace('setPresentationName(P+"ReportSteps")','setPresentationName(publicObjectName(P+"ReportSteps"))')
    source=source.replace('monitor.setPresentationName(P+name+"_Monitor")','monitor.setPresentationName(publicObjectName(P+name)+"_Monitor")')
    source=source.replace('private LogicUpdateEvent averagingWindow(Simulation sim,PhysicalTimeMonitor clock,String name,String start,String stop) {','private LogicUpdateEvent averagingWindow(Simulation sim,PhysicalTimeMonitor clock,String name,String start,String stop) {\n        name=publicObjectName(name);')
    source=source.replace('private FieldMeanMonitor scheduledMean(Simulation sim,String name,FieldFunction field,List<? extends NamedObject> parts,LogicUpdateEvent event) {','private FieldMeanMonitor scheduledMean(Simulation sim,String name,FieldFunction field,List<? extends NamedObject> parts,LogicUpdateEvent event) {\n        name=publicObjectName(name);')
    source=source.replace('new LinkedHashSet<>(Arrays.asList(', 'canonicalSet(Arrays.asList(',1)
    source=source.replace('scalarMean("AllTime_"+signal.getPresentationName().substring(P.length()),signal,', 'scalarMean("AllTime_"+privateObjectName(signal.getKey()).substring(P.length()),signal.getValue(),')
    source=source.replace('for(Report signal:new ArrayList<>(sampled.values()))scalarMean(', 'for(Map.Entry<String,Report> signal:new ArrayList<>(sampled.entrySet()))scalarMean(')
    source=source.replace('scheduledReportMonitor(input.getPresentationName().substring(P.length()),window)', 'scheduledReportMonitor(privateObjectName(input.getPresentationName()).substring(P.length()),window)')
    source=source.replace('importantCurve(r.getPresentationName())','importantCurve(privateObjectName(r.getPresentationName()))')
    source=source.replace('private String tdcBucket(String name,boolean parameters) {','private String tdcBucket(String name,boolean parameters) {\n        name=privateObjectName(name);')
    source=source.replace('return "AllTime";', 'return "Results";')
    source=source.replace('return "SubCh_"+side+',f'return (side.equals("A")?"Sub{plan["a"]}":"Sub{plan["b"]}")+')
    source=source.replace('nativeFolder(roots,"TDC")','nativeFolder(roots,"Mixing")').replace('moveGroup(parent,"TDC",all)','moveGroup(parent,"Mixing",all)')
    source=source.replace('String key="AllTime";', 'String key="Fields";')
    return source


SUPPORT=r'''
    private static final Map<String,String> PUBLIC_NAMES=new LinkedHashMap<>();
    static {
NAME_ENTRIES
    }
    private static String publicObjectName(String name) {
        String result=PUBLIC_NAMES.get(name);if(result!=null)return result;
        if(name.endsWith("_Monitor"))return publicObjectName(name.substring(0,name.length()-8))+"_Monitor";
        if(name.endsWith("Monitor"))return publicObjectName(name.substring(0,name.length()-7))+"Monitor";
        return name;
    }
    private static String privateObjectName(String name) {
        for(Map.Entry<String,String> entry:PUBLIC_NAMES.entrySet())if(entry.getValue().equals(name))return entry.getKey();
        if(name.endsWith("_Monitor"))return privateObjectName(name.substring(0,name.length()-8))+"_Monitor";
        if(name.endsWith("Monitor"))return privateObjectName(name.substring(0,name.length()-7))+"Monitor";
        return name;
    }
    private static Set<String> canonicalSet(List<String> names) {
        Set<String> result=new LinkedHashSet<>();for(String name:names)result.add(publicObjectName(name));return result;
    }
    private static String publicDefinition(String definition) {
        java.util.regex.Matcher matcher=java.util.regex.Pattern.compile("\\$\\{([^}]+)\\}").matcher(definition);
        StringBuffer out=new StringBuffer();
        while(matcher.find()) {
            String name=matcher.group(1);
            if(name.endsWith("Report"))name=publicObjectName(name.substring(0,name.length()-6))+"Report";
            else name=publicObjectName(name);
            matcher.appendReplacement(out,java.util.regex.Matcher.quoteReplacement("${"+name+"}"));
        }
        matcher.appendTail(out);return out.toString();
    }
'''
