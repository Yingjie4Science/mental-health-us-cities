"""NDVI response (fitted GAM) and depression cases prevented (PD)."""
import numpy as np


def delta_ndvi(model, features, means, cur_feat, new_feat):
    """GAM(new) - GAM(current) for arrays of tracts; non-positive changes are set to 0.

    cur_feat / new_feat: dict feature -> array. Missing values are filled with the city mean.
    Returns (current prediction, new prediction, delta, zeroed mask).
    """
    def X(d):
        cols = []
        for f in features:
            v = np.asarray(d[f], float).copy()
            if f in means:
                v[np.isnan(v)] = means[f]
            cols.append(v)
        return np.column_stack(cols)

    cp = model.predict(X(cur_feat))
    npred = model.predict(X(new_feat))
    d = npred - cp
    zeroed = d <= 0
    return cp, np.where(zeroed, cp, npred), np.where(zeroed, 0.0, d), zeroed


def prevented_cases(prevalence, population, odds_ratio, dndvi):
    """PD = sum max(0, (1 - RR) * p * P), RR = OR_d / (1 - p + p * OR_d), OR_d = OR ** (dNDVI / 0.1).

    prevalence / population: arrays over the population grid cells of a tract (here aggregated by
    prevalence value, which gives the same sum because PD is linear in P for a fixed p).
    """
    if not dndvi > 0 or len(prevalence) == 0:
        return 0.0
    ord_ = odds_ratio ** (dndvi / 0.1)
    rr = ord_ / (1.0 - prevalence + prevalence * ord_)
    return float(np.sum(np.maximum(0.0, (1.0 - rr) * prevalence * population)))
