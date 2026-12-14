"""Build a temporary Advisor checkout from a reviewed manual or OCR runner."""
import re

from advisor_plans import qualifies
from career_shops import advisor_reference, fingerprint, offered_tiers
from sandbox_inputs import aptitudes, boolean, build, integer


def evolution_counters(card, stats, owned, completed, career, metadata):
    """Only non-stat, non-inventory milestones can be supplied manually."""
    conditions = {i for r in career['evolutions'].values() if r['card']==card
                  for group in r['groups'] for i in group}
    if (not isinstance(completed,list) or len(completed)>len(conditions) or
            any(type(i)!=int or i not in conditions for i in completed)):
        raise ValueError('Choose a milestone for this outfit.')
    descriptions = advisor_reference()['descriptions']
    counters = []
    for i in sorted(conditions):
        text = descriptions.get(str(i),'')
        stat = re.fullmatch(r'Attain at least ([0-9,]+) (Speed|Stamina|Power|Guts|Wit)',text)
        count = re.match(r'Obtain at least (\d+) ',text)
        if stat:
            total = int(stat[1].replace(',',''))
            current = stats['wisdom' if stat[2]=='Wit' else stat[2].lower()]
        elif count or text=='Obtain the skill "Runaway"':
            total = int(count[1]) if count else 1
            # The planner subtracts the initial count before scoring upgrades.
            current = sum(qualifies(text,s,metadata) for s in owned)
        elif text:
            total,current = 1,int(i in completed)
        else:
            continue
        counters.append(dict(condition_id=i,total_count=total,current_count=current))
    return counters


def custom_shop(data, master, definitions):
    if not isinstance(data,dict) or not isinstance(data.get('uma'),dict):
        raise ValueError('Enter a custom runner.')
    source = data['uma']
    card = integer(source.get('cardId'),'Outfit',1,2**31-1)
    uma = build(dict(id='custom',name=str(card),cardId=card,charaId=card//100,
                     stats=source.get('stats'),skills=source.get('skills'),
                     aptitudes=aptitudes(source.get('aptitudes')),fans=source.get('fans',0),
                     careerWins=source.get('careerWins',0)))
    focal = dict(uma=uma,strategy=integer(data.get('strategy'),'Strategy',1,4),aptitudeOverrides={})
    fast = boolean(data.get('fast'),'Fast Learner')
    budget = integer(data.get('budget'),'SP',0,99999)
    rank = integer(data.get('rank'),'Awakening level',1,5)
    career = master['career']
    skills = career['skills']
    owners = master.get('localCatalog',{}).get('skillOwners',{})
    known = {int(sid) for sid,cards in owners.items() if card in cards}
    owned,base_owned,floors = set(),set(),{}
    unique = 0
    for entry in uma['skills']:
        sid = entry['id']
        rule = career['evolutions'].get(str(sid))
        if rule:
            if rule['card']!=card:
                raise ValueError('That evolution belongs to a different outfit.')
            if str(sid) not in definitions:
                raise ValueError('That evolution is unavailable in the simulator.')
            sid = rule['gold']
        row = skills.get(str(sid))
        if not row or str(sid) not in definitions:
            raise ValueError(f'Learned skill {sid} is unavailable in the simulator.')
        if row['rarity'] in (3,4,5):
            if sid not in known:
                raise ValueError('Choose the unique skill for this outfit.')
            integer(entry['level'],'Unique level',1,6)
            unique += 1
        elif row['rarity'] not in (1,2) or entry['level']!=1:
            raise ValueError('Invalid learned skill or level.')
        if row['group'] in floors:
            raise ValueError('Keep one learned tier per skill.')
        floors[row['group']] = row['order']
        owned.add(entry['id'])
        base_owned.add(sid)
    if unique!=1:
        raise ValueError('Choose an outfit with its native unique skill.')

    offers = data.get('offers')
    if not isinstance(offers,list) or len(offers)>len(skills):
        raise ValueError('Invalid custom skill shop.')
    hints,ceilings = {},{}
    for offer in offers:
        if not isinstance(offer,dict):
            raise ValueError('Choose a skill and hint level.')
        sid = integer(offer.get('id'),'Skill ID',1,2**31-1)
        row = skills.get(str(sid))
        if (not row or row['rarity'] not in (1,2) or row['order']<=0 or not row['cost']
                or str(sid) not in definitions):
            raise ValueError(f'Skill {sid} cannot be purchased in this simulator.')
        group = row['group']
        if group in ceilings or row['order']<=floors.get(group,0):
            raise ValueError('Choose one upgrade above the learned tier per skill.')
        ceilings[group] = row['order']
        hints[group,row['rarity']] = integer(offer.get('hint'),'Hint',0,5)
        if row['rarity']==2:
            hints[group,1] = integer(offer.get('white',0),'Prerequisite hint',0,5)
    native = {i for i,level in advisor_reference()['offers'].get(str(card),[]) if level<=rank}
    choices = [dict(c,evo=None) for c in offered_tiers(career,base_owned,hints,fast,native,set())
               if skills[str(c['id'])]['order']<=ceilings[c['group']]]
    if not {o['id'] for o in offers}<={c['id'] for c in choices}:
        raise ValueError('One of the selected upgrades has an ambiguous price.')
    counters = evolution_counters(card,uma['stats'],base_owned,data.get('completed',[]),career,master['skills'])
    # Preserve the reviewed forms until the user changes them or refunds the skills.
    initial_gold = sorted(int(i) for i,r in career['evolutions'].items()
                          if r['card']==card and r['gold'] in owned)
    shop = dict(sandbox=True,initialGold=initial_gold,pending=True,fast=fast,rank=rank,budget=budget,
                focal=focal,owned=sorted(owned),choices=choices,counters=counters,progress=[])
    return dict(shop,key=fingerprint(shop)[:24])
