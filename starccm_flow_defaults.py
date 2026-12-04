"""Nominal reference flow derived from the original source sections."""
import math


def nominal_area(catalog, cap):
    return math.fsum(catalog['nominal_sections'][number][0] for number in cap['sources'])


def nominal_bulk_velocity(catalog, fluid, yplus):
    sections = catalog['nominal_sections'].values()
    area = math.fsum(a for a, _ in sections)
    perimeter = math.fsum(p for _, p in sections)
    re = float(yplus.get('reynolds', yplus.get('re', 200000.)))
    mu, rho = float(fluid['dyn_vis']), float(fluid['density'])
    if any(not math.isfinite(v) or v <= 0 for v in (area, perimeter, re, mu, rho)):
        raise ValueError('Проверьте Re, свойства и номинальную геометрию для расчёта расхода')
    return re * mu / (rho * (4 * area / perimeter))


def calculator_mass_flow(catalog, fluid, yplus, surface):
    cap = next((row for row in catalog.get('endcaps', []) if row['id'] == surface), None)
    if cap is None:
        raise ValueError('Для расчётного расхода выберите вход или выход')
    return fluid['density'] * nominal_bulk_velocity(catalog, fluid, yplus) * nominal_area(catalog, cap)
