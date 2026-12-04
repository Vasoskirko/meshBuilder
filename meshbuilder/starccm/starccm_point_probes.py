"""PointPart locations and STAR 2602 recorder-based creation."""

def locations(catalog,height,workflow):
    result=[];seen=set();paths={}
    if workflow.get('gap_points',True):
        for row in catalog['sides']:
            if not row['shared']:continue
            pair=tuple(sorted((row['source'],row['neighbor'])))
            identity=row.get('pair_id') or pair
            if identity in seen:continue
            seen.add(identity);paths[pair]=paths.get(pair,0)+1
            suffix='' if paths[pair]==1 else f'_Path{paths[pair]}'
            x,y=row['center']
            for index,fraction in enumerate((.25,.5,.75),1):
                result.append((f'Probe_Gap_Sub{pair[0]}_Sub{pair[1]}{suffix}_{index}',[x,y,height*fraction]))
    for index,xyz in enumerate(workflow.get('custom_points',[]),1):
        if not 0<=xyz[2]<=height:raise ValueError('Z точечного зонда вне высоты модели')
        result.append((f'Probe_Point_User_{index}',xyz))
    return result


def emit(catalog,height,workflow):
    return [f'            createPointProbe(sim,uLen,subchannelRegions,"{name}",new double[] {{{",".join(format(x,".17g") for x in xyz)}}});'
            for name,xyz in locations(catalog,height,workflow)]


SUPPORT=r'''
    private void createPointProbe(Simulation sim,Units metres,List<? extends NamedObject> parts,String name,double[] xyz) {
        PointPart point=findOwned(sim,sim.getPartManager(),name,PointPart.class);
        if(point==null) {
            point=sim.getPartManager().createPointPart(new ArrayList<>(Collections.<NamedObject>emptyList()),new DoubleVector(new double[]{0,0,0}),null);
            point.setPresentationName(name);own(sim,point);
        }
        point.getInputParts().setQuery(null);point.getInputParts().setObjects(parts);
        point.getPointCoordinate().setCoordinate(metres,metres,metres,new DoubleVector(xyz));
    }
'''
