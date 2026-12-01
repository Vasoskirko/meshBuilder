"""Constant-property native TDC: measured heating and target-cut decomposition."""
import json


def measured_heating(source,plan,fuse):
    # Keep global q*S for the prescribed uniform sink. Balance uses the actual,
    # outward-signed wall flux, borrowing an identical managed integral if present.
    source='\n'.join(line for line in source.split('\n')
                     if not any('surface("HeatArea_'+s+'_' in line for s in 'AB'))
    for side,number in (('A',plan['a']),('B',plan['b'])):
        parts=[]
        for row in plan['catalog']['rods']:
            if number not in row['sources'] or row['kind']!='fuel':continue
            if len(row['sources'])==1:
                index=0 if fuse else number-1
                part=f'(Boundary)required(modelRegions.get({index}).getBoundaryManager(),{json.dumps(row["id"])},Boundary.class)'
            else:
                part=f'(NamedObject)required(sim.getPartManager(),"TDC_Sub{number}_Heat_{row["id"]}",NamedObject.class)'
            parts.append(part)
        lines=[f'        List<NamedObject> heat{side}=Arrays.<NamedObject>asList('+','.join(parts)+');',
               f'        staticIntegral("{side}_WallHeatSigned",heat{side},field("BoundaryHeatFlux"),false);',
               f'        expression("{side}_WallHeating","-"+rr("{side}_WallHeatSigned"),dim(1,2,-3,0),true);']
        if not parts:
            lines=[f'        expression("{side}_WallHeating","0",dim(1,2,-3,0),true);']
        old=next(line for line in source.split('\n') if f'expression("{side}_WallHeating",' in line)
        source=source.replace(old,'\n'.join(lines),1)
        # Both end normals are native outward normals. Include their conductive
        # sum instead of assuming perfect cancellation between periodic copies.
        ends=','.join(f'(NamedObject)required(sim.getPartManager(),"Subchannel_{number}_{role}Side",NamedObject.class)' for role in ('Inlet','Outlet'))
        old=next(line for line in source.split('\n') if f'expression("{side}_Exchange_NoStorage",' in line)
        diff=f'        surface("{side}_AxialDiffusiveOut",Arrays.<NamedObject>asList({ends}),field("BoundaryConductionHeatFlux"),true);'
        amended=old.replace(',dim(1,2,-3,0),true);',f'+" - "+rr("{side}_AxialDiffusiveOut"),dim(1,2,-3,0),true);')
        source=source.replace(old,diff+'\n'+amended,1)
    return source


def guarded(expression,condition):
    """An invalid/unfilled window publishes zero; status must accompany it."""
    return f'({condition}) ? ({expression}) : 0'


def rr(name):return '${TDC_'+name+'Report}'


def component_results(key,fuse,ready):
    lines=[]
    for side in 'AB':
        input_side='A' if fuse else side
        sign='-' if not fuse and side=='B' else ''
        if input_side==side:
            lines.append(f'        targetFieldMeans("{key}","{side}",window_{key});')
        for mechanism in ('Advective','Molecular','Diffusive'):
            expr=sign+rr(key+'_Target_'+input_side+'_'+mechanism)
            lines.append(f'        expression("{key}_Target_{mechanism}_{side}_W",{json.dumps(guarded(expr,ready))},dim(1,2,-3,0),false);')
        if fuse and side=='B':
            lines.append(f'        expression("{key}_Target_MeanFlow_B_W",{json.dumps(rr(key+"_Target_MeanFlow_A_W"))},dim(1,2,-3,0),false);')
        for mechanism,expr in (
            ('Resolved',rr(key+'_Target_Advective_'+side+'_W')+'-'+rr(key+'_Target_MeanFlow_'+side+'_W')),
            ('Modeled',rr(key+'_Target_Diffusive_'+side+'_W')+'-'+rr(key+'_Target_Molecular_'+side+'_W')),
            ('NonMolecular',rr(key+'_Exchange_'+side+'_W')+'-'+rr(key+'_Target_Molecular_'+side+'_W')),
            ('BalanceRemainder',rr(key+'_Exchange_'+side+'_W')+'-'+rr(key+'_Target_Advective_'+side+'_W')+'-'+rr(key+'_Target_Diffusive_'+side+'_W'))):
            lines.append(f'        expression("{key}_Target_{mechanism}_{side}_W",{json.dumps(guarded(expr,ready))},dim(1,2,-3,0),false);')
    return lines


SUPPORT=r'''
    private FieldFunction sensibleEnergyField;
    private final Map<String,List<NamedObject>> targetParts=new HashMap<>();
    private final Map<String,FieldFunction> targetVelocities=new HashMap<>();
    private void targetFieldMeans(String key,String side,LogicUpdateEvent event) {
        List<NamedObject> parts=targetParts.get(side);
        String energyName="Mean_"+P+key+"_Target_"+side+"_EnergyDensity";
        String velocityName="Mean_"+P+key+"_Target_"+side+"_NormalVelocity";
        scheduledMean(sim,energyName,sensibleEnergyField,parts,event);
        scheduledMean(sim,velocityName,targetVelocities.get(side),parts,event);
        // Multiply pointwise means, then integrate; never multiply surface means.
        UserFieldFunction product=ff(key+"_Target_"+side+"_MeanFlowFlux",
            "${"+field(energyName+"Monitor").getFunctionName()+"} * ${"+field(velocityName+"Monitor").getFunctionName()+"}",dim(1,0,-3,0));
        surface(key+"_Target_MeanFlow_"+side+"_Raw",parts,product,false);
        String oriented=(side.equals("B")?"-":"")+rr(key+"_Target_MeanFlow_"+side+"_Raw");
        String stop=key.equals("AllTime")?"${t_end}":"${t_block"+Integer.parseInt(key.substring(6))+"}";
        expression(key+"_Target_MeanFlow_"+side+"_W","($Time >= "+stop+"+0.5*${timeStep}) ? ("+oriented+") : 0",dim(1,2,-3,0),false);
    }
'''
