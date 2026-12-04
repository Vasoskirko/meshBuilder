"""Shared purpose-based folders for the current import and mixing macros."""
RULES=r'''
    private String purposeFolder(String name,String category) {
        if(category.equals("Parameters")) {
            if(Arrays.asList("TimeStep","timeStep","N_prolet_start","N_prolet_stat","t_prolet","t_statistic","t_end").contains(name))return "Time";
            if(Arrays.asList("rho","dynvis","kinvis","Cp","lambda","Pr").contains(name))return "Properties";
            if(Arrays.asList("P_ref","T_ref").contains(name))return "Reference";
            if(Arrays.asList("P_init","T_init","U_init").contains(name))return "Initial";
            if(name.matches("S_in_Sub[0-9]+")||Arrays.asList("P_wet","S_in","D_hyd","P_wet_Mesh","S_in_Mesh","D_hyd_Mesh","ExportHeight","MB_ExportHeight").contains(name))return "Geometry";
            if(Arrays.asList("y_plus_target","h1_wall").contains(name))return "Quality";
            return "Flow";
        }
        if(name.endsWith("_Monitor"))name=name.substring(0,name.length()-8);
        else if(name.endsWith("Monitor"))name=name.substring(0,name.length()-7);
        if(name.startsWith("Mean_AllTime_"))name="Mean_"+name.substring(13);
        if(name.startsWith("Mean_"))return "MeanFields/"+(name.contains("Temperature")||name.contains("Enthalpy")||name.contains("HeatFlux")?"Thermal":"Flow");
        if((category.equals("Parts")||category.equals("DerivedParts"))) {
            if(name.contains("Gap_"))return "Gaps";
            if(name.contains("Probe")||name.contains("Point"))return "Probes";
            if(name.contains("Section")||name.contains("InletSide")||name.contains("OutletSide"))return "Sections";
            if(name.startsWith("Subchannel_")||name.startsWith("TDC_Sub"))return "Subchannels";
            return "Geometry";
        }
        if(name.startsWith("Quality_")||name.startsWith("Bad")||Arrays.asList("CellQuality","FaceValidity","VolumeChange","SkewnessAngle").contains(name))return "Quality";
        if(name.contains("CFL")||name.contains("Courant")||name.startsWith("Residual"))return "Numerics";
        if(name.contains("Imbalance")||name.contains("Balance")||name.contains("EnergyFluxResidual")||name.startsWith("Energy_Flow_")||name.contains("EnergyFlow_")||name.endsWith("_VolumeSource")||name.equals("EnergyFluxMismatch"))return "Balances";
        if(name.contains("Mask")||Arrays.asList("One","GeometryOne","X","Y","Z","ZFraction").contains(name))return "Geometry";
        if(name.contains("Area")||name.contains("Volume")||name.contains("Perimeter")||name.contains("Wetted")||name.contains("Hydraulic")||name.contains("Centroid"))return "Geometry";
        if(name.contains("Temperature")||name.contains("Heat")||name.contains("Enthalpy")||name.matches("q[1-9][0-9]*"))return "Thermal";
        if(name.contains("Gap_")||name.contains("_Gap_"))return "Gaps";
        return "Flow";
    }
'''

TREE=r'''
    private void placePurposeFolders(Object groups,Map<String,List<NamedObject>> paths) throws Exception {
        Map<String,Map<String,List<NamedObject>>> branches=new TreeMap<>();
        for(Map.Entry<String,List<NamedObject>> entry:paths.entrySet()) {
            String[] path=entry.getKey().split("/",2);String rest=path.length==1?"":path[1];
            branches.computeIfAbsent(path[0],k->new TreeMap<>()).computeIfAbsent(rest,k->new ArrayList<>()).addAll(entry.getValue());
        }
        for(Map.Entry<String,Map<String,List<NamedObject>>> branch:branches.entrySet()) {
            List<NamedObject> all=new ArrayList<>();for(List<NamedObject> row:branch.getValue().values())all.addAll(row);
            putPurposeFolder(groups,branch.getKey(),all);
            Object folder=purposeFolderObject(groups,branch.getKey());
            Map<String,List<NamedObject>> children=new TreeMap<>(branch.getValue());children.remove("");
            if(!children.isEmpty())placePurposeFolders(folder.getClass().getMethod("getGroupsManager").invoke(folder),children);
        }
    }
'''


