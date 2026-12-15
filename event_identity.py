"""Opt-in semantic opportunity keys, separate from journal row identity.

Old checkpoints retain their original random streams. A local occurrence counter
separates repeated events involving the same subjects in a season.
"""
KINDS = frozenset(('death', 'contract_defaulted', 'mining_upgrade', 'sale'))


def configure(w):
    w['event_identity_version'] = 1


def audit(w):
    if 'event_identity_version' in w and (type(w['event_identity_version']) is not int
                                          or w['event_identity_version'] != 1):
        raise ValueError('unknown event identity version')


def attach(w, api, event):
    if not w.get('event_identity_version') or event['kind'] not in KINDS:
        return
    fields = ('actor', 'peer', 'object', 'contract', 'owner', 'axis', 'level', 'child')
    event['opportunity_key'] = api.stream_key(w, 'experienced-event-v2',
        event['period'], event['kind'], *(event.get(k) for k in fields))


def key(event):
    return event.get('opportunity_key', event['id'])
