"""Semantic reuse and real native folder lookup for the unified TDC controller."""
SUPPORT = r'''
    private final Map<String,Report> geometryAliases=new HashMap<>();
    private boolean managed(NamedObject o){return tagged(o,OWNER)||tagged(o,"meshBuilder.Managed");}
    private String normalized(String value){
        StringBuilder out=new StringBuilder();boolean quoted=false,escape=false;
        for(char c:value.toCharArray()) {
            if(quoted){out.append(c);if(escape)escape=false;else if(c=='\\')escape=true;else if(c=='"')quoted=false;}
            else if(c=='"'){quoted=true;out.append(c);}else if(!Character.isWhitespace(c))out.append(c);
        }
        String text=out.toString();
        try{return Double.toString(Double.parseDouble(text));}catch(NumberFormatException expression){return text;}
    }
    private UserFieldFunction sharedFF(String name,String definition,Dimensions units,FieldFunctionTypeOption.Type type) {
        // Borrow matching managed functions read-only. Never overwrite a user field.
        for(boolean shared:new boolean[]{true,false})for(Object o:objects(sim.getFieldFunctionManager()))if(o instanceof UserFieldFunction) {
            UserFieldFunction f=(UserFieldFunction)o;
            if((shared?tagged(f,"meshBuilder.Managed"):tagged(f,OWNER)) && normalized(f.getDefinition()).equals(normalized(definition))
                && Objects.equals(f.getDimensions(),units) && f.getTypeOption().getSelectedElement()==type)return f;
        }
        Object previous=find(sim.getFieldFunctionManager(),P+name);
        if(previous!=null && !(previous instanceof UserFieldFunction))throw new IllegalStateException("Field type collision: "+name);
        UserFieldFunction f=(UserFieldFunction)previous;
        if(f==null){f=sim.getFieldFunctionManager().createFieldFunction();f.setPresentationName(P+name);f.setFunctionName(P+name);own(f);}else requireOwned(f);
        f.setSyncName(true);f.getTypeOption().setSelected(type);f.setDimensions(units);f.setDefinition(definition);return f;
    }
    private UserFieldFunction vectorFF(String name,String definition,Dimensions units){return sharedFF(name,definition,units,FieldFunctionTypeOption.Type.VECTOR);}
    private void clearGeometryAliases(){
        geometryAliases.clear();
        for(Object o:objects(sim.getReportManager()))if(o instanceof Report && managed((NamedObject)o)) {
            List<String> remove=new ArrayList<>();
            for(Object t:objects(call(o,"getTagGroup"))) {
                String n=((NamedObject)t).getPresentationName();if(n.startsWith(OWNER+".GeometryAlias."))remove.add(n);
            }
            for(String n:remove)unmark((NamedObject)o,n);
        }
    }
    private String reportName(String name) {
        Report alias=geometryAliases.get(name);
        if(alias==null)for(Object o:objects(sim.getReportManager()))if(o instanceof Report && managed((NamedObject)o) && tagged((NamedObject)o,OWNER+".GeometryAlias."+name)) {
            if(alias!=null && alias!=o)throw new IllegalStateException("Ambiguous geometry alias "+name);alias=(Report)o;
        }
        if(alias!=null){geometryAliases.put(name,alias);return alias.getPresentationName();}return P+name;
    }
    private String geometrySignature() {
        TreeMap<String,String> definitions=new TreeMap<>();
        for(Object o:objects(sim.getReportManager()))if(o instanceof Report && managed((NamedObject)o)) {
            Report r=(Report)o;List<String> aliases=new ArrayList<>();
            for(Object t:objects(call(r,"getTagGroup"))) {
                String tag=((NamedObject)t).getPresentationName();if(tag.startsWith(OWNER+".GeometryAlias."))aliases.add(tag);
            }
            if(aliases.isEmpty())continue;
            TreeSet<String> selected=new TreeSet<>();Object parts=call(r,"getParts");
            for(Object part:objects(parts))selected.add(part.getClass().getSimpleName()+":"+((NamedObject)part).getPresentationName());
            String definition=r.getPresentationName()+":"+r.getClass().getSimpleName()+":"+((FieldFunction)call(r,"getFieldFunction")).getFunctionName()+":"+call(parts,"getQuery")+":"+selected;
            for(String alias:aliases)definitions.put(alias,definition);
        }
        return definitions.toString();
    }
    private Report matchingIntegral(Class<? extends Report> type,List<? extends NamedObject> parts,FieldFunction field) {
        Set<Object> expected=new HashSet<>(parts);
        for(boolean shared:new boolean[]{true,false})for(Object o:objects(sim.getReportManager()))if(type.isInstance(o)) {
            Report r=(Report)o;
            if(!(shared?tagged(r,"meshBuilder.Managed"):tagged(r,OWNER)))continue;
            if(call(r,"getFieldFunction")!=field)continue;
            Object selected=call(r,"getParts");
            // A query can change the selection after setup; only fixed parts are reusable.
            if(call(selected,"getQuery")!=null)continue;
            if(new HashSet<>(objects(selected)).equals(expected))return r;
        }
        return null;
    }
    private Report staticIntegral(String name,List<? extends NamedObject> parts,FieldFunction f,boolean volume) {
        Class<? extends Report> type=volume?VolumeIntegralReport.class:SurfaceIntegralReport.class;
        Report r=matchingIntegral(type,parts,f);
        if(r==null) {
            if(volume){VolumeIntegralReport v=report(name,VolumeIntegralReport.class);v.setFieldFunction(f);v.getParts().setQuery(null);v.getParts().setObjects(parts);r=v;}
            else {SurfaceIntegralReport v=report(name,SurfaceIntegralReport.class);v.setFieldFunction(f);v.getParts().setQuery(null);v.getParts().setObjects(parts);r=v;}
        }
        geometryAliases.put(name,r);mark(r,OWNER+".GeometryAlias."+name);return r;
    }
    private Object nativeFolder(Object groups,String name) {
        Object result=null;
        try{result=call(groups,"getObject",name);}catch(IllegalStateException missing){/* Native lookup throws for a missing folder. */}
        if(result==null){Object created=call(groups,"createGroup",name);try{result=call(groups,"getObject",name);}catch(IllegalStateException missing){result=created;}}
        if(result==null)throw new IllegalStateException("Native folder not found after createGroup: "+name);
        return result;
    }
    private String tdcBucket(String name,boolean parameters) {
        if(!parameters) {
            if(name.startsWith(P+"AllTime_"))return "AllTime";
            if(name.startsWith(P+"Block_"))return name.substring(P.length(),P.length()+8);
            if(name.startsWith(P+"Energy_"))return "EnergySnapshots";
            if(name.startsWith(P+"Path_Side"))return "PeriodicSurfaces";
            for(String side:new String[]{"A","B"})if(name.startsWith(P+side+"_"))
                return "SubCh_"+side+(name.startsWith(P+side+"_z")?"/Z":"");
            if(name.startsWith(P+"Cumulative_")||name.startsWith(P+"LastBlock_"))return "Statistics";
        }
        return bucket(name,parameters);
    }
    private void groupManager(Object manager,boolean parameters) {
        Map<String,List<NamedObject>> categories=new TreeMap<>();List<NamedObject> all=new ArrayList<>();
        for(Object o:objects(manager))if(o instanceof NamedObject && (tagged((NamedObject)o,OWNER)||tagged((NamedObject)o,"meshBuilder.TDC.Dependency"))) {
            NamedObject n=(NamedObject)o;all.add(n);categories.computeIfAbsent(tdcBucket(n.getPresentationName(),parameters),k->new ArrayList<>()).add(n);
        }
        if(all.isEmpty())return;
        try {
            Object roots=call(manager,"getGroupsManager");Object parent=nativeFolder(roots,"TDC");moveGroup(parent,"TDC",all);
            Object folders=call(parent,"getGroupsManager");
            for(Map.Entry<String,List<NamedObject>> e:categories.entrySet()) {
                Object nested=folders,leaf=null;
                for(String segment:e.getKey().split("/")) {
                    leaf=nativeFolder(nested,segment);moveGroup(leaf,segment,e.getValue());nested=call(leaf,"getGroupsManager");
                }
                Object actual=call(leaf,"getObjects");
                if(actual instanceof Collection && !((Collection<?>)actual).containsAll(e.getValue()))throw new IllegalStateException("Missing members in TDC/"+e.getKey());
            }
        }catch(Exception e){sim.println("[TDC OPTIONAL] Grouping "+manager.getClass().getSimpleName()+": "+e.getMessage());}
    }
'''


