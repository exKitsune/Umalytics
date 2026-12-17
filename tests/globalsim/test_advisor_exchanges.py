"""Budgeted CM proposals across several skill families, independent of skill IDs."""
from pathlib import Path
from random import Random
import sys
from types import SimpleNamespace
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[2]/'desktop'))
from advisor_exchanges import Move, estimates, exchanges, gain, moves, propose, savings
from advisor_personalize import MatchedEffects


def offer(i,group,price):
    return dict(id=i,group=group,price=price)


def shop():
    # Two tier reductions and a removal pay for one new skill and one upgrade.
    return {i:offer(i,g,p) for i,g,p in (
        (1,10,110),(2,10,235),(3,20,100),(4,20,220),(5,30,150),
        (6,40,320),(7,50,75),(8,60,80))}


class ExchangeTests(unittest.TestCase):
    def test_can_reprice_five_families_without_overspending(self):
        choices = shop()
        values = {1:.06,2:.065,3:.04,4:.046,5:.02,6:.12,7:.025,8:.01}
        candidates = exchanges((2,4,5),choices,605,set(),[values]*3,13)
        self.assertIn((1,3,6,7),candidates)
        self.assertNotIn((2,4,5),candidates)
        self.assertEqual(len(set(candidates)),len(candidates))
        remaining = exchanges((2,4,5),choices,605,set(candidates),[values]*3,13)
        self.assertTrue(set(remaining).isdisjoint(candidates))
        for row in candidates+remaining:
            self.assertEqual(len({choices[i]['group'] for i in row}),len(row))
            self.assertLessEqual(sum(choices[i]['price'] for i in row),605)

    def test_new_family_uses_capacity_but_an_upgrade_does_not(self):
        choices = shop()
        values = {1:.06,2:.065,3:.04,4:.046,5:.02,6:.12,7:.025,8:.01}
        for owned in ((),{7}):
            candidates = exchanges((2,4,5),choices,605,set(),[values]*3,13,3,owned)
            self.assertEqual((1,3,6,7) in candidates,bool(owned))
            self.assertTrue(all(sum(i not in owned for i in ids)<=3 for ids in candidates))

    def test_skip_incompatible_anchor_or_unbounded_catalog(self):
        choices = shop()
        values = dict.fromkeys(choices,.1)
        for ids in ((),(1,2),(1,99),(2,4,6)):
            self.assertEqual(exchanges(ids,choices,605,set(),[values]*3,13),[])
        extra = {i:offer(i,i,1) for i in range(1,202)}
        self.assertEqual(exchanges((1,),extra,100,set(),[values]*3,13),[])

    def test_refunds_are_exact_for_price_ties_and_spare_points(self):
        rng = Random(38712)
        costs = [Move(0,0,(),())]
        values = {i:rng.choice([0,.1,.15,.2]) for i in range(1,22)}
        changes = [Move(rng.choice([20,40,60,61]),1<<(j%7),(j,),()) for j in values]
        costs.extend(moves(changes,True))
        index = savings(costs,values)
        for amount in (-3,0,1,20,40,46,80,120,170,180,181,182,183,184):
            brute = sorted((-gain(move,values),move) for move in costs if move.sp>=amount)
            self.assertEqual(list(index(amount)),brute[:12])
        for move in costs:
            self.assertEqual(move.groups.bit_count(),len(move.drop))

    def test_owned_speed_is_subtracted_before_nominating_an_upgrade(self):
        ledger = MatchedEffects()
        full = (True,0,{7},False,1,dict(seconds=88,ally=2))
        ledger.observe(7,7,full,full)
        effect = lambda i:dict(travel=3. if i==7 else 2.,late=True,accel_random=0)
        profile = SimpleNamespace(by_id={7:shop()[7]},form={7:7},replaces={7:9},
                                  observed=ledger,ctx=SimpleNamespace(effect=effect))
        models = [{7:.03}]*4
        anchor = estimates(profile,models)
        profile.replaces[7] = None
        whole = estimates(profile,models)
        self.assertEqual(anchor[0][7],whole[0][7])
        self.assertLess(anchor[1][7],whole[1][7])
        self.assertLess(anchor[2][7],whole[2][7])

    def test_multiple_bids_and_manual_training_respect_constraints_and_are_deterministic(self):
        rng = Random(9234)
        for n in (3,7,14,26):
            for _ in range(6):
                choices = {i:offer(i,(i-1)//2,rng.randint(65,290)) for i in range(1,2*n+1)}
                removed = 1
                choices.pop(removed)
                ids = tuple(range(2,2*n+1,2))
                models = [{i:rng.random()*.15 for i in choices} for _ in range(4)]
                budget = sum(choices[i]['price'] for i in ids)
                ledger = MatchedEffects()
                for i in choices:
                    full = (False,2,{i},False,0,dict(seconds=87,ally=4))
                    ledger.observe(i,i,full,full)
                ctx = SimpleNamespace(effect=lambda _:dict(travel=1.,late=0.,accel_random=0))
                profile = SimpleNamespace(by_id=choices,budget=budget,observed=ledger,ctx=ctx,
                                          form={i:i for i in choices},replaces=dict.fromkeys(choices),owned=[99])
                manual = (removed,*ids)
                seen = {ids}
                leaders = [ids,ids[1:]]
                first = propose(profile,models,leaders,manual,seen,9)
                self.assertEqual(first,propose(profile,models,leaders,manual,seen,9))
                self.assertEqual(seen,{ids})
                self.assertLessEqual(len(first),9)
                self.assertEqual(len(set(first)),len(first))
                for row in first:
                    self.assertNotIn(row,seen)
                    self.assertNotIn(removed,row)
                    self.assertEqual(len({choices[i]['group'] for i in row}),len(row))
                    self.assertLessEqual(sum(choices[i]['price'] for i in row),budget)
