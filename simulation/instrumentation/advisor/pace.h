// Position keep, rushing, downhill mode and conserved power.
#pragma once
#include "runner.h"

namespace checkout {
template <int N> FN void pace_maker(const Track &t, Race &r) {
    int top = -1;
    for (int k = 0; k < N; k++) {
        int j = r.order[k];
        if (r.live[j].pos < t.distance) {
            top = j;
            break;
        }
    }
    if (top < 0)
        return;
    float pos = r.live[top].pos;
    int section = int(double(pos) / (t.distance / 24.f));
    if (section > 23)
        section = 23;
    if (!r.handed && (section >= t.pace_end || (section <= r.pm_section && r.pm_count < 2)))
        return;
    int lead = top;
    for (int k = 1; k < N; k++) {
        int j = r.order[k];
        if (r.live[j].pos < t.distance && r.style[j] < r.style[lead])
            lead = j;
    }
    int forward = r.style[lead], selected = r.pm;
    if (section > r.pm_section && section < t.pace_end) {
        if (r.style[top] == forward && !r.handed)
            selected = lead;
        if ((forward > 1 || r.handed) && pos - r.live[lead].pos >= 10) {
            selected = top;
            for (int k = 0; k < N; ++k) {
                int j = r.order[k];
                if (r.live[j].pos < t.distance && pos - r.live[j].pos < 10 && r.style[j] < r.style[selected])
                    selected = j;
            }
            r.pm_count = 0;
        }
        if (r.style[top] != forward) {
            bool below = ++r.pm_count < 2;
            if (!below || r.handed) {
                if (!below)
                    r.pm_count = 0;
                int candidate = top;
                if (r.style[top] >= 3)
                    for (int k = 0; k < N; k++) {
                        int j = r.order[k];
                        if (r.live[j].pos < t.distance && r.style[j] < r.style[top] &&
                            pos - r.live[j].pos <= 10) {
                            candidate = j;
                            break;
                        }
                    }
                if (!below || (r.style[candidate] == forward && forward <= 1)) {
                    selected = candidate;
                    if (r.style[candidate] != forward) {
                        r.pm_count = 0;
                        r.handed = 1;
                    }
                }
            }
        }
        r.pm = selected;
        r.pm_section = section;
    } else if ((r.handed || r.pm_count >= 2) &&
               (r.style[top] == forward ||
                (lead != selected && r.live[selected].pos < t.distance && r.rank[lead] < r.rank[selected]))) {
        int returning = lead;
        for (int k = 0; k < N; k++) {
            int j = r.order[k];
            if (r.live[j].pos >= t.distance)
                continue;
            if (j == selected)
                break;
            if (r.style[j] == forward)
                returning = j;
        }
        r.pm = returning;
        r.pm_section = section;
        r.pm_count = 0;
        r.handed = 0;
    }
}
template <int N> FN void keep(const Track &t, const Start &src, Race &r, State &h, const Entry &e, int i) {
    if (bool(h.rushing) != h.pace_rush) {
        h.pace_rush = h.rushing != 0;
        h.mode = 0;
        h.pace = 1;
        h.cooldown = h.interval = 0;
    }
    float section = floorf(t.distance / 24.f);
    if (!h.mode) {
        if (h.position < section * (t.pace_start - 1) || h.position >= section * t.pace_end)
            return;
        if (h.cooldown > 0 && (h.cooldown -= t.dt) > 0)
            return;
        if (h.interval > 0 && (h.interval -= t.dt) > 0)
            return;
        h.interval = t.interval;
    }
    int running = h.rushing ? (h.rushing == 1 ? 3 : h.rushing == 2 ? 2 : 1) : r.style[i];
    bool self = r.pm == i, run = e.strategy == 5;
    bool later = r.highest[i] > r.style[i];
    float gap = r.live[r.pm].pos - h.position;
    int rank = r.rank[i];
    bool behind = rank < N;
    float back = behind ? hi(h.position - r.live[r.order[rank]].pos, 0.f) : 0;
    float end = t.speed_end[run ? 2 : self && r.style[i] != 1 ? 0 : int(r.fronts == 1)];
    bool met = behind ? back >= end : !h.rushing;
    if (h.mode) {
        bool stop = h.position >= h.pace_end;
        switch (h.mode) {
        case 1:
            stop |= behind && met;
            break;
        case 2:
            stop |= rank == 1 && (!behind || back >= t.overtake_end[run]);
            break;
        case 3:
            stop |= gap <= h.exit_gap;
            break;
        case 4:
            stop |= self || h.has_speed() || gap >= h.exit_gap;
            break;
        case 5:
            stop |= !later;
            break;
        }
        if (stop) {
            h.mode = 0;
            h.pace = 1;
            h.cooldown = t.cooldown;
        }
        return;
    }
    float low = t.low[running], high = t.high[running];
    int mode = 0;
    if (running == 1)
        mode = h.rushing ? 1 : later ? 5 : rank == 1 ? 1 : 2;
    else if (r.rank[r.pm] < rank && r.style[r.pm] > r.style[i])
        mode = 5;
    else if (gap < low)
        mode = self ? 0 : 4;
    else if (gap > high)
        mode = 3;
    if (!mode || (mode == 4 && h.has_speed()) || (mode == 1 && met))
        return;
    if (mode <= 3 && !h.rushing && r.real(src, 0, 100) >= e.log_wit * t.wisdom[mode - 1][run])
        return;
    h.mode = mode;
    h.pace_end = h.position + section * t.continuation[run];
    if (mode == 3 || mode == 4) {
        if (mode == 4 && h.phase == 1)
            high = low + (high - low) * clip(t.gap_mid, 0, 1);
        h.exit_gap = r.real(src, low, high);
    }
    h.pace = t.coeff[mode - 1][mode == 4 ? h.phase == 1 : run];
}
FN void rush(const Track &t, const Start &src, Race &r, State &h, const Entry &e) {
    if (!h.rushing) {
        if (h.used_rush || h.position / (t.distance / 24.f) < e.rush_start)
            return;
        h.used_rush = true;
        if (style(e.strategy) == 1)
            h.rushing = 4;
        else {
            int roll = r.integer(src, 100);
            h.rushing = e.strategy == 2   ? 3
                        : e.strategy == 3 ? (roll < 25 ? 2 : 3)
                                          : (roll < 10   ? 1
                                             : roll < 30 ? 2
                                                         : 3);
        }
        h.rush_rem = 12;
        h.rush_check = 3;
        return;
    }
    if (h.rush_forced >= 0) {
        h.rush_forced = hi(h.rush_forced - t.dt, 0);
        if (!h.rush_forced)
            h.rushing = 0;
    } else {
        h.rush_rem = hi(h.rush_rem - t.dt, 0);
        if (!h.rush_rem)
            h.rushing = 0;
        else if ((h.rush_check -= t.dt) <= 0) {
            h.rush_check = 3;
            if (r.integer(src, 100) < 55)
                h.rushing = 0;
        }
    }
}
FN void downhill(const Track &t, const Start &src, Race &r, State &h, const Entry &e) {
    if (h.slope >= 0) {
        if (h.downhill) {
            h.downhill = false;
            h.down_rem = 1;
        }
        return;
    }
    if (h.down_rem > 0) {
        h.down_rem -= t.dt;
        return;
    }
    h.down_rem = 1;
    float roll = r.real(src, 0, 100);
    h.downhill = h.downhill ? roll >= 20 : roll < lo(100, clip(e.wit, 1, 2000) * .04f);
}
struct Conserve {
    double gauge, rate;
    float elapsed, threshold, remaining, modifier;
    bool blocked, rush, spot, started, closed, had_spot, had_rush;
    FN void advance(const Track &t, const Entry &e, State &h, bool was_rushing, bool was_spot) {
        double style = e.strategy == 2 ? .75 : e.strategy == 4 ? .7 : 1.;
        double section = floor(double(t.distance) / 24.);
        if (h.position >= section * (double(t.pace_start) - 1.) && h.position < section * t.pace_end) {
            had_spot |= h.spot == 1;
            had_rush |= was_rushing;
        }
        if (e.rawpower <= 1200 || h.spurt)
            return;
        bool accumulating = h.position < section * 10.;
        if (started)
            elapsed += t.dt;
        else if (accumulating) {
            started = true;
            threshold = 1;
        }
        if (!closed && threshold > 0 && elapsed >= threshold) {
            gauge += rate;
            threshold += 1;
        }
        if (h.rushing && !rush)
            gauge *= .8;
        if (was_spot && !spot)
            gauge *= .95;
        rush = bool(h.rushing);
        spot = was_spot;
        if (!accumulating) {
            closed = true;
            return;
        }
        rate = (h.mode == 4 ? 6.7 : 4.2) * style;
        if ((h.mode && h.mode != 4) || rush || spot) {
            blocked = true;
            threshold = 0;
        } else if (blocked) {
            blocked = false;
            elapsed = 0;
            threshold = 2.5f;
        }
    }
    FN void release(const Track &t, const Entry &e) {
        if (e.rawpower <= 1200)
            return;
        float duration = float(gauge * sqrt(double(t.distance)) * t.cp_factor / 1450.);
        if (duration < .2f)
            return;
        double value = e.cp_modifier;
        if (had_spot)
            value *= .98;
        if (had_rush)
            value *= .8;
        modifier = float(value);
        remaining = duration;
    }
};
} // namespace checkout