def install(source,replace_method):
    # The reference template now has this helper too; unified support supplies it once.
    if '    private Object nativeFolder(' in source:source=replace_method(source,'nativeFolder','')
    source=replace_method(source,'rr','    private String rr(String name){return "${"+reportName(name)+"Report}";}')
    source=replace_method(source,'reportValue','    private double reportValue(String name){return ((Report)required(sim.getReportManager(),reportName(name),Report.class)).getReportMonitorValue();}')
    source=replace_method(source,'ff','''    private UserFieldFunction ff(String name,String definition,Dimensions units){return sharedFF(name,definition,units,FieldFunctionTypeOption.Type.SCALAR);}''')
    source=source.replace('        sampled.clear();\n        UserFieldFunction one=', '        sampled.clear();clearGeometryAliases();\n        UserFieldFunction one=')
    source=source.replace('        VolumeIntegralReport r=report(name,VolumeIntegralReport.class);','        if(!monitor){staticIntegral(name,parts,f,true);return;}\n        VolumeIntegralReport r=report(name,VolumeIntegralReport.class);')
    source=source.replace('        SurfaceIntegralReport r=report(name,SurfaceIntegralReport.class);','        if(!monitor){staticIntegral(name,parts,f,false);return;}\n        SurfaceIntegralReport r=report(name,SurfaceIntegralReport.class);')
    source=replace_method(source,'moveGroup',r'''    private void moveGroup(Object folder,String name,List<NamedObject> members) throws Exception {
        // STAR 2602 recorder: existingFolder.getGroupsManager().groupObjects(name,list).
        // The THREE-argument overload creates a new sibling and must never be used here.
        Object manager=call(folder,"getGroupsManager");
        for(Method method:manager.getClass().getMethods()) {
            if(!method.getName().equals("groupObjects")||method.getParameterCount()!=2||method.getParameterTypes()[0]!=String.class)continue;
            Class<?> expected=method.getParameterTypes()[1];Object selected;
            if(expected.isAssignableFrom(ArrayList.class))selected=new ArrayList<>(members);
            else if(expected.isAssignableFrom(Vector.class))selected=new Vector<>(members);
            else if(expected.getName().equals("star.base.neo.NeoObjectVector"))selected=expected.getConstructor(Object[].class).newInstance((Object)members.toArray());
            else continue;
            try{method.invoke(manager,name,selected);return;}catch(IllegalArgumentException incompatible){/* Try another recorded two-argument collection type. */}
        }
        throw new IllegalStateException("Existing-folder groupObjects(String,List) API unavailable");
    }''')
    source=replace_method(source,'groupManaged','''    private void groupManaged() {
        Object parameters=sim.get(GlobalParameterManager.class);
        for(Object o:objects(sim.getPartManager()))if(o instanceof NamedObject && tagged((NamedObject)o,"meshBuilder.Managed")
                && ((NamedObject)o).getPresentationName().matches("TDC_Sub[0-9]+_(Inlet|Outlet|Heat_.*)"))mark((NamedObject)o,"meshBuilder.TDC.Dependency");
        for(Object manager:new Object[]{sim.getReportManager(),sim.getMonitorManager(),sim.getFieldFunctionManager(),parameters,
                sim.getPartManager(),sim.getPlotManager(),sim.getUpdateEventManager()})
            groupManager(manager,manager==parameters);
    }''')
    source=source.replace('text.append(manifestReportNames());return text.toString();','text.append(geometrySignature()).append(manifestReportNames());return text.toString();')
    source=source.replace('name.contains("Mean_")||name.contains("LastBlock_")','name.contains("Mean_")||name.contains("LastBlock_")||name.contains("Cumulative_")')
    source=source.replace('if(name.contains("Gap")||','if(name.contains("Path_")||name.contains("Target_")||name.contains("Normal")||name.contains("Gap")||')
    return source.replace('    // Pure Java numerical kernel,',SUPPORT+'\n    // Pure Java numerical kernel,')
