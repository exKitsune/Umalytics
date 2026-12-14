// Included inside the checkout namespace in the host evaluator only.
#pragma once
// AVX2 broad phase. Evaluate eight runners per vector, with zero
// padding. Every set bit is reduced in engine order for ties.
struct Neighbors {
    alignas(32) float positions[16], lanes[16];
    template <int N> FN void init(const Race &r) {
        for (int j = 0; j < N; j++) {
            positions[j] = r.before[j].pos;
            lanes[j] = r.before[j].lane;
        }
        for (int j = N; j < 16; j++)
            positions[j] = lanes[j] = 0;
    }
    static FN __m256 abs8(__m256 x) { return _mm256_andnot_ps(_mm256_set1_ps(-0.f), x); }
    static FN unsigned mask(__m256 x) { return _mm256_movemask_ps(x); }
    static FN __m256 lt(__m256 a, __m256 b) { return _mm256_cmp_ps(a, b, _CMP_LT_OQ); }
    static FN __m256 le(__m256 a, __m256 b) { return _mm256_cmp_ps(a, b, _CMP_LE_OQ); }
    static FN __m256 vis(__m256 ratio) {
        // One correctly rounded float after the double product and sum.
        auto half = [](__m128 a) {
            auto u = _mm256_cvtps_pd(a);
            auto x = _mm256_mul_pd(u, _mm256_set1_pd(.6388888955116272f * .5));
            return _mm256_cvtpd_ps(_mm256_add_pd(x, _mm256_set1_pd(.1111111119389534f * .5)));
        };
        return _mm256_insertf128_ps(_mm256_castps128_ps256(half(_mm256_castps256_ps128(ratio))),
                                    half(_mm256_extractf128_ps(ratio, 1)), 1);
    }
    template <int N>
    FN Side collect(const Track &t, const State &h, int i, bool count, unsigned &edges) const {
        float lane = h.lane, pos = h.position;
        Side s = {-1, -1, lane > 0.0001f, lane < h.width, false, false, lane, h.width - lane, FLT_MAX, 0, 0};
        edges = 0;
        unsigned all = (bit(N) - 1) & ~bit(i);
        unsigned front = 0, side = 0, nearby = 0;
        const __m256 zero = _mm256_setzero_ps();
        for (int j = 0; j < 16; j += 8) {
            __m256 gap = _mm256_sub_ps(_mm256_load_ps(positions + j), _mm256_set1_ps(pos));
            __m256 offset = _mm256_sub_ps(_mm256_load_ps(lanes + j), _mm256_set1_ps(lane));
            __m256 distance = abs8(gap), width = abs8(offset);
            __m256 vision = _mm256_set1_ps(h.vision > 0 ? h.vision : 1);
            __m256 limit = vis(_mm256_div_ps(gap, vision));
            __m256 visible = _mm256_and_ps(_mm256_and_ps(le(zero, gap), le(gap, vision)),
                                           _mm256_and_ps(le(width, limit), le(width, _mm256_set1_ps(.375f))));
            s.visible |= mask(visible) << j;
            front |=
                mask(_mm256_and_ps(_mm256_and_ps(lt(zero, gap), lt(gap, _mm256_set1_ps(t.front_distance))),
                                   le(width, _mm256_set1_ps(t.front_lane))))
                << j;
            __m256 range = _mm256_and_ps(_mm256_and_ps(le(zero, gap), le(gap, _mm256_set1_ps(3.f))),
                                         lt(width, _mm256_set1_ps(.1111111119389534f)));
            edges |= mask(_mm256_and_ps(range, lt(offset, zero))) << j;
            edges |= mask(_mm256_and_ps(range, lt(zero, offset))) << (16 + j);
            side |= mask(lt(distance, _mm256_set1_ps(t.side_distance))) << j;
            if (count)
                nearby |=
                    mask(_mm256_and_ps(le(distance, _mm256_set1_ps(3.f)), le(width, _mm256_set1_ps(.16666f))))
                    << j;
        }
        s.visible = h.vision > 0 ? s.visible & all : 0;
        front &= all;
        side &= all;
        nearby &= all;
        edges &= all | (all << 16);
        // A rounded float difference can tie a threshold from above,
        // so verify all surviving near-count candidates in double.
        while (nearby) {
            int j = next_bit(nearby);
            s.near_count += fabs(double(positions[j]) - pos) <= 3 && fabs(double(lanes[j]) - lane) <= .16666f;
        }
        while (front) {
            int j = next_bit(front);
            float gap = positions[j] - pos;
            float narrowing = (gap / t.front_distance) * .6f;
            if (gap < s.nearest && fabsf(lanes[j] - lane) <= float((1. - double(narrowing)) * t.front_lane)) {
                s.front = j;
                s.nearest = gap;
            }
        }
        while (side) {
            int j = next_bit(side);
            float offset = lanes[j] - lane, width = fabsf(offset);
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
            s.side |= positions[j] < t.distance && width < t.side_lane && width > 0;
        }
        s.force_in = t.empty_in && h.phase == 0 && lane >= t.force_in_threshold && s.inner != -1;
        return s;
    }
};
