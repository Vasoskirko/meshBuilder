"""Native mean windows: disjoint step samples and recorded STAR event wiring."""
import unittest,tempfile,subprocess
from pathlib import Path
from starccm_native_averages import windows,selected_fields,emit,SUPPORT,energy_snapshots,FIELDS

class NativeAverageScheduleTests(unittest.TestCase):
    def test_windows_have_no_shared_samples_and_alltime_matches_union(self):
        dt=.025;plan=dict(warmup=.25,block=.125,end=1.,flight=.025)
        rows=windows(plan,5,dt)
        def samples(row):return {i for i in range(1,50) if row['start']+.5*dt<=i*dt<=row['stop']+.25*dt}
        total=samples(rows[0]);seen=set()
        for row in rows[1:]:
            now=samples(row);self.assertFalse(seen&now);seen.update(now)
        self.assertEqual(total,seen);self.assertEqual(len(total),30)
        self.assertEqual(rows[-1]['stop'],1.)
        with self.assertRaises(ValueError):windows(plan,7,dt)
        with self.assertRaisesRegex(ValueError,'32'):windows(plan,33,dt)
        with self.assertRaises(ValueError):windows(dict(plan,end=.999),5,dt)
    def test_storage_snapshots_capture_exactly_each_window_boundary(self):
        dt=.025;plan=dict(warmup=.25,block=.125,end=1.)
        snaps=energy_snapshots(plan,5,dt)
        self.assertEqual(len(snaps),6)
        for snap in snaps:
            captured=[i*dt for i in range(1,50) if snap['start']<=i*dt<=snap['stop']]
            self.assertEqual(len(captured),1)
            self.assertAlmostEqual(captured[0],snap['time'])
        self.assertEqual(snaps[0]['time'],plan['warmup']);self.assertEqual(snaps[-1]['time'],plan['end'])
    def test_recorded_template_mistakes_not_carried_into_generation(self):
        opts=dict(export_mode='tdc',enable_thermal=True,use_iapws=False,time_mean_fields=list(FIELDS),time_step=.025,workflow=dict(blocks_per_run=5,time_input_mode='passes',runup_passes=10,block_passes=5,tdc_settings=dict(blocks=True)))
        fields=selected_fields(opts)
        self.assertIn('TotalEnthalpy',fields)
        for axis in 'ijk':self.assertIn('WallShearStress_'+axis,fields)
        code='\n'.join(emit(opts,dict(warmup=.25,block=.125,end=1.,flight=.025)))
        self.assertIn('"${t_end}+0.25*${timeStep}"',code)
        self.assertNotIn('LogicUpdateEvent window_Block_',code)
        self.assertNotIn('"${t_block5}+${duration_block}"',code)
        self.assertIn('ceil(${N_runup}*${t_prolet}/${timeStep})*${timeStep}',code)
        self.assertIn('ceil(${N_collect_unit}*${t_prolet}/${timeStep})*${timeStep}',code)
        self.assertIn('getOrCreateFF(sim,"WallShearStress_j","$${WallShearStress}[1]")',code)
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
