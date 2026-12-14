// One thread evaluates one whole field. Maintain the retail tick and draw order.
#pragma once
#include "skills.h"

namespace checkout {
template <int N> FN void simulate(const Track &t, const Start &src, Outcome &out, int limit = 6010) {
    Race r = {};
    r.pending_recoveries = src.starting_recoveries;
    State all[N] = {};
    History past[N] = {};
    Effects effects[N] = {};
    Conserve cp[N] = {};
    Side sides[N];
    int focal = src.focal;
    out = {};
    for (int i = 0; i < N; i++) {
        r.has_priority |= int(src.entry[i].priority != 0);
        init_runner<N>(t, src, r, all[i], i);
        effects[i].init(src.entry[i]);
        effects[i].load(all[i], r);
        for (int j = src.entry[i].begin; j < src.entry[i].end; j++) {
            int v = src.detail[j].formula;
            effects[i].filter.setup(j - src.entry[i].begin, src, src.detail[j]);
            if (v >= 0)
                for (int k = v & 65535; k < (v >> 16); k++) {
                    if (src.term[k].kind == P_is_activate_any_skill) {
                        past[i].observed |= 1u << (j - src.entry[i].begin);
                    }
                }
        }
        if (r.strategy[i] == 1)
            r.fronts++;
        if (r.style[i] < r.style[r.pm])
            r.pm = i;
    }
    sort_field<N>(r);
    int remaining = N;
    float rush_score = 1;
    int phase_score = 0;
#ifdef __CUDA_ARCH__
    // Cohorts may begin with only a subset of a warp (some races
    // declined export). Every member votes until the whole cohort finishes.
    const unsigned lanes = __activemask();
    for (int tick = 0; tick < limit; tick++) {
        bool live = remaining != 0 && r.time < 400 && !r.failed;
        unsigned racing = __ballot_sync(lanes, live);
        if (!racing)
            break;
        if (!live)
            continue;
#else
    for (int tick = 0; tick < limit && remaining && r.time < 400 && !r.failed; tick++) {
#endif
        bool lead = true;
        for (int j = 0; j < N; j++) {
            if (r.style[j] == r.style[focal] && r.rank[j] < r.rank[focal])
                lead = false;
            r.before[j] = r.live[j];
        }
#ifndef __CUDACC__
        Neighbors nb;
        nb.init<N>(r);
#endif
        r.time += t.dt;
        bool late = r.before[r.order[0]].pos >= t.final_straight && t.corners;
        for (int i = 0; i < N; i++) {
            auto &h = all[i];
            h.was_crossed = h.crossed;
            if (late)
                proximity<N>(t, r, h, i);
            course_events(t, h, tick > 0);
#ifndef __CUDACC__
            sides[i] = nb.collect<N>(t, h, i, effects[i].filter.near3 != 0, r.edges[i]);
#else
            sides[i] = collect<N>(t, r, h, i);
#endif
            if (h.finished)
                h.after += t.dt;
            if (h.spot == 1)
                h.spot_rem += t.dt;
            if (cp[i].remaining > 0)
                cp[i].remaining -= t.dt;
            effects[i].tick(h, r, src, t.dt, i, t.distance / 1000.f);
            if (h.final_turn && h.position >= t.final_straight)
                past[i].straight++;
        }
#ifdef __CUDA_ARCH__
        __syncwarp(racing);
#endif
        skills<N>(t, src, r, all, past, effects, sides, out);
        r.blockers = 0;
        for (int i = 0; i < N; i++) {
            auto &h = all[i];
            r.live[i].target = h.with_speed(h.target);
            if (sides[i].front >= 0)
                r.blockers |= bit(i);
            h.blocked_front = sides[i].front >= 0 ? h.blocked_front + t.dt : 0.;
            h.blocked_side = sides[i].side ? h.blocked_side + t.dt : 0.;
        }
        for (int i = 0; i < N; i++) {
            auto &h = all[i];
            auto &a = past[i];
            movement<N>(t, src, r, h, cp[i], i, sides[i]);
            if (!(h.position >= 0.f)) {
                r.failed = 3;
            }
            if (h.crossed) {
                float frac = clip((h.position - t.distance) / (h.position - r.before[i].pos), 0, 1);
                out.finish[i] = float(double(r.time) - double(frac) * t.dt);
                remaining--;
            }
            if (src.entry[i].observers & 2) {
                bool targeted = false;
                for (int j = 0; j < N; ++j)
                    targeted |= r.rank[j] > r.rank[i] && (all[j].targets & bit(i));
                a.target_time = targeted ? a.target_time + t.dt : 0.f;
                a.no_up = h.targets ? a.no_up + t.dt : 0.f;
                a.no_down = h.targets ? a.no_down + t.dt : 0.f;
            }
        }
#ifdef __CUDA_ARCH__
        __syncwarp(racing);
#endif
        overlap<N>(r, all);
        if (late)
            for (int i = 0; i < N; i++)
                duel_start<N>(t, src, r, all, i);
        if (r.live[r.order[0]].pos >= 150.f)
            spot_update<N>(t, src, r, all);
        for (int i = 0; i < N; i++) {
            auto &h = all[i];
            if (h.delay > 0)
                continue;
            if (src.entry[i].observers & 1)
                update_near<N>(t, r, h, i);
            if (late)
                duel_end<N>(src, r, all, i);
        }
        for (int i = 0; i < N; i++)
            if (r.time >= 5 && (src.entry[i].observers & 4)) {
                auto &a = past[i];
                int rank = r.rank[i];
                if (!a.best || rank < a.best)
                    a.best = rank;
                if (rank > a.worst)
                    a.worst = rank;
            }
        update_rank<N>(t, r, all, past);
        // One shared checkpoint, after 150 retail updates (~10 seconds).
        if (tick == 149)
            for (int i = 0; i < N; i++)
                out.early[i] = r.rank[i];
        const auto &f = all[focal];
        if (f.rushing && (rush_score -= t.dt) <= 0) {
            rush_score = 1;
            out.penalty++;
        }
        if (phase_score != f.phase) {
            if (lead)
                out.phases |= bit(f.phase);
            phase_score = f.phase;
        }
        if (f.spurt_count == 1)
            out.spurt = f.spurt_result == 1;

        out.ticks = tick + 1;
    }
    // The condition evaluator already maintains one bit per fired
    // detail. Copy once, without per-tick logging or additional RNG.
    for (int i = 0; i < N; i++)
        out.used[i] = past[i].used;
    out.draws = r.pos;
    out.failed = r.failed;
    out.empty = all[focal].empty;
    out.rush = all[focal].used_rush;
}
} // namespace checkout
