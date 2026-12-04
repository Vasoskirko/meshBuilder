"""Native report statistics and signed bulk temperatures from STAR 2602 recordings."""
SUPPORT = r'''
    private void bulkTemperature(String name,List<? extends NamedObject> parts) {
        MassFlowAverageReport result=report(name,MassFlowAverageReport.class);
        result.setFieldFunction(field("Temperature"));
        result.getParts().setQuery(null);result.getParts().setObjects(parts);
        result.setSignedMassFlow(true);
    }
    private void scalarMean(String name,Report input,LogicUpdateEvent window,LogicUpdateEvent firstSample) {
        // Keep warmup history available to ordinary curves; Statistics starts at firstSample.
        // The source stops at t_end so the finalization step cannot enter the mean.
        ReportMonitor monitor=scheduledReportMonitor(input.getPresentationName().substring(P.length()),window);
        StatisticsReport result=report(name,StatisticsReport.class);
        result.setMonitor(monitor);
        // A newly created StatisticsReport uses Mean and All samples. The start
        // event is deliberately one physical step wide, NOT the repeated window.
        AllSamplesFilter filter=(AllSamplesFilter)result.getSampleFilterManager().getObject("All samples");
        filter.setUpdateEvent(firstSample);filter.setIncludeStartEventSample(true);
    }
'''


def replace_temperature_chain(source, plan):
    """Retain end mass balances; replace all temperature ratio helpers by native reports."""
    source='\n'.join(line for line in source.split('\n') if 'UserFieldFunction tempFlux=' not in line)
    count=plan['settings']['sections']
    for side in 'AB':
        for k in range(count):
            prefix=f'{side}_z{k}'
            source='\n'.join(line for line in source.split('\n') if f'surface("{prefix}_TemperatureFlux",' not in line)
            if k not in (0,count-1):
                source='\n'.join(line for line in source.split('\n') if f'surface("{prefix}_MassFlow",' not in line)
            old=next(line for line in source.split('\n') if f'expression("{prefix}_TemperatureBulk",' in line)
            # Use the original surface selection, including native end sides.
            part=f'Collections.singletonList(planes.get({"AB".index(side)}).get({k}))'
            source=source.replace(old,f'        bulkTemperature("{prefix}_TemperatureBulk",{part});',1)
    return source
