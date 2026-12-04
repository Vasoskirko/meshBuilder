"""Readable report names and conservative reuse of import-macro geometry."""
import json


def install(source,plan,replace_method):
    source=replace_method(source,'report','''    private <T extends Report>T report(String name,Class<T> type){return reportExact(publicReportName(name),type);}''')
    source=source.replace('}return P+name;', '}return publicReportName(name);',1)
    source=source.replace('NamedObject n=(NamedObject)o;all.add(n);',
        'NamedObject n=(NamedObject)o;if(n.getPresentationName().equals("Volume_All"))continue;all.add(n);',1)
    source=source.replace('        try {\n            Object groups=call(sim.getMonitorManager()',
        '        try {\n            Object volume=find(sim.getReportManager(),"Volume_All");if(volume instanceof Report && tagged((NamedObject)volume,OWNER))moveGroup(nativeFolder(call(sim.getReportManager(),"getGroupsManager"),"Geometry"),"Geometry",Collections.singletonList((NamedObject)volume));\n            Object groups=call(sim.getMonitorManager()',1)
    for row in plan['catalog']['rods']:
        if row['kind']!='fuel' or len(row['sources'])!=1:continue
        number=row['sources'][0]
        # A total RodArea is interchangeable only if this is the only rod group
        # of this source. In particular do not replace fuel area by fuel+guide area.
        if sum(number in r['sources'] for r in plan['catalog']['rods'])!=1:continue
        name='HeatArea_'+row['id']
        lines=source.splitlines()
        old=next((x for x in lines if f'surface("{name}",' in x),None)
        if old:
            source=source.replace(old,f'        if(!borrowRodArea({json.dumps(name)},{number},one))'+old.strip(),1)
    source=source[:-1]+SUPPORT+'\n}'
    return source


SUPPORT=r'''
    private String publicReportName(String name) {
        if(name.equals("Heating_All"))return "Heating_All_Theory";
        if(name.equals("Volume_All"))return "Volume_All";
        return P+name;
    }
    private boolean borrowRodArea(String alias,int number,FieldFunction one) {
        Object report=find(sim.getReportManager(),"Sub"+number+"_RodArea");
        Object part=find(sim.getPartManager(),"Subchannel_"+number+"_RodWalls");
        if(!(report instanceof SurfaceIntegralReport)||part==null||!managed((NamedObject)report))return false;
        if(call(report,"getFieldFunction")!=one)return false;
        Object selection=call(report,"getParts");
        if(call(selection,"getQuery")!=null||!new HashSet<>(objects(selection)).equals(Collections.singleton(part)))return false;
        geometryAliases.put(alias,(Report)report);mark((NamedObject)report,OWNER+".GeometryAlias."+alias);
        return true;
    }
'''
