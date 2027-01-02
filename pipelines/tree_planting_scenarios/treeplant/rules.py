"""Opt-in land-access, tract headroom, allocation and scoring rules.

The legacy planner is deliberately independent of this module. All areas are m2,
canopy increments and rooms are percentage points, and prevalence is a fraction.
"""
import numpy as np
import pandas as pd

from .health import prevented_cases
from .planting import DEV_COLS

CLASSES = (21, 31, 52, 71, 22)
DEFAULT_COST = {21: 13.7, 31: 27.9, 52: 15.9, 71: 13.7, 22: 41.1}
LAND_LEVELS = {'A0': 0., 'A-0.25': .25, 'A-0.5': .5, 'A-0.75': .75, 'A1': 1., 'A-fill': 1.}


def _options(options):
    return {} if options is None else options


def _bool(values):
    """Parse flags without treating the CSV string 'False' as true."""
    if values.dtype == bool:
        return values.to_numpy()
    return values.astype(str).str.lower().isin(['true', '1']).to_numpy()


def prepare(tracts, options=None):
    """Prepare one city's joined bundle/add-on rows; retain all rows for C99/area.

    Required add-on fields: census_pop, adult_pop, census_pop_whole,
    prevalence_2024, arid_city, svi_rpl_themes. Whole-tract population is only
    needed for the whole_tract exclusion basis. No unknown population is filled.

    Options added 2027-01-02 (defaults keep the 2026-12-30 behaviour):
    - ecoregion_open_classes: {EPA Level I name: [open classes]}, applied when the
      frame has a `main_L1` column (decision M10c: Mediterranean California -> [21, 31]).
    - area_basis: 'whole_tract' (default) or 'in_city' (decision AB1). With 'in_city',
      `total_area_m2` becomes tract area x `area_share_in_city`, so the target, the
      allocation weights, shortfall and cost use in-city area; rooms, headroom and
      increments stay in pp of the tract (same land-class mix assumed in the city part).
      The whole-tract area is kept in `total_area_m2_whole`.
    - percentile_basis: 'all' (default) or 'non_excluded' (decision L2a): the city
      ceiling is the unweighted percentile over tracts not excluded from planting.
    """
    opts = _options(options)
    f = tracts.copy().reset_index(drop=True)
    if f.empty or f.city.nunique() != 1 or f[['city', 'GEOID']].duplicated().any():
        raise ValueError('prepare requires unique tract keys for exactly one nonempty city')
    if not f.GEOID.astype(str).str.fullmatch(r'\d{11}').all():
        raise ValueError('GEOID must be an 11-character string')
    a, c = f.total_area_m2.to_numpy(float), f.current_tcc.to_numpy(float)
    if not (np.isfinite(a).all() and (a > 0).all() and np.isfinite(c).all()):
        raise ValueError('tract area must be positive and baseline canopy finite')
    classes = [int(k) for k in opts.get('open_classes', [21, 31, 52, 71])]
    if opts.get('use_desert_classes', True) and 'arid_city' in f and _bool(f.arid_city).any():
        classes = [int(k) for k in opts.get('desert_open_classes', [21, 31])]
    eco = opts.get('ecoregion_open_classes') or {}
    if eco and 'main_L1' in f:
        region = f.main_L1.dropna().unique()
        if len(region) > 1:
            raise ValueError('one city must have one main_L1 ecoregion')
        if len(region) and str(region[0]) in eco:
            classes = [int(k) for k in eco[str(region[0])]]
    classes = [int(k) for k in opts.get('city_open_classes', {}).get(str(f.city.iloc[0]), classes)]
    if not set(classes) <= {21, 31, 52, 71} or len(set(classes)) != len(classes):
        raise ValueError('open_classes must be a unique subset of NLCD 21/31/52/71')
    for k in CLASSES:
        net = f[f'net_m2_{k}'].to_numpy(float)
        if not np.isfinite(net).all() or (net < -1e-8).any():
            raise ValueError(f'nonfinite or negative net area for NLCD {k}')
        f[f'room_{k}_pp'] = np.maximum(net, 0) / a * 100
    f['room_open_pp'] = f[[f'room_{k}_pp' for k in classes]].sum(axis=1) if classes else 0.
    f['plantable_open_classes'] = ','.join(map(str, classes))
    # Rooms above are pp of the whole tract; only now may the area weight change.
    area_basis = opts.get('area_basis', 'whole_tract')
    f['total_area_m2_whole'] = a
    if area_basis == 'in_city':
        share = f.area_share_in_city.to_numpy(float)
        if not (np.isfinite(share).all() and (share > 0).all() and (share <= 1 + 1e-9).all()):
            raise ValueError('area_share_in_city must be in (0, 1] for area_basis in_city')
        f['total_area_m2'] = a * np.minimum(share, 1.)
    elif area_basis != 'whole_tract':
        raise ValueError('area_basis must be whole_tract or in_city')
    f['area_basis'] = area_basis
    pct = opts.get('percentile', 99.)
    if pct is not None and not 0 <= float(pct) <= 100:
        raise ValueError('percentile must be in [0,100] or null')
    pct_basis = opts.get('percentile_basis', 'all')
    if pct_basis not in ('all', 'non_excluded'):
        raise ValueError('percentile_basis must be all or non_excluded')
    gain_cap = opts.get('gain_cap_pp', 15.)
    if gain_cap is not None and (not np.isfinite(gain_cap) or gain_cap < 0):
        raise ValueError('gain_cap_pp must be nonnegative or null')
    f['gain_cap_pp'] = float(gain_cap) if gain_cap is not None else np.inf
    basis = opts.get('exclusion_basis', 'in_city')
    if basis not in ('in_city', 'whole_tract'):
        raise ValueError('exclusion_basis must be in_city or whole_tract')
    if opts.get('apply_exclusions', True):
        col = 'census_pop' if basis == 'in_city' else 'census_pop_whole'
        pop = f[col].to_numpy(float)
        if not np.isfinite(pop).all():
            raise ValueError(f'cannot apply exclusions with missing {col}')
        special = f.GEOID.str[5:9].astype(int).between(9800, 9899).to_numpy()
        low = pop < float(opts.get('min_population', 50))
        spec = special & (pop < float(opts.get('min_special_population', 500)))
        excluded = low | spec
        f['exclusion_reason'] = np.where(low, 'population_below_50', np.where(spec, 'special_use_population_below_500', ''))
    else:
        excluded = np.zeros(len(f), dtype=bool)
        f['exclusion_reason'] = ''
    f['excluded_from_planting'] = excluded
    f['exclusion_basis'] = basis
    ref = c[~excluded] if pct_basis == 'non_excluded' and (~excluded).any() else c
    # A city with every tract excluded has zero headroom anyway; its ceiling then uses all tracts.
    f['cap_value_used'] = float(np.percentile(ref, float(pct), method='linear')) if pct is not None else 100.
    f['percentile_basis'] = pct_basis
    f.attrs['open_classes'] = classes
    return f


