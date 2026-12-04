"""Exercise public names, alias resolution and real Java report creation boundaries."""
import json,re,subprocess,tempfile,unittest
from copy import deepcopy
from pathlib import Path
import test_unified_tdc as fixture
from meshbuilder.starccm.tdc.starccm_tdc_export import replace_method
from meshbuilder.starccm.tdc.starccm_tdc_names import public_names
from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller
from meshbuilder.starccm.tdc.starccm_tdc_statistics import scalar_signals


class PublicNamesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass()
        cls.app=fixture.UnifiedTdcTests.app
        cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan

    def generated(self,fuse=True):
        d=fixture.enable_tdc(self.dialog());p=deepcopy(self.plan(d));o=d.read_options()
        # The renderer must use actual selection numbers, not role indices.
        p['a'],p['b']=3,7;o['inter_fuse']=fuse
        p['volumes']={3:p['volumes'][1],7:p['volumes'][2]}
        for row in p['catalog']['rods']:row['sources']=[{1:3,2:7}[n] for n in row['sources']]
        for path in p['paths']:path['source']={1:3,2:7}[path['source']]
        return render_native_controller(p,o),p,o

    def test_live_names_and_removed_references_are_consistent(self):
        for fuse in (True,False):
            with self.subTest(fuse=fuse):
                code,p,o=self.generated(fuse);names=public_names(code,p,o)
                live=set(re.findall(r'\b(?:surface|volume|expression|bulkTemperature|staticIntegral|average|report)\("([^"\n]+)"',code))
                live.update('AllTime_'+n for n in scalar_signals(p,fuse))
                live.update('AllTime_Target_MeanFlow_'+side+'_W' for side in ('A',) if fuse)
                if not fuse:live.update('AllTime_Target_MeanFlow_'+side+'_W' for side in 'AB')
                mapped=[names['TDC_'+n] for n in live]
                self.assertEqual(len(mapped),len(set(mapped)), 'Two live reports share a public name')
                for name in mapped:
                    self.assertNotRegex(name,r'TDC_|AllTime|Target_|(?:^|_)[AB](?:_|$)')
                self.assertIn('Sub3_BulkTemperature_Z30mm',mapped)
                self.assertIn('Gap_Sub3_Sub7_BalancePower_FromSub7',mapped)
                # Every removed-wrapper reference must resolve to an actual live report.
                for ref in re.findall(r'\$\{(TDC_[^}]+)Report\}',code):
                    self.assertIn(names.get(ref,ref),mapped,ref)
                for removed in ('AllTime_Target_Advective_A_W','AllTime_Target_NonMolecular_A_W',
                                'AllTime_Target_NonMolecular_B_W','AllTime_MassFluxRef','AllTime_A_OtherOut','AllTime_B_OtherOut'):
                    self.assertNotIn(removed,live)
                for effect in ('MeanFlow','Resolved','Modeled'):
                    self.assertEqual('AllTime_Target_'+effect+'_B_W' in live,not fuse)
                self.assertIn('AllTime_Target_BalanceRemainder_B_W',live)
                self.assertIn('name=publicObjectName(name);',code)
                self.assertIn('importantCurve(privateObjectName(curve.getPresentationName()))',code)
                self.assertNotIn('FrequencyMonitorUpdateEvent event=',code)
                self.assertIn('definition=publicDefinition(definition);',code)

    def test_other_side_flux_and_frame_names_are_readable(self):
        d=fixture.enable_tdc(self.dialog())
        left=[r for r in d._surface_catalog['sides'] if r['source']==1 and not r['shared']]
        right=[r for r in d._surface_catalog['sides'] if r['source']==2 and not r['shared']]
        for a,b in zip(left,right):d._pairs.append(dict(first=a['id'],second=b['id'],kind='periodic'))
        p=self.plan(d);o=d.read_options();code=render_native_controller(p,o);names=public_names(code,p,o)
        for path in p['paths']:
            if path['method']!='boundary':continue
            stem='TDC_Path_'+path['id']
            self.assertEqual(names[stem+'_MassFlowOut'],path['id']+'_OutwardMassFlow')
            self.assertEqual(names[stem+'_Out'],path['id']+'_OutwardPower')
            self.assertEqual(names['TDC_Normal_'+path['id']],path['id']+'_NormalFrame')
        self.assertEqual(names['TDC_Gap_Sub1_Sub2_NormalVelocity'],'Gap_Sub1_Sub2_NormalVelocity')
        self.assertIn('name=publicObjectName(name);\n        if(!Double.isFinite(nx)',code)

    def test_actual_java_report_creation_aliases_and_formula_references(self):
        import test_tmc_hybrid as jt
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not Siemens SDK')
        for fuse in (True,False):
            code,p,o=self.generated(fuse)
            def method(name):
                if name=='find':return next(line for line in code.splitlines() if 'private Object find(' in line)
                changed=replace_method(code,name,'EXTRACTED');start=changed.index('EXTRACTED')
                return code[start:len(code)-len(changed[start+len('EXTRACTED'):])]
            support=code[code.index('    private static final Map<String,String> PUBLIC_NAMES='):code.index('    private String purposeFolder(')]
            helpers='\n'.join(method(n) for n in ('report','reportExact','publicReportName','expression','sample','find'))
            harness=r'''import java.util.*;
class CheckNames {
 static String P="TDC_",OWNER="owner";
 static class NamedObject {String name;boolean owned;String getPresentationName(){return name;}void setPresentationName(String n){name=n;}}
 static class Dimensions {}
 static class Report extends NamedObject {}
 static class ExpressionReport extends Report {String definition;void setDefinition(String d){definition=d;}void setDimensions(Dimensions d){}}
 static class Manager {List<NamedObject> values=new ArrayList<>();<T extends Report>T createReport(Class<T> t){try{T r=t.getDeclaredConstructor().newInstance();values.add(r);return r;}catch(Exception e){throw new RuntimeException(e);}}}
 static class Simulation {Manager reports=new Manager();Manager getReportManager(){return reports;}}
 Simulation sim=new Simulation();Map<String,Report> reportCache=new HashMap<>(),sampled=new LinkedHashMap<>();
 Set<String> scalarSignals=canonicalSet(Arrays.asList("TDC_Target_A_Advective"));
 Collection<?> objects(Object m){return ((Manager)m).values;}
 void own(NamedObject n){n.owned=true;}void requireOwned(NamedObject n){if(!n.owned)throw new IllegalStateException("unowned");}void mark(NamedObject n,String t){}
 HELPERS
 SUPPORT
 static void eq(Object actual,Object expected){if(!Objects.equals(actual,expected))throw new AssertionError(actual+" != "+expected);}
 public static void main(String[] args){
  CheckNames c=new CheckNames();String gap="Gap_Sub3_Sub7_";
  Report r=c.report("Target_A_Advective",Report.class);eq(r.name,gap+"AdvectivePower_OutOfSub3");eq(c.report("Target_A_Advective",Report.class),r);
  c.sample(r);eq(c.sampled.get(r.name),r);
  ExpressionReport mean=c.expression("AllTime_Target_Resolved_A_W","${TDC_AllTime_Target_Advective_A_WReport}-${TDC_AllTime_Target_MeanFlow_A_WReport}",new Dimensions(),false);
  eq(mean.name,gap+"ResolvedPower");eq(mean.definition,"${"+gap+"MeanAdvectivePower_OutOfSub3Report}-${"+gap+"MeanFlowPowerReport}");
  eq(c.find(c.sim.reports,"TDC_Target_A_Advective"),r);
  eq(publicObjectName("Mean_TDC_AllTime_Target_A_NormalVelocityMonitor"),gap+"MeanNormalVelocity_OnSub3Monitor");
  eq(privateObjectName(gap+"AdvectivePower_OutOfSub3_Monitor"),"TDC_Target_A_Advective_Monitor");
  eq(publicDefinition("${rho}*${Cp}*${U_b}+$${Velocity}[2]+${Sub3_RodAreaReport}"),"${rho}*${Cp}*${U_b}+$${Velocity}[2]+${Sub3_RodAreaReport}");
  eq(publicDefinition("${TDC_AllTime_MassFluxRefReport}"),"${ReferenceMassFluxReport}");
  eq(publicObjectName("TDC_ReportSteps"),gap+"ReportSteps");
  // Idempotence: clearing the local cache must still find the existing owned report.
  c.reportCache.clear();eq(c.report("Target_A_Advective",Report.class),r);
  Report user=new Report();user.name="Sub3_ControlVolume";c.sim.reports.values.add(user);
  try{c.report("A_Volume",Report.class);throw new AssertionError("unowned object overwritten");}catch(IllegalStateException expected){}
  eq(publicObjectName("TDC_AllTime_Target_Advective_B_W"),B_ADVECTIVE);
 }
}'''.replace('HELPERS',helpers).replace('SUPPORT',support)
            expected='Gap_Sub3_Sub7_MeanAdvectivePower_OutOfSub3' if fuse else 'Gap_Sub3_Sub7_AdvectivePower_FromSub7'
            harness=harness.replace('B_ADVECTIVE',json.dumps(expected))
            with tempfile.TemporaryDirectory() as tmp:
                path=Path(tmp)/'CheckNames.java';path.write_text(harness)
                result=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
