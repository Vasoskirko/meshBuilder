from dataclasses import replace
import math
from pathlib import Path
import re
import tempfile
import unittest

from shapely.geometry import Polygon

from meshbuilder.bundle.bundle_geometry import BundleModel
from meshbuilder.meshing.mesh_core import MeshParams, generate_mesh
from meshbuilder.starccm.starccm_export_profile import load_profile, save_profile, validate_options
from meshbuilder.starccm.starccm_flow_defaults import calculator_mass_flow
from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
from meshbuilder.starccm.starccm_surface_catalog import surface_catalog
import test_corner_mesh


def parameter(code, name):
    return float(re.search(r'"' + name + r'",\s*([\d.eE+-]+),', code)[1])


class NominalStarGeometryTests(unittest.TestCase):
    def test_reynolds_based_flow_is_invariant_to_mesh_resolution(self):
        model = BundleModel(s_flat=80)
        model.apply_rod_change((0, 0), 'guide', 10.3)
        model.apply_rod_change((2, 0), 'instrument', 10.)
        ids = [next(sid for sid, sub in model.subchannels.items() if sub.sub_type == kind)
               for kind in ('interior', 'peripheral', 'corner', 'guide_sub', 'instrument_sub')]
        builder = test_corner_mesh.CornerMeshTests()
        fluid = dict(density=800., dyn_vis=0.001)
        yplus = dict(reynolds=5000.125)
        geom_a = math.fsum(model.subchannels[sid].a_fluid_mm2 * 1e-6 for sid in ids)
        geom_p = math.fsum(model.subchannels[sid].p_wet_mm * 1e-3 for sid in ids)
        expected_g = yplus['reynolds'] * fluid['dyn_vis'] * geom_p / 4
        expected = []
        mesh_areas = []
        mesh_perimeters = []
        for ni in (9, 13):
            _, mesh = builder.full(model, ids, builder.params(ni=ni))
            for fuse in (False, True):
                with self.subTest(ni=ni, fuse=fuse):
                    catalog = surface_catalog(mesh, model, rod_mode='by_rod', fuse=fuse)
                    caps = [cap for cap in catalog['endcaps'] if cap['role'] == 'Inlet']
                    areas = {n: model.subchannels[sid].a_fluid_mm2 * 1e-6
                             for n, sid in enumerate(dict.fromkeys(mesh.physical_plan.block_source_ids), 1)}
                    pairs = [dict(first=cap['id'], second=cap['id'].replace('Inlet', 'Outlet'),
                                  kind='fully_developed', mass_flow=1., mass_flow_auto=True)
                             for cap in caps]
                    options = validate_options(dict(
                        inter_fuse=fuse, inlet_outlet_mode='single' if fuse else 'by_subchannel',
                        region_mode='monolithic' if fuse else 'by_subchannel', rod_wall_mode='by_rod',
                        workflow=dict(fluid=fluid, boundary_pairs=pairs)))
                    code = generate_starccm_java_macro('mesh.xyz', mesh, model, fluid, yplus, options)
                    a, p = parameter(code, 'S_in'), parameter(code, 'P_wet')
                    dh = 4 * a / p
                    velocity = yplus['reynolds'] * fluid['dyn_vis'] / (fluid['density'] * dh)
                    flow = fluid['density'] * velocity * a
                    self.assertEqual((a, p), (geom_a, geom_p))
                    self.assertEqual(parameter(code, 'Re_in'), yplus['reynolds'])
                    self.assertAlmostEqual(flow, expected_g)
                    expected.append((a, p, dh, velocity, flow))
                    for definition in ('4*${S_in}/${P_wet}', '${Re_in}*${dynvis}/${D_hyd}',
                                       '${rhoW_in}/${rho}', '${rho}*${U_b}*${S_in}'):
                        self.assertIn(f'"{definition}"', code)
                    region_flows = []
                    for cap in caps:
                        source = cap['sources'][0]
                        definition = '${G_subchannel}'
                        if not fuse:
                            source_a = parameter(code, f'S_in_Sub{source}')
                            self.assertEqual(source_a, areas[source])
                            definition += f'*${{S_in_Sub{source}}}/${{S_in}}'
                        self.assertIn(f'getFullyDevelopedMassFlowRate().setDefinition("{definition}")', code)
                        region_flow = calculator_mass_flow(catalog, fluid, yplus, cap['id'])
                        self.assertAlmostEqual(region_flow, expected_g if fuse else expected_g * areas[source] / geom_a)
                        region_flows.append(region_flow)
                    self.assertAlmostEqual(math.fsum(region_flows), expected_g)
                    if fuse:
                        area_mesh = parameter(code, 'S_in_Mesh')
                        independent_a = math.fsum(Polygon([
                            (x[i, j], y[i, j]), (x[i+1, j], y[i+1, j]),
                            (x[i+1, j+1], y[i+1, j+1]), (x[i, j+1], y[i, j+1]),
                        ]).area for x, y in mesh.blocks for i in range(x.shape[0]-1) for j in range(x.shape[1]-1))
                        self.assertAlmostEqual(area_mesh, independent_a, places=14)
                        self.assertNotEqual(area_mesh, geom_a)
                        mesh_areas.append(area_mesh)
                        mesh_perimeters.append(parameter(code, 'P_wet_Mesh'))
        self.assertTrue(all(values == expected[0] for values in expected))
        self.assertNotEqual(*mesh_areas)
        self.assertNotEqual(*mesh_perimeters)

    def test_invalid_section_geometry_fails_without_fallback(self):
        model = BundleModel(s_flat=80)
        sid = next(k for k, s in model.subchannels.items() if s.sub_type == 'interior')
        builder = test_corner_mesh.CornerMeshTests()
        _, mesh = builder.full(model, [sid])
        sub = model.subchannels[sid]
        for field, value, message in (('a_fluid_mm2', math.nan, 'Номинальная площадь'),
                                      ('p_wet_mm', 0., 'Номинальный смоченный периметр')):
            with self.subTest(field=field):
                previous = getattr(sub, field)
                setattr(sub, field, value)
                try:
                    with self.assertRaisesRegex(ValueError, message):
                        generate_starccm_java_macro('mesh.xyz', mesh, model, {}, {}, {})
                finally:
                    setattr(sub, field, previous)
        standalone = generate_mesh(MeshParams(ni=8, nj=20, nz=1))
        collapsed = replace(standalone, blocks=[(x*0, y*0) for x, y in standalone.blocks])
        with self.assertRaisesRegex(ValueError, 'Площадь построенной сетки'):
            generate_starccm_java_macro('mesh.xyz', collapsed, None, {}, {}, {})

    def test_profile_roundtrip_keeps_automatic_and_explicit_flow_sources(self):
        pairs = [dict(first='Inlet_s1', second='Outlet_s1', kind='fully_developed', mass_flow=.15, mass_flow_auto=True),
                 dict(first='Inlet_s2', second='Outlet_s2', kind='fully_developed', mass_flow=.27)]
        options = validate_options(dict(workflow=dict(boundary_pairs=pairs)))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'star.json'
            save_profile(options, path)
            options = load_profile(path, 2)
            self.assertEqual(options['workflow']['boundary_pairs'], pairs)
        model = BundleModel(s_flat=80)
        ids = [sid for sid, sub in model.subchannels.items() if sub.sub_type == 'interior'][:2]
        _, mesh = test_corner_mesh.CornerMeshTests().full(model, ids)
        code = generate_starccm_java_macro('mesh.xyz', mesh, model, {}, {}, options)
        self.assertIn('getFullyDevelopedMassFlowRate().setDefinition("${G_subchannel}*${S_in_Sub1}/${S_in}")', code)
        self.assertIn(f'getFullyDevelopedMassFlowRate().setDefinition("{.27:.16e}")', code)
        self.assertIn('abs(${MassFlow_Inlet_TotalReport} + ${MassFlow_Outlet_TotalReport})', code)
        self.assertIn('createHeatReport(sim, "Heat_Flux_Rods_Total", thermalRods, reportCounts);', code)