def _alpha(land_level):
    if land_level in LAND_LEVELS:
        return LAND_LEVELS[land_level]
    if isinstance(land_level, (int, float)) and 0 <= land_level <= 1:
        return float(land_level)
    raise ValueError(f'unknown land level {land_level!r}; expected {list(LAND_LEVELS)}')


def headroom(frame, land_level):
    """Per-tract pp; excluded tracts have zero headroom."""
    alpha = _alpha(land_level)
    room = frame.room_open_pp.to_numpy(float) + alpha * frame.room_22_pp.to_numpy(float)
    cap = np.maximum(0., frame.cap_value_used.to_numpy(float) - frame.current_tcc.to_numpy(float))
    h = np.minimum(np.minimum(room, cap), frame.gain_cap_pp.to_numpy(float))
    return np.where(_bool(frame.excluded_from_planting), 0., np.maximum(h, 0.))


def _level(start, area, h, q):
    """Water filling from a finite set of level-change events (q in pp*m2)."""
    if q <= 0:
        return np.zeros(len(h))
    if q >= np.sum(area * h):
        return h.copy()
    active = h > 0
    events = np.unique(np.r_[start[active], (start + h)[active]])
    last = events[0]
    value = 0.
    for level in events[1:]:
        slope = area[active & (start <= last) & (start + h > last)].sum()
        next_value = value + slope * (level - last)
        if slope > 0 and next_value >= q:
            return np.clip(last + (q - value) / slope - start, 0, h)
        last, value = level, next_value
    return h.copy()


