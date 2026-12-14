// Per-tick field state, blockers, passing targets and lane movement.
#pragma once
#include "state.h"
#include <cfloat>
#include <cmath>
#ifndef __CUDA_ARCH__
#include <immintrin.h>
#include <intrin.h>
#endif
#if defined(__CUDACC__)
#define FN __host__ __device__ __forceinline__
#define SLOW __host__ __device__ __noinline__
#else
#define FN __forceinline
#define SLOW __declspec(noinline)
#endif
namespace checkout {
FN float lo(float a, float b) { return a < b ? a : b; }
FN float hi(float a, float b) { return a > b ? a : b; }
FN float clip(float x, float l, float r) { return lo(hi(x, l), r); }
FN bool approx(float a, float b) {
    return fabsf(a - b) < hi(1e-6f * hi(fabsf(a), fabsf(b)), 1.1210387714598537e-44f);
}
FN int style(int x) { return x == 5 ? 1 : x; }
FN int bit(int i) { return 1 << i; }
FN unsigned next_bit(unsigned &v) {
#ifdef __CUDA_ARCH__
    int i = __ffs(v) - 1;
#else
    unsigned long i;
    _BitScanForward(&i, v);
#endif
    v &= v - 1;
    return unsigned(i);
}

struct Point {
    float pos, lane, speed, target;
};
struct Race {
    bool spots_closed;
    // Passing follows chains of close runners to either side. The low
    // and high halves hold candidates on the inside and outside, using
    // the same pre-move coordinates as the blocker and visibility checks.
    unsigned edges[12];
    unsigned blockers, previous_recoveries, pending_recoveries;
    int has_priority, pos, pm, pm_section, pm_count, handed, fronts;
    int failed, heals, history[12], new_heals, new_history[12];
    int order[12], prev[12], rank[12], highest[12], style[12], strategy[12];
    Point before[12], live[12];
    float minimum[12];
    float time;
    FN double sample(const Start &src) {
        if (pos >= int(sizeof(src.randoms) / sizeof(src.randoms[0]))) {
            failed = 1;
            return 0.;
        }
        return src.randoms[pos++] * (1. / 2147483647.);
    }
    FN int integer(const Start &src, int n) { return int(sample(src) * double(n)); }
    FN float real(const Start &src, float left, float right) {
        return clip(float(sample(src)) * fabsf(right - left) + left, left, right);
    }
};
struct State {
    float position, lane, speed, observed, target, lane_target, lat_speed, delay, x, z, hp;
    float width, extra, passing, slope, slope_end;
    int next_slope, next_width, turn, corner, final_turn, section, phase;
    int targets, target_count, target_order[12];
    float move_time;
    int move_dir;
    bool force, move, dash, finished, empty;
    float after;
    float cooldown, interval, pace, pace_end, exit_gap;
    int mode;
    bool pace_rush, downhill, used_rush;
    int rushing;
    float down_rem, rush_rem, rush_check, rush_forced;
    int spot, duel, group;
    float spot_rem;
    bool cutoff;
    float duel_proximity[12];
    bool crossed, was_crossed;
    bool pending, spurt;
    int spurt_count, spurt_result;
    float spurt_at, spurt_speed;
    double blocked_front, blocked_side, near_front, near_behind, near_wide;
    int counts[3], heals;
    float accel;
    int overtake;
    float vision, fixed_goal;
    int preference;
    int naccel, ntarget, nlane;
    float modify_accel[12], modify_target[16], modify_lane[4];
    float natural, ordinary, one_frame, speeds[16];
    int nspeed;
    float pending_hp;
    FN float with_speed(float t) const {
        for (int j = 0; j < nspeed; j++)
            t += speeds[j];
        return t;
    }
    FN bool has_speed() const {
        float t = 0;
        for (int j = 0; j < ntarget; j++)
            t += modify_target[j];
        return ordinary > 0 || t > 0 || spot == 1 || duel == 1;
    }
};
struct Side {
    int front, inner;
    bool can_in, can_out, force_in, side;
    float inside, outside, nearest;
    unsigned visible;
    int near_count;
    FN bool reaches(float gap) const {
        return gap == 0 || (gap > 0 ? can_out && gap <= outside : can_in && -gap <= inside);
    }
};
#ifndef __CUDACC__
#include "neighbors.h"
#else
template <int N> FN Side collect(const Track &t, Race &race, const State &h, int i) {
    float lane = h.lane, pos = h.position;
    Side s = {-1, -1, lane > 0.0001f, lane < h.width, false, false, lane, h.width - lane, FLT_MAX, 0, 0};
    unsigned edges = 0;
    for (int j = 0; j < N; j++) {
        if (i == j)
            continue;
        const auto &b = race.before[j];
        float gap = b.pos - pos, offset = b.lane - lane;
        float distance = fabsf(gap), width = fabsf(offset);
        if (gap >= 0 && gap <= 3 && width > 0 && width < .1111111119389534f)
            edges |= bit(j + (offset > 0 ? 16 : 0));
        // This is only a rejection filter. A float subtraction can round
        // to a threshold from outside. The full predicate rechecks survivors
        // with the original double subtraction before any activation.
        s.near_count += distance <= 3.f && width <= .16666f;
        if (gap >= 0 && gap <= h.vision && h.vision > 0 && width <= .375f) {
            float ratio = gap / h.vision;
            float limit = float((double(ratio) * .6388888955116272f + .1111111119389534f) * .5);
            if (width <= limit)
                s.visible |= bit(j);
        }
        if (gap > 0 && gap < t.front_distance && gap < s.nearest) {
            float narrowing = (gap / t.front_distance) * .6f;
            if (width <= float((1. - double(narrowing)) * t.front_lane)) {
                s.front = j;
                s.nearest = gap;
            }
        }
        if (distance < t.side_distance) {
            if (offset < 0) {
                s.inside = lo(s.inside, width);
                if (width < t.side_lane) {
                    s.can_in = false;
                    s.inner = j;
                }
            } else if (offset > 0) {
                s.outside = lo(s.outside, width);
                if (width < t.side_lane)
                    s.can_out = false;
            }
            s.side |= b.pos < t.distance && width < t.side_lane && width > 0;
        }
    }
    race.edges[i] = edges;
    s.force_in = t.empty_in && h.phase == 0 && lane >= t.force_in_threshold && s.inner != -1;
    return s;
}
#endif
FN bool eligible(const Race &race, const State &h, int i, int j, int front) {
    float target = race.live[i].target;
    auto b = race.before[j];
    float gap = b.pos - h.position, speed = h.observed - b.speed;
    if (gap < -1.f)
        return false;
    if (front == j)
        return race.live[j].speed < target;
    if (gap < 1 || gap > 20 || speed <= 0 || gap / speed > 15)
        return false;
    bool slow = race.live[j].speed < target, lower = race.live[j].target < target;
    // An already moved runner uses its new speed, but blocking is
    // defined on the common snapshot before any runner moves.
    return (race.blockers & bit(j)) ? slow : lower;
}
template <int N> FN void update_targets(const Track &t, const Race &race, State &h, int i, const Side &s) {
    unsigned candidates = s.visible | h.targets;
    int keep = 0;
    while (candidates) {
        int j = next_bit(candidates);
        if (eligible(race, h, i, j, s.front))
            keep |= bit(j);
    }
    int n = 0;
    if (h.targets != keep) {
        for (int k = 0; k < h.target_count; k++) {
            int j = h.target_order[k];
            if (keep & bit(j))
                h.target_order[n++] = j;
        }
        unsigned added = keep & ~h.targets;
        while (added)
            h.target_order[n++] = next_bit(added);
    } else
        n = h.target_count;
    if (s.front != -1 && !(keep & bit(s.front))) {
        keep |= bit(s.front);
        h.target_order[n++] = s.front;
    }
    h.targets = keep;
    h.target_count = n;
    if (keep)
        h.passing = t.lane_cooldown;
    else if (h.passing > 0 && (h.passing -= t.dt) <= 0)
        h.force = true;
}
struct Routes {
    float target, score, origin, direction;
    FN bool fits(const State &h, const Side &s, float side, float cand) const {
        float in = s.inside < h.lane ? hi(s.inside - side, 0.f) : s.inside;
        float out = s.outside < h.width - h.lane ? hi(s.outside - side, 0.f) : s.outside;
        return cand < h.lane ? h.lane - cand <= in : cand - h.lane <= out;
    }
    FN void check(const State &h, const Race &race, const Side &s, float side, float cand, float end,
                  float pos, float dir) {
        constexpr float C = .04444444924592972f, L = .0555555559694767f;
        if (cand < 0 || cand > h.width || !s.reaches(cand - h.lane))
            return;
        float gap = h.lane - cand;
        float w = gap <= 0 ? 1.f : h.phase == 0 ? 100.f : h.phase >= 2 ? 1.15f : 1.f;
        float skill = (h.preference == 1 && gap > 0) || (h.preference == 2 && gap < 0) ? 1.5f : 1.f;
        float value = fabsf(gap * w * skill);
        if (!(value < score ||
              (value == score && pos > origin && -gap * dir > 0 && (target - h.lane) * direction > 0 &&
               fits(h, s, side, cand) && !fits(h, s, side, target))))
            return;
        bool shifted = dir == 0 && h.lane != cand;
        float left = shifted ? float(double(h.lane) - C - L) : cand - C;
        float right = shifted ? float(double(h.lane) + C - L) : cand + C;
        unsigned mask = s.visible;
        while (mask) {
            const Point p = race.live[next_bit(mask)];
            if (p.pos >= h.position && p.pos <= end && p.lane >= left && p.lane <= right)
                return;
        }
        target = cand;
        score = value;
        origin = pos;
        direction = dir;
    }
};
template <int N> SLOW float passing(const Track &t, const Race &race, const State &h, int i, const Side &s) {
    float lane = h.lane;
    Routes route = {lane, FLT_MAX, -FLT_MAX, 0.f};
    float nearest = FLT_MAX;
    for (int k = 0; k < h.target_count; ++k) {
        int j = h.target_order[k];
        nearest = lo(nearest, race.live[j].pos);
        for (int dir = -1; dir <= 1; dir += 2) {
            int edge = j;
            for (;;) {
                float last = race.live[edge].lane;
                int next = -1;
                // Preserve the live lane tie break, excluding the passing
                // runner even when it would qualify in the snapshot.
                unsigned adj = (race.edges[edge] >> (dir > 0 ? 16 : 0)) & (65535u ^ bit(i));
                while (adj) {
                    int m = next_bit(adj);
                    if (dir * (race.live[m].lane - last) > 0) {
                        last = race.live[m].lane;
                        next = m;
                    }
                }
                if (next == -1)
                    break;
                edge = next;
            }
            auto p = race.live[edge];
            route.check(h, race, s, t.side_lane, p.lane + dir * .055555559694767f, p.pos + .5f,
                        race.before[j].pos, float(dir));
        }
    }
    float straight = h.phase < 2 && s.can_in && lane > .0555555559694767f ? lane - .0555555559694767f : lane;
    route.check(h, race, s, t.side_lane, straight, nearest + 3, -FLT_MAX, 0);
    float extra = h.extra >= 0 ? h.extra : h.fixed_goal;
    if (route.target >= lane && extra > route.target && s.reaches(extra - lane))
        return extra;
    return route.target;
}
template <int N>
FN float lane_choice(const Track &t, const Start &src, Race &race, State &h, int i, const Side &s) {
    float lane = h.lane, delta = h.lane_target - lane;
    if (!h.force && !h.targets && fabsf(delta) >= 1.f / 36 && (delta > 0 ? s.can_out : s.can_in))
        return h.lane_target;
    h.force = false;
    if (h.extra < 0 && h.position >= t.final_corner)
        h.extra = clip(clip(lane / t.outward_normalize, 0, 1) * t.outward_coeff +
                           race.real(src, 0, t.outward_random),
                       0, h.width);
    if ((h.targets || h.passing > 0) &&
        (h.phase >= 2 || h.position < t.first_move - 200.f || h.position > t.first_move))
        return passing<N>(t, race, h, i, s);
    if (h.fixed_goal != 0) {
        if (h.fixed_goal > lane && s.can_out)
            return lo(h.fixed_goal, lane + .05f);
        if (h.fixed_goal < lane && s.can_in)
            return hi(h.fixed_goal, lane - .05f);
        return lane;
    }
    if (h.hp <= 0)
        return lane;
    if (h.mode == 4)
        return .18f;
    if (h.extra >= 0)
        return h.extra > lane && s.can_out ? lo(lane + .05f, h.extra) : lane;
    if (h.phase < 2 && s.can_in)
        return lane - .05f;
    if (h.phase == 1 && s.inner >= 0 && lane - race.before[s.inner].lane < t.side_lane - 1.f / 72)
        return lo(lane + .05f, race.live[s.inner].lane + t.side_lane);
    return lane;
}
FN bool move_lane(const Track &t, const Entry &e, const Race &race, State &h, int i, const Side &s) {
    float goal = h.lane_target = clip(h.lane_target, 0, h.width), lane = h.lane;
    if (approx(goal, lane)) {
        h.move_time = 0;
        return false;
    }
    bool same = h.move_dir == (goal >= lane);
    h.move_dir = goal >= lane;
    float speed;
    if (h.after >= 1.f)
        speed = goal < lane ? -t.dt : t.dt;
    else {
        double factor = h.phase >= 2                 ? 1. + double(race.rank[i] - 1) * .01f
                        : h.position <= t.first_move ? 1. + double(lane / h.width) * .05f
                                                     : 1.;
        float rate = float(double(e.lane_speed) * factor);
        double acceleration = double(1.5f) * .02f * t.dt;
        h.lat_speed = hi(0, h.lat_speed < rate ? lo(float(h.lat_speed + acceleration), rate)
                                               : hi(float(h.lat_speed - acceleration), rate));
        speed = h.lat_speed;
        for (int j = 0; j < h.nlane; j++)
            speed += h.modify_lane[j];
        speed = clip(speed, 0, .6f);
        if (approx(speed, 0))
            return false;
        if (goal < lane)
            speed = float(-double(speed) * (1. + lane));
    }
    float next = float(double(lane) + double(t.dt) * speed);
    next = clip(goal < lane ? hi(next, goal) : lo(next, goal), 0, h.width);
    if ((next < lane && !s.can_in) || (next > lane && !s.can_out))
        return false;
    h.lane = next;
    if (same)
        h.move_time += t.dt;
    if (approx(next, goal))
        h.lat_speed = 0;
    return next != lane;
}
} // namespace checkout
