"""Native mean windows: disjoint step samples and recorded STAR event wiring."""
import unittest,tempfile,subprocess
from pathlib import Path
from meshbuilder.starccm.starccm_native_averages import windows,selected_fields,emit,SUPPORT,FIELDS

class NativeAverageScheduleTests(unittest.TestCase):
    def test_single_window_uses_absolute_unrounded_bounds(self):
        rows=windows(dict(warmup=.251,end=.997))
        self.assertEqual(rows,[dict(name='AllTime',start=.251,stop=.997)])
        with self.assertRaises(ValueError):windows(dict(warmup=1.,end=.9))
    def test_recorded_template_mistakes_not_carried_into_generation(self):
        opts=dict(export_mode='tdc',enable_thermal=True,use_iapws=False,time_mean_fields=list(FIELDS),time_step=.025,workflow=dict(blocks_per_run=5,time_input_mode='passes',runup_passes=10,block_passes=5,tdc_settings=dict(blocks=True)))
        fields=selected_fields(opts)
        self.assertIn('TotalEnthalpy',fields)
        for axis in 'ijk':self.assertIn('WallShearStress_'+axis,fields)
        code='\n'.join(emit(opts,dict(warmup=.25,block=.125,end=1.,flight=.025)))
        self.assertIn('"${t_end}+1e-8*${timeStep}"',code)
        self.assertNotIn('LogicUpdateEvent window_Block_',code)
        self.assertNotIn('"${t_block5}+${duration_block}"',code)
        self.assertNotIn('createParam(sim,meanParameters',code)
        self.assertNotIn('t_block',code)
        self.assertIn('sim.getFieldFunctionManager().getFunction("WallShearStress").getComponentFunction(1)',code)
        self.assertIn('"Mean_AllTime_TotalEnthalpy"',code)
        self.assertNotIn('Action',code.replace('no Action controller',''))
    def test_actual_recorded_java_helpers_reuse_means_and_bind_event(self):
        import test_tmc_hybrid as jt
        _,java=jt.compiler()
        if not java:self.skipTest('JDK unavailable, contract is not Siemens SDK')
        source=r'''import java.util.*;
class CheckNativeMeans {
 static String OWNER="owner";boolean tagged(NamedObject x,String tag){return false;}
 static class NamedObject {String name;void setPresentationName(String n){name=n;}}
 static class Manager {List<NamedObject> items=new ArrayList<>();<T extends NamedObject>T createUpdateEvent(Class<T> type){try{T x=type.getDeclaredConstructor().newInstance();items.add(x);return x;}catch(Exception e){throw new RuntimeException(e);}}Object create(String type){FieldMeanMonitor x=new FieldMeanMonitor();items.add(x);return x;}}
 static class Simulation {Object getSolution(){return null;} Manager events=new Manager(),monitors=new Manager();Manager getUpdateEventManager(){return events;}Manager getMonitorManager(){return monitors;}}
 static class PhysicalTimeMonitor extends NamedObject {}
 static class LogicUpdateEvent extends NamedObject {Manager events=new Manager();Manager getUpdateEventManager(){return events;}}
 static class UpdateEventRangeOption {enum Type {GREATER_THAN_OR_EQUALS,LESS_THAN_OR_EQUALS}Type selected;void setSelected(Type t){selected=t;}}
 static class Quantity {String text;void setDefinition(String s){text=s;}}
 static class RangeMonitorUpdateEvent extends NamedObject {PhysicalTimeMonitor clock;UpdateEventRangeOption option=new UpdateEventRangeOption();Quantity q=new Quantity();void setMonitor(PhysicalTimeMonitor c){clock=c;}UpdateEventRangeOption getRangeOption(){return option;}Quantity getRangeQuantity(){return q;}}
 static class FieldFunction extends NamedObject {}
 static class Parts {Object query="old";List<?> parts;void setQuery(Object q){query=q;}void setObjects(List<?> p){parts=p;}}
 static class StarUpdateModeOption {enum Type {EVENT}void setSelected(Type t){}}
 static class EventFrequency {LogicUpdateEvent event;void setUpdateEvent(LogicUpdateEvent e){event=e;}}
 static class StarUpdate {StarUpdateModeOption mode=new StarUpdateModeOption();EventFrequency frequency=new EventFrequency();StarUpdateModeOption getUpdateModeOption(){return mode;}EventFrequency getEventUpdateFrequency(){return frequency;}}
 static class Stageable {StarUpdate update=new StarUpdate();StarUpdate getStarUpdate(){return update;}}
 static class FieldMeanMonitor extends NamedObject {Parts parts=new Parts();FieldFunction field;Stageable stage=new Stageable();Parts getParts(){return parts;}void setFieldFunction(FieldFunction f){field=f;}Stageable getStarUpdateStageable(){return stage;}}
 Collection<?> objects(Manager m){return m.items;}
 <T extends NamedObject>T findOwned(Simulation s,Manager m,String n,Class<T> type){for(NamedObject x:m.items)if(n.equals(x.name))return type.cast(x);return null;}
 void own(Simulation s,NamedObject x){}
 SUPPORT
 public static void main(String[] args){CheckNativeMeans c=new CheckNativeMeans();Simulation s=new Simulation();PhysicalTimeMonitor clock=new PhysicalTimeMonitor();s.monitors.items.add(clock);FieldFunction shear=new FieldFunction();List<NamedObject> walls=List.of(new NamedObject());
 LogicUpdateEvent event=c.averagingWindow(s,clock,"Block1","${t_statistic}","${t_block1}");FieldMeanMonitor first=c.scheduledMean(s,"tau_j",shear,walls,event);
 if(c.averagingWindow(s,clock,"Block1","${t_statistic}","${t_block1}")!=event||event.events.items.size()!=2)throw new AssertionError("event duplicated");
 if(c.scheduledMean(s,"tau_j",shear,walls,event)!=first||s.monitors.items.size()!=2||first.field!=shear||first.parts.query!=null||first.parts.parts!=walls||first.stage.update.frequency.event!=event)throw new AssertionError("mean wiring wrong");
 RangeMonitorUpdateEvent lo=(RangeMonitorUpdateEvent)event.events.items.get(0),hi=(RangeMonitorUpdateEvent)event.events.items.get(1);
 if(lo.clock!=clock||hi.clock!=clock||lo.option.selected!=UpdateEventRangeOption.Type.GREATER_THAN_OR_EQUALS||hi.option.selected!=UpdateEventRangeOption.Type.LESS_THAN_OR_EQUALS||!hi.q.text.equals("${t_block1}"))throw new AssertionError("window wrong");
 }}'''.replace('SUPPORT',SUPPORT)
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'CheckNativeMeans.java';path.write_text(source)
            r=subprocess.run([java,str(path)],capture_output=True,text=True,timeout=60)
            self.assertEqual(r.returncode,0,r.stdout+r.stderr)