def allocate_vector(rule, area, baseline, svi, h, q, geoids=None):
    """Allocate q pp*m2, with q clipped to feasible capacity; return tract pp."""
    a, c, s, h = [np.asarray(v, float) for v in (area, baseline, svi, h)]
    q = min(max(float(q), 0.), float(np.sum(a * h)))
    ids = np.asarray(geoids if geoids is not None else np.arange(len(a)).astype(str))
    if rule == 'uniform':
        return _level(np.zeros(len(a)), a, h, q)
    if rule in ('floor', 'floor-raising'):
        return _level(c, a, h, q)
    if rule == 'LowFirst':
        order = np.lexsort((ids, c))
    elif rule == 'SVI-first':
        order = np.lexsort((ids, np.where(np.isfinite(s), -s, np.inf)))
    else:
        raise ValueError(f'unknown siting rule {rule!r}')
    x = np.zeros(len(a))
    for i in order:
        take = min(q, a[i] * h[i])
        x[i] = take / a[i]
        q -= take
        if q <= 0:
            break
    return x


def allocate(frame, land_level, rule, target_pp=5., options=None):
    """One city allocation; attrs report target/achieved/shortfall and Q in m2."""
    if not np.isfinite(target_pp) or target_pp < 0:
        raise ValueError('target_pp must be finite and nonnegative')
    a, c = frame.total_area_m2.to_numpy(float), frame.current_tcc.to_numpy(float)
    s = frame.svi_rpl_themes.to_numpy(float)
    ids = frame.GEOID.to_numpy()
    h = headroom(frame, land_level)
    target = target_pp * a.sum()
    q = min(target, float(np.sum(a * h)))
    if land_level == 'A-fill':
        h0 = headroom(frame, 'A0')
        q0 = min(q, float(np.sum(a * h0)))
        x0 = allocate_vector(rule, a, c, s, h0, q0, ids)
        # Stage two starts only once all open-land headroom is exhausted.
        x = x0 + allocate_vector(rule, a, c + x0 if rule in ('floor', 'floor-raising') else c,
                                 s, np.maximum(h - h0, 0), max(0., q - q0), ids)
    else:
        x = allocate_vector(rule, a, c, s, h, q, ids)
    # Remove rank-division roundoff before splitting classes. In particular A0
    # must never create a positive class-22 remainder, even at machine epsilon.
    x = np.clip(x, 0., h)
    out = frame[['city', 'GEOID']].copy()
    open_gain = np.minimum(x, frame.room_open_pp.to_numpy(float))
    classes = [int(k) for k in frame.plantable_open_classes.iloc[0].split(',') if k]
    for k in CLASSES:
        out[f'add_{k}_pp'] = 0.
    for k in classes:
        frac = np.divide(frame[f'room_{k}_pp'].to_numpy(float), frame.room_open_pp.to_numpy(float),
                         out=np.zeros(len(frame)), where=frame.room_open_pp.to_numpy(float) > 0)
        out[f'add_{k}_pp'] = open_gain * frac
    out['add_22_pp'] = np.maximum(0., x - open_gain)
    within = _options(options).get('within_tract_rule', 'open_first')
    if within != 'open_first':
        if within not in ('cheapest', 'proportional'):
            raise ValueError('within_tract_rule must be open_first|cheapest|proportional')
        permitted = classes + ([22] if _alpha(land_level) > 0 else [])
        rooms = {k: frame[f'room_{k}_pp'].to_numpy(float) * (_alpha(land_level) if k == 22 else 1.) for k in permitted}
        if within == 'proportional':
            total = sum(rooms.values(), np.zeros(len(frame)))
            for k in permitted:
                out[f'add_{k}_pp'] = np.divide(x * rooms[k], total, out=np.zeros(len(frame)), where=total>0)
        else:
            costs = {int(k):float(v) for k,v in _options(options).get('cost_per_m2', DEFAULT_COST).items()}
            remaining = x.copy()
            for k in sorted(permitted, key=lambda k: (costs[k], [71,21,52,31,22].index(k))):
                use = np.minimum(remaining, rooms[k])
                out[f'add_{k}_pp'] = use
                remaining -= use
        open_gain = out[[f'add_{k}_pp' for k in CLASSES if k != 22]].sum(axis=1).to_numpy()
    out['add_open_pp'] = open_gain
    out['delta_tcc'] = x
    out['headroom_pp'] = h
    out['land_level'] = land_level
    out['arm'] = rule
    out['target_pp'] = target_pp
    achieved = float(np.sum(a * x) / a.sum())
    out.attrs.update(Q_m2=q / 100., target_area_m2=target / 100., achieved_area_m2=float(np.sum(a*x)/100.),
                     target_pp=float(target_pp), achieved_pp=achieved, shortfall_pp=max(0., target_pp-achieved),
                     land_level=land_level, arm=rule, within_tract_rule=within)
    return out


