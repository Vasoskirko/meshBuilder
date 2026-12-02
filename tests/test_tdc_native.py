"""Setup-only native TDC: generated code, window algebra and recorder contracts."""
import unittest,tempfile,subprocess,json,re
from pathlib import Path
import test_unified_tdc as fixture
from starccm_tdc_native import render_native_controller
from starccm_tdc_export import replace_method

class NativeTdcTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass();cls.app=fixture.UnifiedTdcTests.app;cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan
    def code(self):
        d=fixture.enable_tdc(self.dialog());d.blocks_per_run.setValue(5)
        return render_native_controller(self.plan(d),d.read_options()),d
    def test_gap_area_parameter_is_shared_by_every_normalized_coefficient(self):
        code,d=self.code();plan=self.plan(d)
        for area in (plan['area'],plan['area']*1.5):
            with self.subTest(area=area):
                changed=dict(plan,area=area)
                text=render_native_controller(changed,d.read_options())
                self.assertIn(f'"TDC_TargetGapArea",{area:.17g},"m^2",Dimensions.Builder().length(2).build(),null)',text)
                rows=re.findall(r'expression\("([^"\n]+)","((?:\\.|[^"\\])*)",',text)
                coefficients=[(name,expr) for name,expr in rows if name=='Live_TDC_Provisional' or name.startswith('AllTime_TDC_') and name!='AllTime_TDC_FluctuatingMixing']
                self.assertEqual(len(coefficients),7)
                for name,expr in coefficients:self.assertIn('${TDC_TargetGapArea}',expr,name)
    def test_all_objects_are_prepared_without_action_or_solver_calls(self):
        code,d=self.code()
        from starccm_export_contract import verify_native_export
        verify_native_export(code,d.read_options())
        for old in ('param("Action"','step(1)','setEnergyFrozen','runUntil('):self.assertNotIn(old,code)
        self.assertIn('if(time()!=0.)',code)
        for name in ('AllTime',):
            self.assertIn('Mean_'+name+'_TotalEnthalpy',code)
            self.assertIn(name+'_TDC_TotalHeatExchange',code)
            self.assertIn(name+'_ResultValid',code)
        self.assertIn('getStarUpdateStageable().getStarUpdate()',code)
        self.assertIn('field(monitorName+"Monitor")',code)
        self.assertIn('scheduledReportMonitor("Live_TDC_Provisional",window_AllTime)',code)
        self.assertNotIn('event.setMonitor(flag)',code)
        self.assertIn('report("CFL_Max",MaxReport.class)',code)
        self.assertIn('average("CFL_VolumeMean",modelRegions,cfl,true,true)',code)
        self.assertIn('getOrCreateFF(sim,"WallShearStress_k","$${WallShearStress}[2]")',code)
        self.assertNotIn('"t_block5"',code)
        self.assertNotIn('"t_block6"',code)
    def test_explicit_no_field_profile_keeps_required_scalar_windows(self):
        code,d=self.code();self.assertTrue(d.mean_checkboxes['temperature'].isChecked())
        self.assertTrue(d.mean_checkboxes['temperature'].isEnabled())
        values=d.read_options();values['time_mean_fields']=[]
        other=self.dialog();other.apply_options(values)
        self.assertEqual(other.read_options()['time_mean_fields'],[])
        code=render_native_controller(self.plan(other),other.read_options())
        self.assertNotIn('scheduledMean(sim,"Mean_AllTime_Temperature"',code)
        self.assertIn('LogicUpdateEvent window_AllTime=',code)
        self.assertIn('scalarMean("AllTime_"+',code)
        self.assertIn('AllTime_TDC_TotalHeatExchange',code)
        values=other.read_options();values['workflow']['tdc_settings']['blocks']=False
        from starccm_tdc_plan import build_plan
        plan=build_plan(other.mesh_result,other.bundle_model,values,other.read_fluid(),other.yplus_data)
        code=render_native_controller(plan,values)
        self.assertNotIn('window_Block_01=',code)
        self.assertNotIn('LogicUpdateEvent snapshotEnd1=',code)
        self.assertNotIn('LogicUpdateEvent snapshot',code)
    def test_actual_generated_stationary_algebra_and_invalid_balance(self):
        code,d=self.code();plan=self.plan(d)
        expressions={name:json.loads('"'+raw+'"') for name,raw in re.findall(r'expression\("([^"\n]+)","((?:\\.|[^"\\])*)",',code)}
        values={'TDC_TargetGapArea':plan['area'],'t_statistic':1.,'t_end':3.,'timeStep':.1,'Cp':2.,'Time':3.1,
            'TDC_AllTime_A_Exchange_NoStorageReport':10.,'TDC_AllTime_B_Exchange_NoStorageReport':-10.,
            'TDC_AllTime_A_OtherOutReport':0.,'TDC_AllTime_B_OtherOutReport':0.,
            'TDC_Energy_Start_AReport':0.,'TDC_Energy_End5_AReport':4.,
            'TDC_Energy_Start_BReport':2.,'TDC_Energy_End5_BReport':0.,
            'TDC_A_SensibleEnergyReport':4.,'TDC_B_SensibleEnergyReport':0.,
            'TDC_AllTime_DeltaT_BulkLengthReport':2.,'TDC_AllTime_MassFluxRefReport':5.,
            'TDC_AllTime_Target_A_AdvectiveReport':8.,'TDC_AllTime_Target_A_DiffusiveReport':2.}
        values.update(TDC_AllTime_A_MassResidualReport=0.,TDC_AllTime_B_MassResidualReport=0.)
        def evaluate(name):
            from test_tdc_physics_revision import evaluate as eval_expression
            result=eval_expression(expressions[name],values)
            values['TDC_'+name+'Report']=result;return result
        self.assertAlmostEqual(evaluate('AllTime_Exchange_A_W'),10.)
        self.assertAlmostEqual(evaluate('AllTime_Exchange_B_W'),10.)
        evaluate('AllTime_BalanceRelative');evaluate('AllTime_SidePairRelative');evaluate('AllTime_TargetClosureRelative');evaluate('AllTime_MassBalanceRelative')
        self.assertTrue(evaluate('AllTime_ResultValid'))
        self.assertAlmostEqual(evaluate('AllTime_TDC_TotalHeatExchange'),10/(plan['area']*2*5*2))
        values['TDC_TargetGapArea']=2*plan['area']
        self.assertAlmostEqual(evaluate('AllTime_TDC_TotalHeatExchange'),10/(2*plan['area']*2*5*2))
        for area in (0.,-plan['area']):
            values['TDC_TargetGapArea']=area
            self.assertFalse(evaluate('AllTime_ResultValid'))
            self.assertEqual(evaluate('AllTime_TDC_TotalHeatExchange'),0.)
            self.assertEqual(evaluate('Live_TDC_Provisional'),0.)
        values['TDC_TargetGapArea']=plan['area'];evaluate('AllTime_ResultValid')
        values['TDC_AllTime_A_MassResidualReport']=1.
        evaluate('AllTime_MassBalanceRelative');self.assertFalse(evaluate('AllTime_ResultValid'))
        values['TDC_AllTime_A_MassResidualReport']=0.
        evaluate('AllTime_MassBalanceRelative');evaluate('AllTime_ResultValid')
        values['TDC_AllTime_DeltaT_BulkLengthReport']=0.
        self.assertFalse(evaluate('AllTime_ResultValid'))
        self.assertEqual(evaluate('AllTime_TDC_TotalHeatExchange'),0.)
        values['TDC_AllTime_DeltaT_BulkLengthReport']=2.
        evaluate('AllTime_ResultValid')
        values['TDC_AllTime_Target_A_DiffusiveReport']=7.
        evaluate('AllTime_TargetClosureRelative');self.assertFalse(evaluate('AllTime_ResultValid'))
        values['TDC_AllTime_Target_A_DiffusiveReport']=2.
        evaluate('AllTime_TargetClosureRelative');evaluate('AllTime_ResultValid')
        self.assertAlmostEqual(evaluate('Live_TDC_Provisional'),evaluate('AllTime_TDC_TotalHeatExchange'))
        self.assertNotIn('$Time',expressions['AllTime_ResultValid'])
        self.assertNotIn('Live_BalanceReady',expressions)
        values['TDC_AllTime_B_Exchange_NoStorageReport']=0.
        evaluate('AllTime_Exchange_B_W');evaluate('AllTime_BalanceRelative')
        self.assertFalse(evaluate('AllTime_ResultValid'))
    def test_fused_and_separate_five_block_controllers_compile(self):
        import test_tmc_hybrid as jt
        command,java=jt.compiler()
        if command is None:self.skipTest('JDK unavailable; compile contracts are not Siemens SDK')
        for scenario in ("fuse","separate","scalars_only","max_blocks","no_components","alltime_only"):
            separate=scenario=="separate"
            with self.subTest(scenario=scenario),tempfile.TemporaryDirectory() as tmp:
                code,d=self.code()
                if separate:
                    v=d.read_options();v.update(inter_fuse=False,region_mode='by_subchannel',inlet_outlet_mode='by_subchannel')
                    v['workflow']['boundary_pairs']=[dict(first=f'Inlet_s{i}',second=f'Outlet_s{i}',kind='fully_developed',mass_flow=.1,mass_flow_auto=True) for i in (1,2)]
                    from starccm_tdc_plan import build_plan
                    plan=build_plan(d.mesh_result,d.bundle_model,v,d.read_fluid(),d.yplus_data);code=render_native_controller(plan,v)
                if scenario=="scalars_only":
                    v=d.read_options();v['time_mean_fields']=[];code=render_native_controller(self.plan(d),v)
                if scenario in ('max_blocks','no_components','alltime_only'):
                    from starccm_tdc_plan import build_plan
                    v=d.read_options()
                    if scenario=='max_blocks':v['workflow']['blocks_per_run']=32
                    elif scenario=='no_components':v['workflow']['tdc_settings']['target_components']=False
                    else:v['workflow']['tdc_settings']['blocks']=False
                    p=build_plan(d.mesh_result,d.bundle_model,v,d.read_fluid(),d.yplus_data)
                    code=render_native_controller(p,v)
                root=Path(tmp);jt.write_stubs(root);(root/'macro').mkdir();(root/'macro/TDC_Hybrid.java').write_text(code)
                r=subprocess.run(command+[str(root/'classes')]+[str(p) for p in root.rglob('*.java')],capture_output=True,text=True,timeout=60)
                self.assertEqual(r.returncode,0,r.stdout+r.stderr)

    def test_scalar_mean_keeps_product_and_is_independent_of_carrier_area(self):
        import test_tmc_hybrid as jt
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not Siemens SDK')
        code,d=self.code();marker='EXTRACTED';changed=replace_method(code,'scalarMean',marker);start=changed.index(marker);suffix=changed[start+len(marker):];method=code[start:len(code)-len(suffix)]
        source=r'''import java.util.*;import java.util.function.DoubleSupplier;
class CheckScalarMean {
 static String P="TDC_";static class Dimensions {}static class NamedObject {String name;String getPresentationName(){return name;}}
 static class Report extends NamedObject {double value;}
 static class FieldFunction {DoubleSupplier value;FieldFunction(DoubleSupplier v){value=v;}}
 static class UserFieldFunction extends FieldFunction {UserFieldFunction(DoubleSupplier v){super(v);}}
 static class Parts {List<?> parts;Object query;void setQuery(Object q){query=q;}void setObjects(List<?> p){parts=p;}}
 static class AreaAverageReport extends Report {FieldFunction f;Parts parts=new Parts();void setFieldFunction(FieldFunction x){f=x;}Parts getParts(){return parts;}}
 static class LogicUpdateEvent {}
 static class Mean {FieldFunction input;double sum;int n;Mean(FieldFunction f){input=f;}void sample(){sum+=input.value.getAsDouble();n++;}double value(){return sum/n;}}
 Object sim=new Object();Map<String,Report> reports=new HashMap<>();Map<String,Mean> means=new HashMap<>();String definition;
 Dimensions sampleDimensions(String name){return new Dimensions();}
 UserFieldFunction ff(String name,String text,Dimensions d){definition=text;String input=text.substring(2,text.length()-7);return new UserFieldFunction(()->reports.get(input).value);}
 void scheduledMean(Object s,String name,FieldFunction input,List<NamedObject> carrier,LogicUpdateEvent event){means.put(name,new Mean(input));}
 FieldFunction field(String name){return new FieldFunction(()->means.get(name.substring(0,name.length()-7)).value());}
 <T extends Report>T report(String name,Class<T> type){AreaAverageReport r=new AreaAverageReport();r.name=P+name;reports.put(r.name,r);return type.cast(r);}
 METHOD
 public static void main(String[] args){for(int size:new int[]{1,1000}){CheckScalarMean c=new CheckScalarMean();Report input=new Report();input.name="TDC_Input";c.reports.put(input.name,input);List<NamedObject> carrier=new ArrayList<>();for(int i=0;i<size;i++)carrier.add(new NamedObject());c.scalarMean("AllTime_Input",input,carrier,new LogicUpdateEvent());
 input.value=1.*1.;c.means.values().forEach(Mean::sample);input.value=3.*5.;c.means.values().forEach(Mean::sample);
 AreaAverageReport result=(AreaAverageReport)c.reports.get("TDC_AllTime_Input");
 if(result.f.value.getAsDouble()!=8.||result.parts.parts!=carrier||!c.definition.equals("${TDC_InputReport}"))throw new AssertionError("not mean of instantaneous product / wrong reference");
 if(result.f.value.getAsDouble()==((1.+3.)/2)*((1.+5.)/2))throw new AssertionError("product of separate means substituted");
 }}}
'''.replace('METHOD',method)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckScalarMean.java';path.write_text(source)
            r=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
