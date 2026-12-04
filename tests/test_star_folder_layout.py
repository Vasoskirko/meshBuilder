"""Native folder movement, consistent purpose rules and diagnostic tags."""
import subprocess,tempfile,unittest
from pathlib import Path
from meshbuilder.starccm.starccm_folder_layout import import_groups,RULES,TREE,MIXING,TRACKING
from meshbuilder.starccm.starccm_group_support import GROUP_SUPPORT


class FolderLayoutTests(unittest.TestCase):
    def run_java(self,helpers,body,extra=''):
        import test_tmc_hybrid as jt
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; contracts are not Siemens SDK')
        source=Path('tests/fixtures/star_group_harness.java').read_text()
        source=source[:source.index('    public static void main(')]+body+'\n}'
        source=source.replace('// HELPERS',helpers)
        source=source.replace('public static class Simulation {List<String> warnings=new ArrayList<>();}',r'''
    public static class FieldFunction extends NamedObject {FieldFunction(String n){super(n);}public String getFunctionName(){return name;}}
    public static class UserFieldFunction extends FieldFunction {UserFieldFunction(String n){super(n);}}
    public static class FieldMeanMonitor extends NamedObject {FieldMeanMonitor(String n){super(n);}}
    public static class ReportMonitor extends NamedObject {NamedObject report;ReportMonitor(String n,NamedObject r){super(n);report=r;}public NamedObject getReport(){return report;}}
    public static class Simulation {List<String> warnings=new ArrayList<>();Manager monitors=new Manager();public Manager getMonitorManager(){return monitors;}}
''')
        source=source.replace('    static void require(',extra+'\n    static void require(')
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckGroups.java';path.write_text(source)
            result=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)

    def test_import_groups_reports_monitors_fields_and_parts_by_purpose(self):
        self.run_java(import_groups(GROUP_SUPPORT),r'''
    public static void main(String[] args){
        CheckGroups c=new CheckGroups();Simulation sim=new Simulation();Manager reports=new Manager(),monitors=new Manager(),fields=new Manager(),parts=new Manager();
        NamedObject area=new NamedObject("Sub1_RodArea"),friction=new NamedObject("Sub1_Darcy_Wall"),balance=new NamedObject("Sub1_MassImbalance"),heat=new NamedObject("Sub1_RodHeatPower"),user=new NamedObject("User_Area");user.owned=false;
        reports.members.addAll(List.of(area,friction,balance,heat,user));
        ReportMonitor monitor=new ReportMonitor("custom name",friction);monitors.members.add(monitor);
        FieldMeanMonitor mean=new FieldMeanMonitor("Mean_AllTime_Temperature");monitors.members.add(mean);sim.monitors=monitors;
        FieldFunction output=new FieldFunction("Mean_AllTime_TemperatureMonitor");output.owned=false;fields.members.add(output);
        UserFieldFunction userOutput=new UserFieldFunction("Mean_AllTime_TemperatureMonitor");userOutput.owned=false;fields.members.add(userOutput);
        NamedObject section=new NamedObject("Subchannel_1_Section_Z_30mm"),gap=new NamedObject("Gap_Sub1_Sub2");parts.members.addAll(List.of(section,gap));
        for(int repeat=0;repeat<2;repeat++) {
            c.groupManaged(sim,reports,"Reports");c.groupManaged(sim,monitors,"Monitors");c.groupManaged(sim,fields,"FieldFunctions");c.groupManaged(sim,parts,"DerivedParts");
            require(sim.warnings.isEmpty(),sim.warnings.toString());
            require(reports.groups.getObject("Geometry").members.equals(List.of(area)),"geometry");
            require(reports.groups.getObject("Flow").members.equals(List.of(friction)),"Darcy must be Flow");
            require(reports.groups.getObject("Balances").members.equals(List.of(balance)),"balance");
            require(reports.groups.getObject("Thermal").members.equals(List.of(heat)),"heat");
            require(reports.groups.groups.size()==4,"duplicate or foreign reports grouped");
            require(monitors.groups.getObject("Flow").members.equals(List.of(monitor)),"monitor must follow report");
            require(monitors.groups.getObject("MeanFields").groups.getObject("Thermal").members.equals(List.of(mean)),"mean monitor");
            require(fields.groups.getObject("MeanFields").groups.getObject("Thermal").members.equals(List.of(output)),"automatic output field");
            require(parts.groups.getObject("Sections").members.equals(List.of(section)),"section");require(parts.groups.getObject("Gaps").members.equals(List.of(gap)),"gap");
        }
        Manager events=new Manager();events.members.add(new NamedObject("event"));c.groupManaged(sim,events,"UpdateEvents");require(events.groups.groups.isEmpty(),"events have folders");
    }
''')

    def test_mixing_tree_uses_public_names_and_keeps_pair_results_together(self):
        # The same recorded two-argument native movement API serves both macros.
        helpers=import_groups(GROUP_SUPPORT)+MIXING.replace('PAIR','Gap_Sub3_Sub7')
        # MIXING contains native adapters; use the import adapters already installed.
        helpers=helpers[:helpers.rindex('    private void putPurposeFolder(')]
        self.run_java(helpers,r'''
    public static void main(String[] args)throws Exception{
        CheckGroups c=new CheckGroups();Simulation sim=new Simulation();Manager manager=new Manager();
        Map<String,String> cases=new LinkedHashMap<>();
        cases.put("Gap_Sub3_Sub7_ResolvedCoefficient","Coefficients");cases.put("Gap_Sub3_Sub7_TotalExchangeCoefficient_Monitor","Coefficients");
        cases.put("Gap_Sub3_Sub7_MeanEnergyDensity_OnSub3Monitor","MeanFields");cases.put("Gap_Sub3_Sub7_MeanAdvectivePower_OutOfSub3","HeatTransfer");
        cases.put("Gap_Sub3_Sub7_BalancePower_FromSub7","Balances");cases.put("Sub7_MeanMassImbalance","Balances");
        cases.put("Sub3_BulkTemperature_Z30mm","Temperatures");cases.put("Gap_Sub3_Sub7_MeanDeltaT","Temperatures");
        cases.put("Gap_Sub3_Sub7_AbsMassFlow_Monitor","Crossflow");cases.put("Side_s3_R1_R2_OutwardPower","OtherSides");
        Map<String,List<NamedObject>> paths=new TreeMap<>();
        for(Map.Entry<String,String> entry:cases.entrySet()) {
            String folder=c.mixingFolder(entry.getKey(),"Reports");require(folder.equals("Mixing/Gap_Sub3_Sub7/"+entry.getValue()),entry.getKey()+" -> "+folder);
            NamedObject object=new NamedObject(entry.getKey());manager.members.add(object);paths.computeIfAbsent(folder,k->new ArrayList<>()).add(object);
        }
        for(int repeat=0;repeat<2;repeat++){
            c.placePurposeFolders(manager.groups,paths);
            Group pair=manager.groups.getObject("Mixing").groups.getObject("Gap_Sub3_Sub7");require(pair.groups.groups.size()==7,"duplicate or missing categories");
            for(Map.Entry<String,List<NamedObject>> entry:paths.entrySet())require(pair.groups.getObject(entry.getKey().split("/")[2]).members.equals(entry.getValue()),entry.getKey());
        }
        require(c.mixingFolder("Volume_All","Reports").equals("Geometry"),"volume outside Mixing");
        require(c.mixingFolder("CFL_Max_Monitor","Monitors").equals("Numerics"),"CFL");
        require(c.mixingFolder("Mean_Velocity_kMonitor","FieldFunctions").equals("MeanFields/Flow"),"physical output");
    }
''')

    def test_import_tag_names_and_tracking_classification(self):
        self.run_java(RULES+TRACKING,r'''
    public static void main(String[] args){
        CheckGroups c=new CheckGroups();
        require(c.trackingTag("Sub3_MassImbalance").equals("meshBuilder.Track.Balance"),"mass");
        require(c.trackingTag("Gap_Sub3_Sub7_ClosureResidualPower").equals("meshBuilder.Track.Balance"),"closure");
        require(c.trackingTag("Gap_Sub3_Sub7_ResolvedCoefficient").equals("meshBuilder.Track.Result"),"coefficient");
        require(c.trackingTag("Sub3_Darcy_Wall").equals("meshBuilder.Track.Result"),"Darcy");
        require(c.trackingTag("Sub3_RodArea").isEmpty(),"geometry incorrectly marked important");
        for(String name:List.of("Sub3_VolumeSource","Sub3_EnergyFlow_In","All_EnergyFlow_Out","Sub3_EnergyFluxResidual"))
            require(c.purposeFolder(name,"Reports").equals("Balances"),name+" must accompany its energy balance");
    }
''')

    def test_export_tags_and_windows_keep_final_step_out_of_statistics(self):
        import math,re
        import test_unified_tdc as fixture
        from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller
        from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
        fixture.UnifiedTdcTests.setUpClass();f=fixture.UnifiedTdcTests();d=fixture.enable_tdc(f.dialog())
        options=d.read_options();code=render_native_controller(f.plan(d),options)
        self.assertIn('OWNER="meshBuilder.Mixing"',code)
        for obsolete in ('OWNER+".Sample"','.GeometryAlias.','meshBuilder.TDC.Dependency','FrequencyMonitorUpdateEvent event=','expression("Live_TDC_Provisional",'):
            self.assertNotIn(obsolete,code)
        self.assertNotIn('sim.getPlotManager(),sim.getUpdateEventManager()',code)
        self.assertEqual(len(re.findall(r'LogicUpdateEvent (?:window|history|first|result)_AllTime=',code)),4)
        self.assertIn('scheduledReportMonitor("AllTime_TDC_TotalHeatExchange",result_AllTime)',code)
        self.assertIn('scheduledReportMonitor(privateObjectName(curve.getPresentationName()).substring(P.length()),history_AllTime)',code)
        self.assertIn('mark(window_AllTime,OWNER+".StatisticsConfig.',code)
        self.assertIn('tagTrackingObjects();groupManaged();',code)
        for start,end,dt in ((.2,.5,.1),(.25,.55,.1),(0.,.3,.1)):
            times=[k*dt for k in range(math.ceil(end/dt)+2)]
            samples=[t for t in times if start+1e-8*dt<=t<=end+1e-8*dt]
            first=math.ceil((start+1e-8*dt)/dt)*dt
            self.assertEqual([t for t in samples if first-.25*dt<=t<=first+.25*dt],[samples[0]])
            final=(math.ceil(end/dt)+1)*dt
            self.assertNotIn(final,samples)
            self.assertLess(final,(math.ceil(end/dt)+1.25)*dt)
        options.update(create_summary=False,group_objects=False)
        setup=generate_starccm_java_macro('mesh.xyz',d.mesh_result,d.bundle_model,d.read_fluid(),d.yplus_data,options)
        self.assertIn('OWNER = "meshBuilder.Setup"',setup)
        self.assertIn('meshBuilder.Setup.HeatInput.',setup)
        self.assertNotIn('OWNER = "meshBuilder.Managed"',setup)
        self.assertLess(setup.index('requireCurrentSetupTags(sim);'),setup.index(' = preparedRegions(sim,'))
        self.assertLess(code.index('requireCurrentMixingTags();'),code.index('preflightGeometry();'))
        self.assertEqual(setup.count('tagTrackingObjects(sim);'),1)
        self.assertIn('tagged((NamedObject)candidate,OWNER)',setup)

    def test_scheduling_reuses_only_owned_monitors(self):
        import test_tmc_hybrid as jt
        import test_unified_tdc as fixture
        from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller
        from meshbuilder.starccm.tdc.starccm_tdc_export import replace_method
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not Siemens SDK')
        fixture.UnifiedTdcTests.setUpClass();f=fixture.UnifiedTdcTests();d=fixture.enable_tdc(f.dialog());code=render_native_controller(f.plan(d),d.read_options())
        changed=replace_method(code,'scheduledReportMonitor','EXTRACTED');start=changed.index('EXTRACTED');helper=code[start:len(code)-len(changed[start+9:])]
        source=r'''import java.util.*;
class CheckScheduler {
 static String P="TDC_",OWNER="owner";static CheckScheduler active;
 static class NamedObject {String name;boolean owned;void setPresentationName(String n){name=n;}}
 static class Manager {List<NamedObject> values=new ArrayList<>();}
 static class Report extends NamedObject {ReportMonitor createMonitor(){ReportMonitor m=new ReportMonitor();m.report=this;active.sim.monitors.values.add(m);return m;}}
 static class ReportMonitor extends NamedObject {Report report;Update update=new Update();Report getReport(){return report;}Update getStarUpdate(){return update;}}
 static class LogicUpdateEvent {} static class RangeMonitorUpdateEvent {}
 static class StarUpdateModeOption {enum Type{EVENT}}
 static class Mode {void setSelected(StarUpdateModeOption.Type t){}}
 static class Frequency {Object event;void setUpdateEvent(Object e){event=e;}}
 static class Update {Mode mode=new Mode();Frequency frequency=new Frequency();Mode getUpdateModeOption(){return mode;}Frequency getEventUpdateFrequency(){return frequency;}}
 static class Simulation {Manager monitors=new Manager(),reports=new Manager();Manager getMonitorManager(){return monitors;}Manager getReportManager(){return reports;}}
 Simulation sim=new Simulation();
 Collection<?> objects(Manager manager){return manager.values;}
 Object find(Manager manager,String name){for(NamedObject o:manager.values)if(name.equals(o.name))return o;return null;}
 Object required(Manager manager,String name,Class<?> type){Object o=find(manager,name);if(!type.isInstance(o))throw new AssertionError(name);return o;}
 boolean tagged(NamedObject o,String tag){return o.owned;}void own(NamedObject o){o.owned=true;}String publicObjectName(String n){return n;}
 HELPER
 public static void main(String[] args){
  CheckScheduler c=new CheckScheduler();active=c;Report r=new Report();r.name=P+"Input";r.owned=true;c.sim.reports.values.add(r);
  ReportMonitor user=new ReportMonitor();user.name="User graph";user.report=r;Object manual=new Object();user.update.frequency.event=manual;c.sim.monitors.values.add(user);
  LogicUpdateEvent event=new LogicUpdateEvent();ReportMonitor ours=c.scheduledReportMonitor("Input",event);
  if(ours==user||user.update.frequency.event!=manual||ours.update.frequency.event!=event)throw new AssertionError("user monitor changed");
  if(c.scheduledReportMonitor("Input",event)!=ours||c.sim.monitors.values.size()!=2)throw new AssertionError("duplicate owned monitor");
  c.sim.monitors.values.remove(ours);user.name=P+"Input_Monitor";
  try{c.scheduledReportMonitor("Input",event);throw new AssertionError("foreign name accepted");}catch(IllegalStateException expected){}
  if(c.sim.monitors.values.size()!=1||user.update.frequency.event!=manual)throw new AssertionError("collision mutated objects");
 }
}'''.replace('HELPER',helper)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckScheduler.java';path.write_text(source)
            result=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
