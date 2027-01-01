"""Planting plans: how much land of each NLCD class is converted to tree canopy in each tract.

A city target is an absolute increase of the area-weighted city tree canopy cover (TCC), e.g. +10 pp.
Converting a pixel of class c adds (1 - TCC_pixel/100) * 900 m2 of canopy ("net area"), so the most a
tract can gain is the sum of its net area over the convertible classes (its "ceiling").

Strategies decide WHERE the canopy goes:
  ordered      tracts are sorted (e.g. lowest TCC first, most vulnerable first) and each tract is filled to
               its ceiling before the next one; the last tract is filled only as much as needed.
               Inside a tract, classes are converted in the conversion priority order.
  class_first  city-wide by land class: the first class in the priority order is converted in ALL tracts
               before the next class; when the target is reached inside a class, every tract converts the
               same share of that class ("lowcost" when the priority is the unit-cost order).
"""
import numpy as np

DEV_COLS = {21: 'dev_open_net_pct', 22: 'dev_low_net_pct', 23: 'dev_med_net_pct', 24: 'dev_high_net_pct'}


class Conversion:
    """Which classes may be converted, their unit cost (USD per m2 of canopy) and the conversion order."""

    def __init__(self, name, cost_per_m2, priority='cost'):
        self.name = name
        self.cost = {int(k): float(v) for k, v in cost_per_m2.items()}
        if priority == 'cost':       # unit cost low -> high; ties keep the order given in cost_per_m2
            self.priority = sorted(self.cost, key=lambda c: self.cost[c])
        else:
            self.priority = [int(c) for c in priority]
            assert set(self.priority) == set(self.cost), f"{name}: priority must list exactly the cost classes"
        for c in self.priority:
            if c in (11, 12, 41, 42, 43):
                print(f"  warning [{name}]: class {c} (water/ice/forest) is convertible - "
                      f"forest pixels already count as 100% canopy in current TCC")


def tract_inputs(city_tracts, conv):
    """Per-tract arrays for one city: area, current TCC, net area per convertible class (priority order)."""
    net = np.column_stack([city_tracts[f'net_m2_{c}'].to_numpy(float) for c in conv.priority]) \
        if conv.priority else np.zeros((len(city_tracts), 0))
    area = city_tracts['total_area_m2'].to_numpy(float)
    cur = city_tracts['current_tcc'].to_numpy(float)
    total_net = np.array([sum(x for x in row if x > 0) for row in net])
    tmax = np.minimum(cur + total_net / area * 100.0, 100.0)
    return area, cur, net, total_net, tmax


def _city_target(area, cur, target_pp):
    total_area = sum(area.tolist())
    base = sum((c * a for c, a in zip(cur.tolist(), area.tolist()))) / total_area if total_area > 0 else 0.0
    return total_area, base, min(base + target_pp, 100.0)


def _fill_tract(net_row, needed_m2, priority):
    """greedy fill of one tract in priority order -> converted area per class index, land constrained"""
    areas = np.zeros(len(priority))
    remaining = needed_m2
    for j in range(len(priority)):
        if remaining <= 0:
            break
        if net_row[j] <= 0:
            continue
        use = min(net_row[j], remaining)
        areas[j] = use
        remaining -= use
    return areas, needed_m2 - remaining, remaining > 0


def plan_ordered(area, cur, net, total_net, tmax, target_pp, order, conv):
    """Fill tracts in the given order, each to its ceiling, until the city target is reached."""
    n = len(area)
    conv_area = np.zeros_like(net)
    converted = np.zeros(n)
    constrained = np.zeros(n, bool)
    total_area, base, tgt = _city_target(area, cur, target_pp)
    remaining = (tgt - base) * total_area                    # pp * m2
    if remaining > 0:
        for i in order:
            if remaining <= 0:
                break
            a = area[i]
            mg = (tmax[i] - cur[i]) * a
            if mg <= 0:
                continue
            need = (tmax[i] - cur[i]) / 100.0 * a if mg <= remaining else remaining / a / 100.0 * a
            need = min(need, total_net[i])
            if need < 1.0:
                continue
            conv_area[i], converted[i], constrained[i] = _fill_tract(net[i], need, conv.priority)
            remaining -= converted[i] / a * 100.0 * a
    return conv_area, converted, constrained, base, tgt


