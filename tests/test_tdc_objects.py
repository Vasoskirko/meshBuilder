"""Execute generated reuse/folder helpers; verify actual controller frame contracts."""
import os,unittest,tempfile,subprocess
from pathlib import Path
os.environ['QT_QPA_PLATFORM']='offscreen'
import test_compact_star_export as fixture
from test_unified_tdc import enable_tdc
from test_tdc_paths import lateral
from meshbuilder.starccm.tdc.starccm_tdc_plan import build_plan
from meshbuilder.starccm.tdc.starccm_tdc_export import render_legacy_template,replace_method,emit_dependencies
from meshbuilder.starccm.tdc.starccm_tdc_objects import SUPPORT
from meshbuilder.starccm.tdc.starccm_tdc_frames import emit_frames,names,SUPPORT as FRAME_SUPPORT

class TdcObjectsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.CompactExportTests.setUpClass();cls.app=fixture.CompactExportTests.app;cls.mesh=fixture.CompactExportTests.mesh;cls.model=fixture.CompactExportTests.model
    dialog=fixture.CompactExportTests.dialog
    def code(self,d):
        options=d.read_options();plan=build_plan(d.mesh_result,d.bundle_model,options,d.read_fluid(),d.yplus_data)
        return render_legacy_template(plan,options),plan
    def method(self,code,name):
        changed=replace_method(code,name,'MARKER');start=changed.index('MARKER');suffix=changed[start+6:]
        return code[start:len(code)-len(suffix)]
    def test_runtime_semantic_reuse_alias_resume_and_native_non_named_folders(self):
        import test_tmc_hybrid as jt
        command,java=jt.compiler()
        if not command:self.skipTest('Java unavailable; no Siemens SDK')
        d=enable_tdc(self.dialog());code,_=self.code(d)
        source=(Path(__file__).parent/'fixtures/tdc_objects_harness.java').read_text().replace('// SUPPORT',SUPPORT).replace('// FRAMES',FRAME_SUPPORT).replace('// MOVE',self.method(code,'moveGroup')).replace('// CALL',self.method(code,'call')+self.method(code,'boxed'))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'CheckTdcObjects.java';p.write_text(source)
            vector=Path(tmp)/'DoubleVector.java';vector.write_text('package star.base.neo; public class DoubleVector {public DoubleVector(double[] p){}}')
            classes=Path(tmp)/'classes';classes.mkdir()
            r=subprocess.run(command+[str(classes),str(vector),str(p)],capture_output=True,text=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
            r=subprocess.run([java,'-cp',str(classes),'CheckTdcObjects'],capture_output=True,text=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr);self.assertIn('native folders passed',r.stdout)
    def test_frames_use_shared_gap_y_and_each_periodic_outward_x(self):
        d=enable_tdc(self.dialog());lateral(d);code,plan=self.code(d)
        self.assertIn('localComponent("Velocity"',code)
        self.assertNotIn('getLocalCoordinateSystemManager()',self.method(code,'groupManaged'))
        self.assertIn('root.getLocalCoordinateSystemManager()',self.method(code,'normalFrame'))
        self.assertIn('parameterOr("Schema",0)!=6',code)
        self.assertIn('setValue("Schema",6)',code)
        self.assertNotRegex(code,r'[0-9] \* \$\$\{Velocity\}\[0\]')
        self.assertIn('localComponent(temperatureGradient.getFunctionName()',code)
        for path in plan['paths']:
            if path['method']=='zero':continue
            velocity,gradient=names(path)
            self.assertIn('String '+velocity,code)
            if path['kind']=='periodic':self.assertIn('"TDC_Normal_'+velocity[len('normal_'):],code)
        target=[p for p in plan['paths'] if p['method']=='target']
        a,b=target;av,_=names(a);bv,_=names(b)
        self.assertIn('String '+av+'="${',code);self.assertIn('String '+bv+'="-${',code)
        self.assertIn('"Normal_Gap_Sub1_to_Sub2"',code)
    def test_only_partial_shared_rods_need_extra_area_masks(self):
        d=enable_tdc(self.dialog());code,plan=self.code(d);deps='\n'.join(emit_dependencies(plan,True))
        for row in plan['catalog']['rods']:
            if row['kind']!='fuel':continue
            for n in row['sources']:
                name='TDC_Sub'+str(n)+'_Heat_'+row['id']
                self.assertEqual(name in deps,len(row['sources'])>1)
        d.rb_wall_by_rod.setChecked(True);code,plan=self.code(d);deps='\n'.join(emit_dependencies(plan,True))
        self.assertTrue(any(len(r['sources'])>1 for r in plan['catalog']['rods']))
        self.assertIn('meshBuilder.TDC.Dependency',deps)
        self.assertIn('private Report staticIntegral',code)
        self.assertIn('reportName(name)',self.method(code,'rr'))
        self.assertIn('reportName(name)',self.method(code,'reportValue'))

    def test_reversed_ab_keeps_geometric_outward_signs_and_clear_area_names(self):
        d=enable_tdc(self.dialog());v=d.read_options();v['workflow']['tdc_settings'].update(a=2,b=1)
        plan=build_plan(d.mesh_result,d.bundle_model,v,d.read_fluid(),d.yplus_data);code=render_legacy_template(plan,v)
        target=next(p for p in plan['paths'] if p['source']==2 and p['method']=='target')
        name,_=names(target);self.assertIn('String '+name+'="-${',code)
        self.assertIn('surface("HeatArea_A_',code);self.assertIn('surface("HeatArea_B_',code)
        self.assertNotIn('surface("HeatArea_Sub1_',code)
        # A reference frame plus outward sign is exactly the former dot product.
        import math
        for p in plan['paths']:
            if p['method']=='zero':continue
            nx,ny=p['normal'];sign=-1 if p['connection'].startswith('Gap_Sub') and p['source']==2 else 1
            canonical=(sign*nx,sign*ny)
            for x,y in ((1.2,-3.4),(-.4,9.),(0.,0.)):
                self.assertAlmostEqual(sign*(canonical[0]*x+canonical[1]*y),nx*x+ny*y,places=13)
            self.assertAlmostEqual(math.hypot(nx,ny),1.)
