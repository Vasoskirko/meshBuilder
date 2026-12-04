import unittest
import numpy as np
from scipy.spatial import cKDTree
from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.geometry.peripheral_six import build_six_peripheral
from test_peripheral_rod_layers import block_edges


class PeripheralSixTests(unittest.TestCase):
    def model(self):
        m=BundleModel(s_flat=80)
        return m,next(s for s in m.subchannels.values() if s.sub_type=='peripheral')

    def test_rotated_walls_layers_and_six_conformal_contacts(self):
        m,_=self.model()
        for side in range(6):
            sub=next(s for s in m.subchannels.values() if s.sub_type=='peripheral' and s.wall_side==side)
            blocks,info=build_six_peripheral(m,sub.sub_id,17,9,rod_cells=3,shell_cells=4)
            self.assertEqual(len(blocks),6)
            self.assertEqual([b[0].shape[1] for b in blocks],[12,12,13,13,12,12])
            edges=block_edges(blocks)
            matches=sum(a!=b and u.shape==v.shape and (np.allclose(u,v,rtol=0,atol=1e-13) or np.allclose(u,v[::-1],rtol=0,atol=1e-13))
                        for i,(a,u) in enumerate(edges) for b,v in edges[i+1:])
            self.assertEqual(matches,6)
            area=0.
            for i,(x,y) in enumerate(blocks):
                p=np.stack((x,y),-1);v=np.stack((p[:-1,:-1],p[1:,:-1],p[1:,1:],p[:-1,1:]),-2)
                areas=.5*np.sum(v[...,0]*np.roll(v[...,1],-1,-1)-v[...,1]*np.roll(v[...,0],-1,-1),-1)
                self.assertTrue(np.all(areas>0));area+=areas.sum()
                n=info['wall_cells'][i]
                if i in (2,3):
                    wall=np.asarray(m.hex_vertices[sub.wall_side])*1e-3
                    end=np.asarray(m.hex_vertices[(sub.wall_side+1)%6])*1e-3
                    normal=np.array([-(end-wall)[1],(end-wall)[0]]);normal/=np.linalg.norm(normal)
                    distances=np.abs((p[:,:n+1]-p[:,0,None])@normal);thickness=.0003
                else:
                    rod=min((m.rods[r] for r in sub.rod_ids),key=lambda r:abs(np.linalg.norm(p[0,0]-np.array([r.x,r.y])*1e-3)-r.diameter*.0005))
                    distances=np.linalg.norm(p[:,:n+1]-np.array([rod.x,rod.y])*1e-3,axis=-1)-rod.diameter*.0005;thickness=.0002
                expected=np.r_[0.,np.cumsum(1.2**np.arange(n))];expected*=thickness/expected[-1]
                np.testing.assert_allclose(distances,np.broadcast_to(expected,distances.shape),atol=2e-13)
            self.assertLess(abs(area*1e6-sub.a_fluid_mm2)/sub.a_fluid_mm2,.002)

    def test_equal_rods_reflection_and_thickness_changes_keep_topology(self):
        m,s=self.model();a,b=[np.array([m.rods[r].x,m.rods[r].y])*1e-3 for r in s.rod_ids]
        tangent=(b-a)/np.linalg.norm(b-a);middle=(a+b)/2
        for thickness in (.00005,.0005):
            blocks,_=build_six_peripheral(m,s.sub_id,13,9,rod_thickness=thickness,shell_thickness=thickness,rod_cells=3,shell_cells=3)
            p=np.concatenate([np.stack(b,-1).reshape(-1,2) for b in blocks])
            reflected=p-2*((p-middle)@tangent)[:,None]*tangent
            self.assertLess(cKDTree(p).query(reflected)[0].max(),1e-12)
            self.assertEqual(len(blocks),6)

    def test_unequal_rods_and_invalid_inputs(self):
        m,s=self.model();m.rods[s.rod_ids[0]].diameter=10.3
        blocks,info=build_six_peripheral(m,s.sub_id,9,7,rod_cells=2,shell_cells=3)
        self.assertEqual(len(blocks),6);self.assertIn(info['alignment_used'],(0.,1.))
        before=m.export_dict()
        for kwargs in ({'rod_thickness':float('nan')},{'rod_thickness':.01},{'ni':True},{'shell_cells':0},{'alignment':7}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):build_six_peripheral(m,s.sub_id,**kwargs)
        self.assertEqual(before,m.export_dict())
