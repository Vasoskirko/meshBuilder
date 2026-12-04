"""One absolute statistics interval; old profile keys are read for compatibility."""
import math
from meshbuilder.starccm.starccm_flow_defaults import nominal_bulk_velocity


def schedule(workflow,catalog,fluid,yplus,height,dt):
    flight=None
    if catalog.get('endcaps'):
        velocity=nominal_bulk_velocity(catalog,fluid,yplus)
        flight=height/velocity
    if workflow['time_input_mode']=='passes':
        if flight is None:raise ValueError('Для числа пролётов нужна построенная геометрия и опорная скорость')
        warmup=workflow['runup_passes']*flight
        end=workflow['block_passes']*flight if workflow.get('statistics_absolute_end') else warmup+workflow['block_passes']*flight*workflow['blocks_per_run']
    else:
        warmup=workflow['warmup_duration']
        end=workflow['block_duration'] if workflow.get('statistics_absolute_end') else workflow['end_time'] or warmup+workflow['block_duration']*workflow['blocks_per_run']
    if workflow.get('end_time'):end=workflow['end_time']
    if not all(math.isfinite(x) for x in (warmup,end,dt)) or dt<=0 or warmup<0 or end<=warmup:
        raise ValueError('Окончание статистики должно быть позже разгона')
    if end-warmup<dt*(1-1e-8):raise ValueError('Интервал статистики должен содержать не меньше одного шага')
    return dict(flight=flight,warmup=warmup,block=end-warmup,minimum=end,end=end)