def validate_allocation(frame, allocation, land_level='A1', options=None):
    """Validate a possibly sparse table, returning all known keys with zero fill.

    Aggregate open increments are split proportionally. Explicit per-class input
    permits alternative within-tract sensitivities, subject to each class's room.
    """
    required = ['city', 'GEOID']
    if not set(required) <= set(allocation):
        raise ValueError('allocation requires city and GEOID keys')
    t = allocation.copy()
    if t[required].duplicated().any():
        raise ValueError('duplicate allocation keys')
    known = pd.MultiIndex.from_frame(frame[required])
    if not pd.MultiIndex.from_frame(t[required]).isin(known).all():
        raise ValueError('unknown allocation keys')
    allowed_increments = {f'add_{k}_pp' for k in CLASSES} | {'add_open_pp'}
    supplied_increments = [col for col in t if col.startswith('add_') and col.endswith('_pp')]
    unknown_increments = set(supplied_increments) - allowed_increments
    if unknown_increments:
        raise ValueError(f'unknown allocation increment columns: {sorted(unknown_increments)}')
    for col in supplied_increments:
        try:
            supplied = t[col].to_numpy(float)
        except (ValueError, TypeError) as exc:
            raise ValueError(f'{col} must contain finite nonnegative numbers') from exc
        if not np.isfinite(supplied).all() or (supplied < 0).any():
            raise ValueError(f'{col} must contain finite nonnegative numbers')
    perclass = any(f'add_{k}_pp' in t for k in CLASSES if k != 22) or ('add_22_pp' in t and 'add_open_pp' not in t)
    if not perclass and not {'add_open_pp', 'add_22_pp'} <= set(t):
        raise ValueError('allocation requires add_open_pp and add_22_pp or per-class add_{code}_pp')
    numeric = [f'add_{k}_pp' for k in CLASSES] if perclass else ['add_open_pp', 'add_22_pp']
    for col in numeric:
        if col not in t:
            t[col] = 0.
        try:
            v = t[col].to_numpy(float)
        except (ValueError, TypeError) as exc:
            raise ValueError(f'{col} must contain finite nonnegative numbers') from exc
        if not np.isfinite(v).all() or (v < 0).any():
            raise ValueError(f'{col} must contain finite nonnegative numbers')
        t[col] = v
    if perclass and 'add_open_pp' in t:
        supplied_sum = t[[f'add_{k}_pp' for k in CLASSES if k != 22]].sum(axis=1).to_numpy(float)
        if not np.allclose(t.add_open_pp.to_numpy(float), supplied_sum, atol=1e-8, rtol=0):
            raise ValueError('add_open_pp conflicts with per-class open increments')
    aligned = frame[required].merge(t[required + numeric], on=required, how='left', validate='one_to_one')
    aligned[numeric] = aligned[numeric].fillna(0.)
    if not perclass:
        open_gain = aligned.add_open_pp.to_numpy(float)
        classes = [int(k) for k in frame.plantable_open_classes.iloc[0].split(',') if k]
        for k in CLASSES:
            if k == 22:
                continue
            frac = np.divide(frame[f'room_{k}_pp'].to_numpy(float), frame.room_open_pp.to_numpy(float),
                             out=np.zeros(len(frame)), where=frame.room_open_pp.to_numpy(float) > 0)
            aligned[f'add_{k}_pp'] = open_gain * frac if k in classes else 0.
        if (open_gain > frame.room_open_pp.to_numpy(float) + 1e-8).any():
            raise ValueError('open-land allocation exceeds allowed room')
    else:
        aligned['add_open_pp'] = aligned[[f'add_{k}_pp' for k in CLASSES if k != 22]].sum(axis=1)
    alpha = _alpha(land_level)
    allowed = {int(k) for k in frame.plantable_open_classes.iloc[0].split(',') if k}
    for k in CLASSES:
        bound = frame[f'room_{k}_pp'].to_numpy(float) * (alpha if k == 22 else float(k in allowed))
        if (aligned[f'add_{k}_pp'].to_numpy(float) > bound + 1e-8).any():
            raise ValueError(f'allocation exceeds allowed NLCD {k} room')
    aligned['delta_tcc'] = aligned[[f'add_{k}_pp' for k in CLASSES]].sum(axis=1)
    h = headroom(frame, land_level)
    if ((aligned.delta_tcc.to_numpy(float) > 0) & _bool(frame.excluded_from_planting)).any():
        raise ValueError('planting in excluded tracts')
    if (aligned.delta_tcc.to_numpy(float) > h + 1e-8).any():
        raise ValueError('allocation exceeds tract headroom')
    aligned['headroom_pp'] = h
    aligned.attrs.update(allocation.attrs)
    return aligned


