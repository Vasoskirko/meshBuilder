import json,os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from dataclasses import replace
import numpy as np
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.meshing.mesh_core import MeshParams
from test_physical_boundaries import preview_plan
from meshbuilder.starccm.starccm_physical_boundaries import with_physical_boundaries
from meshbuilder.starccm.starccm_prepared_mesh import as_star_mesh,write_prepared_star_bundle
from meshbuilder.starccm.starccm_export_geometry import export_geometry,domain_expression
from meshbuilder.starccm.starccm_surface_catalog import surface_catalog
from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro


class PreparedStarMacroTests(unittest.TestCase):
    def example(self):
        model=BundleModel(s_flat=80);sid=next(k for k,s in model.subchannels.items() if s.sub_type=='peripheral')
        plan,owners=preview_plan(model,sid)
        return model,with_physical_boundaries(plan,model,owners),MeshParams(nz=2,z_len=.05)

    def test_peripheral_macro_uses_physical_shell_rod_gap_and_polygon_masks(self):
        model=BundleModel(s_flat=80)
        for sid,sub in model.subchannels.items():
            if sub.sub_type!='peripheral':continue
            plan,owners=preview_plan(model,sid)
            result=as_star_mesh(with_physical_boundaries(plan,model,owners),MeshParams(nz=1),model)
            signatures,domains=export_geometry(result,model)
            self.assertEqual({int(row[0]) for row in signatures},{0,1,2})
            self.assertEqual(domain_expression(domains[0]['triangle']).count('>=-1e-16'),4)
            for fuse in (False,True):
                catalog=surface_catalog(result,model,'by_rod',fuse)
                self.assertTrue(catalog['shells']);self.assertEqual(len(catalog['sides']),3)
                heat={r['id']:1000. for r in catalog['rods'] if r['kind']=='fuel'}
                self.assertFalse(set(heat)&{s['id'] for s in catalog['shells']})
                code=generate_starccm_java_macro('prepared.xyz',result,model,{}, {},
                    dict(workflow=dict(heat_enabled=True,heat_values=heat),enable_thermal=True,inter_fuse=fuse,rod_wall_mode='by_rod'))
                self.assertIn('groups[0]=new int[10];',code)
                self.assertIn('identity <= -2',code)
                self.assertIn('shell_',code)
                self.assertIn('createParam(sim',code)
                if fuse:self.assertIn('SubchannelMask_1',code)

    def test_java_executes_actual_physical_surface_classifier(self):
        java=os.environ.get('TMC_JAVA') or shutil.which('java')
        if not java:self.skipTest('JDK unavailable')
        if 'jdk.compiler' not in subprocess.run([java,'--list-modules'],capture_output=True,text=True).stdout:self.skipTest('JDK compiler unavailable')
        model,plan,params=self.example();result=as_star_mesh(plan,params,model)
        code=generate_starccm_java_macro('prepared.xyz',result,model,{}, {},{})
        method=code[code.index('    private int classifyBoundary'):code.index('    private void registerReport')]
        rows,_=export_geometry(result,model)
        literals=',\n'.join('{'+','.join(str(float(v)) for v in row)+'}' for row in rows)
        source='''import java.util.*;
import javax.tools.*;
import com.sun.source.util.JavacTask;
class CheckPhysicalClassifier {
METHOD
public static void main(String[] args) throws Exception {
 CheckPhysicalClassifier h=new CheckPhysicalClassifier();
 double[][] rows=new double[][] {ROWS};
 for(double[] row:rows) {
  int expected=row[0]==2 ? -2-(int)row[1] : (row[0]==0 ? 0 : 1+(int)row[1]);
  if(h.classifyBoundary(row[2],row[3],row[4],rows)!=expected)throw new AssertionError("wrong role");
 }
 if(h.classifyBoundary(1e9,1e9,1e9,rows)!=-1)throw new AssertionError("unknown role");
 double[][] ambiguous={{2,0,1,0,0},{0,0,1,0,0}};boolean failed=false;
 try{h.classifyBoundary(1,0,0,ambiguous);}catch(IllegalStateException expected){failed=true;}
 if(!failed)throw new AssertionError("shell ambiguity ignored");
 JavaCompiler compiler=ToolProvider.getSystemJavaCompiler();
 DiagnosticCollector<JavaFileObject> diagnostics=new DiagnosticCollector<>();
 try(StandardJavaFileManager files=compiler.getStandardFileManager(diagnostics,null,null)) {
  JavacTask task=(JavacTask)compiler.getTask(null,files,diagnostics,List.of("-proc:none"),null,files.getJavaFileObjects(args[0]));
  task.parse();
  for(Diagnostic<?> diagnostic:diagnostics.getDiagnostics())if(diagnostic.getKind()==Diagnostic.Kind.ERROR)throw new AssertionError(diagnostic.toString());
 }
}
}'''.replace('METHOD',method).replace('ROWS',literals)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckPhysicalClassifier.java';path.write_text(source)
            macro=Path(tmp)/'setup_starccm_subchannels.java';macro.write_text(code)
            run=subprocess.run([java,str(path),str(macro)],capture_output=True,text=True,timeout=60)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_complete_bundle_and_stale_or_unsupported_input_guards(self):
        model,plan,params=self.example()
        with tempfile.TemporaryDirectory() as tmp:
            paths=write_prepared_star_bundle(tmp,'peripheral.xyz',plan,params,model)
            self.assertEqual(len(paths),3);self.assertTrue(all(path.is_file() for path in paths))
            metadata=json.loads(paths[1].read_text())
            self.assertTrue(metadata['star_setup_ready']);self.assertFalse(metadata['star_runtime_verified'])
            self.assertTrue(metadata['physical_faces'])
            self.assertIn('peripheral.xyz',paths[2].read_text())
            before={p.name:p.read_bytes() for p in paths}
            from unittest.mock import patch
            real_replace=os.replace
            def fail_java(source,target):
                if Path(target)==paths[2]:raise OSError('simulated macro publication failure')
                return real_replace(source,target)
            with patch('meshbuilder.starccm.starccm_tmc_export.os.replace',side_effect=fail_java):
                with self.assertRaises(OSError):write_prepared_star_bundle(tmp,'peripheral.xyz',plan,replace(params,nz=3),model)
            self.assertEqual(before,{p.name:p.read_bytes() for p in paths})
            self.assertEqual(len(list(Path(tmp).iterdir())),3)
            with self.assertRaises(ValueError):write_prepared_star_bundle(tmp,'../bad.xyz',plan,params,model)
            with self.assertRaises(ValueError):write_prepared_star_bundle(tmp,'peripheral.xyz',plan,params,model,options={'inner_fuse':False})
            self.assertEqual(before,{p.name:p.read_bytes() for p in paths})
        result=as_star_mesh(plan,params,model)
        blocks=list(result.blocks);x,y=blocks[0];blocks[0]=(x+1e-4,y)
        with self.assertRaises(ValueError):export_geometry(replace(result,blocks=blocks),model)
        with self.assertRaises(ValueError):as_star_mesh(replace(plan,physical_faces=()),params,model)
        with self.assertRaises(ValueError):generate_starccm_java_macro('bad.xyz',result,model,{}, {},{'workflow':{'tdc_enabled':True}})
