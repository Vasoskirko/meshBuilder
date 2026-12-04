"""Keep the physical windows while removing irrelevant scalar mean chains."""
import json,re,unittest
import test_unified_tdc as fixture
from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller
from meshbuilder.starccm.tdc.starccm_tdc_statistics import scalar_signals,statistics_manifest


class CompactStatisticsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass()
        cls.app=fixture.UnifiedTdcTests.app
        cls.mesh=fixture.UnifiedTdcTests.mesh
        cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan

    def configured(self,periodic=True):
        d=fixture.enable_tdc(self.dialog());d.blocks_per_run.setValue(5)
        if periodic:
            left=[r for r in d._surface_catalog['sides'] if r['source']==1 and not r['shared']]
            right=[r for r in d._surface_catalog['sides'] if r['source']==2 and not r['shared']]
            for a,b in zip(left,right):d._pairs.append(dict(first=a['id'],second=b['id'],kind='periodic'))
        return d

    def test_explicit_signal_registry_and_field_preservation(self):
        d=self.configured();p=self.plan(d);o=d.read_options()
        signals=scalar_signals(p,True);self.assertEqual(len(signals),12)
        self.assertFalse(any(any(s in name for s in ('CFL','MassFluxRef','SensibleEnergy','WallHeating','VolumeSource')) for name in signals))
        code=render_native_controller(p,o)
        self.assertNotIn('name.matches(".*(MassFlow|Imbalance',code)
        self.assertIn('if(!scalarSignals.contains(r.getPresentationName()))return;',code)
        for name in signals:self.assertIn('"TDC_'+name+'"',code)
        self.assertNotIn('surface("Target_B_Advective"',code)
        self.assertIn('surface("Target_AbsMassFlow"',code)
        self.assertNotIn('expression("AllTime_MassFluxRef",',code)
        self.assertIn('"Mean_AllTime_Velocity_k"',code)
        self.assertLess(code.index('if(name.contains("CFL"))return "Numerics";'),code.index('if(name.contains("Mean_")'))
        manifest=statistics_manifest(p,o)
        self.assertEqual(manifest['scalar_means'],12)
        self.assertEqual(manifest['energy_snapshots'],0)
        self.assertEqual(manifest['field_means'],10)
        self.assertEqual(manifest['target_field_means'],2)
        self.assertEqual(manifest['total_field_mean_monitors'],12)

    def test_zero_sides_are_direct_constants_and_not_sampled(self):
        d=self.configured(False);p=self.plan(d);o=d.read_options()
        signals=scalar_signals(p,True)
        self.assertNotIn('A_OtherOut',signals);self.assertNotIn('B_OtherOut',signals)
        code=render_native_controller(p,o)
        self.assertNotIn('expression("AllTime_A_OtherOut",',code)
        self.assertNotIn('expression("A_OtherOut",',code)
        self.assertIn('expression("AllTime_Exchange_A_W","${TDC_AllTime_A_Exchange_NoStorageReport}"',code)
        self.assertNotIn('surface("Path_'+next(x['id'] for x in p['paths'] if x['method']=='target')+'_MassFlowOut"',code)
        for path in p['paths']:
            if path['method']=='zero':
                self.assertIn('Zero-flux BC changed: '+path['id'],code)
                self.assertNotIn('expression("Path_'+path['id']+'_Out"',code)

    def test_only_target_is_decomposed_and_other_side_totals_keep_checks(self):
        for fuse in (True,False):
            d=self.configured();options=d.read_options()
            if not fuse:
                options.update(inter_fuse=False,region_mode='by_subchannel',inlet_outlet_mode='by_subchannel')
                options['workflow']['boundary_pairs']=[p for p in options['workflow']['boundary_pairs'] if p['kind']=='periodic']+[dict(first=f'Inlet_s{i}',second=f'Outlet_s{i}',kind='fully_developed',mass_flow=.1,mass_flow_auto=True) for i in (1,2)]
            from meshbuilder.starccm.tdc.starccm_tdc_plan import build_plan
            p=build_plan(d.mesh_result,d.bundle_model,options,d.read_fluid(),d.yplus_data);code=render_native_controller(p,options)
            self.assertIn('surface("Target_A_Advective"',code)
            self.assertIn('surface("Target_A_Molecular"',code)
            self.assertIn('surface("Target_A_Diffusive"',code)
            for path in p['paths']:
                if path['method'] in ('target','zero','report'):continue
                stem='Path_'+path['id']
                self.assertIn('surface("'+stem+'_Out"',code)
                self.assertIn('ff("'+stem+'_TotalHeatFlux"',code)
                for removed in ('Advective','Diffusive'):
                    self.assertNotIn('surface("'+stem+'_'+removed+'"',code)
                    self.assertNotIn('ff("'+stem+'_'+removed+'Flux"',code)
                self.assertIn('surface("'+stem+'_MassFlowOut"',code)
                self.assertIn('rr("'+stem+'_Out")',code)
            self.assertNotIn('expression("AllTime_SidePairRelative"',code);self.assertIn('"AllTime_EnergyClosure_W"',code)

    def test_selected_means_of_products_and_ratios_stay_unchanged(self):
        # Synthetic signals have storage, nonzero side loss and correlated axial terms.
        # Average aggregates, not ratios or products of independently averaged fields.
        d=self.configured();p=self.plan(d);o=d.read_options()
        code=render_native_controller(p,o)
        expressions={n:json.loads('"'+v+'"') for n,v in re.findall(r'expression\("([^"\n]+)","((?:\\.|[^"\\])*)",',code)}
        for key in ('AllTime',):
            qa=expressions[key+'_Exchange_A_W']
            self.assertIn('${TDC_'+key+'_A_Exchange_NoStorageReport}',qa)
            self.assertIn('${TDC_'+key+'_A_OtherOutReport}',qa)
            self.assertNotIn('Energy_',qa)
        r=[20-2+3-4,20-2+9-8,20-2+4-7]
        other=[1,2,3];duration=2.;energy_change=0.
        before=sum(x-y for x,y in zip(r,other))/len(r)-energy_change/duration
        after=sum(r)/len(r)-sum(other)/len(other)-energy_change/duration
        self.assertAlmostEqual(before,after)
        self.assertNotEqual(sum([1*2,3*8])/2,((1+3)/2)*((2+8)/2))