def import_groups(source):
    """Leave the legacy exporter alone; the unified exporter uses the new layout."""
    start=source.index('    private String managedBucket(')
    end=source.index('    private void nativeGroupObjects(',start)
    source=source[:start]+RULES+'''    private String managedBucket(NamedObject object,String category) {
        String name=object.getPresentationName();
        if(category.equals("Monitors"))try {
            Object report=object.getClass().getMethod("getReport").invoke(object);
            if(report instanceof NamedObject)name=((NamedObject)report).getPresentationName();
        }catch(ReflectiveOperationException otherMonitor){/* Field means use their own name. */}
        return purposeFolder(name,category);
    }
'''+source[end:]
    start=source.index('    private void groupManaged(')
    return source[:start]+r'''
    private void putPurposeFolder(Object groups,String name,List<NamedObject> members) throws Exception {nativeGroupObjects(groups,name,members);}
    private Object purposeFolderObject(Object groups,String name) throws Exception {return managedRootGroup(groups,name);}
    private void groupManaged(Simulation sim,Object manager,String category) {
        if(category.equals("UpdateEvents"))return;
        Set<String> meanOutputs=new HashSet<>();
        if(category.equals("FieldFunctions"))for(Object monitor:objects(sim.getMonitorManager()))
            if(monitor instanceof FieldMeanMonitor && tagged((NamedObject)monitor,OWNER))meanOutputs.add(((NamedObject)monitor).getPresentationName()+"Monitor");
        Map<String,List<NamedObject>> paths=new TreeMap<>();
        for(Object candidate:objects(manager))if(candidate instanceof NamedObject) {
            NamedObject object=(NamedObject)candidate;
            boolean meanOutput=object instanceof FieldFunction && !(object instanceof UserFieldFunction) && meanOutputs.contains(((FieldFunction)object).getFunctionName());
            if(!tagged(object,OWNER)&&!meanOutput)continue;
            String folder=meanOutput?purposeFolder(((FieldFunction)object).getFunctionName(),category):managedBucket(object,category);
            paths.computeIfAbsent(folder,k->new ArrayList<>()).add(object);
        }
        try {if(!paths.isEmpty())placePurposeFolders(manager.getClass().getMethod("getGroupsManager").invoke(manager),paths);}
        catch(Exception e){warn(sim,"  [!] Grouping "+category+": "+e.getMessage());}
    }
'''+TREE


MIXING=r'''
    private String mixingFolder(String name,String category) {
        // Public names, including generated output functions, determine placement.
        if(name.endsWith("_Monitor"))name=name.substring(0,name.length()-8);
        else if(name.endsWith("Monitor"))name=name.substring(0,name.length()-7);
        String pair="PAIR";
        if(name.startsWith("Mean_"))return purposeFolder(name,category);
        if(name.equals("Volume_All")||name.contains("ControlVolume")||name.contains("HeatArea"))return "Geometry";
        if(name.contains("CFL"))return "Numerics";
        String root="Mixing/"+pair+"/";
        if(name.startsWith("Side_"))return root+"OtherSides";
        if(name.startsWith(pair+"_")) {
            String quantity=name.substring(pair.length()+1);
            if(quantity.contains("Coefficient"))return root+"Coefficients";
            if(quantity.startsWith("MeanEnergyDensity")||quantity.startsWith("MeanNormalVelocity"))return root+"MeanFields";
            if(quantity.contains("DeltaT"))return root+"Temperatures";
            if(quantity.contains("MassFlow")||quantity.contains("MassFlux")||quantity.contains("NormalVelocity"))return root+"Crossflow";
            if(quantity.contains("Balance")||quantity.contains("Closure"))return root+"Balances";
            return root+"HeatTransfer";
        }
        if(name.startsWith("Sub")) {
            if(name.contains("BulkTemperature"))return root+"Temperatures";
            return root+"Balances";
        }
        if(name.equals("ReferenceMassFlux"))return root+"Crossflow";
        if(name.equals("ThermalEnergyDensity")||name.equals("AxialThermalFlux")||name.equals("AxialMassFlux"))return root+"Balances";
        if(name.endsWith("_NormalFrame"))return root+"OtherSides";
        return purposeFolder(name,category);
    }
    private void putPurposeFolder(Object groups,String name,List<NamedObject> members) throws Exception {moveGroup(nativeFolder(groups,name),name,members);}
    private Object purposeFolderObject(Object groups,String name) {return nativeFolder(groups,name);}
'''


