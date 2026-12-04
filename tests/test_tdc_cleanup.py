"""AllTime-only export and geometry naming/reuse without name-only substitution."""
import unittest,tempfile,subprocess
from pathlib import Path
import test_unified_tdc as fixture
from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller
from meshbuilder.starccm.tdc.starccm_tdc_statistics import statistics_manifest
from meshbuilder.starccm.tdc.starccm_tdc_export import prepare_options
from meshbuilder.starccm.starccm_export_contract import verify_native_export


class CleanupTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass();cls.app=fixture.UnifiedTdcTests.app
        cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan

    def test_alltime_only_profile_survives_ui_and_export_preparation(self):
        d=fixture.enable_tdc(self.dialog());self.assertTrue(d.tdc_blocks.isHidden())
        d.tdc_blocks.setChecked(False);v=d.read_options()
        other=self.dialog();other.apply_options(v)
        self.assertFalse(other.tdc_blocks.isChecked())
        v=prepare_options(v);self.assertFalse(v['workflow']['tdc_settings']['blocks'])
        p=self.plan(other);code=render_native_controller(p,v);verify_native_export(code,v)
        self.assertNotIn('LogicUpdateEvent window_Block_',code)
        self.assertNotIn('"t_block1"',code)
        self.assertNotIn('expression("Block_01_',code)
        self.assertNotIn('LogicUpdateEvent snapshot',code)
        self.assertNotIn('Energy_End_A',code)
        stats=statistics_manifest(p,v)
        self.assertEqual(stats['windows'],1);self.assertEqual(stats['energy_snapshots'],0)
        self.assertEqual(stats['target_field_means'],2)

    def test_public_names_and_native_statistics_are_explicit(self):
        d=fixture.enable_tdc(self.dialog());d.rb_wall_rod.setChecked(True)
        code=render_native_controller(self.plan(d),d.read_options())
        for name in ('Heating_All_Theory','Volume_All','AllTime_TDC_TotalHeatExchange','AllTime_TDC_FluctuatingMixing'):
            self.assertIn('"'+name+'"',code)
        self.assertNotIn('TDC_Candidate',code)
        self.assertNotIn('ReportSignal_',code)
        self.assertNotIn('carrier=Collections.singletonList',code)
        self.assertIn('StatisticsReport result=report(name,StatisticsReport.class)',code)
        self.assertIn('result.setMonitor(monitor)',code)
        self.assertNotIn('ff("Scalar_"+name',code)
        self.assertIn('name.equals("Volume_All")||name.contains("ControlVolume")',code)
        self.assertIn('if(!borrowRodArea("HeatArea_rod_s1",1,one))',code)
        self.assertIn('getQuery',code)

    def test_existing_area_is_borrowed_only_for_matching_managed_report(self):
        import test_tmc_hybrid as jt
        from meshbuilder.starccm.tdc.starccm_tdc_cleanup import SUPPORT
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not Siemens SDK')
        source=r'''import java.util.*;
class CheckReuse {
 static String P="TDC_",OWNER="owner";
 static class NamedObject {boolean managed=true;}
 static class FieldFunction {}
 static class Selection {Object query;List<Object> parts=new ArrayList<>();}
 static class Report extends NamedObject {FieldFunction field;Selection parts=new Selection();}
 static class SurfaceIntegralReport extends Report {}
 static class Simulation {Object getReportManager(){return "reports";}Object getPartManager(){return "parts";}}
 Simulation sim=new Simulation();Map<String,Object> found=new HashMap<>();Map<String,Report> geometryAliases=new HashMap<>();
 Object find(Object m,String n){return found.get(n);}boolean managed(NamedObject o){return o.managed;}
 Object call(Object o,String n){return switch(n){case "getFieldFunction" -> ((Report)o).field;case "getParts" -> ((Report)o).parts;case "getQuery" -> ((Selection)o).query;default -> throw new AssertionError(n);};}
 List<Object> objects(Object o){return ((Selection)o).parts;}void mark(NamedObject o,String n){}
 SUPPORT
 public static void main(String[] args){CheckReuse c=new CheckReuse();FieldFunction one=new FieldFunction();NamedObject part=new NamedObject();SurfaceIntegralReport r=new SurfaceIntegralReport();r.field=one;r.parts.parts.add(part);c.found.put("Sub1_RodArea",r);c.found.put("Subchannel_1_RodWalls",part);
 if(!c.borrowRodArea("HeatArea_rod_s1",1,one)||c.geometryAliases.get("HeatArea_rod_s1")!=r)throw new AssertionError("not reused");
 r.parts.query="dynamic";if(c.borrowRodArea("x",1,one))throw new AssertionError("query borrowed");r.parts.query=null;
 r.managed=false;if(c.borrowRodArea("x",1,one))throw new AssertionError("user report borrowed");r.managed=true;
 r.field=new FieldFunction();if(c.borrowRodArea("x",1,one))throw new AssertionError("wrong field borrowed");r.field=one;
 r.parts.parts=List.of(new NamedObject());if(c.borrowRodArea("x",1,one))throw new AssertionError("wrong selection borrowed");
 if(!c.publicReportName("Volume_All").equals("Volume_All")||!c.publicReportName("Heating_All").equals("Heating_All_Theory"))throw new AssertionError("names");
 }}'''.replace('SUPPORT',SUPPORT)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckReuse.java';path.write_text(source)
            result=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
