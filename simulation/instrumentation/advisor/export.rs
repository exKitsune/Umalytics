//! Freeze an initialized solver field for a single checkout. This is the
//! eligibility boundary. Returning None keeps every runner in the Rust engine.
use super::*;
use crate::{checkout_state::*, retail_physics as phy, RaceSpec};
pub(crate) fn pack_track(s: &RaceSolver, dt: f32) -> Option<Box<Track>> {
    let c = s.retail.as_ref()?.config.as_ref();
    let g = c.geometry.as_ref()?;
    let over = g.overrun.as_ref()?;
    if dt != 0.0666_f32
        || g.segments.len() != 1001
        || over.segments.len() != 1001
        || !(g.distance > 0. && over.distance > 0.)
        || !(g.distance_to_world > 0.)
    {
        return None;
    }
    // SAFETY: Schema types contain only numbers and fixed-size numeric arrays.
    let mut zero = Box::<Track>::new_uninit();
    let mut v = unsafe {
        zero.as_mut_ptr().write_bytes(0, 1);
        zero.assume_init()
    };
    v.course_id = g.course_id;
    v.cp_factor = match s.course.distance_type {
        1 => 0.45,
        2 => 1.,
        3 => 0.875,
        _ => 0.8,
    };
    v.empty_in = c.empty_in_move as i32;
    v.dt = dt;
    v.distance = g.distance;
    v.scale = g.distance_to_world;
    v.overrun = over.distance;
    v.initial_width = g.initial_lane_max;
    v.first_move = g.first_move_lane_point;
    v.final_corner = s
        .course
        .corners
        .last()
        .map_or(f32::INFINITY, |r| r.start as f32);
    v.final_straight = s
        .course
        .straights
        .last()
        .map_or(f32::INFINITY, |r| r.start as f32);
    v.straight_end = s.course.straights.last().map_or(0., |r| r.end as f32);
    (v.half_start, v.half_end) = c
        .event_geometry
        .as_ref()
        .and_then(|g| g.final_corner_half)
        .unwrap_or((f32::INFINITY, f32::INFINITY));
    v.phase = phy::phase_boundaries(g.distance);
    v.rotation = g.rotation_fix;
    if s.course.slopes.len() > v.slope.len()
        || g.corner_events.len() > v.corner.len()
        || g.lane_max_changes.len() > v.width.len()
    {
        return None;
    }
    v.slopes = s.course.slopes.len() as i32;
    for (j, r) in s.course.slopes.iter().enumerate() {
        v.slope[j] = Slope {
            start: r.start as f32,
            end: r.start as f32 + r.length as f32,
            value: r.slope as f32,
        };
    }
    v.corners = g.corner_events.len() as i32;
    for (j, &(start, end, id, final_turn, clear)) in g.corner_events.iter().enumerate() {
        v.corner[j] = Corner {
            start,
            end,
            id,
            final_turn: final_turn as i32,
            clear: clear as i32,
        };
    }
    v.widths = g.lane_max_changes.len() as i32;
    for (j, &(start, limit)) in g.lane_max_changes.iter().enumerate() {
        v.width[j] = Width { start, limit };
    }
    for (j, r) in g.segments.iter().chain(&over.segments).enumerate() {
        v.segment[j] = Segment {
            x: r.x,
            dx: r.x_delta,
            z: r.z,
            dz: r.z_delta,
            q: r.rotation,
            delta: r.rotation_delta,
        };
    }
    let p = &c.pace;
    v.pace_start = p.start_section();
    v.pace_end = p.end_section();
    v.cooldown = p.cooldown;
    v.interval = p.interval;
    v.speed_end = p.speed_end;
    v.overtake_end = p.overtake_end;
    v.continuation = p.continue_sections;
    v.gap_mid = p.middle_gap_coefficient;
    v.wisdom = p.wisdom;
    v.coeff = p.coefficients;
    for i in 0..5 {
        (v.low[i], v.high[i]) = p.thresholds(i, g.distance);
    }
    v.force_in_threshold = c.lane.force_in_threshold;
    v.lane_cooldown = c.lane.cooldown;
    v.outward_normalize = c.lane.outward_normalize;
    v.outward_coeff = c.lane.outward_coefficient;
    v.outward_random = c.lane.outward_random;
    v.side_distance = c.lane.block.side_distance;
    v.side_lane = c.lane.block.side_lane;
    v.front_distance = c.lane.block.front_distance;
    v.front_lane = c.lane.block.front_lane;
    v.blocking = c.physics.blocking;
    v.hp_rates = c.physics.hp_rates;
    v.hp_drain = c.physics.hp_drain;
    v.gradient = c.physics.slope;
    v.dash_limit = c.physics.start_dash_speed(g.distance);
    v.course_speed = c.physics.course_speed(g.distance);
    Some(v)
}
fn entry(s: &RaceSolver) -> Option<Entry> {
    // SAFETY: Entry consists entirely of numbers, including its bit masks.
    let mut e: Entry = unsafe { std::mem::zeroed() };
    let r = s.retail.as_ref()?;
    let h = &s.horse;
    let c = &r.config;
    let p = &c.physics;
    e.position = s.pos as f32;
    e.lane = s.lane as f32;
    e.lane_target = s.lane_target as f32;
    e.current_speed = s.current_speed as f32;
    e.target_speed = s.target_speed as f32;
    e.delay = r.delay_remaining;
    [e.start_x, e.start_z] = r.world;
    let HpPolicy::Game(hp) = &s.hp else {
        return None;
    };
    if !s.pending_removal.is_empty()
        || !s.random_gold_reservations.is_empty()
        || s.random_any_request != 0.
        || s.random_gold_request != 0.
        || r.pending_hp != 0.
        || s.pos != 0.
        || !s.lane.is_finite()
        || !s.start_delay.is_finite()
        || !s.running_skills.is_empty()
        || s.activate_count_later_half != 0
        || !s.anyskill_observer.borrow().is_empty()
        || h.raw_power <= 0.
        || !(hp.max_hp > 0.)
        || !hp.max_hp.is_finite()
    {
        return None;
    }
    e.max_hp = hp.max_hp as f32;
    e.ground = hp.ground_modifier;
    e.minimum = s.min_speed as f32;
    e.top_speed = s.last_spurt_speed as f32;
    e.force_in = r.force_in_coefficient;
    e.base_target = s.base_target_speed.map(|x| x as f32);
    for j in 0..24 {
        e.sections[j] = s.section_modifier[j] as f32;
    }
    for phase in 0..3 {
        for slope in 0..2 {
            e.accel[phase][slope] = p.base_acceleration(phy::Acceleration {
                power: h.power as f32,
                strategy: h.strategy as usize,
                phase,
                ground: [10500u32, 10000, 9000, 8000, 7000, 5000, 3000, 1000]
                    [h.surface_aptitude as usize] as f32
                    * 0.0001,
                distance: [10000u32, 10000, 10000, 10000, 10000, 6000, 5000, 4000]
                    [h.distance_aptitude as usize] as f32
                    * 0.0001,
                uphill: slope != 0,
                start_dash: false,
            });
        }
    }
    e.guts_factor = p.hp_guts_factor(h.guts as f32);
    let guts = h.guts.max(1.);
    let modifier = |a: [f32; 3]| (((guts as f32 * a[0]) as f64).powf(a[1] as f64) as f32) * a[2];
    e.spot_time = ((700.0 * guts).powf(0.5)
        * 0.012
        * STRATEGY_PROFICIENCY_MODIFIER_APPROX[h.strategy_aptitude as usize])
        as f32;
    e.spot_add = modifier([500., 0.6, 0.0001]);
    e.duel_add = modifier(c.duel_speed_coefficients);
    e.duel_accel = modifier(c.duel_accel_coefficients);
    e.wit = h.wisdom as f32;
    e.log_wit = crate::retail_position_keep::wisdom_logarithm(e.wit);
    e.power = phy::bounded_stat(h.power as f32);
    e.rawpower = h.raw_power;
    let m = c.movement;
    e.lane_speed = ((e.power as f64 * m.power_coefficient as f64 + m.speed_add as f64)
        * m.base_speed as f64) as f32;
    e.lane_bonus = ((e.power * 0.0002) as f64).sqrt() as f32;
    e.strategy = h.strategy as i32;
    e.rush_start = r.rushing.start_section.map_or(9999, |v| v.1);
    e.team = s.race_context.team_id as i32;
    e.start_count = s.activate_count;
    e.heals = s.activate_count_heal;
    e.green_count = s.activated_green_skills.len() as i32;
    e.cp_modifier = crate::race_solver_builder::asitame_release_modifier(
        h.raw_power,
        h.strategy,
        s.course.distance_type,
    ) as f32;
    e.observers = s.track_near_lane as i32 + 2 * s.track_passing as i32 + 4 * s.track_bands as i32;
    for group in [
        &s.active_target_speed_skills,
        &s.active_accel_skills,
        &s.active_lane_speed_skills,
        &s.active_current_speed_skills,
        &s.active_aux_skills,
    ] {
        for a in group {
            let j = e.effects as usize;
            if j >= e.kinds.len() {
                return None;
            }
            e.kinds[j] = a.effect_type as i32;
            e.amounts[j] = a.modifier as f32;
            e.lasts[j] = a.duration_timer.get() as f32;
            e.effects += 1;
        }
    }
    Some(e)
}
fn rules(
    src: &mut Start,
    r: &crate::activation_conditions::Rules,
    solver: &RaceSolver,
    id: &str,
) -> Option<i32> {
    if r.terms.is_empty() {
        return Some(-1);
    }
    let first = src.terms as usize;
    let n = r.terms.len();
    let skip = usize::from(r.terms[0].kind != 0);
    if first + skip + n > src.term.len() {
        return None;
    }
    for (i, term) in r.terms.iter().enumerate() {
        if !matches!(term.kind, 0..=74 | 76 | 77 | 79 | 101 | 102)
            // Only positive recovery (kind 9) has an advantage-event mask.
            || (term.kind == 79 && (term.arg != 9. || term.op != 0))
            || (term.kind != 0 && (!term.arg.is_finite() || term.arg.fract() != 0.))
        {
            return None;
        }
        // The history at the start of the tick loop includes passives and
        // gate skills. A fired detail need not remain in the pending array.
        let mut captured = *term;
        let used = match term.kind {
            72 => solver.used_skills.contains(&(term.arg as i64).to_string()),
            74 => solver.used_skills.contains(id),
            _ => false,
        };
        if used {
            captured.value = 1.;
        }
        src.term[first + skip + i] = captured;
    }
    if skip != 0 {
        src.term[first] = Term {
            kind: 0,
            op: n as i32,
            arg: f32::NEG_INFINITY,
            value: f32::INFINITY,
        };
    }
    src.terms += (n + skip) as i32;
    let mut j = first;
    while j < src.terms as usize {
        let head = &src.term[j];
        if head.kind != 0 || head.op < 0 {
            return None;
        }
        let end = j + 1 + head.op as usize;
        if end > src.terms as usize || src.term[j + 1..end].iter().any(|v| v.kind == 0) {
            return None;
        }
        j = end;
    }
    Some(first as i32 | (src.terms << 16))
}

