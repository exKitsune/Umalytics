// Retail movement, finish geometry, stamina drain and last-spurt planning.
#pragma once
#include "pace.h"

namespace checkout {
// Original float32 expression boundaries matter even on straight sections.
FN void advance(const Track &t, State &h, float movement) {
    float distance = h.position, length = t.distance;
    int base = 0;
    if (distance > length) {
        distance = fmodf(distance - length, t.overrun);
        length = t.overrun;
        base = 1001;
    }
    float sample = float(double(distance) / length * 1000.);
    if (!(sample >= 0 && sample <= 1001)) {
        h.position = -1.f;
        return;
    }
    int n = int(sample);
    n = n > 1000 ? 1000 : n;
    float u = sample - n;
    const Segment &s = t.segment[base + n];
    float x = float(s.x + s.dx * u), z = float(s.z + s.dz * u);
    float a = s.q[0], b = s.q[1], c = s.q[2], d = s.q[3];
    if (n != 1000) {
        a += s.delta[0] * u;
        b += s.delta[1] * u;
        c += s.delta[2] * u;
        d += s.delta[3] * u;
        float norm = float(sqrt(double(a * a + b * b + c * c + d * d)));
        a /= norm;
        b /= norm;
        c /= norm;
        d /= norm;
    }
    float ax = t.rotation[0], ay = t.rotation[1], az = t.rotation[2], aw = t.rotation[3];
    float qx = d * ax + a * aw + b * az - c * ay;
    float qy = d * ay + b * aw + c * ax - a * az;
    float qz = d * az + c * aw + a * ay - b * ax;
    float qw = d * aw - a * ax - b * ay - c * az;
    float y2 = qy * 2, z2 = qz * 2;
    double offset = h.lane * 11.25f;
    x += float((1. - (double(qy * y2) + double(qz * z2))) * offset);
    z += float((double(qx * z2) - double(qw * y2)) * offset);
    double dx = x - h.x, dz = z - h.z;
    h.x = x;
    h.z = z;
    double squared = dx * dx + dz * dz;
    float allowed = movement * t.scale;
    if (squared > double(allowed) * allowed) {
        float world = float(sqrt(squared));
        if (world > allowed)
            movement = float(double(movement) * (double(allowed) / world));
    }
    h.position += movement;
}
FN float drain(const Track &t, const Entry &e, float speed, float rate, bool late) {
    float gap = (speed - t.course_speed) + t.hp_drain[0];
    float cost = float(double(gap * gap / t.hp_drain[1]) * t.hp_drain[2] * rate * float(e.ground));
    return late ? cost * e.guts_factor : cost;
}
struct Plan {
    float start, speed, time;
};
FN bool less_time(const Plan &a, const Plan &b) { return (a.time - b.time) * 10000 <= -1.f; }
FN void swap_plan(Plan &a, Plan &b) {
    Plan c = a;
    a = b;
    b = c;
}
FN void order_plan(Plan &a, Plan &b) {
    if (less_time(b, a))
        swap_plan(a, b);
}
// The worker falls back to the full reference when the compact domain is
// exceeded, including the comparison-sort depth limit.
SLOW void sort_plans(Race &r, Plan *p, int n) {
    int depth = 0;
    for (int i = n; i; i >>= 1)
        depth += 2;
    int stack[16][3], pending = 0, l = 0, b = n - 1;
    for (;;) {
        int size = b - l + 1;
        if (size <= 16) {
            if (size == 2)
                order_plan(p[l], p[b]);
            else if (size == 3) {
                order_plan(p[l], p[b - 1]);
                order_plan(p[l], p[b]);
                order_plan(p[b - 1], p[b]);
            } else
                for (int j = l + 1; j <= b; j++) {
                    Plan v = p[j];
                    int k = j;
                    while (k > l && less_time(v, p[k - 1])) {
                        p[k] = p[k - 1];
                        k--;
                    }
                    p[k] = v;
                }
            if (!pending)
                return;
            --pending;
            l = stack[pending][0];
            b = stack[pending][1];
            depth = stack[pending][2];
            continue;
        }
        if (depth <= 0 || pending == 16) {
            r.failed = 2;
            return;
        }
        --depth;
        int mid = (l + b) / 2;
        order_plan(p[l], p[mid]);
        order_plan(p[l], p[b]);
        order_plan(p[mid], p[b]);
        Plan pivot = p[mid];
        swap_plan(p[mid], p[b - 1]);
        int i = l, j = b - 1;
        for (;;) {
            while (i < b - 1 && less_time(p[++i], pivot)) {
            }
            while (j > l && less_time(pivot, p[--j])) {
            }
            if (i >= j)
                break;
            swap_plan(p[i], p[j]);
        }
        swap_plan(p[i], p[b - 1]);
        stack[pending][0] = l;
        stack[pending][1] = i - 1;
        stack[pending][2] = depth;
        ++pending;
        l = i + 1;
    }
}
SLOW int choose_plan(const Track &t, const Start &src, Race &r, const Entry &e, State &h, float &at,
                     float &speed) {
    float base = e.base_target[2], remaining = hi(0, t.distance - h.position - 60.f);
    float base_cost = drain(t, e, base, t.hp_rates[0], true);
    speed = e.top_speed;
    at = t.distance;
    if (h.hp < (remaining / base) * base_cost)
        return 4;
    if (h.hp >= float(double(remaining) / speed * drain(t, e, speed, t.hp_rates[0], true))) {
        at = h.position;
        return 1;
    }
    int m = 0;
    Plan choices[101];
    for (int step = 0, tries = 0; step < 101 && tries < 101;) {
        float cost = drain(t, e, speed, t.hp_rates[0], true);
        for (float sprint = remaining; sprint > 0; sprint -= 30.f) {
            float slow = (remaining - sprint) / base, fast = sprint / speed;
            float start = t.distance - 60.f - sprint;
            if (double(h.hp) >= double(slow * base_cost) + double(fast) * cost &&
                start < t.distance - 100.f) {
                choices[m++] = {start, speed, slow + fast};
                break;
            }
        }
        if (m)
            ++tries;
        else
            ++step;
        speed -= .1f;
        if (speed <= lo(base, e.top_speed))
            break;
    }
    if (m == 0) {
        speed = e.top_speed;
        return 8;
    }
    sort_plans(r, choices, m);
    for (int i = 0; i < m; i++) {
        at = hi(h.position, choices[i].start);
        speed = choices[i].speed;
        if (r.integer(src, 100) < 15.f + .05f * e.wit)
            break;
    }
    return 2;
}
FN void spurt(const Track &t, const Start &src, Race &r, State &h, const Entry &e, Conserve &cp) {
    if (h.phase < 2)
        return;
    if (!h.spurt_count || h.pending) {
        float at, speed;
        int result = choose_plan(t, src, r, e, h, at, speed);
        if (!h.spurt_count || result <= 2) {
            h.spurt_result = result;
            h.spurt_speed = speed;
            if (!h.spurt_count || h.spurt_at < 0)
                h.spurt_at = result <= 2 ? at : -1;
        }
        ++h.spurt_count;
        h.pending = false;
    }
    if (!h.spurt && h.spurt_at > 0 && h.position >= h.spurt_at) {
        h.spurt = true;
        cp.release(t, e);
    }
}
FN void course_events(const Track &t, State &h, bool ready) {
    float p = h.position;
    while (h.next_width < t.widths && p >= t.width[h.next_width].start)
        h.width = t.width[h.next_width++].limit;
    if (!ready)
        return;
    while (h.turn < t.corners && p >= t.corner[h.turn].start)
        h.turn++;
    if (h.turn) {
        auto c = t.corner[h.turn - 1];
        h.corner = (p < c.end || (!c.clear && p == c.end)) ? c.id : 0;
        h.final_turn = c.final_turn;
    }
    while (h.next_slope < t.slopes && p >= t.slope[h.next_slope].start) {
        float v = t.slope[h.next_slope++].value;
        h.slope = 0;
        for (int k = 0; k < t.slopes; k++) {
            auto s = t.slope[k];
            if ((s.value >= 0) == (v >= 0) && p >= s.start && p <= s.end) {
                h.slope = v;
                h.slope_end = s.end;
                break;
            }
        }
    }
    if (p > h.slope_end)
        h.slope = 0;
}
FN void set_target(const Track &t, const Entry &e, State &h, const Side &side, float minimum) {
    if (h.finished)
        return;
    int section = int(double(h.position) / (t.distance / 24.f));
    if (section > 23)
        section = 23;
    float base = h.spurt ? h.spurt_speed : e.base_target[section < 4 ? 0 : section < 16 ? 1 : 2];
    float bonus = h.spurt ? 0.f : e.sections[section];
    float target = (base + bonus) * h.pace + (side.force_in ? e.force_in : 0.f);
    for (int j = 0; j < h.ntarget; j++)
        target += h.modify_target[j];
    if (h.nlane && h.move)
        target += e.lane_bonus;
    float slope = float(double(h.slope) / 10000.);
    if (slope > 0)
        target += float(-double(slope) * (double(t.gradient[0]) / e.power));
    else if (slope < 0 && h.downhill)
        target += float(double(t.gradient[1]) - double(slope) / t.gradient[2]);
    if (h.spot == 1 && h.spot_rem < 0)
        target += e.spot_add;
    if (h.duel == 1)
        target += e.duel_add;
    h.target = clip(h.hp > 0 ? target : minimum, 13.f, 30.f);
}
FN float acceleration(const Track &t, const Entry &e, const State &h, float current, const Conserve &cp) {
    if (h.finished)
        return current > h.target ? -4.f : current < h.target ? 1.f : 0.f;
    if (h.hp <= 0)
        return -1.2f;
    if (current > h.target)
        return h.mode == 4 ? -.5f : h.phase == 0 ? -1.2f : h.phase == 1 ? -.8f : -1.f;
    if (current == h.target)
        return 0;
    float value = e.accel[h.phase < 2 ? h.phase : 2][h.slope > 0];
    for (int j = 0; j < h.naccel; j++)
        value += h.modify_accel[j];
    if (h.duel == 1)
        value += e.duel_accel;
    if (cp.remaining > 0)
        value += cp.modifier;
    if (h.dash)
        value += 24.f;
    return hi(0, value);
}
FN void spend(const Track &t, const Entry &e, State &h, bool spot) {
    if (h.finished)
        return;
    int k = spot ? (h.rushing ? 5 : 3) + int(e.strategy == 5) : h.rushing ? 2 : h.mode == 4 ? 1 : 0;
    float rate = t.hp_rates[k];
    if (h.downhill)
        rate *= t.hp_rates[7];
    float loss = h.dash ? float(20. * rate * e.ground) : drain(t, e, h.speed, rate, h.phase >= 2);
    h.hp = hi(0, h.hp - loss * t.dt);
    h.empty |= h.hp <= 0;
}
template <int N>
FN void movement(const Track &t, const Start &src, Race &r, State &h, Conserve &cp, int i, const Side &side) {
    const Entry &e = src.entry[i];
    if (h.pending_hp != 0) {
        if (h.pending_hp > 0 && h.phase >= 2)
            h.pending = true;
        h.hp = clip(h.hp + h.pending_hp, 0, e.max_hp);
        h.pending_hp = 0;
    }
    float minimum = h.finished ? 5.f : h.dash ? 3.f : e.minimum;
    if (!h.dash && !h.finished && side.front >= 0)
        minimum = lo(minimum, r.minimum[side.front]);
    r.minimum[i] = minimum;
    float lag = h.delay;
    if (lag > 0) {
        lag -= t.dt;
        h.delay = hi(0, lag);
        if (lag > 0)
            return;
    }
    if (!h.finished)
        keep<N>(t, src, r, h, e, i);
    update_targets<N>(t, r, h, i, side);
    bool was_rushing = h.rushing != 0;
    bool spot = h.spot == 1 && h.spot_rem < 0;
    if (!h.finished) {
        rush(t, src, r, h, e);
        cp.advance(t, e, h, was_rushing, spot);
    }
    if (t.empty_in && h.after < 1)
        h.lane_target = lane_choice<N>(t, src, r, h, i, side);
    spurt(t, src, r, h, e, cp);
    downhill(t, src, r, h, e);
    set_target(t, e, h, side, minimum);
    float cap = 30.f;
    if (side.front >= 0) {
        float ratio = clip(side.nearest / t.blocking[0], 0, 1);
        float rate = float(double(t.blocking[1]) + double(ratio) * (double(t.blocking[2]) - t.blocking[1]));
        cap = hi(minimum, r.live[side.front].speed * rate);
    }
    h.move = move_lane(t, e, r, h, i, side);
    float current = h.speed + h.one_frame;
    h.accel = acceleration(t, e, h, current, cp);
    float speed = current + h.accel * t.dt;
    speed = current <= h.target ? lo(speed, h.target) : hi(speed, h.target);
    if (h.dash)
        speed = lo(speed, t.dash_limit);
    h.speed = hi(lo(speed, cap), minimum);
    h.observed = lo(hi((h.natural + h.ordinary) + h.speed, minimum), cap);
    float meters = h.observed * t.dt;
    if (lag < 0)
        meters = float(double(meters) * (-double(lag) / t.dt));
    spend(t, e, h, spot);
    h.phase = int(h.position >= t.phase[0]) + int(h.position >= t.phase[1]) + int(h.position >= t.phase[2]) +
              int(h.position >= t.distance);
    advance(t, h, meters);
    h.crossed = h.position > t.distance && !h.finished;
    h.finished |= h.crossed;
    if (h.dash && h.observed >= t.dash_limit)
        h.dash = false;
    h.one_frame = 0;
    r.live[i] = {h.position, h.lane, h.observed, h.with_speed(h.target)};
}
} // namespace checkout
