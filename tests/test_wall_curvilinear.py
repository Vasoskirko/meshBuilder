"""Common engine, source coverage and physical exports for curved shell topology."""
import unittest,tempfile
from dataclasses import replace
from pathlib import Path
import numpy as np
from shapely.geometry import Polygon,Point
from shapely.ops import unary_union
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.bundle.block_classifier import classify_subchannel_blocks
from meshbuilder.meshing.mesh_core import MeshParams
from meshbuilder.meshing.mesh_subchannel import build_mesh_from_bundle_model,fill_subchannel_core
from meshbuilder.meshing.mesh_interface_diagnostics import require_star_conformity
from meshbuilder.geometry.peripheral_common import wall_layout
from meshbuilder.geometry.wall_curvilinear import validate_topology
from meshbuilder.starccm.starccm_prepared_mesh import prepared_geometry,write_prepared_star_bundle

class CurvilinearWallTests(unittest.TestCase):
    def model(self,size=80,factor=1):
        m=BundleModel(s_flat=size);m.wall_topology=dict(partition='curved',corner_divisions=factor);return m
    def params(self,**kwargs):
        return replace(MeshParams(ni=9,nz=1,law='wall_core',mode='layer_growth',wall_layers=8,layer_thickness=.00005,layer_growth=1.15),**kwargs)
    def full(self,m,ids,p=None,**kwargs):
        layer=build_mesh_from_bundle_model(m,p or self.params(),selected_sub_ids=ids,allow_nonconformal=True,**kwargs)
        full=fill_subchannel_core(layer,m,core_mode='controlled_growth',growth=1.4,max_size=.0008,allow_nonconformal=True)
        return layer,full
    def valid(self,m,r,ids):
        self.assertTrue(r.complete);self.assertFalse(r.diagnostics['interface_problems']);require_star_conformity(r)
        self.assertIsNotNone(r.physical_plan);self.assertGreater(r.diagnostics['min_jacobian'],0)
        cells=[]
        for x,y in r.blocks:
            p=np.stack((x,y),-1)*1000;v=np.stack((p[:-1,:-1],p[1:,:-1],p[1:,1:],p[:-1,1:]),-2)
            cells.extend(Polygon(q) for q in v.reshape(-1,4,2))
        self.assertTrue(all(c.is_valid and c.area>0 for c in cells))
        union=unary_union(cells);self.assertLess(abs(sum(c.area for c in cells)-union.area),1e-7)
        domain=unary_union([Polygon(m.subchannels[sid].polygon_points) for sid in ids])
        rods=[r for r in m.rods.values() if domain.distance(Point(r.x,r.y))<r.diameter/2]
        outer=unary_union([Point(r.x,r.y).buffer(r.diameter/2/np.cos(np.pi/2048),quad_segs=512) for r in rods])
        self.assertLess(domain.difference(outer).difference(union).area,1e-7)
        self.assertLess(union.difference(domain).area,1e-7)
        self.assertLess(abs(sum(c.area for c in cells)-sum(m.subchannels[sid].a_fluid_mm2 for sid in ids))/sum(m.subchannels[sid].a_fluid_mm2 for sid in ids),.006)
        prepared_geometry(r,m)
    def test_all_shell_orientations_and_corners_two_thicknesses(self):
        m=self.model()
        ids=[next(k for k,s in m.subchannels.items() if s.sub_type=='peripheral' and s.wall_side==side) for side in range(6)]
        ids += [k for k,s in m.subchannels.items() if s.sub_type=='corner']
        for sid in ids:
            for thickness in (.00005,.00030):
                with self.subTest(sid=sid,thickness=thickness):
                    _,r=self.full(m,[sid],self.params(layer_thickness=thickness));self.valid(m,r,[sid])
    def test_corner_divisions_counts_and_mixed_internal_neighbors(self):
        for factor in (1,2,3,4):
            m=self.model(factor=factor)
            for ids,count in (([54],2+6*factor),([54,55],8+6*factor),([54,71],4+12*factor),([29,54,55,71],16+12*factor)):
                with self.subTest(factor=factor,ids=ids):
                    _,r=self.full(m,ids);self.valid(m,r,ids);self.assertEqual(len(r.blocks),count)
                    self.assertEqual(len(classify_subchannel_blocks(m,ids)[1]),count)
                    if len(ids)>1:self.assertTrue(r.physical_plan.source_contacts)
    def test_two_corner_remainders_and_different_diameters(self):
        for factor in (1,2,4):
            m=self.model(40,factor);sid=next(k for k,s in m.subchannels.items() if s.sub_type=='corner')
            _,r=self.full(m,[sid]);self.valid(m,r,[sid]);self.assertEqual(len(r.blocks),2+8*factor)
        for which in (0,1):
            m=self.model(factor=2);s=m.subchannels[54]
            for rid,kind,d in zip(s.rod_ids,(('guide','instrument') if which==0 else ('instrument','guide')),((12.,8.) if which==0 else (8.,12.))):
                m.rods[rid].diameter=d;m.rods[rid].rod_type=kind
            for sub in m.subchannels.values():m.calc_hydraulics(sub)
            _,r=self.full(m,[54,55,71]);self.valid(m,r,[54,55,71])
    def test_shell_override_core_refill_keeps_layer_and_geometry(self):
        m=self.model(factor=2);p=self.params();rows,center=wall_layout(m,54)
        before=[row['opposite_sample'](17) for row in rows]
        templates,_=classify_subchannel_blocks(m,[54]);shell=replace(p,wall_layers=5,layer_thickness=.00008)
        layer,r=self.full(m,[54],p,template_overrides={k:shell for k,t in templates.items() if t.rod_type=='shell'})
        for mode in ('fixed_count','aspect_alignment'):
            r=fill_subchannel_core(layer,m,core_mode=mode,growth=1.4,max_size=.0008,core_layers=14,allow_nonconformal=True)
            self.valid(m,r,[54])
            for old,new in zip(layer.blocks,r.blocks):
                for a,b in zip(old,new):np.testing.assert_array_equal(a,b[:,:a.shape[1]])
        after,c=wall_layout(m,54);np.testing.assert_array_equal(center,c)
        for old,row in zip(before,after):np.testing.assert_array_equal(old,row['opposite_sample'](17))
    def test_common_normal_laws_and_hermite(self):
        m=self.model(factor=2)
        for law in ('uniform','geometric','tanh','sinh','power'):
            for hermite in (False,True):
                with self.subTest(law=law,hermite=hermite):
                    p=self.params(law=law,mode='shape_count' if law=='uniform' else 'first_count',nj=11,h1=5e-6,shape=1.2)
                    r=build_mesh_from_bundle_model(m,p,selected_sub_ids=[54,55],hermite_tfi=hermite)
                    self.valid(m,r,[54,55])
    def test_invalid_geometry_thick_layer_and_incompatible_overrides(self):
        for value in (True,0,5,1.5):
            with self.assertRaises(ValueError):validate_topology(dict(partition='curved',corner_divisions=value))
        m=self.model();s=m.subchannels[54];m.rods[s.rod_ids[0]].diameter=13.8
        with self.assertRaisesRegex(ValueError,'пересекают'):wall_layout(m,54)
        m=self.model()
        with self.assertRaises(ValueError):self.full(m,[54],self.params(layer_thickness=.0015))
        m.wall_topology['corner_divisions']=2
        layer=build_mesh_from_bundle_model(m,self.params(),selected_sub_ids=[54],block_custom_overrides={1:self.params(ni=13)},allow_nonconformal=True)
        full=fill_subchannel_core(layer,m,core_mode='controlled_growth',growth=1.4,max_size=.0008,allow_nonconformal=True)
        self.assertTrue(full.diagnostics['interface_problems'])
        with self.assertRaises(ValueError):build_mesh_from_bundle_model(m,self.params(),selected_sub_ids=[54],block_custom_overrides={1:self.params(ni=13)})
    def test_physical_export_with_subdivided_corner(self):
        m=self.model(factor=3);_,r=self.full(m,[54,55,71]);self.valid(m,r,[54,55,71])
        with tempfile.TemporaryDirectory() as tmp:
            paths=write_prepared_star_bundle(tmp,'curved.xyz',r.physical_plan,r.params,m)
            self.assertTrue(paths)
            self.assertTrue(any(Path(tmp).glob('*.java')))

    def test_symmetric_peripheral_templates_remain_mirrored(self):
        m=self.model();templates,instances=classify_subchannel_blocks(m,[55])
        self.assertEqual(len(templates),3)
        for a,b in ((0,5),(1,4),(2,3)):self.assertEqual(instances[a].template_id,instances[b].template_id)