// Retail distance predicates use floor(position). In a conjunction their
// exact truth interval can be intersected with the existing activation
// windows, skipping the predicate dispatch outside that interval. Do not
// narrow an OR or a stateful observer's visits.
fn distance_band(src: &Start, program: i32, distance: f64) -> (f32, f32) {
    let mut from = 0f32;
    let mut to = f32::INFINITY;
    if program < 0 {
        return (from, to);
    }
    let head = (program & 65535) as usize;
    let end = (program >> 16) as usize;
    if head + 1 + src.term[head].op as usize != end {
        return (from, to);
    }
    for term in &src.term[head + 1..end] {
        let (threshold, op) = match term.kind {
            4 => (
                ((term.arg / 100. * distance as f32) + 0.5) as i32 as f32,
                term.op,
            ),
            5 if distance.fract() == 0. => (
                distance as f32 - term.arg,
                match term.op {
                    2 => 4,
                    3 => 5,
                    4 => 2,
                    5 => 3,
                    op => op,
                },
            ),
            _ => continue,
        };
        if matches!(op, 0 | 5) {
            from = from.max(threshold);
        }
        if matches!(op, 0 | 3) {
            to = to.min(threshold + 1.);
        }
        if op == 2 {
            to = to.min(threshold);
        }
        if op == 4 {
            from = from.max(threshold + 1.);
        }
    }
    (from, to)
}

