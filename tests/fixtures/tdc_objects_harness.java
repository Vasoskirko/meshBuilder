import java.util.*;
import java.lang.reflect.*;
public class CheckTdcObjects {
 static final String OWNER="tdc",P="TDC_";
 public static class NamedObject {String name="";Set<String> tags=new HashSet<>();public String getPresentationName(){return name;}public void setPresentationName(String n){name=n;}public List<NamedObject> getTagGroup(){List<NamedObject> r=new ArrayList<>();for(String s:tags){NamedObject o=new NamedObject();o.name=s;r.add(o);}return r;}}
 public static class Dimensions {String value;Dimensions(String s){value=s;}public boolean equals(Object o){return o instanceof Dimensions&&value.equals(((Dimensions)o).value);}public int hashCode(){return value.hashCode();}}
 public static class FieldFunctionTypeOption {enum Type{SCALAR,VECTOR}Type type=Type.SCALAR;public Type getSelectedElement(){return type;}public void setSelected(Type t){type=t;}}
 public static class FieldFunction extends NamedObject {Dimensions units=dim();public Dimensions getDimensions(){return units;}public String getFunctionName(){return name;}}
 public static class UserFieldFunction extends FieldFunction {String definition;FieldFunctionTypeOption option=new FieldFunctionTypeOption();public String getDefinition(){return definition;}public void setDefinition(String d){definition=d;}public void setDimensions(Dimensions d){units=d;}public FieldFunctionTypeOption getTypeOption(){return option;}public void setSyncName(boolean b){}public void setFunctionName(String n){name=n;}}
 public static class Parts {List<Object> list=new ArrayList<>();Object query;public Collection<?> getObjects(){return list;}public Object getQuery(){return query;}public void setQuery(Object q){query=q;}public void setObjects(Object... o){list.clear();if(o.length==1&&o[0] instanceof Collection)list.addAll((Collection<?>)o[0]);else list.addAll(Arrays.asList(o));}}
 public static class Report extends NamedObject {Parts parts=new Parts();FieldFunction field;public Parts getParts(){return parts;}public FieldFunction getFieldFunction(){return field;}public void setFieldFunction(FieldFunction f){field=f;}}
 public static class VolumeIntegralReport extends Report {}
 public static class SurfaceIntegralReport extends Report {}
 // Folder deliberately is NOT a NamedObject; getObjects() on Groups does not
 // enumerate its folders. This reproduces the real lookup failure.
 public static class Folder {List<NamedObject> members=new ArrayList<>();Groups groups=new Groups(this);public Groups getGroupsManager(){return groups;}public Collection<?> getObjects(){return members;}}
 public static class Groups {Folder parent;Map<String,Folder> folders=new HashMap<>();Groups(Folder p){parent=p;}public Object getObject(String n){if(!folders.containsKey(n))throw new IllegalStateException("missing");return folders.get(n);}public Object createGroup(String n){Folder f=new Folder();folders.put(n,f);return f;}public Collection<?> getObjects(){return Collections.emptyList();}public void groupObjects(String n,Vector<NamedObject> members,boolean move){Folder f=folders.get(n);f.members.clear();for(NamedObject o:members)if(parent==null||parent.members.contains(o))f.members.add(o);}}
 public static class Manager {List<NamedObject> members=new ArrayList<>();Groups groups=new Groups(null);public Collection<?> getObjects(){return members;}public Groups getGroupsManager(){return groups;}public UserFieldFunction createFieldFunction(){UserFieldFunction f=new UserFieldFunction();members.add(f);return f;}}
 public static class Simulation {Manager fields=new Manager(),reports=new Manager();List<String> warnings=new ArrayList<>();public Manager getFieldFunctionManager(){return fields;}public Manager getReportManager(){return reports;}CoordinateSystemManager coordinates=new CoordinateSystemManager();public CoordinateSystemManager getCoordinateSystemManager(){return coordinates;}public UnitsManager getUnitsManager(){return new UnitsManager();}public void println(String s){warnings.add(s);}}
 public static class Units {}
 public static class UnitsManager {public Units getObject(String n){return new Units();}}
 public static class CoordinateAxis {double[] value;public void setComponents(double x,double y,double z){value=new double[]{x,y,z};}}
 public static class CoordinateOrigin {public void setCoordinate(Units a,Units b,Units c,Object p){}}
 public static class CartesianCoordinateSystem extends NamedObject {CoordinateOrigin origin=new CoordinateOrigin();CoordinateAxis x=new CoordinateAxis(),y=new CoordinateAxis();public CoordinateOrigin getOrigin(){return origin;}public CoordinateAxis getXVector(){return x;}public CoordinateAxis getXyPlane(){return y;}}
 public static class LocalCoordinateSystemManager extends Manager {public <T>T createLocalCoordinateSystem(Class<T> type,String n){CartesianCoordinateSystem f=new CartesianCoordinateSystem();members.add(f);return type.cast(f);}}
 public static class LabCoordinateSystem extends NamedObject {LocalCoordinateSystemManager locals=new LocalCoordinateSystemManager();LabCoordinateSystem(){name="Laboratory";}public LocalCoordinateSystemManager getLocalCoordinateSystemManager(){return locals;}}
 public static class CoordinateSystemManager {LabCoordinateSystem lab=new LabCoordinateSystem();public LabCoordinateSystem getLabCoordinateSystem(){return lab;}}
 Simulation sim=new Simulation();
 static Dimensions dim(){return new Dimensions("0");}
 boolean tagged(NamedObject o,String t){return o.tags.contains(t);}void mark(NamedObject o,String t){o.tags.add(t);}void unmark(NamedObject o,String t){o.tags.remove(t);}void own(NamedObject o){mark(o,OWNER);}void requireOwned(NamedObject o){if(!tagged(o,OWNER))throw new IllegalStateException("unowned");}
 Collection<?> objects(Object o){if(o instanceof Collection)return (Collection<?>)o;return (Collection<?>)call(o,"getObjects");}
 Object find(Object m,String n){for(Object o:objects(m))if(o instanceof NamedObject&&((NamedObject)o).name.equals(n))return o;return null;}
 <T extends Report>T report(String n,Class<T> c){try{Object old=find(sim.reports,P+n);if(old!=null){requireOwned((NamedObject)old);return c.cast(old);}T r=c.getConstructor().newInstance();r.name=P+n;own(r);sim.reports.members.add(r);return r;}catch(Exception e){throw new IllegalStateException(e);}}
 String bucket(String n,boolean p){return n.contains("Area")||n.contains("Volume")?"Geometry":"Flow";}
 static void check(boolean b,String m){if(!b)throw new AssertionError(m);}
 // SUPPORT
 // MOVE
 // FRAMES
 // CALL
 public static void main(String[] args){
  CheckTdcObjects c=new CheckTdcObjects();UserFieldFunction one=c.sim.fields.createFieldFunction();one.name="One";one.definition="1.0";c.mark(one,"meshBuilder.Managed");
  check(c.sharedFF("One"," 1 ",dim(),FieldFunctionTypeOption.Type.SCALAR)==one,"constant duplicate");
  check(c.sim.fields.members.size()==1,"field count");
  check(!c.normalized("f(\"Frame A\")").equals(c.normalized("f(\"FrameA\")")),"quoted frame names conflated");
  NamedObject domain=new NamedObject();domain.name="Domain";NamedObject wall=new NamedObject();wall.name="rod_s1";NamedObject partial=new NamedObject();partial.name="masked wall";
  VolumeIntegralReport v=new VolumeIntegralReport();v.name="Sub2_Volume";v.field=one;v.parts.setObjects(domain);c.mark(v,"meshBuilder.Managed");c.sim.reports.members.add(v);
  for(int i=0;i<2;i++) {
   check(c.staticIntegral("A_Volume",List.of(domain),one,true)==v,"shared volume duplicated");
   Report full=c.staticIntegral("HeatArea_rod_s1",List.of(wall),one,false);
   check(c.staticIntegral("HeatArea_Sub2_rod_s1",List.of(wall),one,false)==full,"whole wall duplicate");
   check(c.staticIntegral("HeatArea_Sub1_rod_s1",List.of(partial),one,false)!=full,"partial wall conflated");
   check(c.sim.reports.members.size()==3,"rerun duplicates");
  }
  c.geometryAliases.clear();check(c.reportName("A_Volume").equals("Sub2_Volume"),"aliases not persisted for next macro action");
  check(v.parts.list.equals(List.of(domain))&&v.field==one&&!c.tagged(v,OWNER),"shared report modified/ownership stolen");
  UserFieldFunction wrong=c.sharedFF("Other","1",new Dimensions("length"),FieldFunctionTypeOption.Type.SCALAR);check(wrong!=one,"units ignored");
  UserFieldFunction vector=c.sharedFF("Vector","1",dim(),FieldFunctionTypeOption.Type.VECTOR);check(vector!=one,"type ignored");
  UserFieldFunction user=c.sim.fields.createFieldFunction();user.name="TDC_User";user.definition="x";
  try{c.sharedFF("User","different",dim(),FieldFunctionTypeOption.Type.SCALAR);throw new AssertionError("user field overwritten");}catch(IllegalStateException good){}
  Manager m=c.sim.reports;
  for(int i=0;i<2;i++){
   c.groupManager(m,false);check(c.sim.warnings.isEmpty(),"group warnings: "+c.sim.warnings);
   Folder root=(Folder)m.groups.getObject("TDC");check(root.members.size()==2&&!root.members.contains(v),"shared object moved / root empty");
   Folder geo=(Folder)root.groups.getObject("Geometry");check(geo.members.size()==2,"leaf empty");
  }
  String beforeSelectionChange=c.geometrySignature();v.parts.query="dynamic";check(!beforeSelectionChange.equals(c.geometrySignature()),"shared selection changes invisible to series fingerprint");Report distinct=c.staticIntegral("AnotherVolume",List.of(domain),one,true);check(distinct!=v,"dynamic query reused");
  c.clearGeometryAliases();check(c.geometryAliases.isEmpty(),"aliases not cleared");check(!c.tagged(v,OWNER+".GeometryAlias.A_Volume"),"stale alias tag retained");
  CartesianCoordinateSystem frame=c.normalFrame("TDC_Normal_A",0,0,0,.6,.8,false);
  check(Arrays.equals(frame.x.value,new double[]{.6,.8,0}),"outward X normal wrong");
  check(Arrays.equals(frame.y.value,new double[]{-.8,.6,0}),"frame not right-handed");
  check(c.normalFrame("TDC_Normal_A",0,0,0,.6,.8,false)==frame,"frame duplicated");
  check(c.localComponent("Velocity",frame,0).equals("$${Velocity}(@CoordinateSystem(\"Laboratory.TDC_Normal_A\"))[0]"),"local syntax wrong");
  CartesianCoordinateSystem gap=c.normalFrame("Normal_Gap_Sub1_to_Sub2",0,0,0,0,1,true);
  check(gap.x.value[0]==1&&gap.x.value[1]==0&&gap.y.value[0]==0&&gap.y.value[1]==1,"shared Y convention wrong");
  gap.tags.remove(OWNER);c.mark(gap,"meshBuilder.Managed");
  check(c.normalFrame("Normal_Gap_Sub1_to_Sub2",0,0,0,0,1,true)==gap,"shared coordinate system duplicated");
  try{c.normalFrame("Bad",0,0,0,2,0,false);throw new AssertionError("nonunit normal accepted");}catch(IllegalStateException good){}
  System.out.println("semantic reuse and native folders passed");
 }
}
