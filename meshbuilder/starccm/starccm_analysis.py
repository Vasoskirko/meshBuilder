"""Native STAR helpers for selected subchannel diagnostics and transient sampling."""
ANALYSIS_SUPPORT = r'''
    private void createShearForceReport(Simulation sim,String name,List<? extends NamedObject> parts,int[] counts) {
        ForceReport force=ownedReport(sim,name,ForceReport.class);
        force.getDirection().setComponentsAndUnits(0.0,0.0,1.0,sim.getUnitsManager().getObject(""));
        force.getForceOption().setSelected(ForceReportForceOption.Type.SHEAR);
        force.getParts().setQuery(null);force.getParts().setObjects(parts);
        registerReport(sim,force,counts);
    }
    private void exportHeight(Simulation sim, double length) {
        if (!Double.isFinite(length) || length<=0) throw new IllegalArgumentException("Invalid export height");
        GlobalParameterManager manager=sim.get(GlobalParameterManager.class);
        ScalarGlobalParameter height=findOwned(sim,manager,"ExportHeight",ScalarGlobalParameter.class);
        if (height==null) {
            height=(ScalarGlobalParameter)manager.createGlobalParameter(ScalarGlobalParameter.class,"Scalar");
            height.setPresentationName("ExportHeight"); own(sim,height);
        }
        height.setDimensions(Dimensions.Builder().length(1).build());
        height.getQuantity().setValueAndUnits(length,sim.getUnitsManager().getObject("m"));
    }
    private List<Boundary> rodBoundaries(Region region) {
        List<Boundary> result=new ArrayList<>();
        for (Boundary b : region.getBoundaryManager().getBoundaries())
            if (isPhysicalWall(b) && tagged(b,"meshBuilder.Role.Rod")) result.add(b);
        return result;
    }
    private boolean isPhysicalWall(Boundary boundary) {
        return !(boundary instanceof InterfaceBoundary) && boundary.getBoundaryType() instanceof WallBoundary;
    }
    private List<Boundary> shellBoundaries(Region region) {
        List<Boundary> result=new ArrayList<>();
        for (Boundary b : region.getBoundaryManager().getBoundaries())
            if (isPhysicalWall(b)
                    && (tagged(b,"meshBuilder.Role.Shell") || b.getPresentationName().matches("shell_[0-9]+_W[0-9]+")))
                result.add(b);
        return result;
    }
    private FieldFunction analysisField(Simulation sim, String key) {
        FieldFunction ff=sim.getFieldFunctionManager().getFunction(key);
        if (ff==null) throw new IllegalStateException("Missing solution field " + key);
        return ff;
    }
    private void scalarReport(Simulation sim, String kind, String name, List<? extends NamedObject> parts,
            FieldFunction field, int[] counts) {
        try {
            if (parts.isEmpty()) throw new IllegalStateException("No input parts");
            if (kind.equals("area")) {
                AreaAverageReport r=ownedReport(sim,name,AreaAverageReport.class);
                r.setFieldFunction(field); r.getParts().setQuery(null); r.getParts().setObjects(parts); registerReport(sim,r,counts);
            } else if (kind.equals("massflow")) {
                MassFlowAverageReport r=ownedReport(sim,name,MassFlowAverageReport.class);
                r.setFieldFunction(field); r.getParts().setQuery(null); r.getParts().setObjects(parts); registerReport(sim,r,counts);
            } else if (kind.equals("surface")) {
                SurfaceIntegralReport r=ownedReport(sim,name,SurfaceIntegralReport.class);
                r.setFieldFunction(field); r.getParts().setQuery(null); r.getParts().setObjects(parts); registerReport(sim,r,counts);
            } else if (kind.equals("volume")) {
                VolumeIntegralReport r=ownedReport(sim,name,VolumeIntegralReport.class);
                r.setFieldFunction(field); r.getParts().setQuery(null); r.getParts().setObjects(parts); registerReport(sim,r,counts);
            } else throw new IllegalArgumentException("Unknown report kind " + kind);
        } catch (Exception e) { warn(sim,"  [!] Report " + name + ": " + e.getMessage()); }
    }
    private void derivedReport(Simulation sim, String name, String expression, Dimensions dims, int[] counts) {
        try {
            java.util.regex.Matcher refs=java.util.regex.Pattern.compile("\\$\\{([^}]+)Report\\}").matcher(expression);
            while (refs.find()) if (findOwned(sim,sim.getReportManager(),refs.group(1),Report.class)==null)
                throw new IllegalStateException("Missing managed dependency " + refs.group(1));
            ExpressionReport r=ownedReport(sim,name,ExpressionReport.class);
            r.setDimensions(dims); r.setDefinition(expression); registerReport(sim,r,counts);
        } catch (Exception e) { warn(sim,"  [!] Report " + name + ": " + e.getMessage()); }
    }
    private String reportRef(String name) { return "${" + name + "Report}"; }
    private void createSubchannelAnalysis(Simulation sim,int number,List<? extends NamedObject> domain,
            List<? extends NamedObject> rods,List<? extends NamedObject> shell,List<? extends NamedObject> inlet,List<? extends NamedObject> outlet,
            NamedObject section,double length,List<String> choices,boolean thermal,boolean constantDensity,int[] counts) {
        createSubchannelAnalysisParts(sim,number,domain,rods,shell,inlet,outlet,section,length,choices,thermal,constantDensity,counts);
    }
    private void createSubchannelAnalysis(Simulation sim, int number, List<? extends NamedObject> domain,
            List<? extends NamedObject> rods, List<? extends NamedObject> shell, NamedObject inlet, NamedObject outlet, double length,
            List<String> choices, boolean thermal, boolean constantDensity, int[] counts) {
        createSubchannelAnalysis(sim,number,domain,rods,shell,inlet,outlet,null,length,choices,thermal,constantDensity,counts);
    }
    private void createSubchannelAnalysis(Simulation sim, int number, List<? extends NamedObject> domain,
            List<? extends NamedObject> rods, List<? extends NamedObject> shell, NamedObject inlet, NamedObject outlet, NamedObject geometrySection, double length,
            List<String> choices, boolean thermal, boolean constantDensity, int[] counts) {
        createSubchannelAnalysisParts(sim,number,domain,rods,shell,Collections.singletonList(inlet),Collections.singletonList(outlet),geometrySection,length,choices,thermal,constantDensity,counts);
    }
    private void createSubchannelAnalysisParts(Simulation sim,int number,List<? extends NamedObject> domain,
            List<? extends NamedObject> rods,List<? extends NamedObject> shell,List<? extends NamedObject> in,List<? extends NamedObject> out,
            NamedObject geometrySection,double length,List<String> choices,boolean thermal,boolean constantDensity,int[] counts) {
        String prefix=number==0?"All_":"Sub"+number+"_";
        // Geometry is invariant along this straight extrusion. Before initialization
        // a periodic InterfaceBoundary/its Threshold may have no usable field data.
        // Keep native interface sides for FLOW; use an interior cut for AREA only.
        List<? extends NamedObject> areaIn=geometrySection==null?in:Collections.singletonList(geometrySection);
        List<? extends NamedObject> areaOut=geometrySection==null?out:Collections.singletonList(geometrySection);
        Dimensions dimless=Dimensions.Builder().build(), len=Dimensions.Builder().length(1).build();
        Dimensions pressure=Dimensions.Builder().mass(1).length(-1).time(-2).build();
        FieldFunction one=getOrCreateFF(sim,"MB_One","1.0");
        // Geometry and hydraulic dependencies are explicit; no exported constant rho/mu is used.
        if(choices.contains("geometry") || choices.contains("hydraulics") || choices.contains("wall")) try {
            scalarReport(sim,"surface",prefix+"Area_In",areaIn,one,counts);
            scalarReport(sim,"volume",prefix+"Volume",domain,one,counts);
            exportHeight(sim,length);
            String wettedArea=null;
            if (!rods.isEmpty()) {
                scalarReport(sim,"surface",prefix+"RodArea",rods,one,counts);
                wettedArea=reportRef(prefix+"RodArea");
            }
            if (!shell.isEmpty()) {
                scalarReport(sim,"surface",prefix+"ShellArea",shell,one,counts);
                String shellArea=reportRef(prefix+"ShellArea");
                wettedArea=wettedArea==null ? shellArea : "("+wettedArea+" + "+shellArea+")";
            }
            if (wettedArea==null) throw new IllegalStateException("No physical wetted walls");
            derivedReport(sim,prefix+"WettedPerimeter",wettedArea+" / ${ExportHeight}",len,counts);
            derivedReport(sim,prefix+"HydraulicDiameter","4 * "+reportRef(prefix+"Area_In")+" / "+reportRef(prefix+"WettedPerimeter"),len,counts);
        } catch (Exception e) { warn(sim,"  [!] Subchannel geometry " + number + ": " + e.getMessage()); }
        if (choices.contains("hydraulics") || choices.contains("wall") || choices.contains("balance_mass") || choices.contains("balance_energy")) try {
            createMassFlowReport(sim,prefix+"MassFlow_In",in,counts);
            createMassFlowReport(sim,prefix+"MassFlow_Out",out,counts);
            if(choices.contains("hydraulics") || choices.contains("wall")) {
            if(!constantDensity) {
            scalarReport(sim,"area",prefix+"Density_In",in,analysisField(sim,"Density"),counts);
            scalarReport(sim,"area",prefix+"Viscosity_In",in,analysisField(sim,"DynamicViscosity"),counts);
            scalarReport(sim,"area",prefix+"Density_Out",out,analysisField(sim,"Density"),counts);
            scalarReport(sim,"area",prefix+"Viscosity_Out",out,analysisField(sim,"DynamicViscosity"),counts);
            }
            FieldFunction axial=analysisField(sim,"Velocity").getComponentFunction(2);
            scalarReport(sim,"area",prefix+"BulkAxialVelocity_In",in,axial,counts);
            scalarReport(sim,"area",prefix+"BulkAxialVelocity_Out",out,axial,counts);
            scalarReport(sim,"area",prefix+"Pressure_In",in,analysisField(sim,"Pressure"),counts);
            scalarReport(sim,"area",prefix+"Pressure_Out",out,analysisField(sim,"Pressure"),counts);
            derivedReport(sim,prefix+"PressureDrop",reportRef(prefix+"Pressure_In")+" - "+reportRef(prefix+"Pressure_Out"),pressure,counts);
            derivedReport(sim,prefix+"Reynolds_In","abs("+reportRef(prefix+"MassFlow_In")+") * "+reportRef(prefix+"HydraulicDiameter")+
                " / ("+reportRef(prefix+"Area_In")+" * "+(constantDensity?"${dynvis}":reportRef(prefix+"Viscosity_In"))+")",dimless,counts);
            derivedReport(sim,prefix+"Reynolds_Out","abs("+reportRef(prefix+"MassFlow_Out")+") * "+reportRef(prefix+"HydraulicDiameter")+
                " / ("+reportRef(prefix+"Area_In")+" * "+(constantDensity?"${dynvis}":reportRef(prefix+"Viscosity_Out"))+")",dimless,counts);
            UserFieldFunction localRe=getOrCreateFF(sim,"MB_Reynolds_Sub"+number,
                "${Density} * mag($$Velocity) * "+reportRef(prefix+"HydraulicDiameter")+" / ${DynamicViscosity}");
            localRe.setDimensions(dimless);
            derivedReport(sim,prefix+"DynamicPressure_In","0.5 * "+(constantDensity?"${rho}":reportRef(prefix+"Density_In"))+" * pow("+reportRef(prefix+"BulkAxialVelocity_In")+", 2)",pressure,counts);
            }
        } catch (Exception e) { warn(sim,"  [!] Subchannel hydraulics " + number + ": " + e.getMessage()); }
        if (choices.contains("wall") || choices.contains("hydraulics")) try {
            FieldFunction shear=analysisField(sim,"WallShearStress");
            if(choices.contains("wall"))scalarReport(sim,"area",prefix+"WallShearMean",rods,shear.getMagnitudeFunction(),counts);
            createShearForceReport(sim,prefix+"ShearForce_Wall",rods,counts);
            if(choices.contains("wall"))derivedReport(sim,prefix+"Cf_Wall","abs("+reportRef(prefix+"ShearForce_Wall")+") / ("+reportRef(prefix+"RodArea")+" * "+reportRef(prefix+"DynamicPressure_In")+")",dimless,counts);
            if(choices.contains("wall"))derivedReport(sim,prefix+"Darcy_Wall","4 * "+reportRef(prefix+"Cf_Wall"),dimless,counts);
            else derivedReport(sim,prefix+"Darcy_Wall","4 * abs("+reportRef(prefix+"ShearForce_Wall")+") / ("+reportRef(prefix+"RodArea")+" * "+reportRef(prefix+"DynamicPressure_In")+")",dimless,counts);
            if (!shell.isEmpty()) {
                if(choices.contains("wall"))scalarReport(sim,"area",prefix+"ShellShearMean",shell,shear.getMagnitudeFunction(),counts);
                createShearForceReport(sim,prefix+"ShearForce_Shell",shell,counts);
                if(choices.contains("wall"))derivedReport(sim,prefix+"Cf_Shell","abs("+reportRef(prefix+"ShearForce_Shell")+") / ("+reportRef(prefix+"ShellArea")+" * "+reportRef(prefix+"DynamicPressure_In")+")",dimless,counts);
                if(choices.contains("wall"))derivedReport(sim,prefix+"Darcy_Shell","4 * "+reportRef(prefix+"Cf_Shell"),dimless,counts);
                else derivedReport(sim,prefix+"Darcy_Shell","4 * abs("+reportRef(prefix+"ShearForce_Shell")+") / ("+reportRef(prefix+"ShellArea")+" * "+reportRef(prefix+"DynamicPressure_In")+")",dimless,counts);
            }
        } catch (Exception e) { warn(sim,"  [!] Subchannel wall friction " + number + ": " + e.getMessage()); }
        if ((choices.contains("thermal") || choices.contains("balance_energy")) && thermal) try {
            FieldFunction temperature=analysisField(sim,"Temperature");
            if(choices.contains("thermal")) {
            scalarReport(sim,"massflow",prefix+"BulkTemperature_In",in,temperature,counts);
            scalarReport(sim,"massflow",prefix+"BulkTemperature_Out",out,temperature,counts);
            }
            if(choices.contains("wall") && choices.contains("thermal")) {
                scalarReport(sim,"area",prefix+"WallTemperature",rods,temperature,counts);
                scalarReport(sim,"area",prefix+"WallHeatFluxMean",rods,analysisField(sim,"BoundaryHeatFlux"),counts);
            }
            if(choices.contains("thermal"))createHeatReport(sim,prefix+"RodHeatPower",rods,counts);
        } catch (Exception e) { warn(sim,"  [!] Subchannel thermal " + number + ": " + e.getMessage()); }
        if(choices.contains("balance_mass")) {
            derivedReport(sim,prefix+"Imbalance_MassFlow","100*abs("+reportRef(prefix+"MassFlow_In")+"+"+reportRef(prefix+"MassFlow_Out")+")/max(abs("+reportRef(prefix+"MassFlow_In")+"),1e-30)",dimless,counts);
        }
        if(choices.contains("balance_energy") && thermal) {
            createEnthalpyReport(sim,prefix+"TotalEnthalpy_In",in,counts);
            createEnthalpyReport(sim,prefix+"TotalEnthalpy_Out",out,counts);
            Dimensions power=Dimensions.Builder().mass(1).length(2).time(-3).build();
            derivedReport(sim,prefix+"EnergyFlow_In",reportRef(prefix+"MassFlow_In")+"*"+reportRef(prefix+"TotalEnthalpy_In"),power,counts);
            derivedReport(sim,prefix+"EnergyFlow_Out",reportRef(prefix+"MassFlow_Out")+"*"+reportRef(prefix+"TotalEnthalpy_Out"),power,counts);
            List<NamedObject> physicalWalls=new ArrayList<>(rods);physicalWalls.addAll(shell);
            String heatName=shell.isEmpty() && choices.contains("thermal")?prefix+"RodHeatPower":prefix+"WallHeatPower";
            if(!heatName.equals(prefix+"RodHeatPower"))createHeatReport(sim,heatName,physicalWalls,counts);
            scalarReport(sim,"volume",prefix+"VolumeSource",domain,analysisField(sim,"UserSpecifiedEnergySource"),counts);
            String residual="("+reportRef(prefix+"EnergyFlow_In")+"+"+reportRef(prefix+"EnergyFlow_Out")+"+"+reportRef(heatName)+"-"+reportRef(prefix+"VolumeSource")+")";
            derivedReport(sim,prefix+"EnergyFluxResidual",residual,power,counts);
            derivedReport(sim,prefix+"Imbalance_Energy","100*abs("+residual+")/max(max(abs("+reportRef(prefix+"EnergyFlow_In")+"),abs("+reportRef(prefix+"EnergyFlow_Out")+")),max(abs("+reportRef(heatName)+"),1e-30))",dimless,counts);
        }
        if (choices.contains("thermal") && !thermal) warn(sim,"  [!] Thermal reports require energy: Sub"+number);
    }
    private void createTimeMean(Simulation sim, List<? extends NamedObject> parts, String fieldName, int start) {
        String name="MB_TimeMean_"+fieldName;
        try {
            if (sim.getSolverManager().getSolver(ImplicitUnsteadySolver.class)==null)
                throw new IllegalStateException("Field means require an implicit unsteady solver");
            FieldFunction field;
            if(fieldName.matches("(Velocity|WallShearStress)_[ijk]")){int split=fieldName.lastIndexOf('_');field=analysisField(sim,fieldName.substring(0,split)).getComponentFunction("ijk".indexOf(fieldName.substring(split+1)));}
            else field=analysisField(sim,fieldName);
            FieldMeanMonitor monitor=findOwned(sim,sim.getMonitorManager(),name,FieldMeanMonitor.class);
            if (monitor!=null) {
                sim.println("  • Preserve accumulated field statistics: "+name.substring(3)); return;
            }
            PhysicalTimeMonitor clock=null;
            for (Object candidate : objects(sim.getMonitorManager()))
                if (candidate instanceof PhysicalTimeMonitor) { clock=(PhysicalTimeMonitor)candidate; break; }
            if (clock==null) throw new IllegalStateException("Physical time monitor unavailable");
            String eventName=name+"_Steps";
            FrequencyMonitorUpdateEvent event=findOwned(sim,sim.getUpdateEventManager(),eventName,FrequencyMonitorUpdateEvent.class);
            if (event==null) {
                event=sim.getUpdateEventManager().createUpdateEvent(FrequencyMonitorUpdateEvent.class);
                event.setPresentationName(eventName); own(sim,event);
            }
            event.setMonitor(clock); event.setSampleFrequency(1); event.setStartCount(start);
            monitor=sim.getMonitorManager().createMonitor(FieldMeanMonitor.class);
            monitor.setPresentationName(name); own(sim,monitor);
            monitor.setObjects(new ArrayList<NamedObject>(parts)); monitor.setFieldFunction(field);
            monitor.getStarUpdate().getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);
            monitor.getStarUpdate().getEventUpdateFrequency().setUpdateEvent(event);
            sim.println("  • Field mean "+name.substring(3)+": one sample per time step, constant dt required, start="+start);
        } catch (Exception e) { warn(sim,"  [!] Field mean " + name + ": " + e.getMessage()); }
    }
'''