// The reference solver advances a high-water mark in pending detail order.
// A queued effect with ID d can only observe when the scan first reaches d.
// The accelerated scan skips inactive details. Inversions strictly on one side
// of every delayed ID cannot change which activations fall before its turn.
// Keep the original full-order requirement for mixed priority passes.
fn ordered_turns(skills: impl Iterator<Item = (i64, bool, i32)>) -> bool {
    let mut high = i64::MIN;
    let mut delayed = i64::MIN;
    let mut priority = false;
    let mut inversion = false;
    for (id, additional, pass) in skills {
        priority |= pass != 0;
        inversion |= id < high;
        if id < delayed || (additional && id < high) || (priority && inversion) {
            return false;
        }
        if additional {
            delayed = id;
        }
        high = high.max(id);
    }
    true
}

#[cfg(test)]
#[test]
fn only_inversions_away_from_delayed_turns_are_safe() {
    let ordered = |ids: &[i64], delayed: &[i64], p: i64| {
        ordered_turns(ids.iter().map(|&id| (id, delayed.contains(&id), (id == p) as i32)))
    };
    assert!(ordered(&[110211, 200331, 102102111, 201102], &[110211], 0));
    assert!(ordered(&[3, 1, 4, 4, 7, 6, 8], &[4, 8], 0));
    assert!(!ordered(&[3, 5, 4, 6], &[4], 0));
    assert!(!ordered(&[3, 4, 6, 2], &[4], 0));
    assert!(!ordered(&[3, 4, 6, 5, 7], &[4], 7));
    assert!(ordered(&[3, 4, 5, 6, 7], &[4], 5));
}

