// Simcenter STAR-CCM+ macro: addtion_command_macros.java
// Written by Simcenter STAR-CCM+ 21.02.007
package macro;

import java.util.*;

import star.common.*;
import star.base.neo.*;
import star.base.report.*;

public class addtion_command_macros extends StarMacro {

  @Override
  public void execute() {
    execute0();
    execute1();
  }

  private void execute0() {

    Simulation simulation_0 = 
      getActiveSimulation();

    ScalarGlobalParameter scalarGlobalParameter_1 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "Scalar");

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_1)));

    scalarGlobalParameter_1.setPresentationName("t_block1");

    scalarGlobalParameter_1.setDimensions(Dimensions.Builder().time(1).build());

    ScalarGlobalParameter scalarGlobalParameter_2 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "Scalar");

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_2)));

    scalarGlobalParameter_2.setPresentationName("t_prolet");

    Units units_0 = 
      simulation_0.getUnitsManager().getPreferredUnits(Dimensions.Builder().length(1).build());

    Units units_2 = 
      simulation_0.getUnitsManager().getPreferredUnits(Dimensions.Builder().length(1).time(-1).build());

    Units units_3 = 
      simulation_0.getUnitsManager().getInternalUnits(new IntVector(new int[] {0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0}));

    scalarGlobalParameter_2.getQuantity().setDefinition("${ExportHeight}/${U_b}");

    scalarGlobalParameter_2.setDimensions(Dimensions.Builder().time(1).build());

    Units units_1 = 
      simulation_0.getUnitsManager().getPreferredUnits(Dimensions.Builder().time(1).build());

    ScalarGlobalParameter scalarGlobalParameter_0 = 
      ((ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).getObject("t_statistic"));

    scalarGlobalParameter_0.getQuantity().setDefinition("10*${t_prolet}");

    scalarGlobalParameter_0.setDimensions(Dimensions.Builder().time(1).build());

    ScalarGlobalParameter scalarGlobalParameter_3 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "Scalar");

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_3)));

    scalarGlobalParameter_3.setPresentationName("numBlocks");

    scalarGlobalParameter_3.getQuantity().setValueAndUnits(5.0, units_3);

    ScalarGlobalParameter scalarGlobalParameter_4 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "t_block1 copy");

    scalarGlobalParameter_4.copyProperties(scalarGlobalParameter_1);

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_4)));

    scalarGlobalParameter_4.setPresentationName("t_block2");

    ScalarGlobalParameter scalarGlobalParameter_5 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "t_block1 copy");

    scalarGlobalParameter_5.copyProperties(scalarGlobalParameter_1);

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_5)));

    ScalarGlobalParameter scalarGlobalParameter_6 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "t_block1 copy");

    scalarGlobalParameter_6.copyProperties(scalarGlobalParameter_1);

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_6)));

    ScalarGlobalParameter scalarGlobalParameter_7 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "t_block1 copy");

    scalarGlobalParameter_7.copyProperties(scalarGlobalParameter_1);

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_7)));

    scalarGlobalParameter_5.setPresentationName("t_block3");

    scalarGlobalParameter_6.setPresentationName("t_block4");

    scalarGlobalParameter_7.setPresentationName("t_block5");

    ScalarGlobalParameter scalarGlobalParameter_8 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "Scalar");

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_8)));

    scalarGlobalParameter_8.setPresentationName("N_t_prolet_in_block");

    scalarGlobalParameter_8.getQuantity().setValueAndUnits(5.0, units_3);

    scalarGlobalParameter_1.getQuantity().setDefinition("${t_statistic}+${N_t_prolet_in_block}*${t_prolet}");

    scalarGlobalParameter_4.getQuantity().setDefinition("${t_block1}+${N_t_prolet_in_block}*${t_prolet}");

    RangeMonitorUpdateEvent rangeMonitorUpdateEvent_3 = 
      simulation_0.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);

    rangeMonitorUpdateEvent_3.setPresentationName("t_ragron");

    rangeMonitorUpdateEvent_3.setPresentationName("t_razgon");

    rangeMonitorUpdateEvent_3.getRangeOption().setSelected(UpdateEventRangeOption.Type.LESS_THAN_OR_EQUALS);

    PhysicalTimeMonitor physicalTimeMonitor_0 = 
      ((PhysicalTimeMonitor) simulation_0.getMonitorManager().getMonitor("Physical Time"));

    rangeMonitorUpdateEvent_3.setMonitor(physicalTimeMonitor_0);

    rangeMonitorUpdateEvent_3.getRangeQuantity().setDefinition("${t_statistic}");

    LogicUpdateEvent logicUpdateEvent_2 = 
      simulation_0.getUpdateEventManager().createUpdateEvent(LogicUpdateEvent.class);

    logicUpdateEvent_2.setPresentationName("t_block1");

    RangeMonitorUpdateEvent rangeMonitorUpdateEvent_4 = 
      logicUpdateEvent_2.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);

    rangeMonitorUpdateEvent_4.setMonitor(physicalTimeMonitor_0);

    rangeMonitorUpdateEvent_4.getRangeQuantity().setDefinition("${t_statistic}");

    rangeMonitorUpdateEvent_4.setPresentationName("t_block1");

    rangeMonitorUpdateEvent_4.setPresentationName("timeBlock1");

    rangeMonitorUpdateEvent_4.setPresentationName("timeBlock1=>t_statistic");

    RangeMonitorUpdateEvent rangeMonitorUpdateEvent_5 = 
      logicUpdateEvent_2.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);

    rangeMonitorUpdateEvent_5.setPresentationName("timeBlock1<=timeBlock2");

    rangeMonitorUpdateEvent_5.getRangeOption().setSelected(UpdateEventRangeOption.Type.LESS_THAN_OR_EQUALS);

    rangeMonitorUpdateEvent_5.setMonitor(physicalTimeMonitor_0);

    rangeMonitorUpdateEvent_5.getRangeQuantity().setDefinition("${t_block2}");

    logicUpdateEvent_2.setPresentationName("timeBlock1");

    LogicUpdateEvent logicUpdateEvent_3 = 
      simulation_0.getUpdateEventManager().createUpdateEvent(LogicUpdateEvent.class);

    logicUpdateEvent_3.setPresentationName("timeFull");

    RangeMonitorUpdateEvent rangeMonitorUpdateEvent_6 = 
      logicUpdateEvent_3.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);

    RangeMonitorUpdateEvent rangeMonitorUpdateEvent_7 = 
      logicUpdateEvent_3.getUpdateEventManager().createUpdateEvent(RangeMonitorUpdateEvent.class);

    rangeMonitorUpdateEvent_6.setPresentationName("timeStart");

    rangeMonitorUpdateEvent_7.setPresentationName("timeEnd");

    rangeMonitorUpdateEvent_6.getRangeOption().setSelected(UpdateEventRangeOption.Type.LESS_THAN_OR_EQUALS);

    rangeMonitorUpdateEvent_6.setMonitor(physicalTimeMonitor_0);

    rangeMonitorUpdateEvent_7.setMonitor(physicalTimeMonitor_0);

    rangeMonitorUpdateEvent_6.getRangeQuantity().setDefinition("${t_statistic}");

    rangeMonitorUpdateEvent_7.getRangeOption().setSelected(UpdateEventRangeOption.Type.LESS_THAN_OR_EQUALS);

    rangeMonitorUpdateEvent_6.getRangeOption().setSelected(UpdateEventRangeOption.Type.GREATER_THAN_OR_EQUALS);

    rangeMonitorUpdateEvent_7.getRangeQuantity().setDefinition("${t_end}");

    ScalarGlobalParameter scalarGlobalParameter_9 = 
      (ScalarGlobalParameter) simulation_0.get(GlobalParameterManager.class).createGlobalParameter(ScalarGlobalParameter.class, "Scalar");

    ((ClientServerObjectGroup) simulation_0.get(GlobalParameterManager.class).getGroupsManager().getObject("Time")).getGroupsManager().groupObjects("Time", new ArrayList<>(Arrays.<ClientServerObject>asList(scalarGlobalParameter_9)));

    scalarGlobalParameter_9.setPresentationName("t_end");

    scalarGlobalParameter_9.setDimensions(Dimensions.Builder().time(1).build());

    scalarGlobalParameter_9.getQuantity().setDefinition("${t_block5}+${N_t_prolet_in_block}*${t_prolet}");

    scalarGlobalParameter_5.getQuantity().setDefinition("${t_block2}+${N_t_prolet_in_block}*${t_prolet}");

    scalarGlobalParameter_6.getQuantity().setDefinition("${t_block3}+${N_t_prolet_in_block}*${t_prolet}");

    scalarGlobalParameter_7.getQuantity().setDefinition("${t_block4}+${N_t_prolet_in_block}*${t_prolet}");

    FieldMeanMonitor fieldMeanMonitor_0 = 
      ((FieldMeanMonitor) simulation_0.getMonitorManager().getMonitor("<T>"));

    FieldMeanMonitor fieldMeanMonitor_1 = 
      ((FieldMeanMonitor) simulation_0.getMonitorManager().getMonitor("<tau_w>"));

    FieldMeanMonitor fieldMeanMonitor_2 = 
      ((FieldMeanMonitor) simulation_0.getMonitorManager().getMonitor("<tau_w[i]>"));

    simulation_0.deleteObjects(new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_0, fieldMeanMonitor_1, fieldMeanMonitor_2)));

    FieldMeanMonitor fieldMeanMonitor_3 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_3.setPresentationName("<T>");

    fieldMeanMonitor_3.getParts().setQuery(null);

    Region region_0 = 
      simulation_0.getRegionManager().getRegion("TVS_Assembly");

    Boundary boundary_0 = 
      region_0.getBoundaryManager().getBoundary("Inlet");

    InterfaceBoundary interfaceBoundary_0 = 
      ((InterfaceBoundary) region_0.getBoundaryManager().getBoundary("Inlet [SelectedInterface_1 1]"));

    Boundary boundary_1 = 
      region_0.getBoundaryManager().getBoundary("Outlet");

    InterfaceBoundary interfaceBoundary_1 = 
      ((InterfaceBoundary) region_0.getBoundaryManager().getBoundary("Outlet [SelectedInterface_1 1]"));

    Boundary boundary_2 = 
      region_0.getBoundaryManager().getBoundary("rod_s1");

    Boundary boundary_3 = 
      region_0.getBoundaryManager().getBoundary("rod_s2");

    Boundary boundary_4 = 
      region_0.getBoundaryManager().getBoundary("Side_s1_R9_R13");

    InterfaceBoundary interfaceBoundary_2 = 
      ((InterfaceBoundary) region_0.getBoundaryManager().getBoundary("Side_s1_R9_R13 [SelectedInterface_2 1]"));

    Boundary boundary_5 = 
      region_0.getBoundaryManager().getBoundary("Side_s1_R9_R14");

    InterfaceBoundary interfaceBoundary_3 = 
      ((InterfaceBoundary) region_0.getBoundaryManager().getBoundary("Side_s1_R9_R14 [SelectedInterface_3 1]"));

    Boundary boundary_6 = 
      region_0.getBoundaryManager().getBoundary("Side_s2_R13_R17");

    InterfaceBoundary interfaceBoundary_4 = 
      ((InterfaceBoundary) region_0.getBoundaryManager().getBoundary("Side_s2_R13_R17 [SelectedInterface_3 1]"));

    Boundary boundary_7 = 
      region_0.getBoundaryManager().getBoundary("Side_s2_R14_R17");

    InterfaceBoundary interfaceBoundary_5 = 
      ((InterfaceBoundary) region_0.getBoundaryManager().getBoundary("Side_s2_R14_R17 [SelectedInterface_2 1]"));

    fieldMeanMonitor_3.getParts().setObjects(region_0, boundary_0, interfaceBoundary_0, boundary_1, interfaceBoundary_1, boundary_2, boundary_3, boundary_4, interfaceBoundary_2, boundary_5, interfaceBoundary_3, boundary_6, interfaceBoundary_4, boundary_7, interfaceBoundary_5);

    StarUpdate starUpdate_2 = 
      fieldMeanMonitor_3.getStarUpdateStageable().getStarUpdate();

    starUpdate_2.getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);

    PrimitiveFieldFunction primitiveFieldFunction_160 = 
      ((PrimitiveFieldFunction) simulation_0.getFieldFunctionManager().getFunction("Temperature"));

    fieldMeanMonitor_3.setFieldFunction(primitiveFieldFunction_160);

    EventUpdateFrequency eventUpdateFrequency_0 = 
      starUpdate_2.getEventUpdateFrequency();

    eventUpdateFrequency_0.setUpdateEvent(logicUpdateEvent_3);

    FieldMeanMonitor fieldMeanMonitor_4 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_4.setPresentationName("<U>");

    fieldMeanMonitor_4.getParts().setQuery(null);

    fieldMeanMonitor_4.getParts().setObjects(region_0, boundary_0, interfaceBoundary_0, boundary_1, interfaceBoundary_1, boundary_2, boundary_3, boundary_4, interfaceBoundary_2, boundary_5, interfaceBoundary_3, boundary_6, interfaceBoundary_4, boundary_7, interfaceBoundary_5);

    StarUpdate starUpdate_3 = 
      fieldMeanMonitor_4.getStarUpdateStageable().getStarUpdate();

    starUpdate_3.getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);

    UserFieldFunction userFieldFunction_1 = 
      ((UserFieldFunction) simulation_0.getFieldFunctionManager().getFunction("Velocity_i"));

    fieldMeanMonitor_4.setFieldFunction(userFieldFunction_1);

    EventUpdateFrequency eventUpdateFrequency_1 = 
      starUpdate_3.getEventUpdateFrequency();

    eventUpdateFrequency_1.setUpdateEvent(logicUpdateEvent_3);

    FieldMeanMonitor fieldMeanMonitor_5 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_5.setPresentationName("<U> copy");

    fieldMeanMonitor_5.copyProperties(fieldMeanMonitor_4);

    simulation_0.getMonitorManager().getGroupsManager().groupObjects("", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_5)));

    FieldMeanMonitor fieldMeanMonitor_6 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_6.setPresentationName("<U> copy");

    fieldMeanMonitor_6.copyProperties(fieldMeanMonitor_4);

    simulation_0.getMonitorManager().getGroupsManager().groupObjects("", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_6)));

    fieldMeanMonitor_5.setPresentationName("<V>");

    fieldMeanMonitor_6.setPresentationName("<W>");

    UserFieldFunction userFieldFunction_2 = 
      ((UserFieldFunction) simulation_0.getFieldFunctionManager().getFunction("Velocity_j"));

    fieldMeanMonitor_5.setFieldFunction(userFieldFunction_2);

    UserFieldFunction userFieldFunction_3 = 
      ((UserFieldFunction) simulation_0.getFieldFunctionManager().getFunction("Velocity_k"));

    fieldMeanMonitor_6.setFieldFunction(userFieldFunction_3);

    FieldMeanMonitor fieldMeanMonitor_7 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_7.setPresentationName("<U> copy");

    fieldMeanMonitor_7.copyProperties(fieldMeanMonitor_4);

    simulation_0.getMonitorManager().getGroupsManager().groupObjects("", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_7)));

    fieldMeanMonitor_7.setPresentationName("<tau_w_i>");

    UserFieldFunction userFieldFunction_0 = 
      ((UserFieldFunction) simulation_0.getFieldFunctionManager().getFunction("WallShearStress_i"));

    fieldMeanMonitor_7.setFieldFunction(userFieldFunction_0);

    FieldMeanMonitor fieldMeanMonitor_8 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_8.setPresentationName("<tau_w_i> copy");

    fieldMeanMonitor_8.copyProperties(fieldMeanMonitor_7);

    simulation_0.getMonitorManager().getGroupsManager().groupObjects("", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_8)));

    fieldMeanMonitor_8.setPresentationName("<tau_w_j>");

    fieldMeanMonitor_8.setFieldFunction(userFieldFunction_2);

    FieldMeanMonitor fieldMeanMonitor_9 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_9.setPresentationName("<tau_w_i> copy");

    fieldMeanMonitor_9.copyProperties(fieldMeanMonitor_7);

    simulation_0.getMonitorManager().getGroupsManager().groupObjects("", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_9)));

    fieldMeanMonitor_9.setPresentationName("<tau_w_k>");

    fieldMeanMonitor_9.setFieldFunction(userFieldFunction_3);

    simulation_0.getMonitorManager().getGroupsManager().createGroup("New Group");

    ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("New Group")).setPresentationName("Mean");

    ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().createGroup("New Group");

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("New Group")).setPresentationName("AllTime");

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("AllTime")).getGroupsManager().groupObjects("AllTime", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_3, fieldMeanMonitor_7, fieldMeanMonitor_8, fieldMeanMonitor_9, fieldMeanMonitor_4, fieldMeanMonitor_5, fieldMeanMonitor_6)));

    FieldMeanMonitor fieldMeanMonitor_10 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor", ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("AllTime")));

    fieldMeanMonitor_10.setPresentationName("<q_w_rods>");

    fieldMeanMonitor_10.getParts().setQuery(null);

    fieldMeanMonitor_10.getParts().setObjects(boundary_2, boundary_3);

    StarUpdate starUpdate_4 = 
      fieldMeanMonitor_10.getStarUpdateStageable().getStarUpdate();

    starUpdate_4.getUpdateModeOption().setSelected(StarUpdateModeOption.Type.EVENT);

    PrimitiveFieldFunction primitiveFieldFunction_10 = 
      ((PrimitiveFieldFunction) simulation_0.getFieldFunctionManager().getFunction("BoundaryHeatFlux"));

    fieldMeanMonitor_10.setFieldFunction(primitiveFieldFunction_10);

    EventUpdateFrequency eventUpdateFrequency_2 = 
      starUpdate_4.getEventUpdateFrequency();

    eventUpdateFrequency_2.setUpdateEvent(logicUpdateEvent_3);

    ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().createGroup("New Group");

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("New Group")).setPresentationName("block1");

    FieldMeanMonitor fieldMeanMonitor_11 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_11.setPresentationName("<T> copy");

    fieldMeanMonitor_11.copyProperties(fieldMeanMonitor_3);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("AllTime")).getGroupsManager().groupObjects("AllTime", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_11)));

    fieldMeanMonitor_11.setPresentationName("<P>");

    PrimitiveFieldFunction primitiveFieldFunction_61 = 
      ((PrimitiveFieldFunction) simulation_0.getFieldFunctionManager().getFunction("Pressure"));

    fieldMeanMonitor_11.setFieldFunction(primitiveFieldFunction_61);

    FieldMeanMonitor fieldMeanMonitor_12 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_12.setPresentationName("<q_w_rods> copy");

    fieldMeanMonitor_12.copyProperties(fieldMeanMonitor_10);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_12)));

    FieldMeanMonitor fieldMeanMonitor_13 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_13.setPresentationName("<T> copy");

    fieldMeanMonitor_13.copyProperties(fieldMeanMonitor_3);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_13)));

    FieldMeanMonitor fieldMeanMonitor_14 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_14.setPresentationName("<P> copy");

    fieldMeanMonitor_14.copyProperties(fieldMeanMonitor_11);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_14)));

    FieldMeanMonitor fieldMeanMonitor_15 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_15.setPresentationName("<tau_w_i> copy");

    fieldMeanMonitor_15.copyProperties(fieldMeanMonitor_7);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_15)));

    FieldMeanMonitor fieldMeanMonitor_16 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_16.setPresentationName("<tau_w_j> copy");

    fieldMeanMonitor_16.copyProperties(fieldMeanMonitor_8);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_16)));

    FieldMeanMonitor fieldMeanMonitor_17 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_17.setPresentationName("<tau_w_k> copy");

    fieldMeanMonitor_17.copyProperties(fieldMeanMonitor_9);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_17)));

    FieldMeanMonitor fieldMeanMonitor_18 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_18.setPresentationName("<U> copy");

    fieldMeanMonitor_18.copyProperties(fieldMeanMonitor_4);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_18)));

    FieldMeanMonitor fieldMeanMonitor_19 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_19.setPresentationName("<V> copy");

    fieldMeanMonitor_19.copyProperties(fieldMeanMonitor_5);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_19)));

    FieldMeanMonitor fieldMeanMonitor_20 = 
      simulation_0.getMonitorManager().create("star.base.report.FieldMeanMonitor");

    fieldMeanMonitor_20.setPresentationName("<W> copy");

    fieldMeanMonitor_20.copyProperties(fieldMeanMonitor_6);

    ((ClientServerObjectGroup) ((ClientServerObjectGroup) simulation_0.getMonitorManager().getGroupsManager().getObject("Mean")).getGroupsManager().getObject("block1")).getGroupsManager().groupObjects("block1", new ArrayList<>(Arrays.<ClientServerObject>asList(fieldMeanMonitor_20)));

    fieldMeanMonitor_14.setPresentationName("<P> block1");

    fieldMeanMonitor_12.setPresentationName("<q_w_rods> block1");

    fieldMeanMonitor_13.setPresentationName("<T> block1");

    fieldMeanMonitor_15.setPresentationName("<tau_w_i> block1");

    fieldMeanMonitor_16.setPresentationName("<tau_w_j> block1");

    fieldMeanMonitor_17.setPresentationName("<tau_w_k> block1");

    fieldMeanMonitor_18.setPresentationName("<U> block1");

    fieldMeanMonitor_19.setPresentationName("<V> block1");

    fieldMeanMonitor_20.setPresentationName("<W> block1");

    StarUpdate starUpdate_5 = 
      fieldMeanMonitor_14.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_3 = 
      starUpdate_5.getEventUpdateFrequency();

    eventUpdateFrequency_3.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_6 = 
      fieldMeanMonitor_12.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_4 = 
      starUpdate_6.getEventUpdateFrequency();

    eventUpdateFrequency_4.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_7 = 
      fieldMeanMonitor_13.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_5 = 
      starUpdate_7.getEventUpdateFrequency();

    eventUpdateFrequency_5.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_8 = 
      fieldMeanMonitor_15.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_6 = 
      starUpdate_8.getEventUpdateFrequency();

    eventUpdateFrequency_6.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_9 = 
      fieldMeanMonitor_16.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_7 = 
      starUpdate_9.getEventUpdateFrequency();

    eventUpdateFrequency_7.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_10 = 
      fieldMeanMonitor_17.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_8 = 
      starUpdate_10.getEventUpdateFrequency();

    eventUpdateFrequency_8.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_11 = 
      fieldMeanMonitor_18.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_9 = 
      starUpdate_11.getEventUpdateFrequency();

    eventUpdateFrequency_9.setUpdateEvent(logicUpdateEvent_2);

    StarUpdate starUpdate_12 = 
      fieldMeanMonitor_19.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_10 = 
      starUpdate_12.getEventUpdateFrequency();

    eventUpdateFrequency_10.setUpdateEvent(logicUpdateEvent_2);
  }

  private void execute1() {

    Simulation simulation_0 = 
      getActiveSimulation();

    FieldMeanMonitor fieldMeanMonitor_20 = 
      ((FieldMeanMonitor) simulation_0.getMonitorManager().getMonitor("<W> block1"));

    StarUpdate starUpdate_13 = 
      fieldMeanMonitor_20.getStarUpdateStageable().getStarUpdate();

    EventUpdateFrequency eventUpdateFrequency_11 = 
      starUpdate_13.getEventUpdateFrequency();

    LogicUpdateEvent logicUpdateEvent_2 = 
      ((LogicUpdateEvent) simulation_0.getUpdateEventManager().getUpdateEvent("timeBlock1"));

    eventUpdateFrequency_11.setUpdateEvent(logicUpdateEvent_2);
  }
}
