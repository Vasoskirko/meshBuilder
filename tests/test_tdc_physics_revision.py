"""Physical mechanism diagnostics use the same samples and signed conventions."""
import json, re, unittest, subprocess, tempfile
from pathlib import Path
import test_unified_tdc as fixture
from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller


def expressions(code):
    return {n:json.loads('"'+v+'"') for n,v in re.findall(r'expression\("([^"\n]+)","((?:\\.|[^"\\])*)",',code)}


def evaluate(expr, values):
    # Generated expressions have a top-level conditional, whose inactive branch
    # must not read missing/unfilled reports or divide by zero.
    if '?' in expr:
        condition, branches=expr.split('?',1);yes,no=branches.rsplit(':',1)
        return evaluate(yes if evaluate(condition,values) else no,values)
    expr=re.sub(r'\$\{([^}]+)\}',lambda m:repr(values[m[1]]),expr)
    return eval(expr.replace('$Time',repr(values['Time'])).replace('&&',' and '),
                {'__builtins__':{}},{'abs':abs,'max':max,'min':min,'pow':pow,'inf':float('inf'),'nan':float('nan')})


class PhysicsRevisionTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass()
        cls.app=fixture.UnifiedTdcTests.app;cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan

    def code(self):
        d=fixture.enable_tdc(self.dialog());d.blocks_per_run.setValue(5)
        return render_native_controller(self.plan(d),d.read_options()),d

    def test_wall_balance_measures_signed_heat_and_actual_source(self):
        code,_=self.code()
        self.assertIn('staticIntegral("A_WallHeatSigned",heatA,field("BoundaryHeatFlux"),false)',code)
        self.assertIn('expression("A_WallHeating","-"+rr("A_WallHeatSigned")',code)
        self.assertNotIn('expression("qvSource"',code)
        self.assertNotIn('configureSource()',code)
        self.assertNotIn('surface("HeatArea_A_',code)
        self.assertIn('field("UserSpecifiedEnergySource")',code)
        self.assertIn('surface("A_AxialDiffusiveOut",',code)
        self.assertIn('+" - "+rr("A_AxialDiffusiveOut")',code)

    def test_stationary_mode_has_no_storage_reports_or_snapshots(self):
        code,d=self.code()
        self.assertNotIn('LogicUpdateEvent snapshot',code)
        self.assertNotIn('volume("A_SensibleEnergy"',code)
        self.assertNotIn('TDC_Energy_Start_AReport',code)
        self.assertNotIn('Live_Exchange_A_W',code)
        self.assertNotIn('LogicUpdateEvent window_Block_',code)
        self.assertIn('stationary mean assumed',code)
    def test_unheated_control_volume_does_not_create_empty_heat_integral(self):
        from meshbuilder.starccm.tdc.starccm_tdc_physics import measured_heating
        from meshbuilder.starccm.tdc.starccm_tdc_export import render_legacy_template
        _,d=self.code();p=self.plan(d);v=d.read_options()
        template=render_legacy_template(p,v)
        for row in p['catalog']['rods']:
            if p['a'] in row['sources']:row['kind']='guide'
        code=measured_heating(template,p,True)
        self.assertIn('expression("A_WallHeating","0",dim(1,2,-3,0),true)',code)
        self.assertNotIn('staticIntegral("A_WallHeatSigned"',code)

    def test_mass_closure_distinguishes_balanced_crossflow_from_mass_error(self):
        code,_=self.code()
        for side,flow_in,flow_out in (('A',10.,9.),('B',10.,11.)):
            definition=re.search(r'expression\("'+side+r'_MassResidual",(.*),dim\(1,0,-1,0\),true\);',code)[1]
            definition=re.sub(r'rr\("([^\"]+)"\)',lambda m:repr('${TDC_'+m[1]+'Report}'),definition)
            definition=eval(definition,{'__builtins__':{}},{})
            values={'Time':1.,'TDC_'+side+'_z0_MassFlowReport':flow_in,
                    'TDC_'+side+'_z10_MassFlowReport':flow_out,'TDC_Target_MassFlowReport':1.}
            self.assertEqual(evaluate(definition,values),0.)
            values['TDC_'+side+'_z10_MassFlowReport']=flow_in
            self.assertEqual(abs(evaluate(definition,values)),1.)

    def test_completed_results_are_delayed_and_zero_delta_is_guarded(self):
        code,_=self.code();e=expressions(code)
        self.assertNotIn('createParam(sim,meanParameters',code)
        self.assertIn('setDefinition("(ceil(${t_end}/${timeStep})+1)*${timeStep}")',code)
        self.assertIn('"Result_AllTime","${t_statistic}+1e-8*${timeStep}","(ceil(${t_end}/${timeStep})+1.25)*${timeStep}"',code)
        self.assertNotIn('event.setMonitor(flag)',code)
        self.assertNotIn('Live_BalanceReady',e)
        for name,definition in e.items():
            self.assertNotRegex(definition,r'\$Time\s*[<>!=]')
        for key in ('AllTime',):
            self.assertIn('CoefficientDefinedReport}',e[key+'_TDC_TotalHeatExchange'])
            self.assertEqual(evaluate(e[key+'_TDC_TotalHeatExchange'],{'Time':0,'TDC_'+key+'_CoefficientDefinedReport':0}),0)

    def test_mean_flow_and_covariance_are_field_products_not_scalar_products(self):
        code,_=self.code()
        self.assertIn('scheduledMean(sim,energyName,sensibleEnergyField,parts,event)',code)
        self.assertIn('scheduledMean(sim,velocityName,targetVelocities.get(side),parts,event)',code)
        self.assertIn('energyName+"Monitor"',code);self.assertIn('velocityName+"Monitor"',code)
        e=expressions(code)
        for mechanism in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder'):
            self.assertIn('AllTime_TDC_'+mechanism,e)
        values={'Time':4,'TDC_AllTime_Target_Advective_A_WReport':9.,
                'TDC_AllTime_Target_MeanFlow_A_WReport':3.,
                'TDC_AllTime_Target_Diffusive_A_WReport':4.,
                'TDC_AllTime_Target_Molecular_A_WReport':1.,
                'TDC_AllTime_Exchange_A_WReport':15.,'t_end':3.,'timeStep':.1}
        self.assertEqual(evaluate(e['AllTime_Target_Resolved_A_W'],values),6.)
        self.assertEqual(evaluate(e['AllTime_Target_Modeled_A_W'],values),3.)
        self.assertEqual(evaluate(e['AllTime_Target_BalanceRemainder_A_W'],values),2.)
        # Two cells, two times: integral(mean(e)*mean(u))=4, but
        # mean(integral(e*u))=6 and product of area means * area is 6.
        energy=((1.,5.),(3.,3.));velocity=((1.,1.),(3.,-1.))
        meanflow=sum(sum(x)/2*sum(u)/2 for x,u in zip(zip(*energy),zip(*velocity)))
        adv=sum(sum(x*u for x,u in zip(er,ur)) for er,ur in zip(energy,velocity))/2
        self.assertEqual((meanflow,adv,adv-meanflow),(4.,6.,2.))

    def test_signed_contributions_sum_to_candidate_and_reverse_consistently(self):
        code,d=self.code();e=expressions(code);area=self.plan(d)['area']
        for sign in (1.,-1.):
            v={'TDC_TargetGapArea':area,'Time':4.,'t_end':3.,'timeStep':.1,'Cp':2.,
               'TDC_AllTime_CoefficientDefinedReport':1.,'TDC_AllTime_MassFluxRefReport':5.,
               'TDC_AllTime_DeltaT_BulkLengthReport':sign*2.,
               'TDC_AllTime_Exchange_A_WReport':sign*15.,
               'TDC_AllTime_Target_Advective_A_WReport':sign*9.,
               'TDC_AllTime_Target_MeanFlow_A_WReport':sign*3.,
               'TDC_AllTime_Target_Diffusive_A_WReport':sign*4.,
               'TDC_AllTime_Target_Molecular_A_WReport':sign*1.}
            for name in ('Resolved','Modeled','BalanceRemainder'):
                key='AllTime_Target_'+name+'_A_W';v['TDC_'+key+'Report']=evaluate(e[key],v)
            terms=[evaluate(e['AllTime_TDC_'+name],v) for name in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder')]
            self.assertAlmostEqual(sum(terms),evaluate(e['AllTime_TDC_TotalHeatExchange'],v))
            self.assertAlmostEqual(sum(terms),15/(area*2*5*2))
            v['TDC_AllTime_CoefficientDefinedReport']=0
            for name in ('MeanFlow','Resolved','Molecular','Modeled','BalanceRemainder'):
                self.assertEqual(evaluate(e['AllTime_TDC_'+name],v),0)

    def test_actual_java_mean_field_product_integrates_before_surface_averaging(self):
        import test_tmc_hybrid as jt
        from meshbuilder.starccm.tdc.starccm_tdc_export import replace_method
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not Siemens SDK')
        code,_=self.code();changed=replace_method(code,'targetFieldMeans','EXTRACTED')
        start=changed.index('EXTRACTED');suffix=changed[start+9:]
        method=code[start:len(code)-len(suffix)]
        source=r'''import java.util.*;import java.util.function.Supplier;
class CheckTarget {
 static String P="TDC_";static class NamedObject {} static class Dimensions {}
 static class FieldFunction {String name;Supplier<double[]> values;String getFunctionName(){return name;}}
 static class UserFieldFunction extends FieldFunction {}static class LogicUpdateEvent {}
 static class Mean extends FieldFunction {FieldFunction input;double[] sum;int count;void sample(){double[] v=input.values.get();if(sum==null)sum=new double[v.length];for(int i=0;i<v.length;i++)sum[i]+=v[i];count++;}double[] average(){return Arrays.stream(sum).map(x->x/count).toArray();}}
 Object sim;FieldFunction sensibleEnergyField;Map<String,List<NamedObject>> targetParts=new HashMap<>();Map<String,FieldFunction> targetVelocities=new HashMap<>();
 Map<String,FieldFunction> fields=new HashMap<>();Map<String,Mean> means=new HashMap<>();Map<String,FieldFunction> surfaces=new HashMap<>();Map<String,String> expressions=new HashMap<>();
 void scheduledMean(Object s,String n,FieldFunction f,List<NamedObject> p,LogicUpdateEvent e){Mean m=new Mean();m.name=n+"Monitor";m.input=f;m.values=m::average;fields.put(m.name,m);means.put(n,m);}
 FieldFunction field(String n){return fields.get(n);}Dimensions dim(int... a){return new Dimensions();}
 UserFieldFunction ff(String n,String d,Dimensions units){boolean negative=d.startsWith("-");if(negative)d=d.substring(1);String[] inputs=d.split(" \\* ");UserFieldFunction f=new UserFieldFunction();f.name=n;f.values=()->{double[] a=fields.get(inputs[0].substring(2,inputs[0].length()-1)).values.get(),b=fields.get(inputs[1].substring(2,inputs[1].length()-1)).values.get();double[] v=new double[a.length];for(int i=0;i<v.length;i++)v[i]=(negative?-1:1)*a[i]*b[i];return v;};return f;}
 void surface(String n,List<NamedObject> p,FieldFunction f,boolean monitor){surfaces.put(n,f);}
 void expression(String n,String d,Dimensions units,boolean monitor){expressions.put(n,d);}String rr(String n){return "${"+P+n+"Report}";}
 METHOD
 public static void main(String[] args){for(String side:List.of("A","B")){CheckTarget c=new CheckTarget();FieldFunction e=new FieldFunction(),u=new FieldFunction();double[][][] sample={{{1,5},{1,1}},{{3,3},{3,-1}}};int[] index={0};e.values=()->sample[index[0]][0];u.values=()->sample[index[0]][1];c.sensibleEnergyField=e;c.targetVelocities.put(side,u);c.targetParts.put(side,List.of(new NamedObject()));c.targetFieldMeans("Block_02",side,new LogicUpdateEvent());
 for(index[0]=0;index[0]<2;index[0]++)c.means.values().forEach(Mean::sample);
 double integral=Arrays.stream(c.surfaces.get("Block_02_Target_MeanFlow_"+side+"_W").values.get()).sum();if(integral!=(side.equals("B")?-4:4))throw new AssertionError("scalar means substituted: "+integral);
 if(!c.expressions.isEmpty())throw new AssertionError("redundant wrapper reports");
 }}}
'''.replace('METHOD',method)
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'CheckTarget.java';p.write_text(source)
            r=subprocess.run([java,str(p)],capture_output=True,text=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
