// Per-runner trigger masks, cooldowns, effect timers and ordered activation.
#pragma once
#include "conditions.h"

namespace checkout {
struct Filter {
    u32 phase[5], rank[13], turn, straight, final_turn, early;
    u32 spurt, up, down, back3, front1, front3, side2, front_block;
    u32 sec5, sec10, half, mid3, mid2, heals3, end3, start3, near3;
    u32 rank_change;
    SLOW void setup(int id, const Start &src, const Detail &d) {
        u32 f = 1u << id;
        int p = d.formula;
        if (p < 0)
            return;
        int head = p & 65535, n = p >> 16;
        if (head + 1 + src.term[head].op != n) {
            // OR alternatives can be filtered only when every arm rules
            // them out. A change in rank OR sustained blocking is common.
            int not_phases = 31, not_ranks = (1 << (src.n + 1)) - 1, not_corner = 15;
            int not_clock = 1, not_action = 1;
            while (head < n) {
                int stop = head + 1 + src.term[head].op;
                int ph = 0, rk = 0, co = 0, tm = 0, ac = 0;
                for (int j = head + 1; j < stop; j++) {
                    const auto &a = src.term[j];
                    if (a.kind == P_phase) {
                        for (int v = 0; v < 5; v++)
                            if (!compare_test(v, a.op, a.arg))
                                ph |= 1 << v;
                    }
                    if (a.kind == P_order_rate || a.kind == P_order) {
                        int limit = a.kind == P_order_rate ? int((a.arg / 100.) * src.n + .5) : int(a.arg);
                        for (int v = 1; v <= src.n; v++)
                            if (!compare_test(v, a.op, limit))
                                rk |= 1 << v;
                    }
                    if (a.kind == P_corner && a.arg == 0)
                        co |= a.op == 0 ? 1 : a.op == 1 ? 2 : 0;
                    if (a.kind == P_is_finalcorner && a.op == 0)
                        co |= a.arg == 0 ? 4 : a.arg == 1 ? 8 : 0;
                    if (a.kind == P_accumulatetime && a.op == 5 && a.arg >= 5)
                        tm = 1;
                    if ((a.kind == P_change_order_onetime && a.op == 4 && a.arg == 0) ||
                        (a.kind == P_blocked_side_continuetime && a.op == 5 && a.arg >= 2))
                        ac = 1;
                }
                not_phases &= ph;
                not_ranks &= rk;
                not_corner &= co;
                not_clock &= tm;
                not_action &= ac;
                head = stop;
            }
            for (int v = 0; v < 5; v++)
                if (not_phases & (1 << v))
                    phase[v] |= f;
            for (int v = 1; v <= src.n; v++)
                if (not_ranks & (1 << v))
                    rank[v] |= f;
            if (not_corner & 1)
                turn |= f;
            if (not_corner & 2)
                straight |= f;
            if (not_corner & 4)
                final_turn |= f;
            if (not_corner & 8)
                early |= f;
            if (not_clock)
                sec5 |= f;
            if (not_action)
                rank_change |= f;
            return;
        }
        for (int j = head + 1; j < n; j++) {
            auto u = src.term[j];
            int k = u.kind;
            int arg = int(u.arg);
            if (k == P_phase) {
                for (int i = 0; i < 5; i++)
                    if (!compare_test(i, u.op, arg))
                        phase[i] |= f;
            } else if (k == P_order || k == P_order_rate) {
                if (k == P_order_rate)
                    arg = int((u.arg / 100.) * src.n + .5);
                for (int i = 1; i <= src.n; i++)
                    if (!compare_test(i, u.op, arg))
                        rank[i] |= f;
            } else if (k == P_corner && arg == 0) {
                if (u.op == 0)
                    turn |= f;
                if (u.op == 1)
                    straight |= f;
            } else if (k == P_is_finalcorner && u.op == 0) {
                if (arg == 1)
                    early |= f;
                else if (arg == 0)
                    final_turn |= f;
            } else if (k == P_is_lastspurt && u.op == 0 && arg == 1)
                spurt |= f;
            else if (k == P_change_order_onetime && arg == 0) {
                if (u.op == 2)
                    up |= f;
                else if (u.op == 4)
                    down |= f;
            } else if (u.op == 5) {
                if (k == P_behind_near_lane_time && arg == 3)
                    back3 |= f;
                if (k == P_infront_near_lane_time) {
                    if (arg == 1)
                        front1 |= f;
                    if (arg == 3)
                        front3 |= f;
                }
                if (k == P_blocked_side_continuetime && arg == 2)
                    side2 |= f;
                if (k == P_blocked_front_continuetime && arg == 1)
                    front_block |= f;
                if (k == P_accumulatetime) {
                    if (arg == 5)
                        sec5 |= f;
                    if (arg == 10)
                        sec10 |= f;
                }
                if (k == P_distance_rate && arg == 50)
                    half |= f;
                if (k == P_activate_count_middle) {
                    if (arg == 3)
                        mid3 |= f;
                    if (arg == 2)
                        mid2 |= f;
                }
                if (arg == 3) {
                    if (k == P_activate_count_end_after)
                        end3 |= f;
                    if (k == P_activate_count_start)
                        start3 |= f;
                    if (k == P_activate_count_heal)
                        heals3 |= f;
                    if (k == P_near_count)
                        near3 |= f;
                }
            }
        }
    }
    FN u32 eligible(const Track &t, const Race &r, const State &h, int i, int near_count) const {
        int at = r.rank[i];
        u32 v =
            phase[h.phase] | rank[at] | (h.corner ? turn : straight) | (h.final_turn ? final_turn : early);
        if (at <= r.prev[i] && h.blocked_side < 2)
            v |= rank_change;
        if (near_count < 3)
            v |= near3;
        if (h.near_behind < 3)
            v |= back3;
        if (h.near_front < 1)
            v |= front1;
        if (h.near_front < 3)
            v |= front3;
        if (h.blocked_side < 2)
            v |= side2;
        if (h.blocked_front < 1)
            v |= front_block;
        if (h.position < int(t.distance * .5f + .5f))
            v |= half;
        if (r.time < 5)
            v |= sec5;
        if (r.time < 10)
            v |= sec10;
        if (at >= r.prev[i])
            v |= up;
        if (at <= r.prev[i])
            v |= down;
        if (!in_last_spurt(h))
            v |= spurt;
        return ~v;
    }
    FN u32 counting(const State &h) const {
        u32 v = h.counts[1] < 3 ? mid3 : 0;
        if (h.counts[1] < 2)
            v |= mid2;
        if (h.counts[2] < 3)
            v |= end3;
        if (h.counts[0] < 3)
            v |= start3;
        if (h.heals < 3)
            v |= heals3;
        return v;
    }
};
struct Cool {
    u32 group;
    float duration, remaining;
};
struct Effects {
    Filter filter;
    int n;
    int kind[24];
    float value[24], timer[24];
    int index, next, last, greens;
    u32 active, blocked, prereq, reserved;
    int ngold, nany;
    struct Follow {
        int id, ability, triggered, queued;
        float remaining;
    };
    int nf;
    Follow follow[3];
    int extend[24];
    int order_floor;
    SLOW void extend_pass(const Start &src, Race &r, State &h, int i, float extension) {
        for (int j = nf - 1; j >= 0; j--) {
            Follow &v = follow[j];
            const auto &ab = src.ability[v.ability];
            if (ab.additional != 1)
                continue;
            if (h.overtake && v.triggered < 3) {
                v.remaining = float(double(v.remaining) + extension);
                for (int k = 0; k < n; k++)
                    if (extend[k] == v.id)
                        timer[k] = float(double(timer[k]) - extension);
                if (v.remaining > 0) {
                    v.triggered++;
                    apply(src, r, h, i, ab.kind, ab.modifier, float(double(v.remaining) + 1. / 15.), true,
                          v.id);
                }
            }
            if (v.remaining <= 0)
                follow[j] = follow[--nf];
        }
    }
    SLOW void run(Race &r, State &h, const Start &src, int i, int id) {
        for (int j = 0; j < nf; j++) {
            Follow &v = follow[j];
            if (v.id <= order_floor || v.id > id)
                continue;
            const Ability &ab = src.ability[v.ability];
            if (ab.additional == 1)
                continue;
            int cap = ab.additional == 3 ? 2 : 3;
            int n = v.queued;
            v.queued = 0;
            while (n-- > 0 && v.triggered < cap) {
                v.triggered++;
                apply(src, r, h, i, ab.kind, ab.modifier, float(double(v.remaining) + 1. / 15.), true);
            }
            if (v.remaining <= 0) {
                follow[j] = follow[--nf];
                --j;
            }
        }
    }
    int nwait;
    Cool wait[8];
    bool immune;
    float evolution;
    FN void init(const Entry &e) {
        n = e.effects;
        for (int j = 0; j < n; ++j) {
            kind[j] = e.kinds[j];
            value[j] = e.amounts[j];
            timer[j] = e.lasts[j];
        }
        index = e.begin;
        active = e.active;
        prereq = e.prereq;
        next = e.first_event;
        last = e.end_event;
        evolution = e.evolution;
        greens = e.green_count;
    }
    FN void load(State &h, Race &r) {
        h.naccel = h.ntarget = h.nlane = h.nspeed = 0;
        h.natural = h.ordinary = h.fixed_goal = 0;
        h.vision = 20;
        h.preference = 0;
        immune = false;
        for (int j = 0; j < n; j++) {
            float v = value[j];
            switch (kind[j]) {
            case 8:
                h.vision += v;
                break;
            case 11:
                h.preference |= 1;
                break;
            case 12:
                h.preference |= 2;
                break;
            case 21:
                if (h.nspeed >= 16) {
                    r.failed = 121;
                    return;
                }
                h.speeds[h.nspeed++] = v;
                h.ordinary += v;
                break;
            case 22:
                h.natural += v;
                break;
            case 27:
                if (h.ntarget >= 16) {
                    r.failed = 127;
                    return;
                }
                h.modify_target[h.ntarget++] = v;
                break;
            case 28:
                if (h.nlane >= 4) {
                    r.failed = 128;
                    return;
                }
                h.modify_lane[h.nlane++] = v;
                break;
            case 31:
                if (h.naccel >= 12) {
                    r.failed = 131;
                    return;
                }
                h.modify_accel[h.naccel++] = v;
                break;
            case 35:
                h.fixed_goal = v;
                break;
            case 38:
                immune = true;
                break;
            }
        }
    }
    FN void tick(State &h, Race &r, const Start &src, float dt, int i, float extension) {
        order_floor = 0;
        while (next < last && src.event[next].start <= h.position) {
            const auto &v = src.event[next++];
            active = (active | v.enable) & ~v.disable;
        }
        for (int j = 0; j < nf; j++)
            follow[j].remaining -= dt;
        for (int j = nwait - 1; j >= 0; j--) {
            auto &w = wait[j];
            w.remaining += dt;
            if (w.remaining >= 0) {
                if (w.duration > 0) {
                    w.remaining = -w.duration;
                    w.duration = 0;
                } else {
                    blocked &= ~w.group;
                    wait[j] = wait[--nwait];
                }
            }
        }
        int k = 0;
        for (int j = 0; j < n; j++) {
            timer[j] += dt;
            if (timer[j] >= 0) {
                if (kind[j] == 22)
                    h.one_frame += value[j];
                continue;
            }
            if (k != j) {
                kind[k] = kind[j];
                value[k] = value[j];
                timer[k] = timer[j];
                extend[k] = extend[j];
            }
            k++;
        }
        if (k != n) {
            n = k;
            load(h, r);
        }
        if (nf)
            extend_pass(src, r, h, i, extension);
    }
    FN void apply(const Start &src, Race &r, State &h, int i, int kind_, float amount, float duration,
                  bool own, int sid = 0) {
        switch (kind_) {
        case 0:
        case 6:
        case 10:
        case 29:
            break;
        case 9:
            if (own && amount > 0) {
                h.heals++;
                int at = 0;
                while (at < r.new_heals && r.new_history[at] != i)
                    at++;
                if (at == r.new_heals)
                    r.new_heals++;
                for (; at < r.new_heals - 1; at++)
                    r.new_history[at] = r.new_history[at + 1];
                r.new_history[at] = i;
            }
            h.pending_hp += src.entry[i].max_hp * amount;
            break;
        case 13:
            if (h.rushing)
                h.rush_forced = hi(amount, 0);
            break;
        case 36:
            nany = int(amount);
            break;
        case 37:
            ngold = int(amount);
            break;
        case 42:
            evolution = amount;
            break;
        case 8:
        case 11:
        case 12:
        case 21:
        case 22:
        case 27:
        case 28:
        case 31:
        case 35:
        case 38:
            if (n >= 24) {
                r.failed = 224;
                return;
            }
            timer[n] = duration < 0 ? -FLT_MAX : -duration;
            extend[n] = sid;
            kind[n] = kind_;
            value[n++] = amount;
            load(h, r);
            break;
        default:
            r.failed = 5000 + kind_;
        }
    }
    SLOW void reserve(const Start &src, Race &r, u32 choices, int count) {
        choices &= ~(blocked | reserved);
        while (choices && count-- > 0) {
            int n = r.integer(src, bits(choices));
            u32 v = choices;
            int selected = -1;
            while (v) {
                int j = next_bit(v);
                u32 rest = choices;
                int earlier = 0;
                while (rest) {
                    int k = next_bit(rest);
                    earlier += src.detail[index + k].random_order < src.detail[index + j].random_order;
                }
                if (earlier == n) {
                    selected = j;
                    break;
                }
            }
            if (selected < 0) {
                r.failed = 225;
                return;
            }
            reserved |= 1u << selected;
            choices &= ~(1u << selected);
        }
    }
};
FN float scale_duration(const Ability &v, float hp, double gap) {
    if (v.duration_usage == 2)
        return lo(.8f + hi(0, float(gap)) / 62.5f, 1.6f);
    if (v.duration_usage == 3)
        return hp < 2000   ? 1
               : hp < 2400 ? 1.5f
               : hp < 2600 ? 2
               : hp < 2800 ? 2.2f
               : hp < 3000 ? 2.5f
               : hp < 3200 ? 3
               : hp < 3500 ? 3.5f
                           : 4;
    if (v.duration_usage == 7)
        return hp < 1500 ? 1 : hp < 1800 ? 1.5f : hp < 2000 ? 2 : hp < 2100 ? 2.5f : 3;
    return 1;
}
template <int N>
FN u32 select_targets(const Start &src, Race &r, const State *all, const Side &side, int i,
                      const Ability &v) {
    int rank = r.rank[i];
    int limit = v.limit;
    u32 mask = 0;
    switch (v.target) {
    case 1:
        return bit(i);
    case 2:
        return bit(N) - 1;
    case 4:
        for (int k = 0; k < N && limit > 0; k++) {
            int j = r.order[k];
            if (side.visible & bit(j)) {
                mask |= bit(j);
                limit--;
            }
        }
        break;
    case 7:
        // First four places, before team and immunity checks.
        for (int k = 0; k < N && k < 4; ++k)
            if (r.order[k] != i)
                mask |= bit(r.order[k]);
        break;
    case 9:
        for (int k = rank - 2; k >= 0 && limit > 0; k--, limit--)
            mask |= bit(r.order[k]);
        break;
    case 10:
        for (int k = rank; k < N && limit > 0; k++, limit--)
            mask |= bit(r.order[k]);
        break;
    case 19:
    case 20: {
        u32 pool = 0;
        for (int k = 0; k < N; k++) {
            if ((v.target == 19 ? k < rank - 1 : k >= rank) && all[r.order[k]].rushing)
                pool |= bit(v.target == 19 ? N - 1 - k : k);
        }
        while (pool && limit-- > 0) {
            int at = r.integer(src, bits(pool));
            if (at >= bits(pool)) {
                r.failed = 226;
                break;
            }
            u32 z = pool;
            while (at--)
                z &= z - 1;
            int k = next_bit(z);
            pool ^= bit(k);
            mask |= bit(r.order[v.target == 19 ? N - 1 - k : k]);
        }
        break;
    }
    case 18:
    case 21:
        for (int j = 0; j < N; j++)
            if (j != i && r.style[j] == style(limit) && (v.target != 21 || all[j].rushing))
                mask |= bit(j);
        break;
    case 23:
        for (int j = r.heals - 1; j >= 0 && limit > 0; j--, limit--)
            mask |= bit(r.history[j]);
        break;
    case 11:
        for (int j = 0; j < N; j++)
            if (src.entry[i].team && src.entry[i].team == src.entry[j].team)
                mask |= bit(j);
        break;
    default:
        r.failed = 6000 + v.target;
    }
    return mask;
}
template <int N>
SLOW void fire(const Detail &d, const Track &t, const Start &src, Race &r, State *all, History &a,
               Effects *fx, const Side &side, Outcome &out, int i, float *times) {
    auto &h = all[i];
    auto &f = fx[i];
    double gap = double(r.before[r.order[0]].pos) - h.position;
    for (int k = 0; k < f.nf; k++)
        if (f.follow[k].id != d.sid && src.ability[f.follow[k].ability].additional > 1)
            f.follow[k].queued++;
    int added = f.nf;
    float duration = 0;
    for (int k = d.first; k < d.last; k++) {
        const auto &v = src.ability[k];
        if ((v.additional && (v.target != 1 || v.value_usage != 1 || f.nf >= 3)) ||
            (v.duration_usage == 4 && d.sid != 100531 && d.sid != 900531)) {
            r.failed = 7000 + v.additional;
            return;
        }
        u32 selected = select_targets<N>(src, r, all, side, i, v);
        float value = v.modifier;
        if (v.value_usage == 19 && gap >= 20 && gap < 9999)
            value += v.bonus;
        if (v.value_usage == 11)
            value *= a.over_late < 2 ? 1.f : a.over_late < 3 ? 1.1f : a.over_late < 4 ? 1.2f : 1.25f;
        if (v.value_usage == 14)
            value *= f.greens < 3 ? 0 : f.greens < 5 ? 1 : f.greens < 6 ? 2 : 3;
        if (v.kind && (v.value_usage == 8 || v.value_usage == 9)) {
            int roll = r.integer(src, 100);
            value *= roll <= 60 ? 0 : roll <= 90 ? .02f : .04f;
        }
        // Global publishes the caster even for redirected or deferred
        // effects. This differs from the ordered list of heal recipients.
        if (v.kind == 9 && value > 0)
            r.pending_recoveries |= bit(i);
        float length = v.duration * scale_duration(v, h.hp, gap) * (d.evo ? f.evolution : 1.f);
        duration = hi(duration, length);
        if (v.additional) {
            f.follow[f.nf++] = {d.sid, k, 0, 0, 0};
            continue;
        }
        while (selected) {
            int j = next_bit(selected);
            if (v.debuff && (fx[j].immune || (i != j && !opponent(src, i, j))))
                continue;
            fx[j].apply(src, r, all[j], j, v.kind, value, length, j == i, v.duration_usage == 4 ? d.sid : 0);
        }
    }
    for (int k = added; k < f.nf; k++)
        f.follow[k].remaining = duration;
    a.used |= 1u << int((&d - src.detail) - f.index);
    h.counts[h.phase < 2 ? h.phase : 2]++;
    if (h.position >= t.distance / 2)
        a.later++;
    if (d.green)
        f.greens++;
    if (i == src.focal) {
        if (out.count >= 96) {
            r.failed = 227;
            return;
        }
        if (N == 1 && times)
            times[out.count] = r.time;
        out.activations[out.count++] = d.sid;
    }
    f.blocked |= d.siblings;
    if (d.cooldown > 0 && d.cooldown < 410) {
        if (f.nwait >= 8) {
            r.failed = 228;
            return;
        }
        f.wait[f.nwait++] = {d.siblings, d.cooldown, -duration};
    }
}
template <int N>
FN void skills(const Track &t, const Start &src, Race &r, State *all, History *past, Effects *fx, Side *sides,
               Outcome &out, float *times) {
    // Priority is field-specific. Never put a warp barrier inside this loop.
    for (int pass = r.has_priority; pass >= 0; pass--) {
        for (int i = 0; i < N; i++) {
            const auto &e = src.entry[i];
            auto &f = fx[i];
            u32 eligible = pass ? e.priority : ~e.priority;
            if (!eligible)
                continue;
            u32 check = eligible & f.prereq;
            while (check) {
                int j = next_bit(check);
                const auto &d = src.detail[e.begin + j];
                if (qualifies<N>(d.precondition, t, src, r, all, past[i], sides[i], i, j))
                    f.prereq ^= 1u << j;
            }
            u32 requested = eligible & ~f.blocked;
            u32 next = f.active & ~f.prereq & requested;
            if (next)
                next &= f.filter.eligible(t, r, all[i], i, sides[i].near_count);
            u32 force = ((past[i].observed & ~f.prereq) | f.reserved) & requested;
            u32 test = (next & ~f.filter.counting(all[i])) | force;
            while (test) {
                int j = next_bit(test);
                const auto &d = src.detail[e.begin + j];
                if (f.nf)
                    f.run(r, all[i], src, i, d.sid);
                if (d.sid > f.order_floor)
                    f.order_floor = d.sid;
                if (past[i].observed & (1u << j)) {
                    const auto &h = all[i];
                    auto &a = past[i];
                    int node = bits(a.observed & ((1u << j) - 1u));
                    if (node >= 4) {
                        r.failed = 229;
                        break;
                    }
                    int v = h.counts[0] + h.counts[1] + h.counts[2] - a.trues[node];
                    if (v > a.counted[node]) {
                        a.trues[node]++;
                        a.change |= 1u << j;
                    } else
                        a.change &= ~(1u << j);
                    a.counted[node] = v;
                }
                if (!(f.reserved & (1u << j)) &&
                    (!(f.active & (1u << j)) ||
                     !qualifies<N>(d.formula, t, src, r, all, past[i], sides[i], i, j)))
                    continue;
                fire<N>(d, t, src, r, all, past[i], fx, sides[i], out, i, times);
                u32 higher = ~((1u << j) | ((1u << j) - 1u));
                test = ((next & ~f.filter.counting(all[i])) | force) & higher & ~f.blocked;
            }
            if (!pass) {
                if (f.nf)
                    f.run(r, all[i], src, i, 2147483647);
                f.reserved = 0;
                if (f.ngold) {
                    f.reserve(src, r, e.gold, f.ngold);
                    f.ngold = 0;
                }
                if (f.nany) {
                    f.reserve(src, r, e.gold | e.white, f.nany);
                    f.nany = 0;
                }
            }
        }
    }
    r.previous_recoveries = r.pending_recoveries;
    r.pending_recoveries = 0;
    if (r.new_heals) {
        r.heals = r.new_heals;
        for (int j = 0; j < r.heals; j++)
            r.history[j] = r.new_history[j];
    }
}
} // namespace checkout
