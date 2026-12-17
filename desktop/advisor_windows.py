"""Explain missed last-spurt opportunities in measured nine-runner comparisons."""
import re
from advisor_solo_context import threshold

# Deliberately narrow. A second branch, random gate, extra precondition
# or different skill definition would make the attribution ambiguous.
CONDITION = re.compile(r'distance_type==(\d+)&is_lastspurt==1&corner==0&order_rate>=(\d+)&order_rate<=(\d+)')


def window(definition,distance):
    branches = definition.get('alternatives') or []
    if len(branches)!=1 or branches[0].get('precondition') or definition.get('wisdomCheck')!=1:
        return
    match = CONDITION.fullmatch(branches[0].get('condition',''))
    if match:
        category,low,high = map(int,match.groups())
        first,last = max(1,threshold(low,9)),threshold(high,9)
        if category==distance and first<=last<=9:
            return first,last


def record(row,reading,index,fired,won,other_won):
    if reading is None:
        return
    ranks = reading&511
    state = (reading>>(9+2*index))&3
    if state not in (1,2):
        return
    row['samples'] += 1
    if fired:
        row['active'] += 1
        if other_won is not None:
            row['gained'] += int(won and not other_won)
            row['lost'] += int(other_won and not won)
        return
    # Position first. Count a failed Wit roll as the blocker only if the
    # positional gate actually opened. Never assume two seen ranks imply
    # the runner also passed through every rank between them.
    ahead = (1<<(row['first']-1))-1
    through = (1<<row['last'])-1
    if not ranks:
        row['noStraight'] += 1
    elif not ranks & ~ahead:
        row['ahead'] += 1
        row['aheadWins'] += int(won)
    elif not ranks & through:
        row['behind'] += 1
        row['behindWins'] += int(won)
    elif ranks & (through ^ ahead) and state==2:
        row['wit'] += 1
    else:
        row['other'] += 1


class SpurtWindows:
    def __init__(self,races,variants,params):
        self.rows = []
        if not getattr(races,'report_windows',False):
            return
        track = races.refs.course_data[str(params['course']['courseId'])]
        entries = [{s['id'] for s in runner['uma']['skills']} for _,_,_,runner in variants]
        watch = []
        for sid in sorted(set.union(*entries)):
            bounds = window(races.refs.skill_data.get(str(sid),{}),track['distanceType'])
            if not bounds or len(watch)>=8:
                continue
            index = len(watch)
            watch.append(sid)
            for side,owned in enumerate(entries):
                if sid in owned:
                    self.rows.append((index,side,dict(label=variants[side][0],id=sid,first=bounds[0],last=bounds[1],
                        samples=0,active=0,gained=0,lost=0,ahead=0,aheadWins=0,behind=0,behindWins=0,
                        wit=0,noStraight=0,other=0)))
        races.spurt_watch = watch

    def observe(self,block):
        for index,side,row in self.rows:
            _,place,skills,_,_,detail,_ = block[side]
            other = block[1-side][1]==0 if len(block)==2 else None
            record(row,detail.get('spurtRanks'),index,row['id'] in skills,place==0,other)

    def report(self):
        return [row for _,_,row in self.rows if row['samples']]
