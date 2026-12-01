"""Explicit native TDC scalar statistics; independent of ordinary plot monitors.

One registry is used by Java generation, metadata and regression checks.
Constants, energy inventories and unrelated import-macro reports are not means.
Energy inventories are sampled separately at each window boundary.
"""
from collections import defaultdict

SCHEMA = 'compact-scalars-v1'


def scalar_signals(plan, fuse):
    signals = ['A_Exchange_NoStorage', 'B_Exchange_NoStorage', 'DeltaT_BulkLength']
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
        signals.extend(('Target_A_Advective', 'Target_A_Molecular'))
        # Distinct native interface sides remain independent measurements.
        if not fuse:
            signals.extend(('Target_B_Advective', 'Target_B_Molecular'))
    return tuple(dict.fromkeys(signals))


def statistics_manifest(plan, options):
    signals = scalar_signals(plan, options['inter_fuse'])
    windows = options['workflow']['blocks_per_run'] + 1
    from starccm_native_averages import selected_fields
    fields = len(selected_fields(options)) * windows
    snapshots = 2 * windows
    return dict(schema=SCHEMA, scalar_signals=list(signals), windows=windows,
                scalar_means=len(signals) * windows, field_means=fields,
                energy_snapshots=snapshots,
                total_field_mean_monitors=len(signals) * windows + fields + snapshots)
