"""Geometry fingerprints and source-subchannel masks for STAR-CCM+ export."""
import math
from collections import defaultdict
import numpy as np


def surface_signature(lines, height):
    area = 0.0
    moment = np.zeros(2)
    for line in lines:
        line = np.asarray(line)
        lengths = np.linalg.norm(np.diff(line, axis=0), axis=1)
        weights = lengths * height
        area += weights.sum()
        moment += (weights[:, None] * (line[1:] + line[:-1]) / 2).sum(axis=0)
    if area <= 0:
        raise ValueError("Пустая или вырожденная поверхность экспорта")
    return float(area * 1e6), *(moment / area)


def export_geometry(result, model):
    """Use the actual block order, not the mutable GUI selection order."""
    from meshbuilder.meshing.mesh_interface_diagnostics import require_star_conformity
    require_star_conformity(result)
    if getattr(result,'physical_plan',None) is not None:
        from meshbuilder.starccm.starccm_prepared_mesh import prepared_geometry
        return prepared_geometry(result,model)
    blocks = result.blocks
    instances = getattr(result, 'instances_map', [])
    signatures = []
    domains = []
    rod_lines = defaultdict(list)
    if model is None or len(instances) != len(blocks):
        return signatures, domains
    ids = list(dict.fromkeys(row[0] for row in instances))
    for number, sid in enumerate(ids, 1):
        sub = model.subchannels[sid]
        triangle = np.array([(model.rods[r].x, model.rods[r].y) for r in sub.rod_ids]) * 1e-3
        if triangle.shape != (3, 2):
            raise ValueError("Экспорт поддерживает треугольные подканалы")
        a, b = triangle[1] - triangle[0], triangle[2] - triangle[0]
        cross = a[0] * b[1] - a[1] * b[0]
        if cross < 0:
            triangle = triangle[[0, 2, 1]]
        domains.append(dict(number=number, source_id=sid, triangle=triangle,
                            center=np.asarray(sub.fluid_center) * 1e-3))
        per_rod = defaultdict(list)
        gaps = defaultdict(list)
        for idx, row in enumerate(instances):
            if row[0] != sid:
                continue
            x, y = blocks[idx]
            starts = result.wall_starts[idx]
            arc = np.column_stack((x[:, 0 if starts else -1], y[:, 0 if starts else -1]))
            # Identify the physical rod using all wall nodes, independent of CW/CCW ordering.
            errors = []
            for rid in sub.rod_ids:
                r = model.rods[rid]
                error = np.max(np.abs(np.linalg.norm(arc - np.array([r.x, r.y])*1e-3, axis=1) - r.diameter*0.5e-3))
                errors.append((error, rid))
            error, rid = min(errors)
            if error > result.params.pitch * 1e-6:
                raise ValueError("Не удалось сопоставить стенку блока со стержнем")
            per_rod[rid].append(arc)
            rod_lines[rid].append(arc)
            signatures.append((1, rid, *surface_signature([arc], result.params.z_len)))
            gap = np.column_stack((x[-1], y[-1]))
            midpoint = result.geom_data[idx]['opposite'][-1]
            gaps[tuple(np.round(midpoint, 12))].append(gap)
            signatures.append((0, -1, *surface_signature([gap], result.params.z_len)))
        for rid, lines in per_rod.items():
            signatures.append((1, rid, *surface_signature(lines, result.params.z_len)))
        for lines in gaps.values():
            signatures.append((0, -1, *surface_signature(lines, result.params.z_len)))
    # Fuse may join contiguous arcs of a rod across several source subchannels.
    for rid, lines in rod_lines.items():
        remaining = list(lines)
        while remaining:
            component = [remaining.pop()]
            changed = True
            while changed:
                changed = False
                for line in remaining[:]:
                    if any(np.min(np.linalg.norm(line[[0, -1], None] - other[None, [0, -1]], axis=2)) < result.params.pitch*1e-8 for other in component):
                        component.append(line)
                        remaining = [candidate for candidate in remaining if candidate is not line]
                        changed = True
            signatures.append((1, rid, *surface_signature(component, result.params.z_len)))
    return signatures, domains


