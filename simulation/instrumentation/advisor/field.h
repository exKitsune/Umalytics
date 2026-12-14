// Rank changes, proximity histories, duels and competition for the lead.
#pragma once
#include "motion.h"

namespace checkout {
struct History {
    double last_pass[12];
    float target_time, no_up, no_down;
    u32 used, observed, change;
    int counted[4], trues[4];
    int best, worst, later, straight;
    int over_end, over_final, over_late, over_middle;
};
template <int N> FN void init_runner(const Track &t, const Start &src, Race &r, State &h, int i) {
    const auto &e = src.entry[i];
    h.position = e.position;
    h.lane = e.lane;
    h.lane_target = e.lane_target;
    h.delay = e.delay;
    h.observed = h.speed = e.current_speed;
    h.target = e.target_speed;
    h.dash = true;
    h.x = e.start_x;
    h.z = e.start_z;
    h.hp = e.max_hp;
    h.pace = 1;
    h.extra = -1;
    h.spurt_at = -1;
    h.spurt_result = 8;
    h.rush_forced = -1;
    h.width = t.initial_width;
    h.counts[0] = e.start_count[0];
    h.counts[1] = e.start_count[1];
    h.counts[2] = e.start_count[2];
    h.heals = e.heals;
    h.group = -1;
    h.vision = 20;
    r.style[i] = style(e.strategy);
    r.strategy[i] = e.strategy;
    r.live[i] = {h.position, h.lane, h.observed, h.target};
    r.minimum[i] = 3;
    r.order[i] = i;
    r.rank[i] = i + 1;
    for (int j = 0; j < N; j++)
        h.duel_proximity[j] = -1;
}
template <int N> FN void sort_field(Race &r) {
    int highest = 0;
    for (int k = 1; k < N; k++) {
        int i = r.order[k], m = k;
        while (m > 0) {
            int j = r.order[m - 1];
            float a = r.live[j].pos, b = r.live[i].pos;
            if (a > b || (a == b && j < i))
                break;
            r.order[m] = j;
            m--;
        }
        r.order[m] = i;
    }
    for (int j = 0; j < N; j++) {
        int i = r.order[j];
        r.rank[i] = j + 1;
        r.highest[i] = highest;
        if (r.style[i] > highest)
            highest = r.style[i];
    }
}
template <int N> FN void update_rank(const Track &t, Race &r, State *all, History *past) {
    pace_maker<N>(t, r);
    for (int j = 0; j < N; j++)
        r.prev[j] = r.rank[j];
    sort_field<N>(r);
    for (int i = 0; i < N; i++) {
        auto &h = all[i];
        auto &a = past[i];
        h.overtake = 0;
        if (r.before[i].pos >= t.distance || r.prev[i] == r.rank[i])
            continue;
        if (r.prev[i] < r.rank[i])
            a.no_down = 0;
        else {
            int j = r.order[r.rank[i]];
            if (r.time >= a.last_pass[j]) {
                a.last_pass[j] = double(r.time) + 6.;
                a.no_up = 0;
                h.overtake = 1;
                a.over_middle += h.phase == 1;
                a.over_end += h.phase >= 2;
                a.over_final += h.final_turn;
                a.over_late += h.phase >= 2 && h.corner != 0;
            }
        }
    }
}
template <int N> FN void update_near(const Track &t, const Race &r, State &h, int i) {
    int rank = r.rank[i];
    bool front = false, behind = false, wide = false;
    if (r.prev[i] == rank) {
        if (rank > 1) {
            auto b = r.live[r.order[rank - 2]];
            front = double(b.pos) - h.position <= 2.5 && fabs(double(b.lane) - h.lane) <= .0556f;
        }
        if (rank < N) {
            auto b = r.live[r.order[rank]];
            double gap = double(h.position) - b.pos, lane = fabs(double(h.lane) - b.lane);
            behind = gap <= 2.5 && lane <= .0556f;
            wide = gap <= 5 && lane <= .15f;
        }
    }
    h.near_front = front ? h.near_front + t.dt : 0;
    h.near_behind = behind ? h.near_behind + t.dt : 0;
    h.near_wide = wide ? h.near_wide + t.dt : 0;
}
FN void separate(Point a, Point &b, State &h) {
    constexpr float sep = float(.4 / 18.);
    if (fabsf(a.pos - b.pos) < .4f && fabsf(a.lane - b.lane) < sep) {
        b.lane = h.lane = a.lane + sep;
        h.force = true;
    }
}
template <int N> FN void overlap(Race &r, State *all) {
    // Lane sorting is stable on *integer* keys. Most ticks are already
    // ordered. Keep the sequential adjustment of overlapping runners.
    bool sorted = true;
    for (int j = 1; j < N; j++)
        sorted &= int(r.live[j - 1].lane) <= int(r.live[j].lane);
    if (sorted) {
        all[0].force = false;
        for (int j = 1; j < N; ++j)
            separate(r.live[j - 1], r.live[j], all[j]);
        return;
    }
    int order[12];
    for (int j = 0; j < N; j++) {
        int m = j;
        while (m > 0 && int(r.live[order[m - 1]].lane) > int(r.live[j].lane)) {
            order[m] = order[m - 1];
            m--;
        }
        order[m] = j;
    }
    all[order[0]].force = false;
    for (int k = 1; k < N; k++) {
        int j = order[k];
        separate(r.live[order[k - 1]], r.live[j], all[j]);
    }
}
template <int N> FN void spot_update(const Track &t, const Start &src, Race &r, State *all) {
    // Once the last Front Runner has passed the entry window or
    // participated, a new contest is impossible. Let active ones finish.
    if (r.spots_closed)
        return;
    double section = double(t.distance) / 24.;
    bool cutoff = false;
    bool possible = false;
    for (int i = 0; i < N; i++) {
        auto &h = all[i];
        h.cutoff |= h.spot == 1 && h.spot_rem < 0 && double(h.position) >= section * 8.;
        cutoff |= h.cutoff;
        possible |= h.spot == 1 || (r.style[i] == 1 && !h.spot && double(h.position) < section * 6.);
    }
    if (!possible) {
        r.spots_closed = true;
        return;
    }
    for (int i = 0; i < N; i++) {
        int strategy = r.strategy[i];
        if (r.style[i] != 1)
            continue;
        auto &h = all[i];
        if (h.delay > 0)
            continue;
        if (h.spot == 1) {
            bool nearby = false;
            if (!cutoff && h.spot_rem < 0)
                for (int j = 0; j < N; j++) {
                    if (i != j && r.strategy[j] == strategy && all[j].spot &&
                        fabs(double(h.position) - all[j].position) <= 5. &&
                        fabs(double(h.lane) - all[j].lane) < .416) {
                        nearby = true;
                        break;
                    }
                }
            if (!nearby)
                h.spot = 2;
        } else if (!h.spot && all[r.order[0]].position >= 150) {
            int front = -1;
            for (int j = 0; j < N; j++) {
                int k = r.order[j];
                if (strategy != 5 && r.strategy[k] == 5)
                    continue;
                if (strategy == r.strategy[k])
                    front = k;
                break;
            }
            if (front < 0)
                continue;
            bool used = false;
            for (int j = 0; j < N; j++)
                used |= r.strategy[j] == strategy && all[j].spot;
            if (used)
                continue;
            int participants = 0;
            bool early = false, partner = false;
            for (int j = 0; j < N; j++) {
                if (r.strategy[j] != strategy)
                    continue;
                const auto &b = all[j];
                bool before = b.position < section * 6.;
                if ((front == j || before) && double(all[front].position) - b.position <= 3.75 &&
                    fabs(double(all[front].lane) - b.lane) <= .165) {
                    participants |= bit(j);
                    partner |= j != front;
                    early |= before;
                }
            }
            if (partner && early)
                for (int j = 0; j < N; j++)
                    if (participants & bit(j)) {
                        all[j].spot = 1;
                        all[j].spot_rem = -src.entry[j].spot_time;
                    }
        }
    }
}
template <int N> FN void proximity(const Track &t, const Race &r, State &h, int i) {
    if (h.duel)
        return;
    auto p = r.before[i];
    bool straight = t.corners && p.pos >= t.final_straight && p.pos < t.straight_end;
    for (int j = 0; j < N; j++) {
        auto b = r.before[j];
        bool other = t.corners && b.pos >= t.final_straight && b.pos < t.straight_end;
        float &v = h.duel_proximity[j];
        bool near =
            i != j && (straight || other) && fabsf(p.pos - b.pos) <= 3 && fabsf(p.lane - b.lane) <= .25f;
        v = near ? (v < 0 ? 0 : v + t.dt) : -1;
    }
}
template <int N> FN void duel_start(const Track &t, const Start &src, const Race &r, State *all, int i) {
    auto &h = all[i];
    auto p = r.before[i];
    if (h.duel || h.delay > 0 || !t.corners ||
        !(p.pos >= t.final_straight && p.pos < t.straight_end || h.was_crossed ||
          (p.pos >= t.distance && h.final_turn && !h.corner)))
        return;
    if (double(h.hp) / src.entry[i].max_hp < .15)
        return;
    int best = -1;
    for (int j = 0; j < N; j++) {
        if (h.duel_proximity[j] < 2 || (best != -1 && h.duel_proximity[j] <= h.duel_proximity[best]))
            continue;
        if (r.rank[i] > (N + 1) / 2 && r.rank[j] > (N + 1) / 2)
            continue;
        if (fabs(double(p.speed) - r.before[j].speed) > .6000000238418579)
            continue;
        if (double(all[j].hp) / src.entry[j].max_hp < .15)
            continue;
        best = j;
    }
    if (best < 0 || all[best].duel == 2)
        return;
    auto &peer = all[best];
    if (peer.group < 0)
        peer.group = i < best ? i : best;
    h.group = peer.group;
    peer.duel = h.duel = 1;
}
template <int N> FN void duel_end(const Start &src, const Race &r, State *all, int i) {
    auto &h = all[i];
    if (h.duel != 1)
        return;
    if (double(h.hp) / src.entry[i].max_hp >= .05) {
        for (int j = 0; j < N; j++)
            if (i != j && all[j].group == h.group && fabs(double(all[j].position) - h.position) <= 5.)
                return;
    }
    h.duel = 2;
}
} // namespace checkout
