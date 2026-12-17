// Preserve separate multiplications and additions on every toolset.
#if defined(_MSC_VER) && _MSC_VER < 1930
#pragma float_control(precise, on)
#pragma float_control(except, on)
#pragma fenv_access(on)
#endif
#pragma fp_contract(off)
#include "simulate.h"
extern "C" void simulate_solo(const Track *t, const Start *s, Outcome *out, float *times, int drain, float *health,
                              float *splits) {
    checkout::simulate<1>(*t, *s, *out, 6010, times, drain, health, splits);
}
extern "C" void simulate_on_cpu(const Track *t, const Start *s, Outcome *res) {
    if (s->n == 12)
        checkout::simulate<12>(*t, *s, *res);
    else
        checkout::simulate<9>(*t, *s, *res);
}
