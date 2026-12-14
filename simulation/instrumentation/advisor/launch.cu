#include "simulate.h"

template <int N>
__device__ __forceinline__ void run(const Track *courses, const Start *jobs, Outcome *out, int count) {
    const int j = blockIdx.x * blockDim.x + threadIdx.x;
    if (j >= count)
        return;
    const Start &s = jobs[j];
    if (s.n != N || unsigned(s.layout) >= MAX_LAYOUTS) {
        // A lane can be intentionally empty after a Rust fallback.
        out[j] = {};
        out[j].failed = 100;
        return;
    }
    Outcome result;
    checkout::simulate<N>(courses[s.layout], s, result);
    out[j] = result;
}

extern "C" __global__ void run_nine(const Track *t, const Start *s, Outcome *out, int n) {
    run<9>(t, s, out, n);
}
extern "C" __global__ void run_twelve(const Track *t, const Start *s, Outcome *out, int n) {
    run<12>(t, s, out, n);
}