def install_native(source,plan,replace_method):
    source=replace_method(source,'tdcBucket','')
    source=replace_method(source,'groupNativeMeans','')
    source=source.replace('groupManaged();groupNativeMeans();','groupManaged();')
    source=replace_method(source,'groupManager',r'''    private void groupManager(Object manager,boolean parameters) {
        String category=parameters?"Parameters":manager==sim.getPartManager()?"Parts":manager==sim.getFieldFunctionManager()?"FieldFunctions":manager==sim.getMonitorManager()?"Monitors":"Reports";
        Set<String> meanOutputs=new HashSet<>();
        if(category.equals("FieldFunctions"))for(Object monitor:objects(sim.getMonitorManager()))
            if(monitor instanceof FieldMeanMonitor && tagged((NamedObject)monitor,OWNER))meanOutputs.add(((NamedObject)monitor).getPresentationName()+"Monitor");
        Map<String,List<NamedObject>> paths=new TreeMap<>();
        for(Object candidate:objects(manager))if(candidate instanceof NamedObject) {
            NamedObject object=(NamedObject)candidate;
            boolean meanOutput=object instanceof FieldFunction && !(object instanceof UserFieldFunction) && meanOutputs.contains(((FieldFunction)object).getFunctionName());
            if(!tagged(object,OWNER)&&!meanOutput)continue;
            String name=meanOutput?((FieldFunction)object).getFunctionName():object.getPresentationName();
            paths.computeIfAbsent(mixingFolder(name,category),k->new ArrayList<>()).add(object);
        }
        try {if(!paths.isEmpty())placePurposeFolders(call(manager,"getGroupsManager"),paths);}
        catch(Exception e){sim.println("[meshBuilder] Grouping "+category+": "+e.getMessage());}
    }''')
    source=replace_method(source,'groupManaged',r'''    private void groupManaged() {
        Object parameters=sim.get(GlobalParameterManager.class);
        for(Object manager:new Object[]{sim.getReportManager(),sim.getMonitorManager(),sim.getFieldFunctionManager(),parameters,sim.getPartManager(),sim.getPlotManager()})
            groupManager(manager,manager==parameters);
    }''')
    # The explicit registry and in-memory aliases make these per-object tags redundant.
    source=source.replace('sampled.put(r.getPresentationName(),r);mark(r,OWNER+".Sample");','sampled.put(r.getPresentationName(),r);')
    source=replace_method(source,'clearGeometryAliases','    private void clearGeometryAliases() {geometryAliases.clear();}')
    source=replace_method(source,'reportName',r'''    private String reportName(String name) {
        Report alias=geometryAliases.get(name);return alias==null?publicReportName(name):alias.getPresentationName();
    }''')
    source=source.replace('mark(r,OWNER+".GeometryAlias."+name);','').replace('mark((NamedObject)report,OWNER+".GeometryAlias."+alias);','')
    source=replace_method(source,'geometrySignature','')
    source=source.replace('"meshBuilder.Managed"','"meshBuilder.Setup"').replace('"meshBuilder.TDC.unified.v4"','"meshBuilder.Mixing"')
    source=source.replace('        groupManaged();','        tagTrackingObjects();groupManaged();')
    source=source.replace('        preflightGeometry();','        requireCurrentMixingTags();preflightGeometry();')
    return source[:-1]+RULES+MIXING.replace('PAIR',f'Gap_Sub{plan["a"]}_Sub{plan["b"]}')+TREE+TRACKING+r'''
    private void requireCurrentMixingTags() {
        for(Object region:objects(sim.getRegionManager()))if(region instanceof Region && tagged((NamedObject)region,"meshBuilder.Managed"))
            throw new IllegalStateException("Legacy setup tag scheme: use a new simulation. Existing mesh was retained.");
        for(Object event:objects(sim.getUpdateEventManager()))if(event instanceof NamedObject && tagged((NamedObject)event,"meshBuilder.TDC.unified.v4"))
            throw new IllegalStateException("Legacy mixing tag scheme: use a new simulation. Existing statistics were retained.");
    }
    private void tagTrackingObjects() {
        for(Object manager:new Object[]{sim.getReportManager(),sim.getMonitorManager()})for(Object candidate:objects(manager))
            if(candidate instanceof NamedObject && tagged((NamedObject)candidate,OWNER)) {
                NamedObject object=(NamedObject)candidate;String name=object.getPresentationName();
                if(object instanceof ReportMonitor)name=((ReportMonitor)object).getReport().getPresentationName();
                String label=trackingTag(name);if(!label.isEmpty())mark(object,label);
            }
    }
}
'''

