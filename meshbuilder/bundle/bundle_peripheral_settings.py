"""Validated peripheral GUI settings, independent of Qt."""
import math

DEFAULTS=dict(ni=33,nj=25,nz=10,height=50.,rod_thickness=.2,rod_cells=6,rod_growth=1.2,
              shell_thickness=.3,shell_cells=6,shell_growth=1.2,clustering=1.,hermite=True)
RANGES=dict(ni=(3,513),nj=(3,513),nz=(1,10000),height=(.001,100000.),rod_thickness=(.000001,100.),rod_cells=(1,128),rod_growth=(1.,3.),shell_thickness=(.000001,100.),shell_cells=(1,128),shell_growth=(1.,3.),clustering=(0.,6.))


def validate_settings(data):
    if not isinstance(data,dict) or set(data)!=set(DEFAULTS):raise ValueError('Неверные настройки периферийной сетки.')
    for key,default in DEFAULTS.items():
        value=data[key]
        if isinstance(default,bool):
            if type(value) is not bool:raise ValueError('Неверная настройка Hermite.')
        elif type(value) not in ((int,) if type(default) is int else (int,float)) or not math.isfinite(value) or not RANGES[key][0]<=value<=RANGES[key][1]:
            raise ValueError('Неверный параметр периферийной сетки: '+key)
    cells=(data['ni']-1)*(6*(data['nj']-1)+4*data['rod_cells']+2*data['shell_cells'])*data['nz']
    if cells>2000000:raise ValueError('Для первого периферийного режима доступно до 2 млн ячеек. Уменьшите разбиение.')
    return dict(data,hermite=True)
