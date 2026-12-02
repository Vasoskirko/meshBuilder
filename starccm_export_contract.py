"""Fail publication if the current TDC entry point returns legacy/incomplete Java."""
import re

GENERATOR_ID='native-events-v6'
LEGACY_CONTROLS=frozenset(('Action','AllowStatistic','AllowStatistics','SeriesId','Ready','Schema',
    'CompletedBlocks','BlocksToRun','PlannedBlocks','CreateFieldMeans','MaxStepsPerAction'))


def verify_native_export(source,options):
    if f'// meshBuilder generator: {GENERATOR_ID}' not in source:
        raise ValueError('TDC: получен устаревший генератор вместо нативных событий')
    calls=re.findall(r'\b(?:param|createParam)\([^;\n]*?"([^"]+)"',source)
    bad=[name for name in calls if name.removeprefix('TDC_') in LEGACY_CONTROLS]
    if bad:raise ValueError('TDC: запрещены старые параметры: '+', '.join(bad))
    for name in ('t_prolet','t_statistic','collect_unit_duration','t_end','t_finalize'):
        line=next((s for s in source.splitlines() if f'createParam(sim,meanParameters,null,"{name}"' in s),'')
        if '${' not in line:raise ValueError('TDC: нет формулы временного параметра '+name)
    if 'LogicUpdateEvent window_AllTime=' not in source or 'carrier,window_AllTime);' not in source:
        raise ValueError('TDC: не создано общее окно AllTime')
    if 'LogicUpdateEvent snapshot' in source:
        raise ValueError('TDC: снимки энергии отключены в установившемся режиме')
    count=0
    for i in range(1,count+1):
        if f'"t_block{i}"' not in source or f'LogicUpdateEvent window_Block_{i:02d}=' not in source:
            raise ValueError(f'TDC: не создано событие блока {i}')
        if f'carrier,window_Block_{i:02d});' not in source:
            raise ValueError(f'TDC: средние не связаны с блоком {i}')
    actual=len(re.findall(r'LogicUpdateEvent window_Block_\d+=',source))
    if actual!=count:raise ValueError('TDC: число событий блоков не совпадает с настройками')
