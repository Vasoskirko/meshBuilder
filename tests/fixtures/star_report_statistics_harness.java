// Behavioral contract for the recorded API; not a Siemens implementation.
import java.util.*;
class CheckReportStatistics {
    static String P="TDC_";
    static String privateObjectName(String name){return name;}
    static class Report {String name;double value;String getPresentationName(){return name;}}
    static class LogicUpdateEvent {
        double start,stop;
        LogicUpdateEvent(double a,double b){start=a;stop=b;}
        boolean active(double t){return t>=start&&t<=stop;}
    }
    static class Sample {double t,value;Sample(double t,double v){this.t=t;value=v;}}
    static class ReportMonitor {
        Report source;LogicUpdateEvent event;List<Sample> data=new ArrayList<>();
        void update(double t){if(event.active(t))data.add(new Sample(t,source.value));}
    }
    static class AllSamplesFilter {
        LogicUpdateEvent start;boolean include;
        void setUpdateEvent(LogicUpdateEvent event){start=event;}
        void setIncludeStartEventSample(boolean value){include=value;}
    }
    static class Filters {
        AllSamplesFilter all=new AllSamplesFilter();
        Object getObject(String name){if(!name.equals("All samples"))throw new AssertionError(name);return all;}
    }
    static class StatisticsReport extends Report {
        ReportMonitor monitor;Filters filters=new Filters();
        void setMonitor(ReportMonitor value){monitor=value;}
        Filters getSampleFilterManager(){return filters;}
        double mean(){
            double sum=0;int count=0;double first=Double.POSITIVE_INFINITY;
            for(Sample sample:monitor.data)if(filters.all.start.active(sample.t)){first=sample.t;break;}
            for(Sample sample:monitor.data)if(sample.t>first || filters.all.include && sample.t==first){sum+=sample.value;count++;}
            return sum/count;
        }
    }
    Map<String,Report> reports=new HashMap<>();Map<String,ReportMonitor> monitors=new HashMap<>();
    ReportMonitor scheduledReportMonitor(String name,Object event){
        ReportMonitor result=monitors.computeIfAbsent(name,k->new ReportMonitor());
        result.source=reports.get(P+name);result.event=(LogicUpdateEvent)event;return result;
    }
    <T extends Report>T report(String name,Class<T> type){
        Report result=reports.get(P+name);
        if(result==null){result=new StatisticsReport();reports.put(P+name,result);}
        return type.cast(result);
    }
    METHOD
    public static void main(String[] args){
        CheckReportStatistics c=new CheckReportStatistics();Report input=new Report();input.name=P+"Input";c.reports.put(input.name,input);
        LogicUpdateEvent window=new LogicUpdateEvent(0,4),first=new LogicUpdateEvent(1.75,2.25);
        c.scalarMean("MeanInput",input,window,first);
        ReportMonitor monitor=c.monitors.get("Input");
        input.value=1000;monitor.update(1); // warmup history retained; filter excludes it
        input.value=1*1;monitor.update(2); // first sample included
        input.value=3*5;monitor.update(3); // mean of products, not product of means
        input.value=8;monitor.update(4);  // last sample included
        input.value=2000;monitor.update(5); // finalization step excluded
        StatisticsReport result=(StatisticsReport)c.reports.get(P+"MeanInput");
        if(monitor.data.size()!=4 || result.mean()!=8 || result.monitor!=monitor || result.filters.all.start!=first || !result.filters.all.include)throw new AssertionError("window or source binding changed");
        c.scalarMean("MeanInput",input,window,first);
        if(result.mean()!=8 || c.monitors.size()!=1)throw new AssertionError("history cleared / duplicate monitor");
    }
}