def nominal_sections(result, model, domains):
    """Original source areas and wetted perimeters, keyed by export number (SI)."""
    sections = {}
    if domains:
        for domain in domains:
            sub = model.subchannels[domain['source_id']]
            sections[domain['number']] = (sub.a_fluid_mm2 * 1e-6, sub.p_wet_mm * 1e-3)
    else:
        from meshbuilder.meshing.mesh_core import MeshResult
        if not isinstance(result, MeshResult):
            raise ValueError('Для номинальной площади и периметра нужна исходная модель подканалов.')
        # The standalone builder uses six 30° rod sectors per triangular source.
        p = result.params
        fraction = len(result.blocks) / 6
        sections[1] = (fraction * (math.sqrt(3) * p.pitch**2 / 4 - math.pi * p.d_rod**2 / 8),
                       fraction * math.pi * p.d_rod / 2)
    for number, (area, perimeter) in sections.items():
        if not math.isfinite(area) or area <= 0:
            raise ValueError(f'Номинальная площадь подканала {number} должна быть положительной и конечной.')
        if not math.isfinite(perimeter) or perimeter <= 0:
            raise ValueError(f'Номинальный смоченный периметр подканала {number} должен быть положительным и конечным.')
    return sections


def mesh_section_geometry(result):
    """Area and wetted perimeter of the exported 2D cells and physical walls (SI)."""
    blocks = result.blocks
    area = 0.
    for x, y in blocks:
        dx1, dy1 = x[1:, 1:] - x[:-1, :-1], y[1:, 1:] - y[:-1, :-1]
        dx2, dy2 = x[:-1, 1:] - x[1:, :-1], y[:-1, 1:] - y[1:, :-1]
        area += float((.5 * np.abs(dx1 * dy2 - dy1 * dx2)).sum())
    plan = getattr(result, 'physical_plan', None)
    if plan is not None:
        from meshbuilder.meshing.mesh_interface_diagnostics import face_nodes
        lines = (face_nodes(blocks[f.block], f.face) for f in plan.physical_faces if f.kind in ('rod', 'shell'))
        perimeter = math.fsum(float(np.linalg.norm(np.diff(line, axis=0), axis=1).sum()) for line in lines)
    else:
        starts = getattr(result, 'wall_starts', getattr(result, 'wall_start', ()))
        perimeter = 0.
        for i, (x, y) in enumerate(blocks):
            column = 0 if i >= len(starts) or starts[i] else -1
            perimeter += float(np.hypot(np.diff(x[:, column]), np.diff(y[:, column])).sum())
    if not math.isfinite(area) or area <= 0:
        raise ValueError('Площадь построенной сетки должна быть положительной и конечной.')
    if not math.isfinite(perimeter) or perimeter <= 0:
        raise ValueError('Смоченный периметр построенной сетки должен быть положительным и конечным.')
    return area, perimeter


def plane_positions(count, keys):
    positions = list(np.linspace(0., 1., count)) if count > 1 else []
    if keys:
        positions.extend([0., .5, 1.])
    return sorted(set(round(float(x), 12) for x in positions))


def domain_expression(triangle):
    terms = []
    for a, b in zip(triangle, np.roll(triangle, -1, axis=0)):
        dx, dy = b-a
        terms.append(f'(({dx:.16e})*($$Centroid[1]-({a[1]:.16e}))-({dy:.16e})*($$Centroid[0]-({a[0]:.16e})))>=-1e-16')
    return '(' + ' && '.join(terms) + ') ? 1.0 : 0.0'


def plane_label(prefix, fraction, height):
    """Compact physical height in mm; geometry keeps full precision separately."""
    z_mm = float(fraction) * float(height) * 1000
    return f'{prefix}_Z_{z_mm:.8g}mm'


def shared_gap_sections(domains):
    """One oriented gap per adjacent pair; use one source side to avoid duplicates."""
    gaps = []
    for idx, a in enumerate(domains):
        for b in domains[idx+1:]:
            shared = [p for p in a['triangle'] if any(np.linalg.norm(p-q) < 1e-12 for q in b['triangle'])]
            if len(shared) != 2:
                continue
            edge = shared[1] - shared[0]
            normal = np.array([-edge[1], edge[0]]) / np.linalg.norm(edge)
            if np.dot(normal, b['center'] - a['center']) < 0:
                normal = -normal
            gaps.append(dict(a=a['number'], b=b['number'], origin=(shared[0]+shared[1])/2, normal=normal))
    return gaps
