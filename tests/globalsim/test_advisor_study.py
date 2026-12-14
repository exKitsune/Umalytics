"""Sanity checks for reproducible, paired Advisor outcome reports."""
import csv
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[2]
SPEC = spec_from_file_location('advisor_report', ROOT/'scripts/report-advisor-transfer.py')
report = module_from_spec(SPEC)
SPEC.loader.exec_module(report)


class TestTransferReport(unittest.TestCase):
    def test_external_roles_share_rooms_only_for_matching_skills(self):
        import contextlib
        import io
        roles = ['original','moe','final-solo','final-team']
        ref = {1:{name:dict(raceSkills=str(min(i,2)), cm='23', personal='80', team='110')
                  for i,name in enumerate(roles)}}
        rows = [[1,23,name,min(i+1,3),9246301,2000,80+min(i,2),20,10,110+min(i,2),
                 min(i,2),0,str(min(i,2))] for i,name in enumerate(roles)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'external.csv'
            def examine(items):
                with path.open('w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow('case cm method slot seed rooms personal ally1 ally2 team gained lost raceSkills'.split())
                    writer.writerows(items)
                with contextlib.redirect_stdout(io.StringIO()):
                    return report.team_compare(ref,path)
            self.assertEqual(examine(rows)[1]['final-team']['team'],112)
            with self.assertRaisesRegex(ValueError,'Missing planned'):
                report.team_compare(ref,path,planned=[1,2])
            with self.assertRaisesRegex(ValueError,'Missing independent'):
                examine(rows[:-1])
            for col in (3,4,5,6,7,8,9,10,11):
                updated = [r[:] for r in rows]
                updated[1][col] += 1
                with self.assertRaises(ValueError):
                    examine(updated)

    def test_same_build_has_same_win_count_on_second_seed(self):
        import contextlib
        import io
        roles = ('moe','final-solo','final-team')
        data = {100*cm+i:{name:dict(cm=str(cm),raceSkills='11 12',personal='24',team='75') for name in roles}
                for cm in (16,17) for i in range(1,13)}
        rows = [[k,k//100,name,2723480+k,8192,50,160,'11 12'] for k in data for name in roles]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'repeat.csv'
            def examine(items):
                with path.open('w',newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow('case cm method seed rooms personal team raceSkills'.split())
                    writer.writerows(items)
                with contextlib.redirect_stdout(io.StringIO()):
                    report.repeated_site(path,data)
            examine(rows)
            with self.assertRaises(ValueError):
                examine(rows[:-1])
            for j in (3,4,5,6):
                dirty = [row[:] for row in rows]
                dirty[2][j] += 1
                with self.assertRaises(ValueError, msg=j):
                    examine(dirty)

    def test_shop_audit_checks_sp_and_race_forms(self):
        import contextlib
        import io
        row = dict(case=1, cm=20, card=1515, budget=240, speed=1550, stamina=1100, power=1190,
                   guts=612, wisdom=1188, distance='A', surface='S', style='A',
                   owned='111', offers='10 20 30', prices='240 180 90',forms='11 20 30',
                   conflicts='||Season')
        base = dict(cm='20',card='1515',budget='240',inactive='0',
                    purchase='10',raceSkills='111 11',spent='240')
        data = {1:{'original':base,'final-team':dict(base,purchase='20',raceSkills='111 20',spent='180')}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'shops.csv'
            def examine(**fields):
                with path.open('w',newline='') as f:
                    w = csv.DictWriter(f,fieldnames=list(row))
                    w.writeheader()
                    w.writerow(dict(row,**fields))
                with contextlib.redirect_stdout(io.StringIO()):
                    return report.inspect_shops(path,data)
            self.assertEqual(examine()[1]['items'][0],[10,240,11,''])
            for bad in [dict(prices='239 180 90'),dict(offers='10 30'),dict(forms='10 20 30'),
                        dict(owned='112'),dict(conflicts='|Weather|'),dict(offers='10 20 20'),
                        dict(case=4),dict(budget=3200)]:
                with self.assertRaises(ValueError, msg=bad):
                    examine(**bad)

    def test_four_way_comparisons_require_consistent_search_and_holdout(self):
        import contextlib
        import io
        with (ROOT/'docs/advisor-transfer-variants.csv').open(encoding='utf8') as f:
            keys = sorted({int(r['case']) for r in csv.DictReader(f)})
        rows = [[k,23,'final',letter,100,500,60-i,110+i,3,90,100+i,100+i,55,108]
                for k in keys for i,letter in enumerate('ABCD')]
        data = {k:{'original':dict(cm='23',budget='100')} for k in keys}
        for k in keys:
            for goal,i in (('solo',0),('team',3)):
                data[k]['final-'+goal] = dict(spent='100',searchRaces='500',
                    searchPersonal=str(60-i),searchTeam=str(110+i),
                    purchase=str(100+i),raceSkills=str(100+i))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'finalists.csv'
            def examine(items):
                with path.open('w',newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow('case cm variant order cost n personal team place time purchase raceSkills personal2 team2'.split())
                    writer.writerows(items)
                with contextlib.redirect_stdout(io.StringIO()):
                    report.finalist_sensitivity(path, data)
            examine(rows)
            with self.assertRaises(ValueError):
                examine(rows[:-1])
            for col,invalid in [(3,'B'),(4,101),(5,0),(6,50),(8,0),(9,'nan'),
                                (10,112),(11,113),(12,109),(13,8193)]:
                dirty = [row[:] for row in rows]
                dirty[0][col] = invalid
                with self.assertRaises(ValueError, msg=col):
                    examine(dirty)

    def test_repeated_seeds_require_one_matched_history(self):
        import contextlib
        import io
        ref = dict(budget='200', cm='23', purchase='2 3', personal='10', team='20',
                   spent='190', searchRaces='3000', searchPersonal='9', searchTeam='30')
        goals = ('solo', 'team')
        data = {k:{'final-'+g:ref for g in goals} for k in range(1,25)}
        rows = [[k,23,g,137621+k+i*298211,190,'2 3',9 if g=='solo' else 30,3000,10,20]
                for k in data for g in goals for i in range(3)]
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'seeds.csv'
            def examine(items):
                with path.open('w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow('case cm goal seed spent purchase finalist n personal team'.split())
                    writer.writerows(items)
                with contextlib.redirect_stdout(io.StringIO()):
                    report.repeated_searches(data, path)
            examine(rows)
            for bad in [rows[1:], rows+[rows[-1]]]:
                with self.assertRaises(ValueError):
                    examine(bad)
            rows[-1][-1] += 1
            with self.assertRaisesRegex(ValueError,'Non-reproducible'):
                examine(rows)
            rows[0][-2] += 1
            with self.assertRaisesRegex(ValueError,'First search'):
                examine(rows)

    def test_win_switches_preserve_rows_and_columns(self):
        a, b = [0, 1, 1, 2], [2, 2, 0, 2]
        self.assertEqual(report.changes(a, b), [0,0,1,1,0,1,0,0,1])
        with self.assertRaises(ValueError):
            report.changes(a, b[:-1])
        with self.assertRaises(ValueError):
            report.changes([0], [3])

    def test_inverted_winners_or_mismatched_builds_are_rejected(self):
        x = dict(raceSkills='1', personal='0', team='0')
        y = dict(raceSkills='2', personal='1024', team='2048')
        inputs = {1:{'control-team':x, 'final-team':y}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)/'results.csv'
            def write(m):
                with path.open('w', newline='') as f:
                    writer = csv.writer(f)
                    writer.writerow(['case','baseline','challenger',*report.COLUMNS])
                    writer.writerow([1,'control-team','final-team',*m])
            v = [2048,1024,1024,0,0,0,0,0,0]
            write(v)
            self.assertEqual(report.transitions(path, inputs, require=False)[1,'control-team','final-team'], v)
            for counts in ([2048,0,0,1024,0,0,1024,0,0], [2048,1023,1024,0,0,0,0,0,0]):
                write(counts)
                with self.assertRaises(ValueError):
                    report.transitions(path, inputs, require=False)
            write(v)
            y['raceSkills'] = x['raceSkills']
            with self.assertRaises(ValueError):
                report.transitions(path, inputs, require=False)
