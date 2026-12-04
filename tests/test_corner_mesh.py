"""Actual corner geometries: orientations, radii, layers, conformity and exports."""
import unittest,tempfile,json
from dataclasses import replace
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon
from shapely.ops import unary_union
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.bundle.block_classifier import classify_subchannel_blocks
from meshbuilder.meshing.mesh_core import MeshParams,layer_distribution
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model,fill_subchannel_core
from meshbuilder.meshing.mesh_interface_diagnostics import require_star_conformity
from meshbuilder.geometry.peripheral_common import wall_layout
from meshbuilder.starccm.starccm_prepared_mesh import prepared_geometry,write_prepared_star_bundle


class CornerMeshTests(unittest.TestCase):
    def params(self,**kwargs):
        return replace(MeshParams(ni=9,nz=1,law='wall_core',mode='layer_first_growth',h1=5e-6,wall_layers=4,layer_growth=1.2),**kwargs)
    def full(self,m,ids,p=None,templates=None,blocks=None,mode='controlled_growth'):
        layer=build_mesh_from_bundle_model(m,p or self.params(),selected_sub_ids=ids,
            template_overrides=templates,block_custom_overrides=blocks,allow_nonconformal=True)
        full=fill_subchannel_core(layer,m,core_mode=mode,growth=1.3,max_size=.0008,core_layers=12,allow_nonconformal=True)
        return layer,full
    def assert_valid(self,m,r,ids):
        self.assertTrue(r.complete);self.assertFalse(r.diagnostics['interface_problems'])
        require_star_conformity(r);self.assertIsNotNone(r.physical_plan)
        cells=[]
        for x,y in r.blocks:
            p=np.stack((x,y),-1)*1000
            v=np.stack((p[:-1,:-1],p[1:,:-1],p[1:,1:],p[:-1,1:]),-2)
            cells.extend(Polygon(q) for q in v.reshape(-1,4,2))
        self.assertTrue(all(c.is_valid and c.area>0 for c in cells))
        area=sum(c.area for c in cells);union=unary_union(cells)
        self.assertLess(abs(area-union.area),1e-8)
        self.assertEqual(union.geom_type,'Polygon');self.assertFalse(union.interiors)
        analytic=sum(m.subchannels[sid].a_fluid_mm2 for sid in ids)
        self.assertLess(abs(area-analytic)/analytic,.006)
        self.assertEqual(r.diagnostics['cells_2d'],len(cells))
        self.assertEqual([row[3] for row in r.instances_map],list(range(1,len(r.blocks)+1)))
        for (x,y),node_ids in zip(r.blocks,r.physical_plan.node_ids):
            np.testing.assert_array_equal(np.stack((x,y),-1),r.physical_plan.points[node_ids])
        prepared_geometry(r,m)
    def test_every_corner_orientation_and_two_layer_thicknesses(self):
        m=BundleModel(s_flat=80);corners=[sid for sid,s in m.subchannels.items() if s.sub_type=='corner']
        self.assertEqual(len(corners),12)
        for sid in corners:
            for h1 in (5e-6,20e-6):
                with self.subTest(sid=sid,h1=h1):
                    layer,r=self.full(m,[sid],self.params(h1=h1))
                    self.assertEqual(len(r.blocks),8);self.assertEqual(len(r.interfaces),9)
                    self.assert_valid(m,r,[sid])
                    for widths in layer.all_block_widths:
                        expected=layer_distribution(self.params(h1=h1))[0]
                        np.testing.assert_allclose(widths,np.broadcast_to(expected,widths.shape))
    def test_different_assembly_sizes_and_two_end_remainders(self):
        for size in (35,40,50,60,70,100):
            m=BundleModel(s_flat=size);sid=next(k for k,s in m.subchannels.items() if s.sub_type=='corner')
            with self.subTest(size=size):
                _,r=self.full(m,[sid]);self.assert_valid(m,r,[sid])
                self.assertEqual(len(r.blocks),10 if size<=50 else 8)
                self.assertEqual(len(r.interfaces),12 if size<=50 else 9)

    def test_guide_instrument_diameters_on_either_rod(self):
        for which in (0,1):
            for kind,diameter in (('guide',10.3),('guide',12.),('instrument',8.)):
                m=BundleModel(s_flat=80);s=m.subchannels[54];rod=m.rods[s.rod_ids[which]]
                rod.rod_type=kind;rod.diameter=diameter;m.calc_hydraulics(s)
                with self.subTest(which=which,kind=kind,diameter=diameter):
                    _,r=self.full(m,[54]);self.assert_valid(m,r,[54])
                    types={f.rod_type for f in r.physical_plan.physical_faces if f.kind=='rod'}
                    self.assertIn(kind,types)
                    templates,_=classify_subchannel_blocks(m,[54]);self.assertEqual(len(templates),8)
    def test_peripheral_corner_corner_corner_and_three_types_together(self):
        m=BundleModel(s_flat=80)
        for ids,count,interfaces in (([54,55],14,17),([54,71],16,20),([29,54,55,71],28,36)):
            with self.subTest(ids=ids):
                _,r=self.full(m,ids);self.assertEqual(len(r.blocks),count);self.assertEqual(len(r.interfaces),interfaces)
                self.assert_valid(m,r,ids)
                self.assertGreaterEqual(len(r.physical_plan.source_contacts),2)
    def test_mixed_neighbors_with_guide_and_instrument_rods(self):
        m=BundleModel(s_flat=80)
        for rid,kind,diameter in ((21,'guide',12.),(27,'instrument',8.)):
            m.rods[rid].rod_type=kind;m.rods[rid].diameter=diameter
        for sub in m.subchannels.values():m.calc_hydraulics(sub)
        for ids in ([54,55],[54,71],[29,54,55,71]):
            with self.subTest(ids=ids):
                _,r=self.full(m,ids);self.assert_valid(m,r,ids)

    def test_shell_template_counts_metrics_and_refill_keep_layer(self):
        m=BundleModel(s_flat=80);p=self.params();templates,_=classify_subchannel_blocks(m,[54,71])
        shell=replace(p,wall_layers=6,h1=8e-6)
        overrides={tid:shell for tid,t in templates.items() if t.rod_type=='shell'}
        layer,r=self.full(m,[54,71],p,templates=overrides);self.assert_valid(m,r,[54,71])
        for metric,(x,y),widths,original in zip(r.block_metrics,r.blocks,layer.all_block_widths,layer.blocks):
            self.assertEqual(metric.nj,x.shape[1])
            expected=6 if 'Оболочка' in metric.rod_name else 4
            self.assertEqual(widths.shape[1],expected)
            np.testing.assert_allclose(x[:,:original[0].shape[1]],original[0],atol=1e-15,rtol=0)
        for mode in ('fixed_count','aspect_alignment'):
            _,r=self.full(m,[54],p,mode=mode);self.assert_valid(m,r,[54])
    def test_all_existing_normal_laws_and_hermite(self):
        m=BundleModel(s_flat=80)
        for law in ('uniform','geometric','tanh','sinh','power'):
            p=self.params(law=law,mode='shape_count' if law=='uniform' else 'first_count',nj=13)
            for hermite in (False,True):
                with self.subTest(law=law,hermite=hermite):
                    r=build_mesh_from_bundle_model(m,p,selected_sub_ids=[54],hermite_tfi=hermite)
                    self.assert_valid(m,r,[54])
    def test_nonconformal_remainder_is_reported_and_star_is_blocked(self):
        m=BundleModel(s_flat=80);p=self.params(law='uniform',mode='shape_count',nj=9)
        r=build_mesh_from_bundle_model(m,p,selected_sub_ids=[54,71],block_custom_overrides={(54,6):replace(p,ni=13)},allow_nonconformal=True)
        self.assertTrue(r.diagnostics['interface_problems']);self.assertIsNone(r.physical_plan)
        with self.assertRaises(ValueError):require_star_conformity(r)
    def test_invalid_layers_geometry_and_shared_height_fail_without_mutation(self):
        m=BundleModel(s_flat=80);before=m.export_dict();p=self.params()
        for bad in (replace(p,h1=.01),replace(p,h1=float('nan')),replace(p,wall_layers=True)):
            with self.assertRaises(ValueError):build_mesh_from_bundle_model(m,bad,selected_sub_ids=[54])
            self.assertEqual(before,m.export_dict())
        with self.assertRaises(ValueError):build_mesh_from_bundle_model(m,p,selected_sub_ids=[54],block_custom_overrides={(54,7):replace(p,nz=2)})
        layer=build_mesh_from_bundle_model(m,p,selected_sub_ids=[54])
        original=[(x.copy(),y.copy()) for x,y in layer.blocks]
        with self.assertRaises(ValueError):fill_subchannel_core(layer,m,core_mode='controlled_growth',growth=1.,max_cells=1)
        for a,b in zip(original,layer.blocks):
            for x,y in zip(a,b):np.testing.assert_array_equal(x,y)
        m.subchannels[54].polygon_points[0][0]+=.1
        with self.assertRaises(ValueError):wall_layout(m,54)
    def test_macro_bundle_has_eight_zones_and_physical_shells_and_stale_guard(self):
        m=BundleModel(s_flat=80);_,r=self.full(m,[54,71])
        with tempfile.TemporaryDirectory() as tmp:
            paths=write_prepared_star_bundle(tmp,'corner.xyz',r.physical_plan,r.params,m)
            self.assertTrue(all(p.is_file() for p in paths));meta=json.loads(paths[1].read_text())
            self.assertEqual(len(meta['blocks']),16);self.assertTrue(meta['physical_faces'])
            self.assertFalse(meta['star_runtime_verified'])
        from meshbuilder.starccm.starccm_export_geometry import export_geometry
        blocks=list(r.blocks);x,y=blocks[-1];blocks[-1]=(x+1e-4,y)
        with self.assertRaises(ValueError):export_geometry(replace(r,blocks=blocks),m)
