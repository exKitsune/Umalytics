//! Optional single-runner specialization of the checkout tick loop.
use super::*;

#[cfg(advisor_native)]
extern "C" {
    fn simulate_solo(
        t: *const Track,
        s: *const Start,
        out: *mut Outcome,
        times: *mut f32,
        drain: i32,
        health: *mut f32,
        splits: *mut f32,
    );
}

pub(crate) struct Finish {
    pub(crate) seconds: f64,
    pub(crate) empty: bool,
    pub(crate) finish_hp: f32,
    pub(crate) health: [f32; 2],
    pub(crate) splits: [f32; 4],
    pub(crate) events: Vec<(i64, f64)>,
}

// Per prepared solo setup. No profile, device, opponent or draw cache.
#[derive(Default)]
#[cfg_attr(not(advisor_native), allow(dead_code))]
pub(crate) struct Solo {
    track: Option<Option<Box<Track>>>,
    start: Option<Box<Start>>,
}

impl Solo {
    #[cfg(advisor_native)]
    pub(crate) fn run(&mut self, field: &RaceField, spec: &RaceSpec, dt: f32) -> Option<Finish> {
        if !native() || field.n != 1 || spec.experimental_later_stamina_mechanics {
            return None;
        }
        let track = self
            .track
            .get_or_insert_with(|| pack::pack_track(&field.solvers[0].borrow(), dt))
            .as_ref()?;
        if track.course_id != spec.course_id || dt != track.dt {
            return None;
        }
        let start = self.start.get_or_insert_with(|| {
            // SAFETY: Start consists entirely of numbers and fixed-size arrays.
            let mut data = Box::<Start>::new_uninit();
            unsafe {
                data.as_mut_ptr().write_bytes(0, 1);
                data.assume_init()
            }
        });
        start.terms = 0;
        start.abilities = 0;
        start.details = 0;
        start.events = 0;
        pack::flatten(field, spec, start)?;
        let mut times = [0_f32; 96];
        let mut health = [f32::NAN, -1.];
        let mut splits = [0_f32; 4];
        let mut out = std::mem::MaybeUninit::<Outcome>::uninit();
        // SAFETY: The shared repr(C) schema contains only numeric fields.
        // One AVX2 runner fills Outcome, two HP values, four crossing times
        // and at most 96 activation times.
        // No pointers are retained across this call.
        let result = unsafe {
            simulate_solo(
                track.as_ref(),
                start.as_ref(),
                out.as_mut_ptr(),
                times.as_mut_ptr(),
                spec.solo_hp_drain as i32,
                health.as_mut_ptr(),
                splits.as_mut_ptr(),
            );
            out.assume_init()
        };
        if result.failed != 0
            || result.finish[0] <= 0.
            || !result.finish[0].is_finite()
            || !splits.iter().all(|value| value.is_finite() && *value > 0.)
            || !health.iter().all(|value| value.is_finite())
            || (result.empty != 0) != (health[1] >= 0.)
            || !(0..=96).contains(&result.count)
        {
            return None;
        }
        let mut events = Vec::with_capacity(result.count as usize);
        for (sid, at) in result
            .activations
            .iter()
            .zip(times)
            .take(result.count as usize)
        {
            if !at.is_finite() || at < 0. || *sid <= 0 {
                return None;
            }
            events.push((*sid as i64, at as f64));
        }
        Some(Finish {
            seconds: result.finish[0] as f64,
            empty: result.empty != 0,
            finish_hp: result.finish_hp,
            health,
            splits,
            events,
        })
    }
    #[cfg(not(advisor_native))]
    pub(crate) fn run(&mut self, _: &RaceField, _: &RaceSpec, _: f32) -> Option<Finish> {
        None
    }
}
