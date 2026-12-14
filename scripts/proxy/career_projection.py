'''Keep only the fields used to reconcile a checkout and simulate a completed build.'''
ROUTE = '/\x75mamusume/single_mode_venus/'
AUTO = '/\x75mamusume/idle_single_mode/end'
FREE = '/\x75mamusume/single_mode_free/'
KEYS = ('single_mode_chara_id','start_time','card_id','turn','skill_point','skill_array',
        'skill_tips_array','chara_effect_id_array','skill_upgrade_info_array','talent_level')
FINAL = ('trained_chara_id','card_id','skill_array','speed','power','stamina','guts','wiz','fans',
         'wins','running_style','proper_distance_short','proper_distance_mile','proper_distance_long',
         'proper_ground_dirt','proper_distance_middle','proper_ground_turf','proper_running_style_nige',
         'proper_running_style_senko','proper_running_style_sashi','proper_running_style_oikomi')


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
    projected = {'chara_info':{k:chara[k] for k in fields if k in chara}}
    if isinstance(d.get('unchecked_event_array'),list):
        projected['unchecked_event_array'] = [True] if d['unchecked_event_array'] else []
    if route in (AUTO, ROUTE+'race_end', FREE+'race_end') and isinstance(d.get('race_history'),list):
        projected['race_history'] = [{'result_rank':r.get('result_rank')} for r in d['race_history'] if isinstance(r,dict)]
    if route in (ROUTE+'finish', FREE+'finish'):
        key = finish.get('trained_chara_id')
        final = finish.get('trained_chara')
        if not key or not isinstance(final,list):
            return None
        projected.update(trained_chara_id=key,trained_chara=[
            {k:v[k] for k in FINAL if k in v} for v in final
            if isinstance(v,dict) and v.get('trained_chara_id')==key])
        projected = {'single_mode_finish_common':projected}
    return {'data':projected}
