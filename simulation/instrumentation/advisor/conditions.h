// Dynamic skill predicates. Static checks and RNG windows stay in Rust.
#pragma once
#include "field.h"

namespace checkout {
FN bool in_last_spurt(const State &h) {
    return h.spurt || (h.phase >= 2 && (h.spurt_result == 1 || h.spurt_result == 2) && h.spurt_at > 0 &&
                       !h.pending && h.position >= h.spurt_at);
}
FN bool opponent(const Start &src, int i, int j) {
    return i != j && (!src.entry[i].team || src.entry[i].team != src.entry[j].team);
}
FN int bits(u32 v) {
#ifdef __CUDA_ARCH__
    return __popc(v);
#else
    return __popcnt(v);
#endif
}
FN bool compare_test(double x, int op, double arg) {
    switch (op) {
    case 0:
        return x == arg;
    case 1:
        return x != arg;
    case 2:
        return x < arg;
    case 3:
        return x <= arg;
    case 4:
        return x > arg;
    default:
        return x >= arg;
    }
}
template <int N>
FN bool check_term(const Term &u, const Track &t, const Start &src, Race &r, const State *all,
                   const History &a, const Side &side, int i, int id) {
    const State &h = all[i];
    const Entry &e = src.entry[i];
    int rank = r.rank[i];
    double x = 0;
    int k = u.kind;
    double arg = u.arg;
    switch (k) {
    case P_phase:
        x = h.phase;
        break;
    case P_corner:
        x = h.corner;
        break;
    case P_is_finalcorner:
        x = h.final_turn;
        break;
    case P_distance_rate:
        x = int(h.position);
        arg = int(u.arg / 100.f * t.distance + .5f);
        break;
    case P_remain_distance:
        x = t.distance - floorf(h.position);
        break;
    case P_accumulatetime:
        x = int(r.time);
        break;
    case P_order:
        x = rank;
        break;
    case P_order_rate:
        x = rank;
        arg = int((arg / 100.) * N + .5);
        break;
    case P_distance_diff_top:
        x = floorf(r.before[r.order[0]].pos - h.position);
        break;
    case P_distance_diff_top_float:
        x = floorf((r.before[r.order[0]].pos - h.position) * 10) / 10.f;
        break;
    case P_distance_diff_rate: {
        float first = r.before[r.order[0]].pos, spread = first - r.before[r.order[N - 1]].pos;
        x = approx(spread, 0) ? 0 : floorf((first - h.position) / spread * 100.f);
        break;
    }
    case P_is_lastspurt:
        x = in_last_spurt(h);
        break;
    case P_lastspurt:
        x = h.spurt_result == 1 ? 2 : h.spurt_result == 2 ? 1 : 0;
        break;
    case P_hp_per:
        x = int(double(h.hp / e.max_hp) * 100.);
        break;
    case P_is_overtake:
        x = h.targets != 0;
        break;
    case P_is_behind_in:
        if (rank == N)
            return false;
        x = h.lane > r.before[r.order[rank]].lane;
        break;
    case P_bashin_diff_infront:
        if (rank == 1)
            return false;
        x = (double(r.before[r.order[rank - 2]].pos) - h.position) / 2.5;
        break;
    case P_bashin_diff_behind:
        if (rank == N)
            return false;
        x = (double(h.position) - r.before[r.order[rank]].pos) / 2.5;
        break;
    case P_is_temptation:
        x = h.rushing != 0;
        break;
    case P_temptation_count:
        x = h.used_rush;
        break;
    case P_temptation_opponent_count_behind:
    case P_temptation_opponent_count_infront:
    case P_temptation_count_behind:
    case P_temptation_count_infront: {
        bool ahead = k == P_temptation_count_infront || k == P_temptation_opponent_count_infront;
        bool rivals = k == P_temptation_opponent_count_infront || k == P_temptation_opponent_count_behind;
        for (int j = 0; j < N; j++)
            x += all[j].rushing && (ahead ? r.rank[j] < rank : r.rank[j] > rank) &&
                 (!rivals || opponent(src, i, j));
        break;
    }
    case P_running_style_temptation_opponent_count_nige:
    case P_running_style_temptation_opponent_count_senko:
    case P_running_style_temptation_opponent_count_sashi:
    case P_running_style_temptation_opponent_count_oikomi:
    case P_running_style_temptation_count_nige:
    case P_running_style_temptation_count_senko:
    case P_running_style_temptation_count_sashi:
    case P_running_style_temptation_count_oikomi: {
        int style = k - P_running_style_temptation_opponent_count_nige;
        for (int j = 0; j < N; j++)
            x += all[j].rushing && (style >= 4 || opponent(src, i, j)) && r.style[j] == (style % 4) + 1;
        break;
    }
    case P_behind_near_lane_time:
        x = int(h.near_behind);
        break;
    case P_behind_near_lane_time_set1:
        x = int(h.near_wide);
        break;
    case P_infront_near_lane_time:
        x = int(h.near_front);
        break;
    case P_blocked_side_continuetime:
        x = int(h.blocked_side);
        break;
    case P_blocked_front_continuetime:
        x = int(h.blocked_front);
        break;
    case P_blocked_all_continuetime:
        x = int(h.blocked_front < h.blocked_side ? h.blocked_front : h.blocked_side);
        break;
    case P_blocked_front:
        x = side.front >= 0;
        break;
    case P_change_order_onetime:
        x = rank - r.prev[i];
        break;
    case P_change_order_up_end_after:
        x = a.over_end;
        break;
    case P_change_order_up_finalcorner_after:
        x = a.over_final;
        break;
    case P_change_order_up_middle:
        x = a.over_middle;
        break;
    case P_near_count:
    case P_near_infront_count: {
        int n = 0;
        for (int j = 0; j < N; j++)
            if (i != j) {
                auto &v = r.before[j];
                double gap = double(v.pos) - h.position;
                n += (k == P_near_count || gap > 0) && fabs(gap) <= 3 &&
                     fabs(double(v.lane) - h.lane) <= .16666f;
            }
        x = n;
        break;
    }
    case P_is_surrounded: {
        bool out = false, front = false, back = false;
        for (int j = 0; j < N; j++)
            if (i != j) {
                float gap = r.before[j].pos - h.position, d = r.before[j].lane - h.lane;
                out |= fabsf(gap) <= 1.5f && d >= 0 && d <= .16666f;
                front |= gap > 0 && gap <= 3 && fabsf(d) <= .08333f;
                back |= gap < 0 && gap >= -3 && fabsf(d) <= .08333f;
            }
        x = out && front && back;
        break;
    }
    case P_overtake_target_time:
        x = int(a.target_time);
        break;
    case P_overtake_target_no_order_down_time:
        x = int(a.no_down);
        break;
    case P_overtake_target_no_order_up_time:
        x = int(a.no_up);
        break;
    case P_activate_count_start:
        x = h.counts[0];
        break;
    case P_activate_count_middle:
        x = h.counts[1];
        break;
    case P_activate_count_end_after:
        x = h.counts[2];
        break;
    case P_activate_count_heal:
        x = h.heals;
        break;
    case P_activate_count_all:
        x = h.counts[0] + h.counts[1] + h.counts[2];
        break;
    case P_activate_count_later_half:
        x = a.later;
        break;
    case P_is_activate_heal_skill:
        x = h.heals > 0;
        break;
    case P_is_last_straight:
        x = h.position >= t.final_straight;
        break;
    case P_is_last_straight_onetime:
        x = a.straight == 1;
        break;
    case P_is_finalcorner_laterhalf:
        if (t.half_start > t.distance)
            return false;
        x = h.position >= t.half_start && h.position <= t.half_end;
        break;
    case P_order_rate_in20_continue:
    case P_order_rate_in40_continue:
    case P_order_rate_in50_continue:
    case P_order_rate_in80_continue: {
        int rate = k == P_order_rate_in20_continue   ? 20
                   : k == P_order_rate_in40_continue ? 40
                   : k == P_order_rate_in50_continue ? 50
                                                     : 80;
        x = a.worst && a.worst <= (N * rate + 50) / 100;
        break;
    }
    case P_order_rate_out20_continue:
    case P_order_rate_out40_continue:
    case P_order_rate_out50_continue:
    case P_order_rate_out70_continue: {
        int rate = k == P_order_rate_out20_continue   ? 20
                   : k == P_order_rate_out40_continue ? 40
                   : k == P_order_rate_out50_continue ? 50
                                                      : 70;
        x = a.best >= (N * rate + 50) / 100;
        break;
    }
    case P_lane_type:
        x = int(h.lane > .2f) + int(h.lane > .4f) + int(h.lane > .6f);
        break;
    case P_visiblehorse:
        x = bits(side.visible);
        break;
    case P_is_move_lane:
        x = h.move_time >= 1.f ? 1 + h.move_dir : 0;
        break;
    case P_is_badstart:
        x = e.bad_start;
        break;
    case P_is_other_character_activate_advantage_skill: {
        // Eligibility restricts this predicate to ability 9. Consult the
        // previous field-wide pass, excluding self and nonzero team mates.
        unsigned others = r.previous_recoveries;
        while (others)
            if (opponent(src, i, next_bit(others)))
                return true;
        return false;
    }
    case P_is_activate_any_skill:
        x = (a.change & (1u << id)) != 0;
        break;
    case P_compete_fight_count:
        x = h.duel != 0;
        break;
    case P_slope:
        x = h.slope > 0 ? 1 : h.slope < 0 ? 2 : 0;
        break;
    case P_is_activate_other_skill_detail:
    case P_is_used_skill_id: {
        if (u.value != 0)
            return true;
        int sid = k == P_is_used_skill_id ? int(arg) : src.detail[e.begin + id].sid;
        u32 m = a.used;
        while (m)
            if (src.detail[e.begin + next_bit(m)].sid == sid)
                return true;
        return false;
    }
    case P_random_lot:
        return e.random_lot < arg;
    case P_post_number:
        x = e.post;
        break;
    default:
        r.failed = 4000 + k;
        return false;
    }
    return compare_test(x, u.op, arg);
}
template <int N>
SLOW bool qualifies(int program, const Track &t, const Start &src, Race &r, const State *all,
                    const History &a, const Side &side, int i, int id) {
    if (program < 0)
        return true;
    int pos = program & 65535;
    int end = program >> 16;
    while (pos < end) {
        const auto &head = src.term[pos++];
        int next = pos + head.op;
        if (all[i].position >= head.arg && all[i].position < head.value) {
            int j = pos;
            for (; j < next; j++)
                if (!check_term<N>(src.term[j], t, src, r, all, a, side, i, id))
                    break;
            if (j == next)
                return true;
        }
        pos = next;
    }
    return false;
}
} // namespace checkout
