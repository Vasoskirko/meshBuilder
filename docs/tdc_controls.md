# Управление новым экспортом TDC

1. В новой пустой симуляции выполнить setup_starccm_subchannels.java.
2. До первого расчётного шага выполнить TDC_Hybrid.java. Он только настраивает объекты.
3. Проверить физику, границы и сток; выполнить Initialize.
4. Нажать Run. Разгон и сбор проходят последовательно, по временным Update Events.
5. После остановки проверять TDC_AllTime_ResultValid и TDC_AllTime_TDC_Candidate.

Новый экспорт не создаёт Action, AllowStatistics, SeriesId, Ready, Schema,
CompletedBlocks, BlocksToRun или MaxStepsPerAction. Ручного управления стадиями нет.

В Parameters/Time находятся t_prolet=L/U_b, t_statistic (начало сбора),
duration_block, t_block1..N и t_end. При задании пролётами входы — N_runup и
N_t_prolet_in_block; при задании секундами — warmup_seconds и block_seconds.
Расчётные времена округляются вверх через ceil до шага timeStep. При ручном
окончании end_seconds не может уменьшить t_end ниже полного плана. numBlocks — число созданных при экспорте блоков;
для другого числа нужен новый экспорт. Maximum Physical Time ссылается на t_end.
Времена абсолютные, от начала расчёта, и должны совпадать с физическими шагами.
Менять их или timeStep после начала сбора нельзя.

Мониторы полей: Mean/AllTime и Mean/Block_NN. Снимки энергии:
Mean/EnergySnapshots. Скалярные средние также используют FieldMean; их поверхность-
носитель не определяет физическую область исходного отчёта.

Три точки в каждом зазоре расположены на 1/4, 1/2 и 3/4 высоты; во вкладке
«Производные части» можно добавить произвольные XYZ. Координаты UI в мм, экспорт в м.
Торцевые части Subchannel_N_InletSide/OutletSide переиспользуются; старые дубликаты
автоматически не удаляются.

[Формулы, смысл энергии и ограничения](tdc_unified.md).
[Архив параметров прежнего Action-контроллера](tdc_controls_legacy.md).
