"""Flat cuts: local velocity/temperature-gradient components, with explicit outward signs."""
import json,re

SUPPORT=r'''
    private final Map<CartesianCoordinateSystem,String> normalFramePaths=new HashMap<>();
    private CartesianCoordinateSystem coordinateRoot(LabCoordinateSystem lab) {
        Object previous=find(lab.getLocalCoordinateSystemManager(),"TDC");
        if(previous!=null && (!(previous instanceof CartesianCoordinateSystem)||!tagged((NamedObject)previous,OWNER)))
            throw new IllegalStateException("Coordinate root TDC belongs to another object");
        CartesianCoordinateSystem root=(CartesianCoordinateSystem)previous;
        if(root==null){root=lab.getLocalCoordinateSystemManager().createLocalCoordinateSystem(CartesianCoordinateSystem.class,"Cartesian");root.setPresentationName("TDC");own(root);}
        Units metres=sim.getUnitsManager().getObject("m");
        root.getOrigin().setCoordinate(metres,metres,metres,new star.base.neo.DoubleVector(new double[]{0,0,0}));
        root.getXVector().setComponents(1,0,0);root.getXyPlane().setComponents(0,1,0);
        return root;
    }
    private CartesianCoordinateSystem normalFrame(String name,double x,double y,double z,double nx,double ny,boolean shared) {
        if(!Double.isFinite(nx)||!Double.isFinite(ny)||Math.abs(Math.hypot(nx,ny)-1)>1e-8)throw new IllegalStateException("Invalid unit normal for "+name);
        LabCoordinateSystem lab=sim.getCoordinateSystemManager().getLabCoordinateSystem();
        LocalCoordinateSystemManager manager=lab.getLocalCoordinateSystemManager();
        String path=lab.getPresentationName()+"."+name;
        // Existing flat frames keep their identities and references. A coordinate
        // manager has no GroupsManager: new side frames use a Cartesian parent.
        Object found=find(manager,name);
        if(!shared && found==null) {
            CartesianCoordinateSystem root=coordinateRoot(lab);manager=root.getLocalCoordinateSystemManager();
            path=lab.getPresentationName()+"."+root.getPresentationName()+"."+name;found=find(manager,name);
        }
        if(found!=null && (!(found instanceof CartesianCoordinateSystem)||!managed((NamedObject)found)))throw new IllegalStateException("Coordinate system collision: "+name);
        CartesianCoordinateSystem frame=(CartesianCoordinateSystem)found;
        boolean created=frame==null;
        if(created){frame=manager.createLocalCoordinateSystem(CartesianCoordinateSystem.class,"Cartesian");frame.setPresentationName(name);own(frame);}
        if(created||tagged(frame,OWNER)) {
            Units m=sim.getUnitsManager().getObject("m");
            frame.getOrigin().setCoordinate(m,m,m,new star.base.neo.DoubleVector(new double[]{x,y,z}));
            // Existing import gap frames have Y normal; new side frames have X normal.
            if(shared){frame.getXVector().setComponents(ny,-nx,0.);frame.getXyPlane().setComponents(nx,ny,0.);}
            else {frame.getXVector().setComponents(nx,ny,0.);frame.getXyPlane().setComponents(-ny,nx,0.);}
        }
        normalFramePaths.put(frame,path);return frame;
    }
    private String localComponent(String function,CartesianCoordinateSystem frame,int component) {
        String path=normalFramePaths.get(frame);
        if(path==null)throw new IllegalStateException("Normal coordinate frame is not bound");
        return "$${"+function+"}(@CoordinateSystem(\""+path+"\"))["+component+"]";
    }
'''


def names(path):
    key=re.sub('[^A-Za-z0-9_]','_',path['id'])
    return 'normal_'+key,'gradient_'+key


def emit_frames(plan):
    lines=[];need_gradient=plan['settings']['target_components'] or any(p['method']=='reconstruct' for p in plan['paths'])
    if need_gradient:lines.append('        UserFieldFunction temperatureGradient=vectorFF("TemperatureGradient","grad(${Temperature})",dim(0,-1,0,1));')
    for p in plan['paths']:
        if p['method']=='zero':continue
        nv,gradient=names(p);key=nv[len('normal_'):]
        match=re.fullmatch(r'Gap_Sub(\d+)_Sub(\d+)',p['connection'])
        shared=match is not None
        sign=1 if not shared or p['source']==int(match[1]) else -1
        nx,ny=[v*sign for v in p['normal']];x,y=p['center']
        frame=f'Normal_Gap_Sub{match[1]}_to_Sub{match[2]}' if shared else 'TDC_Normal_'+key
        component=1 if shared else 0
        lines.append(f'        CartesianCoordinateSystem frame_{key}=normalFrame({json.dumps(frame)},{x:.17g},{y:.17g},{plan["height"]/2:.17g},{nx:.17g},{ny:.17g},{str(shared).lower()});')
        lines.append(f'        UserFieldFunction velocity_{key}=ff("{p["connection"] if shared else key}_NormalVelocity",localComponent("Velocity",frame_{key},{component}),dim(0,1,-1,0));')
        minus='-' if sign<0 else ''
        lines.append(f'        String {nv}="{minus}${{"+velocity_{key}.getFunctionName()+"}}";')
        if need_gradient:lines.append(f'        String {gradient}="{minus}"+localComponent(temperatureGradient.getFunctionName(),frame_{key},{component});')
    return lines
