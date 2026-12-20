"""Stance adoption proposer tests (stance-proposals unit, 2026-12-20).

Acceptance (start declaration sections 1 and 4): a shared member
hypothesis becomes an adoption candidate and then, through the
ordinary motion -> vote -> apply_stance chain, an adopt version on
the institution's chain; the trigger conditions fail closed (no
sharing, cooldown, a current stance already held); tool candidates
come only from the closed catalog; and with the flag off nothing is
proposed, no RNG is drawn by the segment and no state key appears.
The flag on/off lever at the advance level is covered by the
flag_baseline 'stance_proposals' configuration and the post-merge
short run; here the lever is shown at the endogenous_motion level.
"""
import unittest

import constraint_tools
import engine as e
import governance as gov
import institutions as inst
import stance_proposals as sp
import stances
import structural_evolution as se

MEMBERS = ['01', '02', '03', '04']
DOMAIN = 'mining:vein'


class Draw:
    """Deterministic rng: every draw passes, choice takes the first."""

    def __init__(self, value=0.0):
        self.value = value
        self.draws = 0

    def random(self):
        self.draws += 1
        return self.value

    def choice(self, items):
        return items[0]


class StubApi:
    """All members draw 0.0: every motion with a positive score passes."""

    def __init__(self):
        self.keys = []

    def live(self, actor):
        return True

    def amount(self, w, k):
        return 10 ** 9

    def rng(self, w, key):
        self.keys.append(key)
        return Draw(0.0)

    def log(self, *args, **kwargs):
        pass


def make_world(proposals_on=True):
    w = e.init(42, 44)
    w['social_dynamics_version'] = 1
    se.configure(w)
    stances.configure(w, True)
    constraint_tools.configure(w, True)
    if proposals_on:
        sp.configure(w, True)
    e.begin(w)
    inst.found(w, '01', 'a', dict(op='organize', kind='mutual_aid',
                                  dues_cents=10), e.log)
    g = w['institutions']['a']
    g['members'] = list(MEMBERS)
    g['history'] = [dict(period=1, contributors=4, transfers=0,
                         distributed=0, balance=0)]
    w['period'] = 50
    g['formed'] = w['period'] + 1  # young: no review_cycle candidate
    return w, g


def give_belief(w, k, form, domain=DOMAIN, refs=()):
    store = w.setdefault('beliefs', {}).setdefault(k, {
        'holder_id': k, 'holder_kind': 'person', 'calib': {},
        'hypotheses': {}, 'active': {}, 'surprise': {}})
    hyp_id = f'{k}:h1'
    store['hypotheses'][hyp_id] = {
        'hyp_id': hyp_id, 'holder_id': k, 'domain_key': domain,
        'form': list(form), 'status': 'held'}
    store['active'][domain] = hyp_id
    store['calib'][domain] = {'recent_refs': list(refs)}
    return store


def share_majority(w):
    for k in ('01', '02', '03'):
        give_belief(w, k, (1.0, 2.0), refs=['e101', 'e102'])
    give_belief(w, '04', (3.0, 4.0))


