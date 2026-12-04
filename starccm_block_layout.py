"""Explicit Plot3D zone ownership and bounded Java grouping helpers."""
from numbers import Integral


def block_groups(result):
    count=len(result.blocks)
    if count<1:raise ValueError('Нет блоков для макроса STAR-CCM+.')
    rows=getattr(result,'instances_map',())
    declared=getattr(result,'subchannels_count',None)
    if rows:
        if len(rows)!=count:raise ValueError('Число источников блоков не совпадает с сеткой.')
        groups={}
        for zone,row in enumerate(rows,1):
            if not isinstance(row,(tuple,list)) or not row or isinstance(row[0],bool) or not isinstance(row[0],Integral) or row[0]<0:
                raise ValueError('Неверный исходный подканал блока.')
            groups.setdefault(int(row[0]),[]).append(zone)
        if declared is not None and (isinstance(declared,bool) or not isinstance(declared,Integral) or declared!=len(groups)):
            raise ValueError('Число подканалов не совпадает с источниками блоков.')
        return tuple(tuple(values) for values in groups.values())
    # Compatibility only for the original editor, which has no source IDs.
    channels=declared if declared is not None else max(1,count//6)
    if isinstance(channels,bool) or not isinstance(channels,Integral) or channels<1:
        raise ValueError('Неверное число подканалов.')
    if channels==1:return (tuple(range(1,count+1)),)
    if count!=channels*6:raise ValueError('Для произвольной раскладки нужны явные источники блоков.')
    return tuple(tuple(range(i*6+1,(i+1)*6+1)) for i in range(channels))


def layout_metadata(groups):
    """Bound the Java string constant even for very large block tables."""
    import hashlib,json
    digest=hashlib.sha256(json.dumps(groups,separators=(',',':')).encode('ascii')).hexdigest()
    return dict(group_count=len(groups),zone_count=sum(map(len,groups)),
                sizes_preview=[len(g) for g in groups[:32]],truncated=len(groups)>32,sha256=digest)


def layout_support(groups):
    """Keep every generated method below the JVM bytecode-size limit."""
    operations=[]
    for index,zones in enumerate(groups):
        operations.append(f'        groups[{index}]=new int[{len(zones)}];')
        operations.extend(f'        groups[{index}][{offset}]={zone};' for offset,zone in enumerate(zones))
    chunks=[operations[start:start+512] for start in range(0,len(operations),512)]
    lines=['    private int[][] blockGroups() {',f'        int[][] groups=new int[{len(groups)}][];']
    lines.extend(f'        blockGroupChunk{i}(groups);' for i in range(len(chunks)))
    lines+=['        return groups;','    }']
    for i,chunk in enumerate(chunks):lines += [f'    private void blockGroupChunk{i}(int[][] groups) {{',*chunk,'    }']
    return '\n'.join(lines)+'\n'+GROUPING_SUPPORT


GROUPING_SUPPORT=r'''
    private List<Region> combineBlockGroups(RegionManager manager,MeshManager mesh,int[][] groups,boolean fuse) {
        List<List<Region>> pending=new ArrayList<>();
        Set<Region> used=Collections.newSetFromMap(new IdentityHashMap<Region,Boolean>());
        // Validate every imported zone before changing any region.
        for(int[] group:groups) {
            if(group.length==0)throw new IllegalStateException("Empty subchannel block group");
            List<Region> zones=new ArrayList<>();
            for(int zone:group) {
                Region region;
                try {region=manager.getRegion("Zone "+zone);}
                catch(Exception failure) {throw new IllegalStateException("Missing imported Zone "+zone,failure);}
                if(region==null)throw new IllegalStateException("Missing imported Zone "+zone);
                if(!used.add(region))throw new IllegalStateException("Imported zone reused: "+zone);
                zones.add(region);
            }
            pending.add(zones);
        }
        List<Region> result=new ArrayList<>();
        for(int source=0;source<groups.length;source++) {
            List<Region> zones=pending.get(source);
            String anchor="Zone "+groups[source][0];
            if(zones.size()>1)mesh.combineRegions(zones,fuse,true,0.02,true);
            Region region=manager.getRegion(anchor);
            if(region==null)throw new IllegalStateException("Combined region missing: "+anchor);
            region.setPresentationName("Subchannel_"+(source+1));
            result.add(region);
        }
        return result;
    }
'''
