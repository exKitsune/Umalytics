'''Keep only the fields used to reconcile a checkout and simulate a completed build.'''
from datetime import datetime, timezone
import json
import uuid
from storage import atomic_bytes, linked

ROUTE = '/\x75mamusume/single_mode_venus/'
AUTO = '/\x75mamusume/idle_single_mode/end'
FREE = '/\x75mamusume/single_mode_free/'
KEYS = ('single_mode_chara_id','start_time','card_id','turn','skill_point','skill_array',
        'skill_tips_array','chara_effect_id_array','skill_upgrade_info_array','talent_level')
FINAL = ('trained_chara_id','card_id','skill_array','speed','power','stamina','guts','wiz','fans',
         'wins','running_style','proper_distance_short','proper_distance_mile','proper_distance_long',
         'proper_ground_dirt','proper_distance_middle','proper_ground_turf','proper_running_style_nige',
         'proper_running_style_senko','proper_running_style_sashi','proper_running_style_oikomi')


SHOP = 'final-shop.json'
LOAD = (ROUTE+'load', FREE+'load')
HISTORY = (AUTO, ROUTE+'race_end', FREE+'race_end', *LOAD)
MAX_SHOP = 2 * 1024 * 1024
ITEMS = {'skill_array': ('skill_id','level'),
         'skill_tips_array': ('group_id','rarity','level'),
         'skill_upgrade_info_array': ('condition_id','current_count','total_count')}


def project(row, fields):
    result = {}
    for key in fields:
        if key not in row:
            continue
        value = row[key]
        if key in ITEMS:
            if isinstance(value, list):
                result[key] = [{k:item[k] for k in ITEMS[key] if type(item.get(k)) is int}
                               for item in value if isinstance(item,dict)]
        elif key == 'chara_effect_id_array':
            if isinstance(value, list):
                result[key] = [7] if 7 in value else []  # Fast Learner
        elif type(value) is int or (key in ('start_time','single_mode_chara_id','trained_chara_id')
                                    and isinstance(value,str) and len(value)<=64):
            result[key] = value
    return result


def compact(payload, route):
    if (route!=AUTO and not route.startswith((ROUTE,FREE))) or not isinstance(payload,dict):
        return None
    d = payload.get('data')
    if not isinstance(d,dict):
        return None
    if route==AUTO:
        end = d.get('end_info') or {}
        progress = d.get('progress_log_info') or {}
        if not isinstance(end,dict) or not isinstance(progress,dict):
            return None
        d = dict(end, race_history=[h.get('race_history') for h in progress.get('race_history_array') or [] if isinstance(h,dict)])
    finish = d.get('single_mode_finish_common') or {}
    start = d.get('single_mode_start_common') or {}
    if not isinstance(start,dict) or not isinstance(finish,dict):
        return None
    chara = d.get('chara_info') or finish.get('chara_info') or start.get('chara_info')
    if not isinstance(chara,dict) or chara.get('turn')!=78:
        return None
    fields = KEYS+FINAL[1:]+('race_running_style','playing_state','scenario_id','state')
    projected = {'chara_info':project(chara,fields)}
    if isinstance(d.get('unchecked_event_array'),list):
        projected['unchecked_event_array'] = [True] if d['unchecked_event_array'] else []
    history = d.get('race_history')
    if route in HISTORY and isinstance(history,list) and history and all(
            isinstance(r,dict) and type(r.get('result_rank')) is int and r['result_rank']>0 for r in history):
        projected['race_history'] = [{'result_rank':r['result_rank']} for r in history]
    if route in (ROUTE+'finish', FREE+'finish'):
        key = finish.get('trained_chara_id')
        final = finish.get('trained_chara')
        if not key or type(key) not in (int,str) or not isinstance(final,list):
            return None
        projected = {'chara_info':project(chara,KEYS[:4])}
        projected.update(trained_chara_id=key,trained_chara=[
            project(v,FINAL) for v in final
            if isinstance(v,dict) and v.get('trained_chara_id')==key])
        projected = {'single_mode_finish_common':projected}
    return {'data':projected}


def read_shop(path):
    if linked(path) or path.stat().st_size > MAX_SHOP:
        raise ValueError('Invalid final shop')
    rows = json.loads(path.read_bytes())
    if not isinstance(rows,list) or not rows or len(rows)>40 or not all(isinstance(r,dict) for r in rows):
        raise ValueError('Invalid final shop')
    return rows


def career_id(body):
    data = body['data']
    chara = data.get('single_mode_finish_common',data)['chara_info']
    return tuple(chara[k] for k in KEYS[:4])


def bounded_rows(rows):
    # A race_end can follow several turn-78 updates. Keep that history
    # even after the user repeatedly leaves and reopens the shop.
    if len(rows)<=40:
        return rows
    anchor = next((r for r in reversed(rows) if r.get('route') in HISTORY and
                   r.get('body',{}).get('data',{}).get('race_history')),None)
    if anchor and anchor not in rows[-40:]:
        return [anchor]+rows[-39:]
    return rows[-40:]


def save_shop(folder, payload, route):
    body = compact(payload,route)
    if not body:
        return
    identity = career_id(body)
    path = folder/SHOP
    if linked(folder) or linked(path):
        raise ValueError('Linked shop refused')
    rows = []
    if path.exists():
        try:
            previous = read_shop(path)
            if career_id(previous[-1]['body']) == identity:
                if previous[-1]['route']==route and previous[-1]['body']==body:
                    return
                rows = previous
        except (ValueError,KeyError,TypeError,AttributeError):
            pass
    # Preserve the race history and the snapshots immediately before purchase
    # and evolution. Repeated check_event responses need only the latest state.
    if rows and rows[-1]['route']==route and route not in (ROUTE+'gain_skills', FREE+'gain_skills'):
        if route in HISTORY and 'race_history' not in body['data']:
            history = rows[-1]['body']['data'].get('race_history')
            if history:
                body['data']['race_history'] = history
        rows.pop()
    now = datetime.now(timezone.utc)
    name = now.strftime('%Y%m%dT%H%M%S') + '-' + uuid.uuid4().hex[:8] + '.json'
    rows.append(dict(route=route,at=now.isoformat(),file=name,status=200,body=body))
    raw = json.dumps(bounded_rows(rows),separators=(',',':'),allow_nan=False).encode()
    if len(raw)>MAX_SHOP:
        raise ValueError('Oversize final shop')
    folder.mkdir(parents=True,exist_ok=True)
    atomic_bytes(path,raw)
