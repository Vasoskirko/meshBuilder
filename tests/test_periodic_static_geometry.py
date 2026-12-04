"""Geometric audits must not depend on uninitialized periodic solution sides."""
import os,unittest,subprocess,tempfile
from pathlib import Path
from PySide6.QtCore import Qt
os.environ['QT_QPA_PLATFORM']='offscreen'
import test_compact_star_export as fixture
from test_unified_tdc import enable_tdc
from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro

class PeriodicStaticGeometryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CompactExportTests.setUpClass();cls.app=fixture.CompactExportTests.app;cls.mesh=fixture.CompactExportTests.mesh;cls.model=fixture.CompactExportTests.model
    dialog=fixture.CompactExportTests.dialog
    def code(self,d):return generate_starccm_java_macro('mesh.xyz',d.mesh_result,d.bundle_model,d.read_fluid(),d.yplus_data,d.read_options())
    def test_fused_and_separate_area_sections_keep_native_flow_parts(self):
        for fused in (True,False):
            d=enable_tdc(self.dialog());d.report_checkboxes['geometry'].setChecked(True)
            for i in range(d.report_targets.count()):d.report_targets.item(i).setCheckState(Qt.Checked)
            if not fused:
                d.rb_inter_intf.setChecked(True)
                d._pairs=[dict(first=f'Inlet_s{n}',second=f'Outlet_s{n}',kind='fully_developed',mass_flow=.1,mass_flow_auto=True) for n in (1,2)]
            code=self.code(d)
            for n in (1,2):
                line=next(x for x in code.splitlines() if f'createSubchannelAnalysis(sim,{n},' in x)
                self.assertIn(f'(PlaneSection)sim.getPartManager().getObject("Subchannel_{n}_Section_Z_',line)
                self.assertIn('reportIn'+str(n) if fused else 'reportInlets.get('+str(n-1)+')',line)
                self.assertIn('reportOut'+str(n) if fused else 'reportOutlets.get('+str(n-1)+')',line)
            self.assertIn('Subchannel_1_Section_Z_150mm',code)
            self.assertIn('scalarReport(sim,"surface",prefix+"Area_In",areaIn',code)
            self.assertIn('geometrySection==null?in:',code)
    def test_quality_disabled_does_not_request_opening_nonexistent_plots(self):
        d=self.dialog();d.quality_enabled.setChecked(False);code=self.code(d)
        self.assertIn('Контроль качества отключён настройками экспорта.',code)
        self.assertNotIn('Откройте их и проверьте min/max',code)
        d.quality_enabled.setChecked(True);code=self.code(d)
        self.assertIn('if(qualityCounts[0]+qualityCounts[1]>0)',code)
        self.assertIn('гистограммы и сцены не созданы',code)
    def test_unique_managed_part_counts_execute(self):
        import test_tmc_hybrid as jt
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not STAR SDK')
        code=self.code(self.dialog());start=code.index('    private int[] managedDerivedCounts');end=code.index('    private void createPlaneSection',start)
        source='''import java.util.*;
class Count {
 static final String OWNER="owner";
 static class NamedObject {boolean managed=true;}
 static class PlaneSection extends NamedObject {}
 static class LineSection extends NamedObject {}
 static class PointPart extends NamedObject {}
 static class ThresholdPart extends NamedObject {}
 static class Simulation {List<NamedObject> parts=new ArrayList<>();Object getPartManager(){return parts;}}
 Collection<?> objects(Object o){return (Collection<?>)o;}
 boolean tagged(NamedObject o,String tag){return o.managed;}
 HELPERS
 public static void main(String[] x){Simulation s=new Simulation();s.parts.add(new PlaneSection());s.parts.add(new PlaneSection());s.parts.add(new LineSection());s.parts.add(new PointPart());s.parts.add(new ThresholdPart());PlaneSection foreign=new PlaneSection();foreign.managed=false;s.parts.add(foreign);int[] counts=new Count().managedDerivedCounts(s);if(counts[0]!=2||counts[1]!=2)throw new AssertionError(Arrays.toString(counts));}
}'''.replace('HELPERS',code[start:end])
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'Count.java';p.write_text(source);r=subprocess.run([java,str(p)],capture_output=True,text=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)

    def test_even_tdc_sections_reuse_an_existing_interior_cut(self):
        d=enable_tdc(self.dialog());v=d.read_options()
        v['subchannel_reports']=['geometry'];v['workflow']['report_subchannels']=[1,2]
        v['workflow']['tdc_settings']['sections']=4
        v['sub_planes']=False;v['n_planes']=0;v['key_planes']=False
        code=generate_starccm_java_macro('mesh.xyz',d.mesh_result,d.bundle_model,d.read_fluid(),d.yplus_data,v)
        self.assertNotIn('Subchannel_1_Section_Z_150mm',code)
        line=next(x for x in code.splitlines() if 'createSubchannelAnalysis(sim,1,' in x)
        self.assertTrue('Subchannel_1_Section_Z_100mm' in line or 'Subchannel_1_Section_Z_200mm' in line)