def _predict(model, feats, means, values):
    columns = []
    for feature in feats:
        v = np.asarray(values[feature], float).copy()
        if feature in means:
            v[np.isnan(v)] = means[feature]
        columns.append(v)
    return np.asarray(model.predict(np.column_stack(columns)), float)


def score(data, city, frame, allocation, version, options=None):
    """Score an allocation with the existing fitted GAM and existing RR formula."""
    opts = _options(options)
    level = allocation.attrs.get('land_level', opts.get('land_level', 'A1'))
    p = validate_allocation(frame, allocation, level, opts)
    model_info = data.model(city, version)
    if model_info is None:
        raise ValueError(f'no GAM {version} for city {city}')
    model, feats = model_info
    means = data.feature_means(city)
    a, c = frame.total_area_m2.to_numpy(float), frame.current_tcc.to_numpy(float)
    x = p.delta_tcc.to_numpy(float)
    base = {'tcc_pct': np.round(c, 4), 'elevation': frame.elevation.to_numpy(float)}
    new = {'tcc_pct': np.round(c + x, 4), 'elevation': base['elevation']}
    if opts.get('legacy_gam_cap', False):
        cap = float(data.cities.loc[city, 'tcc_cap'])
        new['tcc_pct'] = np.minimum(new['tcc_pct'], np.maximum(cap, base['tcc_pct']))
    for k, col in DEV_COLS.items():
        base[col] = frame[col].to_numpy(float)
        use = p[f'add_{k}_pp'].to_numpy(float) if k in CLASSES else 0.
        new[col] = np.round(np.maximum(0., base[col] - use), 4)
    raw, raw_tcc = np.zeros(len(frame)), np.zeros(len(frame))
    planted = np.round(x, 4) > 0
    if planted.any():
        b = {k: v[planted] for k, v in base.items()}
        n = {k: v[planted] for k, v in new.items()}
        diagnostic = dict(b, tcc_pct=n['tcc_pct'])
        prediction_base = _predict(model, feats, means, b)
        raw[planted] = _predict(model, feats, means, n) - prediction_base
        raw_tcc[planted] = _predict(model, feats, means, diagnostic) - prediction_base
    if not np.isfinite(raw).all() or not np.isfinite(raw_tcc).all():
        raise ValueError('nonfinite GAM response')
    d, d_tcc = np.maximum(raw, 0), np.maximum(raw_tcc, 0)
    odds = float(data.health['odds_ratio_per_0.1_ndvi'])
    pop_mode = opts.get('health_population', 'adults')
    prev_mode = opts.get('prevalence_source', 'places2024')
    if pop_mode not in ('adults', 'legacy') or prev_mode not in ('places2024', 'legacy'):
        raise ValueError('health_population must be adults|legacy; prevalence_source places2024|legacy')
    adults = frame.adult_pop.to_numpy(float)
    if prev_mode == 'places2024':
        prevalence = frame.prevalence_2024.to_numpy(float)
        population = adults if pop_mode == 'adults' else frame.tract_pop_worldpop.to_numpy(float)
        valid = np.isfinite(prevalence) & np.isfinite(population)
        if ((prevalence[valid] < 0) | (prevalence[valid] > 1)).any() or (population[valid] < 0).any():
            raise ValueError('prevalence outside [0,1] or negative population')
        def cases(change):
            ord_ = odds ** (change / .1)
            rr = ord_ / (1 - prevalence + prevalence * ord_)
            return np.where(valid, np.maximum(0., 1-rr) * prevalence * population, np.nan)
        cases_main, cases_tcc = cases(d), cases(d_tcc)
        baseline_cases = prevalence * population
        reason = np.where(~np.isfinite(prevalence), 'missing_PLACES2024_prevalence', np.where(~np.isfinite(population), 'missing_population', ''))
    else:
        cases_main, cases_tcc, baseline_cases, population, prevalence, reason = [np.zeros(len(frame)) for _ in range(6)]
        reason = np.full(len(frame), '', dtype=object)
        for i, geoid in enumerate(frame.GEOID):
            pr, po = data.pop.get((city, geoid), (np.zeros(0), np.zeros(0)))
            if pop_mode == 'adults':
                po = po * adults[i] / po.sum() if po.sum() > 0 else np.zeros_like(po)
            population[i] = po.sum()
            baseline_cases[i] = np.sum(pr * po)
            prevalence[i] = baseline_cases[i] / population[i] if population[i] > 0 else np.nan
            cases_main[i] = prevented_cases(pr, po, odds, d[i])
            cases_tcc[i] = prevented_cases(pr, po, odds, d_tcc[i])
    out = frame.copy()
    for col in p:
        if col not in ('city', 'GEOID'):
            out[col] = p[col].to_numpy()
    out['gam_version'] = version
    out['run'] = data.run
    out['land_level'] = level
    out['arm'] = allocation.attrs.get('arm', opts.get('arm', 'external'))
    out['within_tract_rule'] = allocation.attrs.get('within_tract_rule', 'external')
    out['target_pp'] = allocation.attrs.get('target_pp', opts.get('target_pp', 5.))
    out['new_tcc'] = c + x
    out['tcc_used_in_gam'] = new['tcc_pct']
    out['delta_ndvi_raw'] = raw
    out['delta_ndvi'] = d
    out['delta_ndvi_tcc_only'] = d_tcc
    out['pd_cases'] = cases_main
    out['pd_cases_tcc_only'] = cases_tcc
    out['cases_missing_reason'] = reason
    out['baseline_cases'] = baseline_cases
    out['population'] = population
    out['prevalence_used'] = prevalence
    cost = {int(k): float(v) for k, v in opts.get('cost_per_m2', DEFAULT_COST).items()}
    charge = raw > 0 if opts.get('exclude_zero_response_cost', True) else np.ones(len(frame), bool)
    cost_all = np.zeros(len(frame))
    for k in CLASSES:
        area = p[f'add_{k}_pp'].to_numpy(float) * a / 100.
        if k not in cost or not np.isfinite(cost[k]) or cost[k] < 0:
            raise ValueError(f'missing or invalid unit cost for NLCD {k}')
        cost_k = area * cost[k]
        out[f'area_nlcd{k}_m2'] = area
        out[f'cost_nlcd{k}_usd_all'] = cost_k
        out[f'cost_nlcd{k}_usd'] = np.where(charge, cost_k, 0.)
        cost_all += cost_k
    out['cost_usd_all'] = cost_all
    out['cost_usd'] = np.where(charge, cost_all, 0.)
    out['health_savings_usd'] = cases_main * float(data.health['cost_per_case_usd'])
    out['plantable_classes'] = frame.plantable_open_classes + (',22' if _alpha(level) > 0 else '')
    bounds = np.column_stack([frame.room_open_pp.to_numpy(float) + _alpha(level)*frame.room_22_pp.to_numpy(float),
                              np.maximum(0, frame.cap_value_used.to_numpy(float)-c), frame.gain_cap_pp.to_numpy(float)])
    labels = np.asarray(['plantable_land', 'city_ceiling', 'tract_gain_cap'])
    out['ceiling_binding'] = np.where((x >= p.headroom_pp.to_numpy(float) - 1e-8) & (x > 0),
                                      labels[np.argmin(bounds, axis=1)], 'none')
    out.loc[_bool(frame.excluded_from_planting), 'ceiling_binding'] = 'excluded'
    out.attrs.update(allocation.attrs)
    return out
