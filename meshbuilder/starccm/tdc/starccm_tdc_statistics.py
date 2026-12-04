"""Explicit native TDC statistics; source histories may also feed ordinary plots.

One registry is used by Java generation, metadata and regression checks.
Constants, energy inventories and unrelated import-macro reports are not means.
Only one AllTime window is collected; storage correction is deliberately omitted.
"""

SCHEMA = 'purpose-folders-schedule-v13'


def scalar_signals(plan, fuse):
    signals = ['A_Exchange_NoStorage', 'B_Exchange_NoStorage', 'DeltaT_BulkLength',
               'A_MassResidual', 'B_MassResidual']
    for side, number in (('A', plan['a']), ('B', plan['b'])):
        if any(p['source'] == number and p['method'] not in ('target', 'zero') for p in plan['paths']):
            signals.append(side + '_OtherOut')
    signals.extend(('Target_MassFlow', 'Target_AbsMassFlow'))
    if plan['settings']['target_components']:
        signals.extend(('Target_A_Advective', 'Target_A_Molecular', 'Target_A_Diffusive'))
        # Distinct native interface sides remain independent measurements.
        if not fuse:
            signals.extend(('Target_B_Advective', 'Target_B_Molecular', 'Target_B_Diffusive'))
    return tuple(dict.fromkeys(signals))


def statistics_manifest(plan, options):
    signals = scalar_signals(plan, options['inter_fuse'])
    windows = 1
    from meshbuilder.starccm.starccm_native_averages import selected_fields
    fields = len(selected_fields(options)) * windows
    target_fields = (2 if options['inter_fuse'] else 4) * windows if plan['settings']['target_components'] else 0
    snapshots = 0
    return dict(storage_correction=False,stationary_mean_assumed=True,schema=SCHEMA, scalar_signals=list(signals), windows=windows,
                scalar_means=len(signals) * windows, statistics_reports=len(signals) * windows, field_means=fields,
                target_field_means=target_fields,
                energy_snapshots=snapshots,
                total_field_mean_monitors=fields + target_fields + snapshots)
