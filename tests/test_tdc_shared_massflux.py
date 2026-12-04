"""Run target mass diagnostics with the first macro's actual existing functions."""
import json,re,subprocess,tempfile,unittest
from pathlib import Path
import test_unified_tdc as fixture
from meshbuilder.starccm.tdc.starccm_tdc_export import replace_method
from meshbuilder.starccm.tdc.starccm_tdc_native import render_native_controller
from meshbuilder.starccm.starccm_macro_generator import generate_starccm_java_macro
from meshbuilder.starccm.tdc.starccm_tdc_components import emit_gap_mass_diagnostics
from meshbuilder.starccm.tdc.starccm_tdc_frames import names


class SharedMassFluxTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.UnifiedTdcTests.setUpClass();cls.app=fixture.UnifiedTdcTests.app
        cls.mesh=fixture.UnifiedTdcTests.mesh;cls.model=fixture.UnifiedTdcTests.model
    dialog=fixture.UnifiedTdcTests.dialog
    plan=fixture.UnifiedTdcTests.plan

    def test_setup_fields_survive_target_diagnostics_and_reverse_orientation(self):
        import test_tmc_hybrid as jt
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable; not Siemens SDK')
        for reverse in (False,True):
            d=fixture.enable_tdc(self.dialog())
            if reverse:
                values=d.read_options();values['workflow']['tdc_settings'].update(a=2,b=1);d.apply_options(values)
            plan=self.plan(d);options=d.read_options()
            options["subchannel_reports"]=list(dict.fromkeys(options["subchannel_reports"]+["hydraulics"]))
            options["workflow"]["report_subchannels"]=[0,1,2]
            code=render_native_controller(plan,options)
            setup=generate_starccm_java_macro('mesh.xyz',d.mesh_result,d.bundle_model,d.read_fluid(),d.yplus_data,options)
            definitions={name:definition for name,definition in re.findall(r'getOrCreateFF\(sim,"(Gap_Sub1_Sub2_(?:Abs)?MassFlux)","([^"]+)"\)',setup)}
            self.assertEqual(len(definitions),2)
            def method(name):
                if name=='find':return next(line for line in code.splitlines() if 'private Object find(' in line)
                changed=replace_method(code,name,'EXTRACTED');start=changed.index('EXTRACTED')
                return code[start:len(code)-len(changed[start+9:])]
            helpers='\n'.join(method(name) for name in ('sharedFF','normalized','ff','find'))
            support=code[code.index('    private static final Map<String,String> PUBLIC_NAMES='):code.index('    private String purposeFolder(')]
            path=next(p for p in plan['paths'] if p['source']==plan['a'] and p['method']=='target')
            normal,_=names(path)
            block='\n'.join(emit_gap_mass_diagnostics(plan,True)[:4])
            # This is the same canonical gap orientation supplied by emit_frames.
            value=('-' if reverse else '')+'${Gap_Sub1_Sub2_NormalVelocity}'
            source=HARNESS.replace('HELPERS',helpers).replace('SUPPORT',support)
            source=source.replace('NORMAL_DECL','String '+normal+'='+json.dumps(value)+';').replace('DIAGNOSTICS',block)
            source=source.replace('SETUP_FIELDS','\n'.join('c.add('+json.dumps(name)+','+json.dumps(definition)+',"meshBuilder.Setup");' for name,definition in definitions.items()))
            source=source.replace('EXPECTED_SIGNED',json.dumps('${rho} * ('+value+' )'))
            with tempfile.TemporaryDirectory() as tmp:
                file=Path(tmp)/'CheckMassFlux.java';file.write_text(source)
                result=subprocess.run([java,str(file)],capture_output=True,text=True,timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)


