"""Explicit native TDC scalar statistics; independent of ordinary plot monitors.

One registry is used by Java generation, metadata and regression checks.
Constants, energy inventories and unrelated import-macro reports are not means.
Energy inventories are sampled separately at each window boundary.
"""
from collections import defaultdict

SCHEMA = 'optional-blocks-v3'


def scalar_signals(plan, fuse):
    signals = ['A_Exchange_NoStorage', 'B_Exchange_NoStorage', 'DeltaT_BulkLength',
               'A_MassResidual', 'B_MassResidual']
    for side, number in (('A', plan['a']), ('B', plan['b'])):
        if any(p['source'] == number and p['method'] not in ('target', 'zero') for p in plan['paths']):
            signals.append(side + '_OtherOut')
    pairs = defaultdict(list)
    for path in plan['paths']:
        if path['method'] == 'boundary':
            pairs[path['connection']].append('Path_' + path['id'] + '_Out')
    for members in pairs.values():
        if len(members) == 2:
            signals.extend(members)
    signals.extend(('Target_MassFlow', 'Target_AbsMassFlow'))
    if plan['settings']['target_components']:
        signals.extend(('Target_A_Advective', 'Target_A_Molecular', 'Target_A_Diffusive'))
        # Distinct native interface sides remain independent measurements.
        if not fuse:
            signals.extend(('Target_B_Advective', 'Target_B_Molecular', 'Target_B_Diffusive'))
    return tuple(dict.fromkeys(signals))


def statistics_manifest(plan, options):
    signals = scalar_signals(plan, options['inter_fuse'])
    count=options['workflow']['blocks_per_run']
    blocks=options['workflow']['tdc_settings']['blocks']
    windows = count + 1 if blocks else 1
    from starccm_native_averages import selected_fields
    fields = len(selected_fields(options)) * windows
    target_fields = (2 if options['inter_fuse'] else 4) * windows if plan['settings']['target_components'] else 0
    snapshots = 2 * (count + 1) if blocks else 4
    return dict(schema=SCHEMA, scalar_signals=list(signals), windows=windows,
                scalar_means=len(signals) * windows, field_means=fields,
                target_field_means=target_fields,
                energy_snapshots=snapshots,
                total_field_mean_monitors=len(signals) * windows + fields + target_fields + snapshots)
