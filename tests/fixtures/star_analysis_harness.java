import java.util.*;
class CheckAnalysis {
// HELPERS
    List<String> warnings=new ArrayList<>();
    void warn(Simulation s,String message) { warnings.add(message); }
    Collection<?> objects(Object manager) { return ((Manager)manager).entries.values(); }
    boolean tagged(NamedObject o,String label) { return o instanceof Boundary && ((Boundary)o).roles.contains(label); }
    void own(Simulation s,NamedObject o) { o.owned=true; }
    <T extends NamedObject> T findOwned(Simulation s,Object manager,String name,Class<T> type) {
        NamedObject o=((Manager)manager).entries.get(name);
        if (o!=null && !o.owned) throw new IllegalStateException("user collision");
        return o==null ? null : type.cast(o);
    }
    <T extends Report> T ownedReport(Simulation s,String name,Class<T> type) {
        T r=findOwned(s,s.reports,name,type);
        if (r==null) { r=s.reports.create(type);r.name=name;r.owned=true;s.reports.entries.put(name,r); }
        return r;
    }
    UserFieldFunction getOrCreateFF(Simulation s,String name,String definition) {
        UserFieldFunction ff=findOwned(s,s.fields,name,UserFieldFunction.class);
        if (ff==null) { ff=new UserFieldFunction();ff.name=name;ff.owned=true;s.fields.entries.put(name,ff); }
        ff.definition=definition;return ff;
    }
    void registerReport(Simulation s,Report r,int[] counts) { counts[0]++; }
    void createMassFlowReport(Simulation s,String n,List<? extends NamedObject> p,int[] c) { ownedReport(s,n,Report.class).parts.setObjects(p);c[0]++; }
    void createHeatReport(Simulation s,String n,List<? extends NamedObject> p,int[] c) { ownedReport(s,n,Report.class).parts.setObjects(p);c[0]++; }
    void createEnthalpyReport(Simulation s,String n,List<? extends NamedObject> p,int[] c) { ownedReport(s,n,MassFlowAverageReport.class).parts.setObjects(p);c[0]++; }
    static class NamedObject {
        String name;boolean owned;
        void setPresentationName(String n) { name=n; }
    }
    static class Manager {
        Map<String,NamedObject> entries=new LinkedHashMap<>();
        <T extends NamedObject> T create(Class<T> type) {
            try { return type.getDeclaredConstructor().newInstance(); }
            catch(Exception e) { throw new IllegalStateException(e); }
        }
    }
    static class FieldFunction extends NamedObject {
        Map<Integer,FieldFunction> components=new HashMap<>();
        FieldFunction getComponentFunction(int i){return components.computeIfAbsent(i,k->{FieldFunction f=new FieldFunction();f.name=name+"_"+k;return f;});}
        FieldFunction getMagnitudeFunction(){return this;}
        String getFunctionName() { return name; }
    }
    static class UserFieldFunction extends FieldFunction {
        String definition;Dimensions dims;
        void setDimensions(Dimensions d) { dims=d; }
    }
    static class FieldManager extends Manager {
        FieldFunction getFunction(String name) { return (FieldFunction)entries.get(name); }
    }
    static class Dimensions {
        static Dimensions Builder() { return new Dimensions(); }
        Dimensions length(int v) { return this; } Dimensions mass(int v) { return this; }
        Dimensions time(int v) { return this; } Dimensions build() { return this; }
    }
    static class Quantity { double value;String units;void setValueAndUnits(double v,String u) { value=v;units=u; } }
    static class ScalarGlobalParameter extends NamedObject {
        Quantity quantity=new Quantity();void setDimensions(Dimensions d) {}
        Quantity getQuantity() { return quantity; }
    }
    static class GlobalParameterManager extends Manager {
        NamedObject createGlobalParameter(Class<ScalarGlobalParameter> c,String type) {
            ScalarGlobalParameter p=new ScalarGlobalParameter() {
                @Override void setPresentationName(String n) { super.setPresentationName(n);entries.put(n,this); }
            };return p;
        }
    }
    static class Parts { void setQuery(Object q) {} List<? extends NamedObject> parts;void setObjects(List<? extends NamedObject> p) { parts=p; } }
    static class Report extends NamedObject {
        Parts parts=new Parts(); FieldFunction field;Dimensions dims;String definition;
        Parts getParts() { return parts; } void setFieldFunction(FieldFunction f) { field=f; }
        void setDimensions(Dimensions d) { dims=d; } void setDefinition(String d) { definition=d; }
    }
    static class ExpressionReport extends Report {}
    static class ForceReportForceOption {
        enum Type { SHEAR }
        Type type;
        void setSelected(Type value) { type=value; }
    }
    static class ForceDirection {
        double x,y,z; String units;
        void setComponentsAndUnits(double a,double b,double c,String u) { x=a;y=b;z=c;units=u; }
    }
    static class ForceReport extends Report {
        ForceDirection direction=new ForceDirection();
        ForceReportForceOption option=new ForceReportForceOption();
        ForceDirection getDirection() { return direction; }
        ForceReportForceOption getForceOption() { return option; }
        double getReportMonitorValue() {
            return parts.parts.stream().mapToDouble(p -> ((Boundary)p).axialShearForce).sum()*direction.z;
        }
    }
    static class AreaAverageReport extends Report {}
    static class MassFlowAverageReport extends Report {}
    static class SurfaceIntegralReport extends Report { double getReportMonitorValue(){return parts.parts.size()==1 && parts.parts.get(0) instanceof PlaneSection ? ((PlaneSection)parts.parts.get(0)).area : Double.NaN;} }
    static class VolumeIntegralReport extends Report {}
    static class PlaneSection extends NamedObject { double area=2.615107506207965E-5; }
    static class WallBoundary {}
    static class Boundary extends NamedObject {
        Set<String> roles=new HashSet<>();
        Object type=new WallBoundary();
        double area,axialShearForce;
        Object getBoundaryType() { return type; }
        String getPresentationName() { return name; }
    }
    static class InterfaceBoundary extends Boundary {}
    static class BoundaryManager {
        List<Boundary> boundaries=new ArrayList<>();
        List<Boundary> getBoundaries() { return boundaries; }
    }
    static class Region extends NamedObject {
        BoundaryManager manager=new BoundaryManager();
        BoundaryManager getBoundaryManager() { return manager; }
    }
    static class StarUpdateModeOption {
        enum Type { EVENT } Type selected;void setSelected(Type t) { selected=t; }
    }
    static class EventUpdate { FrequencyMonitorUpdateEvent event; void setUpdateEvent(FrequencyMonitorUpdateEvent e) { event=e; } }
    static class StarUpdate {
        StarUpdateModeOption mode=new StarUpdateModeOption();EventUpdate event=new EventUpdate();
        StarUpdateModeOption getUpdateModeOption() { return mode; } EventUpdate getEventUpdateFrequency() { return event; }
    }
    static class FieldMeanMonitor extends NamedObject {
        FieldFunction field;List<NamedObject> parts;StarUpdate update=new StarUpdate();
        void setObjects(ArrayList<NamedObject> p) { parts=p; } void setFieldFunction(FieldFunction f) { field=f; }
        StarUpdate getStarUpdate() { return update; }
    }
    static class PhysicalTimeMonitor extends NamedObject {}
    static class FrequencyMonitorUpdateEvent extends NamedObject {
        PhysicalTimeMonitor monitor;int frequency,start;
        void setMonitor(PhysicalTimeMonitor m) { monitor=m; } void setSampleFrequency(int f) { frequency=f; } void setStartCount(int s) { start=s; }
    }
    static class MonitorManager extends Manager {
        FieldMeanMonitor createMonitor(Class<FieldMeanMonitor> c) {
            return new FieldMeanMonitor() {
                @Override void setPresentationName(String n) { super.setPresentationName(n);entries.put(n,this); }
            };
        }
    }
    static class EventManager extends Manager {
        FrequencyMonitorUpdateEvent createUpdateEvent(Class<FrequencyMonitorUpdateEvent> c) {
            return new FrequencyMonitorUpdateEvent() {
                @Override void setPresentationName(String n) { super.setPresentationName(n);entries.put(n,this); }
            };
        }
    }
    static class ImplicitUnsteadySolver {}
    static class SolverManager { boolean unsteady=true;Object getSolver(Class<ImplicitUnsteadySolver> c) { return unsteady?new Object():null; } }
    static class UnitsManager { String getObject(String s) { return s; } }
    static class Simulation {
        Manager reports=new Manager();FieldManager fields=new FieldManager();MonitorManager monitors=new MonitorManager();
        GlobalParameterManager parameters=new GlobalParameterManager();EventManager events=new EventManager();SolverManager solvers=new SolverManager();
        Manager getReportManager() { return reports; } FieldManager getFieldFunctionManager() { return fields; }
        MonitorManager getMonitorManager() { return monitors; } EventManager getUpdateEventManager() { return events; }
        SolverManager getSolverManager() { return solvers; } UnitsManager getUnitsManager() { return new UnitsManager(); }
        <T> T get(Class<T> c) { return c.cast(parameters); } void println(String s) {}
    }
    static void require(boolean condition,String message) { if(!condition) throw new AssertionError(message); }
    static Report report(Simulation s,String name) { return (Report)s.reports.entries.get(name); }
    static double wallArea(Report report) {
        return report.parts.parts.stream().mapToDouble(part -> ((Boundary)part).area).sum();
    }
    void checkWettedWalls(Simulation s, List<String> options, int[] counts) {
        double length=.05;
        PlaneSection section=new PlaneSection();
        section.area=.00004;
        Boundary rod=new Boundary();
        rod.name="rod_R1"; rod.area=.0008; rod.roles.add("meshBuilder.Role.Rod");
        Boundary legacyShell=new Boundary();
        legacyShell.name="shell_1_W0"; legacyShell.area=.0004;
        Boundary renamedShell=new Boundary();
        renamedShell.name="renamed"; renamedShell.area=.0003;
        renamedShell.roles.add("meshBuilder.Role.Shell");
        Boundary symmetry=new Boundary();
        symmetry.name="shell_1_W1"; symmetry.type=new Object(); symmetry.roles.add("meshBuilder.Role.Rod");
        Boundary side=new Boundary();
        side.name="Side_s1_E2";
        Boundary periodic=new InterfaceBoundary(), internal=new InterfaceBoundary();
        periodic.name="shell_1_W2"; internal.name="shell_1_W3"; internal.roles.add("meshBuilder.Role.Rod");
        for (int number=1; number<=3; number++) {
            Region source=new Region();
            source.manager.boundaries.addAll(List.of(rod,symmetry,side,periodic,internal));
            if (number>=2) source.manager.boundaries.add(legacyShell);
            if (number==3) source.manager.boundaries.add(renamedShell);
            List<Boundary> shell=shellBoundaries(source);
            List<Boundary> expectedShell=number==1 ? List.of() : number==2 ? List.of(legacyShell) : List.of(legacyShell,renamedShell);
            require(shell.equals(expectedShell),"incorrect shell scope for source "+number);
            List<Boundary> rods=rodBoundaries(source);
            require(rods.equals(List.of(rod)),"incorrect rod scope");
            createSubchannelAnalysis(s,number,List.of(source),rods,shell,section,section,length,options,true,true,counts);
            String prefix="Sub"+number+"_";
            String rodRef=reportRef(prefix+"RodArea");
            String area=number==1 ? rodRef : "("+rodRef+" + "+reportRef(prefix+"ShellArea")+")";
            require(report(s,prefix+"WettedPerimeter").definition.equals(area+" / ${ExportHeight}"),"wetted area dependencies");
            require(report(s,prefix+"HydraulicDiameter").definition.equals("4 * "+reportRef(prefix+"Area_In")+" / "+reportRef(prefix+"WettedPerimeter")),"diameter dependencies");
            Report shellArea=report(s,prefix+"ShellArea");
            require(number==1 ? shellArea==null : shellArea.parts.parts.equals(expectedShell),"shell area scope");
            double perimeter=(wallArea(report(s,prefix+"RodArea"))+(shellArea==null ? 0 : wallArea(shellArea)))/length;
            double diameter=4*((SurfaceIntegralReport)report(s,prefix+"Area_In")).getReportMonitorValue()/perimeter;
            double expectedPerimeter=.016+new double[]{0,.008,.014}[number-1];
            require(Math.abs(perimeter-expectedPerimeter)<1e-12 && Math.abs(diameter-4*.00004/expectedPerimeter)<1e-12,"Pwet or Dh");
            for (String name:List.of("RodArea","WallShearMean","WallTemperature","WallHeatFluxMean","RodHeatPower"))
                require(report(s,prefix+name).parts.parts.equals(List.of(rod)),name+" changed rod scope");
            Report shellShear=report(s,prefix+"ShellShearMean");
            require(number==1 ? shellShear==null : shellShear.parts.parts.equals(expectedShell),"shell shear scope");
            ForceReport force=(ForceReport)report(s,prefix+"ShearForce_Wall");
            require(force.parts.parts.equals(rods),"rod Force scope");
            require(force.option.type==ForceReportForceOption.Type.SHEAR && force.direction.x==0 && force.direction.y==0 && force.direction.z==1 && force.direction.units.equals(""),"recorded Force API/orientation");
            require(report(s,prefix+"Cf_Wall").definition.equals("abs("+reportRef(prefix+"ShearForce_Wall")+") / ("+reportRef(prefix+"RodArea")+" * "+reportRef(prefix+"DynamicPressure_In")+")"),"force-based Cf definition");
            ForceReport shellForce=(ForceReport)report(s,prefix+"ShearForce_Shell");
            require(number==1 ? shellForce==null : shellForce.parts.parts.equals(expectedShell),"shell Force scope");
            for (String end:List.of("In","Out"))
                require(report(s,prefix+"Reynolds_"+end).definition.contains(reportRef(prefix+"HydraulicDiameter")),"Re dependency");
            require(((UserFieldFunction)s.fields.entries.get("MB_Reynolds_Sub"+number)).definition.contains(reportRef(prefix+"HydraulicDiameter")),"local Re dependency");
        }
    }
    public static void main(String[] args) {
        CheckAnalysis c=new CheckAnalysis();Simulation s=new Simulation();
        for(String key:List.of("Density","DynamicViscosity","Pressure","Temperature","BoundaryHeatFlux","WallShearStress","Velocity","UserSpecifiedEnergySource","TotalEnthalpy")) {
            FieldFunction field=new FieldFunction();field.name=key;s.fields.entries.put(key,field);
        }
        PlaneSection in=new PlaneSection(),out=new PlaneSection();Region region=new Region();Boundary wall=new Boundary();
        List<String> options=List.of("geometry","hydraulics","wall","thermal");int[] counts={0,0};
        c.createSubchannelAnalysis(s,2,List.of(region),List.of(wall),List.of(),in,out,.05,options,true,true,counts);
        require(c.warnings.isEmpty(),c.warnings.toString());
        require(s.reports.entries.get("Sub2_Volume") instanceof VolumeIntegralReport,"volume report type");
        require(((Report)s.reports.entries.get("Sub2_RodArea")).parts.parts.equals(List.of(wall)),"source wall scope");
        require(report(s,"Sub2_Density_In")==null && report(s,"Sub2_Viscosity_In")==null,"constant properties must use parameters");
        Report temp=(Report)s.reports.entries.get("Sub2_BulkTemperature_In");
        require(temp instanceof MassFlowAverageReport && temp.field==s.fields.getFunction("Temperature"),"bulk temperature weighting");
        String re=((Report)s.reports.entries.get("Sub2_Reynolds_In")).definition;
        require(re.equals("abs(${Sub2_MassFlow_InReport}) * ${Sub2_HydraulicDiameterReport} / (${Sub2_Area_InReport} * ${dynvis})"),re);
        require(report(s,"Sub2_BulkSpeed_In")==null && report(s,"Sub2_BulkSpeed_Out")==null,"duplicate bulk speeds generated");
        require(report(s,"Sub2_BulkAxialVelocity_In").field==s.fields.getFunction("Velocity").getComponentFunction(2),"signed axial velocity lost");
        require(report(s,"Sub2_Reynolds_Out").definition.contains("${Sub2_Area_InReport}"),"outlet Re must use the single extrusion area");
        Simulation iapws=new Simulation();
        iapws.fields.entries.putAll(s.fields.entries);
        c.createSubchannelAnalysis(iapws,2,List.of(region),List.of(wall),List.of(),in,out,.05,options,true,false,counts);
        require(report(iapws,"Sub2_BulkSpeed_In")==null,"constant-density report generated for IAPWS");
        require(report(iapws,"Sub2_Reynolds_In").definition.contains("${Sub2_Viscosity_InReport}"),"IAPWS must use measured viscosity");
        require(report(iapws,"Sub2_Viscosity_In").field==iapws.fields.getFunction("DynamicViscosity"),"IAPWS viscosity must be local");
        int n=s.reports.entries.size();
        c.createSubchannelAnalysis(s,2,List.of(region),List.of(wall),List.of(),in,out,.05,options,true,true,counts);
        require(s.reports.entries.size()==n,"duplicate reports on rerun");
        // Reproduce unavailable pre-initialization periodic surfaces. AREA must
        // use a regular interior cut, but solution/flow reports keep the sides.
        Boundary periodicIn=new Boundary(),periodicOut=new Boundary();PlaneSection geometry=new PlaneSection();
        Report priorArea=(Report)s.reports.entries.get("Sub2_Area_In");
        c.createSubchannelAnalysis(s,2,List.of(region),List.of(wall),List.of(),periodicIn,periodicOut,geometry,.05,options,true,true,counts);
        SurfaceIntegralReport areaIn=(SurfaceIntegralReport)s.reports.entries.get("Sub2_Area_In");
        require(!s.reports.entries.containsKey("Sub2_Area_Out"),"duplicate extrusion area generated");
        require(areaIn==priorArea && s.reports.entries.size()==n,"area report type/identity changed");
        require(Double.isFinite(areaIn.getReportMonitorValue()) && areaIn.getReportMonitorValue()==geometry.area,"static area unavailable");
        require(areaIn.parts.parts.equals(List.of(geometry)),"area still uses periodic sides");
        require(((Report)s.reports.entries.get("Sub2_BulkAxialVelocity_In")).parts.parts.equals(List.of(periodicIn)),"flow no longer uses interface side");
        SurfaceIntegralReport unavailable=new SurfaceIntegralReport();unavailable.parts.setObjects(List.of(periodicIn));
        require(Double.isNaN(unavailable.getReportMonitorValue()),"test did not reproduce unavailable periodic area");
        ScalarGlobalParameter height=(ScalarGlobalParameter)s.parameters.entries.get("ExportHeight");
        require(height.quantity.value==.05 && height.quantity.units.equals("m"),"height must carry SI units");
        c.derivedReport(s,"MissingDependency","${DoesNotExistReport}",Dimensions.Builder(),counts);
        require(!s.reports.entries.containsKey("MissingDependency"),"invalid expression dependency accepted");
        PhysicalTimeMonitor clock=new PhysicalTimeMonitor();s.monitors.entries.put("clock",clock);
        c.createTimeMean(s,List.of(region),"Velocity",25);
        FieldMeanMonitor mean=(FieldMeanMonitor)s.monitors.entries.get("MB_TimeMean_Velocity");
        require(mean!=null && mean.field==s.fields.getFunction("Velocity") && mean.parts.equals(List.of(region)),"mean source");
        FrequencyMonitorUpdateEvent event=mean.update.event.event;
        require(event.monitor==clock && event.frequency==1 && event.start==25,"time step scheduling");
        c.createTimeMean(s,List.of(region),"Velocity",100);
        require(s.monitors.entries.get("MB_TimeMean_Velocity")==mean && event.start==25,"rerun changed existing statistics");
        require(s.events.entries.size()==1,"duplicate events");
        s.solvers.unsteady=false;c.createTimeMean(s,List.of(region),"Pressure",1);
        require(!s.monitors.entries.containsKey("MB_TimeMean_Pressure"),"mean created for steady solver");
        Simulation wetted=new Simulation();
        wetted.fields.entries.putAll(s.fields.entries);
        c.checkWettedWalls(wetted,options,counts);
        // Net axial force must cancel opposed shear contributions, unlike mag(tau).
        Boundary first=new Boundary(),second=new Boundary();
        first.axialShearForce=3.;second.axialShearForce=-1.;
        c.createShearForceReport(s,"ForceCheck",List.of(first,second),counts);
        ForceReport axialForce=(ForceReport)report(s,"ForceCheck");
        require(axialForce.getReportMonitorValue()==2.,"opposed axial forces not summed before absolute value");
        double rho=1000.,speed=2.,area=.01;
        double darcy=4*Math.abs(axialForce.getReportMonitorValue())/(area*.5*rho*speed*speed);
        require(Math.abs(darcy-.4)<1e-14,"Darcy normalization / factor four");
        first.axialShearForce=-3.;second.axialShearForce=1.;
        require(axialForce.getReportMonitorValue()==-2.,"signed force lost");
        Simulation energyBalance=new Simulation();energyBalance.fields.entries.putAll(s.fields.entries);
        c.createSubchannelAnalysis(energyBalance,0,List.of(region),List.of(wall),List.of(),List.of(in,new PlaneSection()),List.of(out),null,.05,List.of("balance_mass","balance_energy"),true,true,counts);
        require(report(energyBalance,"All_MassFlow_In").parts.parts.size()==2,"whole model lost an inlet");
        require(report(energyBalance,"All_Area_In")==null && report(energyBalance,"All_BulkTemperature_In")==null && report(energyBalance,"All_DynamicPressure_In")==null,"balance-only generated unnecessary reports");
        require(report(energyBalance,"All_VolumeSource") instanceof VolumeIntegralReport && report(energyBalance,"All_VolumeSource").field==energyBalance.fields.getFunction("UserSpecifiedEnergySource"),"balance source is not measured");
        System.out.println("BALANCE="+report(energyBalance,"All_EnergyFluxResidual").definition);
        // Failure of one field must not claim a valid Reynolds report.
        Simulation missing=new Simulation();missing.fields.entries.putAll(s.fields.entries);missing.fields.entries.remove("DynamicViscosity");
        c.createSubchannelAnalysis(missing,1,List.of(region),List.of(wall),List.of(),in,out,.05,List.of("hydraulics"),false,false,counts);
        require(!missing.reports.entries.containsKey("Sub1_Reynolds_In"),"Re created with missing viscosity");
    }
}