HARNESS=r'''import java.util.*;
class CheckMassFlux {
 static final String P="TDC_",OWNER="meshBuilder.Mixing";
 static class NamedObject {String name;Set<String> tags=new HashSet<>();String getPresentationName(){return name;}void setPresentationName(String n){name=n;}}
 static class Dimensions {public boolean equals(Object o){return o instanceof Dimensions;}public int hashCode(){return 1;}}
 static Dimensions dim(int m,int l,int t,int k){return new Dimensions();}
 static class FieldFunctionTypeOption {enum Type{SCALAR,VECTOR}Type type=Type.SCALAR;Type getSelectedElement(){return type;}void setSelected(Type t){type=t;}}
 static class UserFieldFunction extends NamedObject {
  String definition;Dimensions units=new Dimensions();FieldFunctionTypeOption option=new FieldFunctionTypeOption();
  String getDefinition(){return definition;}void setDefinition(String d){definition=d;}Dimensions getDimensions(){return units;}void setDimensions(Dimensions d){units=d;}
  FieldFunctionTypeOption getTypeOption(){return option;}String getFunctionName(){return name;}void setFunctionName(String n){name=n;}void setSyncName(boolean b){}
 }
 static class Manager {List<NamedObject> values=new ArrayList<>();UserFieldFunction createFieldFunction(){UserFieldFunction f=new UserFieldFunction();values.add(f);return f;}}
 static class Simulation {Manager fields=new Manager(),parts=new Manager();Manager getFieldFunctionManager(){return fields;}Manager getPartManager(){return parts;}}
 Simulation sim=new Simulation();Map<String,UserFieldFunction> reports=new HashMap<>();
 Collection<?> objects(Object m){return ((Manager)m).values;}
 void own(NamedObject o){o.tags.add(OWNER);}boolean tagged(NamedObject o,String tag){return o.tags.contains(tag);}void requireOwned(NamedObject o){if(!tagged(o,OWNER))throw new IllegalStateException("unowned "+o.name);}
 Object required(Object m,String n,Class<?> t){NamedObject gap=new NamedObject();gap.name=n;return gap;}
 String ref(String n){if(!n.equals("Rho"))throw new AssertionError(n);return "${rho}";}
 void surface(String name,List<NamedObject> parts,UserFieldFunction field,boolean monitor){reports.put(name,field);}
 UserFieldFunction add(String name,String definition,String owner){UserFieldFunction f=sim.fields.createFieldFunction();f.name=name;f.definition=definition;if(owner!=null)f.tags.add(owner);return f;}
 HELPERS
 SUPPORT
 void diagnostics(){NORMAL_DECL
 DIAGNOSTICS
 }
 static void check(boolean b,String message){if(!b)throw new AssertionError(message);}
 public static void main(String[] args){
  CheckMassFlux c=new CheckMassFlux();SETUP_FIELDS
  NamedObject original=c.sim.fields.values.get(0),absolute=c.sim.fields.values.get(1);
  String originalDefinition=((UserFieldFunction)original).definition,absoluteDefinition=((UserFieldFunction)absolute).definition;
  for(int repeat=0;repeat<2;repeat++) {
   c.diagnostics();UserFieldFunction signed=c.reports.get("Target_MassFlow"),abs=c.reports.get("Target_AbsMassFlow");
   check(signed!=original && abs!=absolute,"different density definitions incorrectly borrowed");
   check(c.normalized(signed.definition).equals(c.normalized(EXPECTED_SIGNED)),"signed formula changed");
   check(abs.definition.equals("abs(${"+signed.name+"})"),"absolute flux points to wrong field");
   check(original.name.equals("Gap_Sub1_Sub2_MassFlux") && ((UserFieldFunction)original).definition.equals(originalDefinition),"setup mass flux changed");
   check(((UserFieldFunction)absolute).definition.equals(absoluteDefinition) && !original.tags.contains(OWNER),"setup field ownership changed");
   check(c.sim.fields.values.size()==4,"rerun duplicated functions");
  }
  CheckMassFlux reused=new CheckMassFlux();UserFieldFunction match=reused.add("ExistingReferenceDensityFlux",EXPECTED_SIGNED,"meshBuilder.Setup");
  reused.diagnostics();check(reused.reports.get("Target_MassFlow")==match,"identical managed function not reused");
  check(!match.tags.contains(OWNER) && match.name.equals("ExistingReferenceDensityFlux"),"borrowed function modified");
  CheckMassFlux foreign=new CheckMassFlux();UserFieldFunction user=foreign.add(publicObjectName(P+"Target_MassFlux"),"${UserValue}",null);
  try{foreign.diagnostics();throw new AssertionError("user function overwritten");}catch(IllegalStateException expected){}
  check(user.definition.equals("${UserValue}") && user.tags.isEmpty() && foreign.sim.fields.values.size()==1,"user collision mutated data");
 }
}
'''
