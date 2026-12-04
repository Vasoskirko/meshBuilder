import os,shutil,subprocess,tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from dataclasses import replace
from meshbuilder.starccm.starccm_block_layout import block_groups,layout_support,layout_metadata


class StarBlockLayoutTests(unittest.TestCase):
    def test_explicit_interleaved_unequal_groups_and_legacy_layout(self):
        result=SimpleNamespace(blocks=[None]*6,subchannels_count=2,instances_map=[(7,),(9,),(7,),(9,),(9,),(9,)])
        self.assertEqual(block_groups(result),((1,3),(2,4,5,6)))
        self.assertEqual(block_groups(SimpleNamespace(blocks=[None]*2)),((1,2),))
        self.assertEqual(block_groups(SimpleNamespace(blocks=[None]*12)),(tuple(range(1,7)),tuple(range(7,13))))
        for values in (dict(blocks=[None]*7,subchannels_count=2),dict(blocks=[None]*2,instances_map=[(1,)]),
                       dict(blocks=[None],instances_map=[(True,)]),dict(blocks=[None],instances_map=[(1,)],subchannels_count=2)):
            with self.assertRaises(ValueError):block_groups(SimpleNamespace(**values))

    def test_generated_macro_uses_real_source_order_instead_of_six_block_arithmetic(self):
        from meshbuilder.bundle.bundle_geometry import BundleModel
        from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model
        from meshbuilder.meshing.mesh_core import MeshParams
        from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
        model=BundleModel();selected=[k for k,s in model.subchannels.items() if s.sub_type=='interior'][:2]
        original=build_mesh_from_bundle_model(model,MeshParams(ni=8,nj=5,nz=1),selected_sub_ids=selected)
        order=[value for pair in zip(range(6),range(6,12)) for value in pair]
        reordered=replace(original,blocks=[original.blocks[i] for i in order],
            instances_map=[original.instances_map[i] for i in order],wall_starts=[original.wall_starts[i] for i in order],
            geom_data=[original.geom_data[i] for i in order])
        code=generate_starccm_java_macro('mesh.xyz',reordered,model,{}, {},{})
        self.assertIn('combineBlockGroups(regMgr,meshMgr,blockGroups()',code)
        self.assertIn('groups[0][1]=3;',code);self.assertIn('groups[1][0]=2;',code)
        self.assertNotIn('(s - 1) * 6',code)
        self.assertIn('"block_groups"',code.replace('\\"','"'))

    def test_java_groups_preflight_missing_zones_and_large_chunked_layout(self):
        java=os.environ.get('TMC_JAVA') or shutil.which('java')
        if not java:self.skipTest('JDK unavailable')
        groups=(tuple(range(1,6001)),(6001,6002,6003))
        support=layout_support(groups)
        source='''import java.util.*;
class CheckBlockGroups {
 static class Region {String name;Region(String n){name=n;}void setPresentationName(String n){name=n;}}
 static class RegionManager {Map<String,Region> data=new HashMap<>();Region getRegion(String n){return data.get(n);}}
 static class MeshManager {int calls=0;List<Integer> sizes=new ArrayList<>();void combineRegions(List<Region> zones,boolean a,boolean b,double t,boolean c){calls++;sizes.add(zones.size());}}
 static void require(boolean value,String message){if(!value)throw new AssertionError(message);}
 SUPPORT
 public static void main(String[] args){
  CheckBlockGroups h=new CheckBlockGroups();int[][] groups=h.blockGroups();
  require(groups.length==2 && groups[0].length==6000 && groups[1][2]==6003,"chunked layout");
  RegionManager manager=new RegionManager();MeshManager mesh=new MeshManager();
  for(int i=1;i<=6;i++)manager.data.put("Zone "+i,new Region("Zone "+i));
  List<Region> result=h.combineBlockGroups(manager,mesh,new int[][]{{1,3},{2,4,5,6}},true);
  require(mesh.sizes.equals(Arrays.asList(2,4)),"unequal groups");
  require(result.get(0).name.equals("Subchannel_1") && result.get(1).name.equals("Subchannel_2"),"names");
  mesh=new MeshManager();boolean failed=false;
  try{h.combineBlockGroups(manager,mesh,new int[][]{{1,3},{2,99}},true);}catch(IllegalStateException expected){failed=true;}
  require(failed && mesh.calls==0,"all zones must be checked before any merge");
  mesh=new MeshManager();failed=false;
  try{h.combineBlockGroups(manager,mesh,new int[][]{{1,3},{2,3}},true);}catch(IllegalStateException expected){failed=true;}
  require(failed && mesh.calls==0,"zone reused");
  mesh=new MeshManager();h.combineBlockGroups(manager,mesh,new int[][]{{1}},true);require(mesh.calls==0,"single block merge");
 }
}'''.replace(' SUPPORT',support)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckBlockGroups.java';path.write_text(source)
            run=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
        self.assertEqual(run.returncode,0,run.stdout+run.stderr)

    def test_metadata_remains_bounded_for_large_tables(self):
        import json
        groups=tuple((i,) for i in range(1,40001))
        metadata=layout_metadata(groups)
        self.assertLess(len(json.dumps(metadata)),512)
        self.assertEqual(metadata['zone_count'],40000)
        self.assertEqual(len(metadata['sizes_preview']),32)
        self.assertTrue(metadata['truncated'])
        self.assertNotEqual(metadata['sha256'],layout_metadata(groups[::-1])['sha256'])
