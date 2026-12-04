"""TDC export revisions: shared ends, uniform source, concise monitoring and probes."""
import math,unittest,tempfile,subprocess
from pathlib import Path
from copy import deepcopy
import test_unified_tdc as fixture
from test_unified_tdc import enable_tdc
from meshbuilder.starccm.tdc.starccm_tdc_export import render_legacy_template
from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
from meshbuilder.starccm.starccm_point_probes import locations
from meshbuilder.starccm.starccm_export_profile import validate_options

class DiagnosticsRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass();cls.app=fixture.UnifiedTdcTests.app;cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan
    def test_single_endpoint_set_and_uniform_source_for_fuse(self):
        d=enable_tdc(self.dialog());options=d.read_options();plan=self.plan(d)
        setup=generate_starccm_java_macro('mesh.xyz',d.mesh_result,d.bundle_model,d.read_fluid(),d.yplus_data,options)
        controller=render_legacy_template(plan,options)
        for n in (1,2):
            for role in ('Inlet','Outlet'):
                self.assertNotIn(f'TDC_Sub{n}_{role}',setup+controller)
                self.assertIn(f'"Subchannel_{n}_{role}Side"',setup)
            self.assertNotIn(f'"Subchannel_{n}_Section_Z_0mm"',setup)
            self.assertNotIn(f'"Subchannel_{n}_Section_Z_300mm"',setup)
        self.assertNotIn('field("UserSpecifiedEnergySource")',controller)
        self.assertIn('expression("A_VolumeSource",rr("qvSource")+" * "+rr("A_Volume")',controller)
        self.assertIn('verifyUniformSource();',controller)
        self.assertIn('source was changed',controller)
    def test_visible_ratio_uses_same_window_and_curves_exclude_intermediates(self):
        d=enable_tdc(self.dialog());code=render_legacy_template(self.plan(d),d.read_options())
        self.assertIn('w.names.get(i).startsWith(P)?w.names.get(i).substring(P.length()):w.names.get(i)',code)
        self.assertIn('rr(prefix+"Exchange_A_W")',code)
        self.assertIn('rr(prefix+"DeltaTMean_K")',code)
        # Native curves are filtered; required sample signals remain available to CSV integration.
        self.assertIn('if(!importantCurve(r.getPresentationName()))continue',code)
        self.assertIn('"A_SensibleEnergy",Collections.singletonList(domains.get(0)),energy,true',code)
        self.assertIn('Field means are created at Action=3',code)
        self.assertIn('return "PeriodicSurfaces"',code)
        self.assertIn('"/Z"',code)
    def test_gap_points_physical_centers_and_custom_xyz_profile(self):
        d=self.dialog();d._add_custom_point([.001,.002,.1]);values=d.read_options()
        other=self.dialog();other.apply_options(values)
        self.assertEqual(other.read_options(),values)
        cat=dict(sides=[dict(shared=True,source=1,neighbor=2,center=[.003,.007]),dict(shared=True,source=2,neighbor=1,center=[.003,.007])])
        points=locations(cat,.3,values['workflow'])
        self.assertEqual(len(points),4)
        for (name,xyz),z in zip(points[:3],[.075,.15,.225]):
            self.assertEqual(xyz[:2],[.003,.007]);self.assertAlmostEqual(xyz[2],z)
        self.assertEqual(points[-1][1],[.001,.002,.1])
        distinct=deepcopy(cat);distinct['sides'][0]['pair_id']='first';distinct['sides'][1]['pair_id']='second'
        two_paths=locations(distinct,.3,values['workflow'])
        self.assertEqual(len(two_paths),7);self.assertEqual(len({name for name,xyz in two_paths}),7)
        w=deepcopy(values['workflow']);w['gap_points']=False
        self.assertEqual(len(locations(cat,.3,w)),1)
        for invalid in ([0,0,math.nan],[0,0],['x',0,0]):
            bad=deepcopy(values);bad['workflow']['custom_points']=[invalid]
            with self.assertRaises(ValueError):validate_options(bad)
        with self.assertRaisesRegex(ValueError,'высоты'):locations(cat,.05,w)

    def test_pointpart_recorded_api_reuses_existing_probe(self):
        import test_tmc_hybrid as jt
        from meshbuilder.starccm.starccm_point_probes import SUPPORT
        command,java=jt.compiler()
        if command is None:self.skipTest('JDK unavailable; recorder contract is not Siemens SDK')
        source=r'''import java.util.*;
class CheckPoints {
 static class NamedObject {String name;void setPresentationName(String n){name=n;}}
 static class Units {}
 static class DoubleVector {double[] values;DoubleVector(double[] p){values=p;}}
 static class Coordinate {double[] xyz;void setCoordinate(Units a,Units b,Units c,DoubleVector p){xyz=p.values;}}
 static class Selection {Object query="old";List<?> parts;void setQuery(Object q){query=q;}void setObjects(List<?> p){parts=p;}}
 static class PointPart extends NamedObject {Selection inputs=new Selection();Coordinate coordinate=new Coordinate();Selection getInputParts(){return inputs;}Coordinate getPointCoordinate(){return coordinate;}}
 static class Manager {List<PointPart> points=new ArrayList<>();PointPart createPointPart(ArrayList<NamedObject> p,DoubleVector v,Object unused){PointPart result=new PointPart();points.add(result);return result;}}
 static class Simulation {Manager manager=new Manager();Manager getPartManager(){return manager;}}
 <T extends NamedObject>T findOwned(Simulation s,Manager m,String n,Class<T> t){for(PointPart p:m.points)if(n.equals(p.name))return t.cast(p);return null;}
 void own(Simulation s,NamedObject p){}
 SUPPORT
 public static void main(String[] args){CheckPoints c=new CheckPoints();Simulation s=new Simulation();Units metres=new Units();NamedObject region=new NamedObject();List<NamedObject> selected=List.of(region);
 c.createPointProbe(s,metres,selected,"Gap",new double[]{.1,.2,.3});PointPart first=s.manager.points.get(0);
 c.createPointProbe(s,metres,selected,"Gap",new double[]{.1,.2,.4});
 if(s.manager.points.size()!=1||first!=s.manager.points.get(0)||first.inputs.query!=null||first.inputs.parts!=selected||first.coordinate.xyz[2]!=.4)throw new AssertionError("probe was duplicated or not configured");
 }}'''.replace('SUPPORT',SUPPORT)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckPoints.java';path.write_text(source)
            result=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(result.returncode,0,result.stdout+result.stderr)
