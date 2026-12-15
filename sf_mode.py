"""Counterfactual switch for future-mining operations only.

Missing flags keep historical semantics; changing modes does not erase history.
"""
def enabled(w):
    return w.get('sf_enabled', True)

def configure(w, enabled=False):
    if type(enabled) is not bool:
        raise ValueError('sf_enabled must be a bool')
    w['sf_enabled'] = enabled