def plan_class_first(area, cur, net, total_net, tmax, target_pp, conv):
    """City-wide, class by class in priority order; the last class is shared proportionally."""
    n = len(area)
    conv_area = np.zeros_like(net)
    total_area, base, tgt = _city_target(area, cur, target_pp)
    need = (tgt - base) * total_area / 100.0                 # m2 of canopy
    if need > 0:
        for j in range(len(conv.priority)):
            if need <= 1e-6:
                break
            avail = np.where(net[:, j] > 0, net[:, j], 0.0)
            tot = sum(avail.tolist())
            if tot <= 0:
                continue
            f = min(1.0, need / tot)
            conv_area[:, j] = avail * f
            need -= tot * f
        small = conv_area.sum(axis=1) < 1.0                  # < 1 m2 in total: no planting
        conv_area[small] = 0.0
    converted = np.array([sum(x for x in row if x > 0) for row in conv_area])
    constrained = (converted >= total_net - 1.0) & (converted > 0)
    return conv_area, converted, constrained, base, tgt


# ------------------------------------------------------------------ tract orders for "ordered" strategies
def order_by(city_tracts, sort_by):
    """sort_by: list of [column, 'asc'|'desc']; missing values go last; stable (ties keep tract order)."""
    cols = []
    for col, direction in sort_by:
        if direction not in ('asc', 'desc'):
            raise ValueError(f"sort direction must be 'asc' or 'desc', got {direction!r}")
        v = city_tracts[col].to_numpy(float)
        cols.append((v, -1.0 if direction == 'desc' else 1.0))

    def key(i):
        k = []
        for v, sign in cols:
            ok = np.isfinite(v[i])
            k += [0 if ok else 1, sign * v[i] if ok else 0.0]
        return tuple(k)
    return sorted(range(len(city_tracts)), key=key)


STRATEGIES = {
    # name: definition used by plan()
    'lowtcc':   {'type': 'ordered', 'sort_by': [['current_tcc', 'asc']]},
    'svi_high': {'type': 'ordered', 'sort_by': [['svi_rpl_themes', 'desc'], ['current_tcc', 'asc']]},
    'lowcost':  {'type': 'class_first'},
}


def plan(city_tracts, conv, target_pp, strategy):
    """Return a dict of per-tract arrays + city values for one city, one conversion and one target."""
    area, cur, net, total_net, tmax = tract_inputs(city_tracts, conv)
    if strategy['type'] == 'ordered':
        order = order_by(city_tracts, strategy['sort_by'])
        conv_area, converted, constrained, base, tgt = plan_ordered(
            area, cur, net, total_net, tmax, target_pp, order, conv)
    elif strategy['type'] == 'class_first':
        conv_area, converted, constrained, base, tgt = plan_class_first(
            area, cur, net, total_net, tmax, target_pp, conv)
    else:
        raise ValueError(f"unknown strategy type {strategy['type']}")

    delta_tcc = converted / area * 100.0
    cost_vec = np.array([conv.cost[c] for c in conv.priority])
    cost = conv_area @ cost_vec if len(cost_vec) else np.zeros(len(area))
    new_dev = {}
    for code, col in DEV_COLS.items():
        d = city_tracts[col].to_numpy(float).copy()
        if code in conv.priority:
            j = conv.priority.index(code)
            ok = np.isfinite(d)
            d[ok] = np.maximum(0.0, d[ok] - conv_area[ok, j] / area[ok] * 100.0)
        new_dev[col] = d
    total_area = area.sum()
    achieved = base + (delta_tcc * area).sum() / total_area
    return {'conv_area': conv_area, 'delta_tcc': delta_tcc, 'cost': cost, 'land_constrained': constrained,
            'theoretical_max_tcc': tmax, 'new_dev': new_dev,
            'city_tcc_baseline': base, 'city_tcc_target': tgt, 'city_tcc_achieved': achieved}