class Candidates(unittest.TestCase):
    def test_shared_hypothesis_is_the_first_candidate(self):
        w, g = make_world()
        share_majority(w)
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        self.assertTrue(cands)
        value, origin, refs = cands[0]
        self.assertEqual(origin, 'endogenous:stance_hypothesis')
        self.assertEqual(value['action'], 'adopt')
        self.assertEqual(value['type'], 'hypothesis')
        content = value['content']
        self.assertEqual(content['form'], [1.0, 2.0])
        self.assertEqual(content['domain_key'], DOMAIN)
        self.assertEqual(content['hypothesis'],
                         f'endogenous:{DOMAIN}:1.0,2.0')
        self.assertEqual(content['evidence_refs'], ['e101', 'e102'])
        self.assertTrue(stances.validate_value(w, g, value))
        self.assertEqual([r['target'] for r in refs], ['e101', 'e102'])

    def test_no_majority_no_hypothesis_candidate(self):
        w, g = make_world()
        give_belief(w, '01', (1.0, 2.0))
        give_belief(w, '02', (1.0, 2.0))
        give_belief(w, '03', (3.0, 4.0))
        give_belief(w, '04', (5.0, 6.0))
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        self.assertEqual([c for c in cands if c[1].endswith('hypothesis')],
                         [])

    def test_single_sharer_is_not_enough(self):
        w, g = make_world()
        give_belief(w, '01', (1.0, 2.0))
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        self.assertEqual([c for c in cands if c[1].endswith('hypothesis')],
                         [])

    def test_current_hypothesis_stance_blocks_new_candidate(self):
        w, g = make_world()
        share_majority(w)
        api = StubApi()
        self.assertTrue(gov.propose(
            w, api, '01', 'a', 'stance',
            {'action': 'adopt', 'type': 'hypothesis',
             'content': {'hypothesis': 'already-official'}},
            'ordinary:test'))
        w['period'] += 1
        gov.vote(w, api, 'a', g)
        self.assertIsNotNone(stances.current_stance(w, g, 'hypothesis'))
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        self.assertEqual([c for c in cands if c[1].endswith('hypothesis')],
                         [])

    def test_motion_fee_candidate_from_recent_activity(self):
        w, g = make_world()
        p = w['period'] + 1
        g['motions'] = [dict(field='dues', value=5, actor='01',
                             origin='ordinary', period=p - 1,
                             status='passed')
                        for _ in range(sp.MOTION_FEE_MIN_MOTIONS)]
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        tools = [c for c in cands if c[0]['type'] == 'tool']
        self.assertEqual(len(tools), 1)
        value, origin, _refs = tools[0]
        self.assertEqual(origin, 'endogenous:stance_tool:motion_fee')
        self.assertEqual(value['content'],
                         {'tool': 'motion_fee',
                          'params': {'amount': sp.MOTION_FEE_AMOUNT}})
        self.assertTrue(stances.validate_value(w, g, value))

    def test_review_cycle_candidate_from_age(self):
        w, g = make_world()
        g['formed'] = w['period'] + 1 - sp.REVIEW_CYCLE_MIN_AGE
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        tools = [c for c in cands if c[0]['type'] == 'tool']
        self.assertEqual(len(tools), 1)
        self.assertEqual(tools[0][0]['content'],
                         {'tool': 'review_cycle',
                          'params': {'seasons': sp.REVIEW_CYCLE_SEASONS}})
        self.assertTrue(stances.validate_value(w, g, tools[0][0]))

    def test_dissonance_fine_candidate_needs_open_dissonance(self):
        w, g = make_world()
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='01')
        self.assertEqual(
            [c for c in cands if 'dissonance_fine' in c[1]], [])
        w['dissonance'] = {'version': 1, 'events': [
            {'id': 'dissonance:1', 'institution': 'a', 'status': 'open'}],
            'open': {'dissonance:1': 0}, 'seq': 1, 'connections': {}}
        cands = sp.candidates(w, g, 'a', MEMBERS, actor='02')
        fines = [c for c in cands if 'dissonance_fine' in c[1]]
        self.assertEqual(len(fines), 1)
        self.assertEqual(fines[0][0]['content']['enforcer'], '02')
        self.assertTrue(stances.validate_value(w, g, fines[0][0]))

    def test_duplicate_window_suppresses_repeat(self):
        w, g = make_world()
        share_majority(w)
        first = sp.candidates(w, g, 'a', MEMBERS, actor='01')[0]
        g['motions'] = [dict(field='stance', value=first[0], actor='01',
                             origin=first[1], period=w['period'] + 1,
                             status='rejected')]
        self.assertEqual(sp.candidates(w, g, 'a', MEMBERS, actor='01'), [])

    def test_flag_off_returns_no_candidates(self):
        w, g = make_world(proposals_on=False)
        share_majority(w)
        self.assertFalse(sp.enabled(w))
        self.assertEqual(sp.candidates(w, g, 'a', MEMBERS, actor='01'), [])


class EndogenousSegment(unittest.TestCase):
    def test_proposal_to_adoption_chain(self):
        w, g = make_world()
        share_majority(w)
        api = StubApi()
        gov.endogenous_motion(w, api, 'a', g, MEMBERS, Draw())
        stance_motions = [m for m in g['motions']
                          if m['field'] == 'stance']
        self.assertEqual(len(stance_motions), 1)
        self.assertEqual(stance_motions[0]['origin'],
                         'endogenous:stance_hypothesis')
        self.assertEqual(g['last_stance_proposal'], w['period'] + 1)
        w['period'] += 1
        gov.vote(w, api, 'a', g)
        self.assertEqual(stance_motions[0]['status'], 'passed')
        current = stances.current_stance(w, g, 'hypothesis')
        self.assertIsNotNone(current)
        self.assertEqual(current['content']['form'], [1.0, 2.0])
        self.assertEqual(current['content']['domain_key'], DOMAIN)
        chain = g['stances']['hypothesis']['versions']
        self.assertEqual([r['action'] for r in chain], ['adopt'])

    def test_cooldown_blocks_second_proposal(self):
        w, g = make_world()
        share_majority(w)
        api = StubApi()
        gov.endogenous_motion(w, api, 'a', g, MEMBERS, Draw())
        self.assertEqual(len(g['motions']), 1)
        # A different shared form would be a fresh candidate, but the
        # dedicated cooldown keeps the segment silent this period.
        for k in ('01', '02', '03'):
            give_belief(w, k, (7.0, 8.0))
        gov.endogenous_motion(w, api, 'a', g, MEMBERS, Draw())
        self.assertEqual(len(g['motions']), 1)

    def test_probability_draw_can_decline(self):
        w, g = make_world()
        share_majority(w)
        api = StubApi()
        gov.endogenous_motion(w, api, 'a', g, MEMBERS, Draw(0.99))
        self.assertEqual([m for m in g.get('motions', [])
                          if m['field'] == 'stance'], [])
        self.assertNotIn('last_stance_proposal', g)

    def test_flag_off_segment_is_fully_inert(self):
        w, g = make_world(proposals_on=False)
        share_majority(w)
        api = StubApi()
        draw = Draw()
        gov.endogenous_motion(w, api, 'a', g, MEMBERS, draw)
        self.assertEqual([m for m in g.get('motions', [])
                          if m['field'] == 'stance'], [])
        self.assertNotIn('last_stance_proposal', g)
        # Only the pre-existing leader draw touched the stream; the
        # stance segment drew nothing and proposed nothing.
        self.assertEqual(draw.draws, 0)


if __name__ == '__main__':
    unittest.main()