TRACKING=r'''
    private String trackingTag(String name) {
        if(name.contains("Imbalance")||name.contains("EnergyFluxResidual")||name.equals("EnergyFluxMismatch")||name.contains("BalancePower")||name.contains("BalanceDifference")||name.contains("ClosureResidual"))return "meshBuilder.Track.Balance";
        if(name.endsWith("Coefficient")||name.endsWith("CoefficientDefined")||name.contains("PressureDrop")||name.contains("Darcy")||name.endsWith("HeatPower")||name.matches("Heat_Flux_.*_Total"))return "meshBuilder.Track.Result";
        return "";
    }
'''


def install_setup_tags(source):
    source=source.replace('"meshBuilder.Managed"','"meshBuilder.Setup"')
    for suffix in ('Mesh.','Source.','Role.','HeatInput.'):
        source=source.replace('"meshBuilder.'+suffix,'"meshBuilder.Setup.'+suffix)
    source=source.replace('        Simulation sim = getActiveSimulation();', '        Simulation sim = getActiveSimulation();\n        requireCurrentSetupTags(sim);')
    # One configuration fingerprint replaces marker + fingerprint tags.
    source=source.replace('tagged((NamedObject)e,OWNER+".NativeGeneralSchedule")', 'tagged((NamedObject)e,OWNER) && ((NamedObject)e).getPresentationName().equals("Mean_AllTime")')
    import re
    source=re.sub(r'mark\(sim,window_AllTime,OWNER\+"\.NativeGeneralSchedule"\);','',source)
    source=source.replace('.NativeGeneralHash.','.StatisticsConfig.')
    source=source.replace('        writeSummary(sim,', '        tagTrackingObjects(sim);\n        writeSummary(sim,',1)
    # Summary can be disabled; tag creation must not depend on writing a summary.
    if '        tagTrackingObjects(sim);' not in source:
        marker='        sim.println("Контроль качества отключён настройками экспорта.");'
        # Insert at the end of execute, before the first helper declaration.
        end=source.index('\n    }',source.index('public void execute()'))
        source=source[:end]+'\n        tagTrackingObjects(sim);'+source[end:]
    return source[:-2]+TRACKING+r'''
    private void requireCurrentSetupTags(Simulation sim) {
        for(Region region:sim.getRegionManager().getRegions())for(Tag label:tags(region))
            if(label.getPresentationName().startsWith("meshBuilder.Mesh."))
                throw new IllegalStateException("Legacy meshBuilder tag scheme: use a new simulation. Existing mesh was retained.");
    }
    private void tagTrackingObjects(Simulation sim) {
        for(Object manager:new Object[]{sim.getReportManager(),sim.getMonitorManager()})for(Object candidate:objects(manager))
            if(candidate instanceof NamedObject && tagged((NamedObject)candidate,OWNER)) {
                NamedObject object=(NamedObject)candidate;String name=object.getPresentationName();
                if(object instanceof ReportMonitor)name=((ReportMonitor)object).getReport().getPresentationName();
                String label=trackingTag(name);if(!label.isEmpty())mark(sim,object,label);
            }
    }
}
'''
