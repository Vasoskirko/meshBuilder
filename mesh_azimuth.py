"""Manual tangential node placement, independent of normal wall/core laws."""
import numpy as np

LAWS=dict(uniform='Равномерное',geometric='Геометрическое',tanh='Гиперболическое tanh',sinh='Гиперболическое sinh',power='Степенное')
FOCI=dict(gap='К зазору',center='К центру подканала',ends='К обоим концам',middle='К середине дуги')
FIELDS=('azimuth_law','azimuth_focus','azimuth_strength')


def validate(p):
    if p.azimuth_law not in LAWS or p.azimuth_focus not in FOCI:
        raise ValueError('Неизвестный закон или направление азимутального распределения')
    value=p.azimuth_strength
    lo=0. if p.azimuth_law in ('tanh','sinh') else 1.
    if isinstance(value,(bool,np.bool_)) or not isinstance(value,(float,int,np.floating,np.integer)) or not np.isfinite(value) or not lo<=value<=100:
        raise ValueError(f'Параметр азимутального распределения: требуется число {lo:g}…100')
    if p.azimuth_law in ('tanh','sinh') and value>20:
        raise ValueError('Параметр азимутального tanh/sinh должен быть не больше 20')


def parameter(count):
    """Geometry samplers accept either the old node count or exact parameters."""
    if np.ndim(count)==0:return np.linspace(0.,1.,count)
    values=np.asarray(count,dtype=float)
    if values.ndim!=1 or len(values)<2 or not np.isfinite(values).all() or values[0]!=0 or values[-1]!=1 or np.any(np.diff(values)<=0):
        raise ValueError('Некорректные азимутальные координаты')
    return values


def nodes(p,count=None):
    """0 is the channel-centre end; 1 is the gap end of a block."""
    validate(p);count=p.ni if count is None else count
    u=np.linspace(0.,1.,count);n=count-1;value=p.azimuth_strength
    if p.azimuth_law=='uniform':return u
    if p.azimuth_law=='geometric':
        indices=np.arange(n,dtype=float)
        exponent={'center':indices,'gap':indices[::-1],'ends':np.minimum(indices,indices[::-1]),'middle':np.abs(indices-(n-1)/2)}[p.azimuth_focus]
        logs=exponent*np.log(value);widths=np.exp(logs-logs.max());u=np.r_[0.,np.cumsum(widths)/widths.sum()]
    else:
        def fine_start(t):
            t=np.clip(t,0.,1.)
            if value==0:return t
            if p.azimuth_law=='power':return t**value
            if p.azimuth_law=='sinh':return np.sinh(value*t)/np.sinh(value)
            return 1-np.tanh(value*(1-t))/np.tanh(value)
        if p.azimuth_focus=='center':u=fine_start(u)
        elif p.azimuth_focus=='gap':u=1-fine_start(1-u)
        elif p.azimuth_focus=='ends':u=np.where(u<=.5,.5*fine_start(2*u),1-.5*fine_start(2*(1-u)))
        else:u=np.where(u<=.5,.5*(1-fine_start(1-2*u)),.5+.5*fine_start(2*u-1))
    u[0],u[-1]=0.,1.
    if not np.isfinite(u).all() or np.any(np.diff(u)<=0):
        raise ValueError('Слишком сильное азимутальное сгущение: совпадающие узлы. Уменьшите параметр.')
    return u