fn build_entry(start: &mut Start, s: &RaceSolver) -> Option<Entry> {
    use crate::activation_conditions::above;
    let mut e = entry(s)?;
    e.evolution = s.modifiers_special_skill_duration_scaling as f32;
    e.begin = start.details;
    e.random_lot = s.random_lot as i32;
    e.post = crate::activation_conditions::gate_block(s.gate_index as i64, start.n as i64) as i32;
    e.bad_start = (s.start_delay > 0.08) as i32;
    e.first_event = start.events;
    let mut windows = Vec::new();
    let mut ids = Vec::new();
    let random = s.pending_skills.iter().any(|k| {
        k.effects.iter().any(|v| {
            matches!(
                v.effect_type,
                SkillType::ActivateRandomGold | SkillType::ActivateRandomSkill
            )
        })
    });
    // Additional-activation abilities take a turn in numeric skill order,
    // even when a skipped detail's regular trigger window is not open.
    let delayed = s
        .pending_skills
        .iter()
        .any(|sk| sk.effects.iter().any(|f| f.additional_activate > 1));
    if delayed
        && !ordered_turns(s.pending_skills.iter().rev().filter_map(|sk| {
            Some((
                sk.numeric_skill_id?,
                sk.effects.iter().any(|f| f.additional_activate > 1),
                sk.priority,
            ))
        }))
    {
        return None;
    }

    let mut observers = 0;
    for skill in s.pending_skills.iter().rev() {
        if skill.skill_id == "asitame" {
            continue;
        }
        if !(0..=1).contains(&skill.priority)
            || !matches!(skill.numeric_skill_id, Some(1..=2147483647))
        {
            return None;
        }
        observers += skill.anyskill_nodes.len();
        if skill.anyskill_nodes.len() > 1 || observers > 4 {
            return None;
        }
        if !s.pending_cooldown_ready(skill) {
            if skill.cooldown > 0. && skill.cooldown * (s.course.distance / 1000.) < 410. {
                return None;
            }
            continue;
        }
        let available = random
            && skill.detail_index == 0
            && skill.numeric_skill_id.is_some()
            && crate::race_solver_builder::random_activation_is_general(&skill.skill_id)
            && skill.effects.iter().all(|v| {
                v.base_duration >= 0.
                    && v.effect_type as i32 > 5
                    && v.effect_type != SkillType::AllStatusUp
            })
            && skill.rarity != SkillRarity::Unique;
        if !available
            && (skill.cooldown_cache.never_normal || skill.trigger.start >= s.course.distance)
        {
            continue;
        }
        let index = (start.details - e.begin) as usize;
        if index >= 32 || start.details as usize >= start.detail.len() {
            return None;
        }
        let bit = 1u32 << index;
        if skill.priority == 1 {
            e.priority |= bit;
        }
        let c = &skill.cooldown_cache;
        let precondition = if skill.prerequisite.is_some() && !skill.prerequisite_satisfied {
            e.prereq |= bit;
            rules(start, &c.rules[0], s, &skill.skill_id)?
        } else {
            -1
        };
        if available {
            if skill.rarity == SkillRarity::White {
                e.white |= bit;
            } else {
                e.gold |= bit;
            }
        }
        let formula = rules(start, &c.rules[1], s, &skill.skill_id)?;
        if !c.never_normal {
            let (a, b) = if skill.anyskill_nodes.is_empty() {
                distance_band(start, formula, s.course.distance)
            } else {
                (0., f32::INFINITY)
            };
            for w in &skill.windows {
                let from = above(w.start.max(skill.trigger.start)).max(a);
                let end = above(w.end.min(skill.trigger.end)).min(b);
                if from >= end {
                    continue;
                }
                windows.push((from, end, bit));
            }
        }
        let first = start.abilities;
        for v in &skill.effects {
            if start.abilities as usize >= start.ability.len()
                || !v.modifier.is_finite()
                || !v.base_duration.is_finite()
                || !matches!(v.duration_usage, 1..=4 | 7)
                || !(matches!(v.target, 1 | 2 | 4 | 9 | 10 | 11 | 18..=21 | 23)
                     || (v.target == 7 && v.target_value == 5))
                || !(0..=3).contains(&v.additional_activate)
            {
                return None;
            }
            start.ability[start.abilities as usize] = Ability {
                kind: v.effect_type as i32,
                target: v.target,
                limit: v.target_value,
                debuff: v.target_is_debuff as i32,
                value_usage: v.value_usage,
                duration_usage: v.duration_usage,
                additional: v.additional_activate,
                modifier: v.modifier as f32,
                duration: (v.base_duration as f32) * (s.course.distance as f32 / 1000.),
                bonus: v.leader_bonus as f32,
            };
            start.abilities += 1;
        }
        let mut siblings = bit;
        for (j, key) in ids.iter().enumerate() {
            if *key == skill.cooldown_key.as_str() {
                siblings |= 1 << j;
                start.detail[e.begin as usize + j].siblings |= bit;
            }
        }
        ids.push(skill.cooldown_key.as_str());
        start.detail[start.details as usize] = Detail {
            sid: skill.numeric_skill_id.map_or(-1, |x| x as i32),
            detail: skill.detail_index as i32,
            formula,
            precondition,
            first,
            last: start.abilities,
            priority: skill.priority,
            green: skill.has_green_tag as i32,
            evo: (skill.rarity == SkillRarity::Evolution) as i32,
            random_order: skill.random_activation_order.map_or(0, |x| x as i32),
            siblings,
            cooldown: skill.cooldown as f32 * (s.course.distance as f32 / 1000.),
        };
        start.details += 1;
    }
    e.end = start.details;
    windows.sort_unstable_by(|a, b| a.2.cmp(&b.2).then_with(|| a.0.total_cmp(&b.0)));
    let mut j = 0;
    let mut events = Vec::with_capacity(windows.len() * 2);
    while j < windows.len() {
        let (from, mut end, bit) = windows[j];
        j += 1;
        while j < windows.len() && windows[j].2 == bit && windows[j].0 <= end {
            end = end.max(windows[j].1);
            j += 1;
        }
        if from <= e.position {
            e.active |= bit;
        } else {
            events.push((from, bit, 0));
        }
        events.push((end, 0, bit));
    }
    events.sort_unstable_by(|a, b| a.0.total_cmp(&b.0));
    for (start_at, enable, disable) in events {
        if start.events > e.first_event && start.event[start.events as usize - 1].start == start_at
        {
            let v = &mut start.event[start.events as usize - 1];
            v.enable |= enable;
            v.disable |= disable;
        } else {
            if start.events as usize >= start.event.len() {
                return None;
            }
            start.event[start.events as usize] = Event {
                start: start_at,
                enable,
                disable,
            };
            start.events += 1;
        }
    }
    e.end_event = start.events;
    Some(e)
}

pub(crate) fn flatten(field: &RaceField, spec: &RaceSpec, start: &mut Start) -> Option<()> {
    start.n = field.n as i32;
    start.focal = spec.player_horse_index as i32;
    start.course_id = spec.course_id;
    start.starting_recoveries = field.checkout_pending_recoveries();
    let first = field.solvers[0].borrow();
    let mut rng = first.retail.as_ref()?.config.random.borrow().clone();
    for x in &mut start.randoms {
        *x = rng.next_int();
    }
    for (i, cell) in field.solvers.iter().enumerate() {
        let s = cell.borrow();
        start.entry[i] = build_entry(start, &s)?;
    }
    Some(())
}
