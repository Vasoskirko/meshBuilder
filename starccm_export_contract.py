"""Fail publication if the current TDC entry point returns legacy/incomplete Java."""
import re

GENERATOR_ID='scoped-setup-v8'
LEGACY_CONTROLS=frozenset(('Action','AllowStatistic','AllowStatistics','SeriesId','Ready','Schema',
    'CompletedBlocks','BlocksToRun','PlannedBlocks','CreateFieldMeans','MaxStepsPerAction'))


def verify_native_export(source,options):
    if f'// meshBuilder generator: {GENERATOR_ID}' not in source:
        raise ValueError('TDC: получен устаревший генератор вместо нативных событий')
    calls=re.findall(r'\b(?:param|createParam)\([^;\n]*?"([^"]+)"',source)
    bad=[name for name in calls if name.removeprefix('TDC_') in LEGACY_CONTROLS]
    if bad:raise ValueError('TDC: запрещены старые параметры: '+', '.join(bad))
    if re.search(r'createParam\(sim,meanParameters,',source):
        raise ValueError('TDC: общие параметры должен создавать первый макрос')
    if 'LogicUpdateEvent window_AllTime=' not in source or 'signal.getValue(),history_AllTime,first_AllTime);' not in source:
        raise ValueError('TDC: не создано общее окно AllTime')
    if 'StatisticsReport result=' not in source or 'filter.setIncludeStartEventSample(true)' not in source or 'ReportSignal_' in source:
        raise ValueError('TDC: требуется штатная статистика монитора без скалярных полей-носителей')
    if 'LogicUpdateEvent snapshot' in source:
        raise ValueError('TDC: снимки энергии отключены в установившемся режиме')
    if 'LogicUpdateEvent window_Block_' in source:raise ValueError('TDC: блочная статистика удалена')
