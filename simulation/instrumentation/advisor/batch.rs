// One full retail initialization per race. Only validated fields
// of the same size share a CUDA launch. Other jobs keep
// the original Rust checkout or the native host loop.
use super::*;
#[path = "popularity.rs"]
mod popularity;
#[path = "observations.rs"]
mod observations;
use observations::{FieldLog, Panel};
use crate::{advisor_driver::Device, checkout_state::*, race_solver::checkout_export as pack};
use popularity::Judges;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{mpsc, Arc, OnceLock};
use std::time::Instant;

// This declaration is compiled only when build.rs also builds the matching
// implementation. The executable is self-contained even on hosts without CUDA.
#[cfg(advisor_native)]
extern "C" {
    fn simulate_on_cpu(t: *const Track, s: *const Start, out: *mut Outcome);
}

fn native() -> bool {
    #[cfg(all(advisor_native, target_arch = "x86_64"))]
    {
        is_x86_feature_detected!("avx2") && is_x86_feature_detected!("popcnt")
    }
    #[cfg(not(all(advisor_native, target_arch = "x86_64")))]
    {
        false
    }
}

#[path = "solo.rs"]
mod solo;
pub(crate) use solo::Solo;

fn host(t: &Track, s: &Start) -> Option<Outcome> {
    #[cfg(advisor_native)]
    {
        let mut out = std::mem::MaybeUninit::<Outcome>::uninit();
        // SAFETY: Both structs have the checked C layout. The native code
        // borrows immutable references, initializes the entire result, and
        // never stores pointers after returning. Called only on AVX2 hosts.
        unsafe {
            simulate_on_cpu(t, s, out.as_mut_ptr());
            Some(out.assume_init())
        }
    }
    #[cfg(not(advisor_native))]
    {
        let _ = (t, s);
        None
    }
}

struct Batch {
    end: usize,
    gpu: usize,
    block: usize,
    entries: Vec<Value>,
    catalog: Value,
    judges: Option<Arc<Judges>>,
    participants: Vec<Value>,
    next: AtomicUsize,
    // At most MAX_LAYOUTS geometry tables per packet. A layout is immutable
    // across weather/going draws. Ground modifiers belong to each entry.
    tracks: BTreeMap<i32, (usize, OnceLock<Option<Box<Track>>>)>,
    twelve: bool,
    native: bool,
    summary: Summary,
    observe: bool,
    watch: [i32; 8],
    shared: Option<Value>,
    draws: Option<Value>,
}
struct Reply {
    ready: Instant,
    first: usize,
    rows: Vec<(Value, Meta)>,
    data: Vec<Start>,
}
type Work = (Arc<Batch>, mpsc::Sender<Result<Reply, String>>);
#[derive(Default)]
pub(super) struct Pool {
    workers: Vec<mpsc::Sender<Work>>,
    device: Option<Option<Device>>,
    // One short-lived pool per comparison. Retain timing only, never inputs.
    balance: [f64; 2],
    calibrated: [bool; 2],
}

#[derive(Default, PartialEq, Eq)]
enum Path {
    #[default]
    Reference,
    Prepared,
    Host,
    Gpu,
}

#[derive(Default)]
struct Meta {
    perm: [usize; 12],
    path: Path,
    finish_hp: Option<f64>,
    opportunity: u32,
    focal: usize,
    runners: usize,
    log: Option<Box<FieldLog>>,
}
pub(super) struct Job<'a> {
    batch: &'a Batch,
    meta: &'a mut Meta,
    src: Option<&'a mut Start>,
}
impl Job<'_> {
    pub(super) fn set_perm(&mut self, perm: Option<&[usize]>) {
        for (i, p) in self.meta.perm.iter_mut().enumerate() {
            *p = perm.and_then(|v| v.get(i).copied()).unwrap_or(i);
        }
    }
    pub(super) fn try_start(&mut self, field: &RaceField, spec: &RaceSpec, dt: f32) -> bool {
        if !matches!(field.n, 9 | 12) || spec.experimental_later_stamina_mechanics {
            return false;
        }
        let Some((id, layout)) = self.batch.tracks.get(&spec.course_id) else {
            return false;
        };
        let Some(track) = layout.get_or_init(|| pack::pack_track(&field.solvers[0].borrow(), dt))
        else {
            return false;
        };
        if track.course_id != spec.course_id || track.dt != dt || spec.player_horse_index >= field.n
        {
            return false;
        }
        let Some(src) = self.src.as_deref_mut() else { return false };
        if pack::flatten(field, spec, src).is_none() {
            src.n = 0;
            return false;
        }
        src.layout = *id as i32;
        if let Some(log) = &mut self.meta.log {
            log.layout(src, spec);
        }
        // Bits 0..8 hold ranks. Two bits per requested skill distinguish
        // passed, failed and missing (including unsupported initialization).
        if self.batch.watch[0] != 0 {
            for skill in &field.solvers[spec.player_horse_index].borrow().pending_skills {
                if let Some(id) = skill.numeric_skill_id {
                    if let Some(index) = self.batch.watch.iter().position(|&x| x > 0 && id as i64 == i64::from(x)) {
                        let state = if skill.cooldown_cache.never_normal { 2 } else { 1 };
                        self.meta.opportunity |= state << (9 + 2 * index);
                    }
                }
            }
        }
        self.meta.focal = spec.player_horse_index;
        self.meta.runners = field.n;
        self.meta.path = Path::Prepared;
        true
    }
}

#[derive(Copy, Clone, PartialEq)]
enum Summary {
    Full,
    Cm,
    // Identical races and draw schedules to Cm, with one extra outcome bit.
    Rematch,
    Points,
}

// A rank of zero wins. The full audit format retains all additional places.
// The two reporting formats have the same layout on every execution path.
fn report(
    place: usize,
    ally: usize,
    skills: Value,
    time: Value,
    empty: bool,
    spurt: bool,
    rushed: bool,
) -> Value {
    json::arr(vec![
        json::num(place as f64),
        json::num(ally as f64),
        skills,
        time,
        json::num((empty as u8 + 2 * spurt as u8 + 4 * rushed as u8) as f64),
    ])
}
// A points race can include practice runners filling vacant allied slots.
// The friendly team need not occupy slots 0..3. Return the winning slot
// separately, plus all three placements required for League of Heroes.
fn point_report(
    places: [usize; 3],
    winner: usize,
    skills: Value,
    time: Value,
    flags: u8,
    start: Value,
    phases: i32,
    rush: i32,
    penalty: i32,
) -> Value {
    json::arr(vec![
        json::num(places[0] as f64),
        json::num(places[1] as f64),
        json::num(places[2] as f64),
        json::num(winner as f64),
        skills,
        time,
        json::num(flags as f64),
        start,
        json::num(phases as f64),
        json::num(rush as f64),
        json::num(penalty as f64),
    ])
}

fn compact(row: Value, summary: Summary) -> Result<Value, String> {
    let Value::Object(mut map) = row else {
        return Err("Incomplete result".into());
    };
    let Some(Value::Array(places)) = map.remove("results") else {
        return Err("Missing places".into());
    };
    if places.len() != if summary == Summary::Points { 12 } else { 9 } {
        return Err("Expected full roster".into());
    }
    let place = |i: usize| {
        places[i]
            .as_i64()
            .map(|v| v as usize)
            .ok_or("Missing place")
    };
    let empty = map
        .get("empty")
        .and_then(Value::as_bool)
        .ok_or("Missing HP")?;
    let spurt = map
        .get("spurt")
        .and_then(Value::as_bool)
        .ok_or("Missing spurt")?;
    let skills = map.remove("activated").ok_or("Missing activations")?;
    let time = map.remove("time").ok_or("Missing time")?;
    if summary == Summary::Points {
        let winner = places
            .iter()
            .position(|v| v.as_i64() == Some(0))
            .ok_or("Missing winner")?;
        let mut phases = 0;
        for phase in map
            .get("phases")
            .and_then(Value::as_array)
            .ok_or("Missing phases")?
        {
            let k = phase
                .as_i64()
                .filter(|i| (0..=4).contains(i))
                .ok_or("Invalid phase")?;
            phases |= 1 << k;
        }
        return Ok(point_report(
            [place(0)?, place(1)?, place(2)?],
            winner,
            skills,
            time,
            empty as u8 + 2 * spurt as u8,
            map.remove("start").ok_or("Missing start")?,
            phases,
            map.get("rush")
                .and_then(Value::as_i64)
                .ok_or("Missing rush")? as i32,
            map.get("penalty")
                .and_then(Value::as_i64)
                .ok_or("Missing penalty")? as i32,
        ));
    }
    let rushed = summary == Summary::Rematch
        && map.get("rush").and_then(Value::as_i64).ok_or("Missing rush")? > 0;
    Ok(report(
        place(0)?,
        place(1)?.min(place(2)?),
        skills,
        time,
        empty,
        spurt,
        rushed,
    ))
}
impl Meta {
    fn finish(&mut self, answer: &mut Value, o: &Outcome, path: Path, summary: Summary) -> bool {
        if o.failed != 0 || !(0..=96).contains(&o.count) {
            return false;
        }
        let n = self.runners;
        if o.finish[..n].iter().any(|v| !v.is_finite() || *v <= 0.) {
            return false;
        }
        let Value::Object(map) = answer else {
            return false;
        };
        let Some(Value::Array(ids)) = map.get_mut("activated") else {
            return false;
        };
        ids.extend(
            o.activations[..o.count as usize]
                .iter()
                .map(|&v| json::num(v as f64)),
        );
        // The stable tie break is the engine index, before undoing gate order.
        let time = json::num(o.finish[self.focal] as f64);
        if let Some(log) = &mut self.log {
            log.finish(o, n);
        }
        self.opportunity |= o.spurt_ranks;
        self.finish_hp = Some(o.finish_hp as f64);
        self.path = path;
        if summary != Summary::Full {
            let place = |slot| {
                let i = self.perm[..n].iter().position(|&p| p == slot).unwrap();
                (0..n)
                    .filter(|&j| o.finish[j] < o.finish[i] || (j < i && o.finish[j] == o.finish[i]))
                    .count()
            };
            let skills = Value::Array(std::mem::take(ids));
            if summary == Summary::Points {
                let mut best = 0;
                for j in 1..n {
                    if o.finish[j] < o.finish[best] {
                        best = j;
                    }
                }
                let Some(start) = map.remove("start") else {
                    return false;
                };
                *answer = point_report(
                    [place(0), place(1), place(2)],
                    self.perm[best],
                    skills,
                    time,
                    (o.empty != 0) as u8 + 2 * (o.spurt != 0) as u8,
                    start,
                    o.phases,
                    o.rush,
                    o.penalty,
                );
                return true;
            }
            *answer = report(
                place(0),
                place(1).min(place(2)),
                skills,
                time,
                o.empty != 0,
                o.spurt != 0,
                summary == Summary::Rematch && o.rush > 0,
            );
            return true;
        }
        let mut order: Vec<_> = (0..n).collect();
        order.sort_by(|&a, &b| o.finish[a].partial_cmp(&o.finish[b]).unwrap());
        let mut results = vec![Value::Null; n];
        for (j, i) in order.into_iter().enumerate() {
            results[self.perm[i]] = json::num(j as f64);
        }
        map.insert("results".into(), Value::Array(results));
        map.insert("time".into(), time);
        map.insert("spurt".into(), Value::Bool(o.spurt != 0));
        map.insert("empty".into(), Value::Bool(o.empty != 0));
        map.insert(
            "phases".into(),
            json::arr(
                (0..=4)
                    .filter(|i| o.phases & (1 << i) != 0)
                    .map(|i| json::num(i as f64))
                    .collect(),
            ),
        );
        map.insert("rush".into(), json::num(o.rush as f64));
        map.insert("penalty".into(), json::num(o.penalty as f64));
        true
    }
}
fn run(
    entry: &Value,
    batch: &Batch,
    setups: &mut seed_sampling::SetupCache,
    job: Option<&mut Job>,
) -> Result<Value, String> {
    let mut course = 0;
    let mut request = if let Some(header) = &batch.shared {
        let row = entry.as_array().ok_or("Expected race array")?;
        let (mut value, row) = if let Value::Array(courses) = header {
            let (index, body) = row.split_last().ok_or("Missing course")?;
            let id = index.as_f64().ok_or("Expected a course index")?;
            if !(id >= 0. && id.fract() == 0.) {
                return Err("Invalid course index".into());
            }
            course = id as usize;
            (
                courses.get(id as usize).ok_or("Unknown course")?.clone(),
                body,
            )
        } else {
            (header.clone(), row.as_slice())
        };
        let Value::Object(map) = &mut value else {
            return Err("Expected race header".into());
        };
        if !matches!(row.len(), 11 | 14) {
            return Err("Expected 9 or 12 participants".into());
        }
        map.insert("seed".into(), row[0].clone());
        map.remove("omitPurchase");
        map.remove("advisorRolls");
        if let Some(s) = row[1].as_str() {
            map.insert("omitPurchase".into(), Value::String(s.to_string()));
        } else if row[1].as_bool() == Some(true) {
            let schedule = batch.draws.clone().ok_or("Missing skill draw schedule")?;
            map.insert("advisorRolls".into(), schedule);
        } else if !row[1].is_null() {
            return Err("Invalid omitted skill".into());
        }
        map.insert("horses".into(), Value::Array(row[2..].to_vec()));
        value
    } else {
        if entry.get("advisorRolls").is_some() {
            return Err("Skill draw schedules require compact CM races".into());
        }
        entry.clone()
    };
    let Value::Object(map) = &mut request else {
        return Err("Bad checkout".into());
    };
    // Packet-local dictionary. Shared values retain immutable, complete
    // participant data including gates, popularity, mood and skill levels.
    let participants = &batch.participants;
    if !participants.is_empty() {
        let Some(Value::Array(horses)) = map.get_mut("horses") else {
            return Err("Invalid lineup".into());
        };
        if !matches!(horses.len(), 9 | 12) {
            return Err("Invalid lineup size".into());
        }
        for horse in horses {
            let idx = horse.as_f64().ok_or("Missing participant")?;
            if !(idx >= 0. && idx.fract() == 0.) {
                return Err("Invalid participant index".into());
            }
            *horse = participants
                .get(idx as usize)
                .ok_or("Unknown participant")?
                .clone();
        }
    }
    map.insert("skillData".into(), batch.catalog.clone());
    let n = request.get_array("horses")?.len();
    if !matches!(n, 9 | 12)
        || request.get_i64("playerHorseIndex")? != 0
        || request
            .get("experimentalRetailRuntime")
            .and_then(Value::as_bool)
            != Some(true)
    {
        return Err("Expected a complete retail lineup".into());
    }
    let seed = request.get_i64("seed")?;
    let omitted = request
        .get("omitPurchase")
        .and_then(Value::as_str)
        .map(str::to_owned);
    // A zero in the first compact rank slot requests popularity calculation.
    // Other lineups have no skill that can read popularity.
    let horses = request.get_array("horses")?;
    let ranks = if batch.shared.is_some()
        && horses[0]
            .as_array()
            .and_then(|v| v.get(16))
            .and_then(Value::as_f64)
            == Some(0.)
    {
        Some(
            batch
                .judges
                .as_ref()
                .ok_or("Missing popularity data")?
                .places(horses, course, omitted.as_deref())?,
        )
    } else {
        None
    };
    let mut race = setups
        .prepare_inner(request, true)
        .ok_or("Could not prepare checkout")?;
    if let Some(places) = ranks {
        race.checkout_ranks(&places);
    }
    race.checkout(seed, omitted.as_deref(), job)
}

fn prepare(
    batch: &Batch,
    first: usize,
    setups: &mut seed_sampling::SetupCache,
) -> Result<Reply, String> {
    let n = (batch.end - first).min(batch.block);
    let mut data = Vec::<Start>::new();
    if batch.native {
        data.reserve_exact(n);
        // SAFETY: Start is repr(C) and contains only numbers and arrays.
        // Zero-initialize in place to keep large workspaces off worker stacks.
        unsafe {
            data.as_mut_ptr().write_bytes(0, n);
            data.set_len(n);
        }
    }
    let mut rows = Vec::with_capacity(n);
    for j in 0..n {
        let mut meta = Meta::default();
        let mut job = (batch.native || batch.observe).then(|| Job {
            batch, meta: &mut meta, src: data.get_mut(j),
        });
        let entry = &batch.entries[first + j];
        let mut answer = run(entry, batch, setups, job.as_mut())?;
        if meta.path == Path::Prepared && first >= batch.gpu {
            let result = batch
                .tracks
                .get(&data[j].course_id)
                .and_then(|(_, layout)| layout.get())
                .and_then(Option::as_ref)
                .and_then(|course| host(course, &data[j]));
            if !result.is_some_and(|o| meta.finish(&mut answer, &o, Path::Host, batch.summary)) {
                meta.path = Path::Reference;
                let mut retry = batch.observe.then(|| Job { batch, meta: &mut meta, src: None });
                answer = run(entry, batch, setups, retry.as_mut())?;
            }
        }
        if meta.path == Path::Reference {
            if let Value::Object(map) = &mut answer {
                meta.finish_hp = map.remove("finishHp").and_then(|v| v.as_f64());
            }
            if batch.native {
                data[j].n = 0;
            }
            if batch.summary != Summary::Full {
                answer = compact(answer, batch.summary)?;
            }
        }
        rows.push((answer, meta));
    }
    if first >= batch.gpu {
        data = Vec::new();
    }
    Ok(Reply { ready: Instant::now(), first, rows, data })
}

fn serve(jobs: mpsc::Receiver<Work>) {
    let mut setups = seed_sampling::SetupCache::default();
    for (batch, replies) in jobs {
        loop {
            let i = batch.next.fetch_add(batch.block, Ordering::Relaxed);
            if i >= batch.end {
                break;
            }
            if replies.send(prepare(&batch, i, &mut setups)).is_err() {
                break;
            }
        }
    }
}

// Balance copy and compute, overlapping the first launch with the remaining
// initializations. Jobs complete out of order. The permutation below is local
// to this request, so the consumer always sees the exact original pairing.
struct Upload<'a> {
    device: &'a mut Device,
    indices: Vec<usize>,
    streams: usize,
    launched: usize,
    uploaded: u64,
}
impl Upload<'_> {
    fn add(&mut self, batch: &Batch, reply: &Reply) -> Option<()> {
        let offset = self.indices.len();
        self.device.load(offset, &reply.data, self.launched)?;
        self.indices
            .extend(reply.first..reply.first + reply.data.len());
        let bound = |i: usize| batch.gpu / 64 * i / self.streams * 64;
        let end = bound(self.launched + 1);
        if end == self.indices.len() {
            let first = bound(self.launched);
            for (idx, layout) in batch.tracks.values() {
                if self.uploaded & (1u64 << idx) == 0 {
                    if let Some(Some(track)) = layout.get() {
                        self.device.load_track(track, *idx)?;
                        self.uploaded |= 1u64 << idx;
                    }
                }
            }
            self.device
                .launch(batch.twelve, first, end - first, self.launched)?;
            self.launched += 1;
        }
        Some(())
    }
    fn finish(self) -> Option<(Vec<usize>, Vec<Outcome>)> {
        if self.launched != self.streams {
            return None;
        }
        let results = self.device.finish(self.indices.len())?;
        Some((self.indices, results))
    }
}

type Rows = Vec<(Value, Meta)>;

// Adjust only the next packet. Both completion times include shared
// preparation, so use a damped correction and ignore small differences.
fn next_balance(old: f64, host: f64, device: f64) -> f64 {
    if host < 0.01 || device < 0.01 || (host - device).abs() < 0.05 * host.max(device) {
        return old;
    }
    ((1.0 + old) * (device / host).sqrt().clamp(0.80, 1.25) - 1.0).clamp(-0.5, 0.75)
}

#[cfg(test)]
mod rematch_tests {
    use super::{compact, json, Summary, Value};

    #[test]
    fn only_rematches_report_rushed_and_keep_the_original_finish_bits() {
        for mask in 0..8 {
            let row = json::obj(vec![
                ("results", json::arr((0..9).map(|i| json::num(i as f64)).collect())),
                ("time", json::num(92.5)),
                ("activated", json::arr(vec![])),
                ("empty", Value::Bool(mask & 1 != 0)),
                ("spurt", Value::Bool(mask & 2 != 0)),
                ("rush", json::num((mask >> 2) as f64)),
            ]);
            for (kind, expected) in [(Summary::Cm, mask & 3), (Summary::Rematch, mask)] {
                let result = compact(row.clone(), kind).unwrap();
                let fields = result.as_array().unwrap();
                assert_eq!(fields.len(), 5);
                assert_eq!(fields[4].as_i64(), Some(expected));
            }
        }
    }
}

#[cfg(test)]
mod balance_tests {
    use super::next_balance;

    #[test]
    fn damped_and_bounded() {
        assert_eq!(next_balance(0.0, 1.0, 1.02), 0.0);
        assert_eq!(next_balance(0.0, 0.0, 1.0), 0.0);
        assert!(next_balance(0.0, 1.0, 2.0) > 0.0);
        assert!(next_balance(0.0, 2.0, 1.0) < 0.0);
        assert_eq!(next_balance(0.7, 1.0, 8.0), 0.75);
        assert_eq!(next_balance(-0.45, 8.0, 1.0), -0.5);
    }
}

impl Pool {
    fn submit(
        &mut self,
        batch: &Arc<Batch>,
        n: usize,
    ) -> Result<mpsc::Receiver<Result<Reply, String>>, String> {
        let (tx, rx) = mpsc::channel();
        while self.workers.len() < n {
            let (send, receive) = mpsc::channel();
            std::thread::Builder::new()
                .name("advisor".into())
                .spawn(move || serve(receive))
                .map_err(|e| e.to_string())?;
            self.workers.push(send);
        }
        for worker in self.workers.iter().take(n) {
            worker
                .send((batch.clone(), tx.clone()))
                .map_err(|_| "Advisor thread stopped")?;
        }
        Ok(rx)
    }

    fn collect(
        &mut self,
        batch: &Arc<Batch>,
        threads: usize,
        allow_device: bool,
    ) -> Result<Rows, String> {
        let n = batch.end;
        let started = Instant::now();
        let mut host_done = started;
        let mut device_done = None;
        let rx = self.submit(batch, threads.min(n))?;
        if allow_device
            && batch.native
            && batch.gpu == 0
            && batch.summary != Summary::Full
            && self.device.is_none()
        {
            // The small first screen runs on the CPU while this thread opens
            // a private CUDA context for the subsequent large validation batch.
            self.device = Some(Device::open());
        }
        let mut ordered: Rows = (0..n).map(|_| (Value::Null, Meta::default())).collect();
        // Fewer, larger launches keep an endurance sweep from waiting on a
        // small trailing wave. The CPU handles a smaller share of those jobs.
        let per_stream = match (batch.twelve, batch.gpu) {
            (false, _) => 4250,
            (true, 22000..=23552) => 4580,
            _ => 3550,
        };
        let mut upload = self
            .device
            .as_mut()
            .and_then(Option::as_mut)
            .filter(|_| batch.gpu > 0)
            .map(|device| Upload {
                device,
                indices: Vec::with_capacity(batch.gpu),
                streams: batch.gpu.div_ceil(per_stream).clamp(1, 6),
                launched: 0,
                uploaded: 0,
            });
        let mut results = None;
        for _ in 0..n.div_ceil(batch.block) {
            let reply = rx.recv().map_err(|_| "Lost checkout race")??;
            if reply.first < batch.gpu {
                if let Some(active) = &mut upload {
                    if active.add(batch, &reply).is_none() {
                        upload = None;
                    } else if active.indices.len() == batch.gpu {
                        results = upload.take().and_then(Upload::finish);
                        device_done = Some(Instant::now());
                    }
                }
            }
            if reply.first >= batch.gpu {
                // Receiving can stall on a device fence. Measure completion
                // on the worker instead of timing the wait on this thread.
                host_done = host_done.max(reply.ready);
            }
            for (target, result) in ordered[reply.first..].iter_mut().zip(reply.rows) {
                *target = result;
            }
        }
        if let Some((indices, results)) = results {
            if let Some(done) = device_done {
                let host = host_done.duration_since(started).as_secs_f64();
                let device = done.duration_since(started).as_secs_f64();
                let adjust = &mut self.balance[batch.twelve as usize];
                *adjust = next_balance(*adjust, host, device);
                self.calibrated[batch.twelve as usize] = true;
            }
            for (ix, o) in indices.into_iter().zip(results) {
                let (answer, m) = &mut ordered[ix];
                if m.path == Path::Prepared {
                    m.finish(answer, &o, Path::Gpu, batch.summary);
                }
            }
        } else if batch.gpu > 0 {
            // No host buffer can be reused until outstanding transfers have
            // stopped. Drop synchronizes and destroys this private context.
            self.device = Some(None);
        }
        Ok(ordered)
    }

    pub(super) fn evaluate(&mut self, request: Value, threads: usize) -> Result<Value, String> {
        let Value::Object(mut map) = request else {
            return Err("Invalid batch".into());
        };
        let Some(Value::Array(entries)) = map.remove("advisorRaces") else {
            return Err("Expected race jobs".into());
        };
        let catalog = map.remove("skillData").ok_or("No catalog")?;
        let participants = match map.remove("advisorParticipants") {
            None => Vec::new(),
            Some(Value::Array(rows)) if !rows.is_empty() && rows.len() <= 40960 * 12 => rows
                .into_iter()
                .map(|v| Value::Shared(Arc::new(v)))
                .collect(),
            _ => return Err("Invalid participant dictionary".into()),
        };
        let n = entries.len();
        if !(1..=40960).contains(&n) || !(1..=32).contains(&threads) {
            return Err("Bad batch size".into());
        }
        let shared = map.remove("advisorCourse");
        // Nine-runner CM sends one header. A points schedule supplies a
        // dictionary of joint conditions with the index after the horses.
        let schedule = shared.as_ref().and_then(Value::as_array);
        if schedule.is_some_and(|v| v.is_empty() || v.len() > 4096) {
            return Err("Invalid race schedule".into());
        }
        let judges = map
            .remove("advisorPopularity")
            .map(|v| Judges::parse(&v, schedule.map_or(1, Vec::len)).map(Arc::new))
            .transpose()?;
        let extra = usize::from(schedule.is_some());
        let all_nine = entries.iter().all(|r| {
            if shared.is_some() {
                r.as_array().is_some_and(|a| a.len() == 11 + extra)
            } else {
                r.get("horses")
                    .and_then(Value::as_array)
                    .is_some_and(|a| a.len() == 9)
            }
        });
        let twelve = !all_nine
            && entries.iter().all(|r| {
                if shared.is_some() {
                    r.as_array().is_some_and(|a| a.len() == 14 + extra)
                } else {
                    r.get("horses")
                        .and_then(Value::as_array)
                        .is_some_and(|a| a.len() == 12)
                }
            });
        let summary = match map.get("advisorSummary") {
            None | Some(Value::Bool(false)) => Summary::Full,
            Some(Value::Bool(true)) if all_nine => Summary::Cm,
            Some(Value::String(mode)) if mode == "rematch" && all_nine => Summary::Rematch,
            Some(Value::String(mode)) if mode == "points" && twelve => Summary::Points,
            _ => return Err("Invalid summary format for lineup".into()),
        };
        let mut watch = [0; 8];
        if let Some(value) = map.get("advisorSpurtWatch") {
            let ids = value.as_array().ok_or("Expected spurt skill ids")?;
            if !matches!(summary, Summary::Cm | Summary::Rematch) || ids.is_empty() || ids.len() > watch.len() {
                return Err("Invalid spurt watch for CM".into());
            }
            for (slot, id) in watch.iter_mut().zip(ids) {
                *slot = id.as_i64().filter(|&n| (1..=2147483647).contains(&n))
                    .ok_or("Invalid spurt skill id")? as i32;
            }
        }
        // Validate once per packet. The same batch can contain ordinary
        // checks, omissions and a screening heat, selected per compact row.
        let draws = if let Some(value) = map.remove("advisorRolls") {
            if !matches!(summary, Summary::Cm | Summary::Rematch)
                || !matches!(shared, Some(Value::Object(_)))
            {
                return Err("Skill draw schedules require compact CM races".into());
            }
            let schedule = retail_initialization::draw_schedule(&value, 192)?;
            Some(Value::Shared(Arc::new(schedule)))
        } else {
            None
        };
        let mut panel = Panel::parse(map.remove("advisorObserve"), n, all_nine, twelve)?;
        let margins = map.get("advisorMargins").and_then(Value::as_bool) == Some(true);
        if margins && (panel.is_none() || summary != Summary::Cm) {
            return Err("Margins require observed CM races".into());
        }
        let native = map.get("accelerate").and_then(Value::as_bool) == Some(true)
            && native()
            && std::env::var_os("UMALYTICS_ADVISOR_REFERENCE").is_none();
        // Recovery packets explicitly bypass both device creation and launch.
        let allow_device = map.get("advisorCpuOnly").and_then(Value::as_bool) != Some(true);
        let mut tracks = BTreeMap::new();
        if native {
            let courses = match &shared {
                Some(Value::Array(options)) => options.as_slice(),
                Some(value) => std::slice::from_ref(value),
                None => entries.as_slice(),
            };
            for course in courses {
                if let Some(id) = course.get("courseId").and_then(Value::as_i64) {
                    let next = tracks.len();
                    if next >= MAX_LAYOUTS {
                        break;
                    }
                    tracks.entry(id as i32).or_insert((next, OnceLock::new()));
                }
            }
        }
        // The longest courses set the tail latency of the device. On a
        // mixed-distance sweep a few short CPU jobs leave the host
        // idle for much of the final wave. Reserve the endurance layouts
        // for the host only when their predicted cost fits that window.
        let multiple = schedule.is_some() && tracks.len() > 1;
        let longest = if multiple {
            let courses = bundled_courses()?;
            tracks
                .keys()
                .filter_map(|id| {
                    courses
                        .get(&id.to_string())
                        .and_then(|opt| opt.get("distance"))
                        .and_then(Value::as_i64)
                })
                .max()
                .unwrap_or(0)
        } else {
            0
        };
        let long = longest > 2600;
        let small = n < 24000;
        let host_endurance = long && (15000..32000).contains(&n) && threads >= 12;
        let per_thread = match (twelve, small, long) {
            (true, false, true) if host_endurance => 372,
            (false, _, _) if n >= 34000 => 565,
            (true, _, _) if n >= 34000 => 605,
            (true, true, true) => 288,
            (true, false, true) => 532,
            (true, true, false) => 350,
            (true, false, false) => 450,
            (false, true, _) => 335,
            (false, false, _) => 410,
        };
        let base = (threads * per_thread).min(n / 3);
        // Each Advisor invocation owns a fresh pool. Seed it with just
        // the last successful correction for this engine and field class.
        let slot = twelve as usize;
        if !self.calibrated[slot] {
            if let Some(value) = map.get("advisorHostHint").and_then(Value::as_f64) {
                self.balance[slot] = value.clamp(-0.5, 0.75);
            }
        }
        let adjustment = if map.get("advisorFixedSplit").and_then(Value::as_bool) == Some(true) {
            0.0
        } else {
            self.balance[twelve as usize]
        };
        let reserve = ((base as f64 * (1.0 + adjustment)).round() as usize).min(n / 2);
        // Keep the device memory ceiling unchanged for larger comparisons.
        let want = n.saturating_sub(reserve).min(32768) / 64 * 64;
        let gpu = if allow_device
            && native
            && (all_nine || twelve)
            && n >= 5500
            && self
                .device
                .get_or_insert_with(Device::open)
                .as_mut()
                .and_then(|d| d.prepare(want))
                .is_some()
        {
            want
        } else {
            0
        };
        // Similar courses make the loop lengths within a warp more even.
        // Stable order within each layout keeps paired opponents together.
        let mut entries = entries;
        let mut permutation = Vec::new();
        if let Some(options) = schedule.filter(|_| gpu > 0 && tracks.len() > 1) {
            let courses = bundled_courses()?;
            let lengths = options
                .iter()
                .map(|option| {
                    let id = option.get_i64("courseId")?;
                    let distance = courses
                        .get(&id.to_string())
                        .ok_or("Unknown course")?
                        .get_i64("distance")?;
                    Ok::<_, String>((std::cmp::Reverse(distance), id))
                })
                .collect::<Result<Vec<_>, _>>()?;
            let mut keyed = Vec::with_capacity(n);
            for (i, row) in entries.into_iter().enumerate() {
                let index = row
                    .as_array()
                    .and_then(|v| v.last())
                    .and_then(Value::as_i64)
                    .ok_or("Missing course index")?;
                let key = *lengths.get(index as usize).ok_or("Missing course")?;
                keyed.push((key, i, row));
            }
            keyed.sort_unstable_by_key(|v| (v.0, v.1));
            if host_endurance {
                keyed.rotate_left(n - gpu);
            }
            (permutation, entries) = keyed.into_iter().map(|(_, i, v)| (i, v)).unzip();
        }
        let block = if gpu > 0 {
            32
        } else {
            (n / (4 * threads)).clamp(1, 4)
        };
        let batch = Arc::new(Batch {
            entries,
            catalog,
            judges,
            participants,
            next: AtomicUsize::new(0),
            native,
            tracks,
            twelve,
            shared,
            draws,
            observe: panel.is_some(),
            gpu,
            end: n,
            block,
            watch,
            summary,
        });
        let mut ordered = match self.collect(&batch, threads, allow_device) {
            Ok(rows) => rows,
            Err(e) => {
                if gpu > 0 {
                    self.device = Some(None);
                }
                return Err(e);
            }
        };
        // Retry only incomplete GPU jobs. Reference fallbacks retain the
        // complete specification and run the same original seed from scratch.
        let missing: Vec<_> = ordered
            .iter()
            .enumerate()
            .filter(|(_, (_, m))| m.path == Path::Prepared)
            .map(|(i, _)| i)
            .collect();
        if !missing.is_empty() {
            let retry = Arc::new(Batch {
                entries: missing.iter().map(|&i| batch.entries[i].clone()).collect(),
                catalog: batch.catalog.clone(),
                judges: batch.judges.clone(),
                participants: batch.participants.clone(),
                next: AtomicUsize::new(0),
                native: false,
                tracks: Default::default(),
                twelve,
                shared: batch.shared.clone(),
                draws: batch.draws.clone(),
                observe: batch.observe,
                gpu: 0,
                end: missing.len(),
                block: 2,
                watch,
                summary,
            });
            for (i, row) in missing
                .into_iter()
                .zip(self.collect(&retry, threads, false)?)
            {
                ordered[i] = row;
            }
        }
        if !permutation.is_empty() {
            let mut restored: Rows = (0..n).map(|_| (Value::Null, Meta::default())).collect();
            for (index, item) in permutation.into_iter().zip(ordered) {
                restored[index] = item;
            }
            ordered = restored;
        }
        // Optional sidecar preserves existing compact result and margin layouts.
        let mut opportunities = (watch[0] != 0).then(|| Vec::with_capacity(n));
        let mut health = (map.get("advisorFinishHp").and_then(Value::as_bool) == Some(true))
            .then(|| Vec::with_capacity(n));
        let mut output = Vec::with_capacity(n);
        let (mut gpu, mut reference) = (0, 0);
        for (mut row, meta) in ordered {
            match meta.path {
                Path::Reference => reference += 1,
                Path::Gpu => gpu += 1,
                Path::Host => (),
                Path::Prepared => return Err("Incomplete checkout".into()),
            }
            if let Some(panel) = &mut panel {
                panel.add(output.len(), &meta, margins.then_some(&mut row))?;
            }
            if let Some(values) = &mut opportunities {
                values.push(if meta.path == Path::Reference {
                    Value::Null
                } else {
                    json::num(meta.opportunity as f64)
                });
            }
            if let Some(values) = &mut health {
                let hp = meta.finish_hp.filter(|v| (0.0..=1.0).contains(v))
                    .ok_or("Missing finish HP")?;
                values.push(json::num((hp * 10000.).round()));
            }
            output.push(row);
        }
        let mut response = vec![
            ("advisorResults", Value::Array(output)),
            ("accelerated", json::num(gpu as f64)),
            ("advisorHostAdjustment", json::num(adjustment)),
            ("advisorNextHint", json::num(self.balance[slot])),
            (
                "gpuReady",
                Value::Bool(allow_device && matches!(self.device, Some(Some(_)))),
            ),
            ("reference", json::num(reference as f64)),
        ];
        if let Some(values) = opportunities {
            response.push(("advisorSpurtRanks", Value::Array(values)));
        }
        if let Some(values) = health {
            response.push(("advisorFinishHp", Value::Array(values)));
        }
        if let Some(panel) = panel {
            response.push(("advisorObservations", panel.report()));
        }
        Ok(json::obj(response))
    }
}

pub(super) fn compact_horse(row: &[Value]) -> Result<HorseInputSpec, String> {
    if row.len() != 17 {
        return Err("Expected 17 runner fields".into());
    }
    let num = |j: usize| {
        row[j]
            .as_f64()
            .filter(|n| n.is_finite())
            .ok_or("Invalid runner number")
    };
    let word = |j: usize| {
        row[j]
            .as_str()
            .map(str::to_owned)
            .ok_or("Invalid runner label")
    };
    let id = |v: &Value| {
        v.as_f64()
            .filter(|n| n.fract() == 0. && (1.0..=2147483647.0).contains(n))
            .map(|n| n as i32)
            .ok_or("Invalid skill ID")
    };
    let raw = row[12].as_array().ok_or("Expected skills")?;
    let mut skills = Vec::with_capacity(raw.len());
    for entry in raw {
        let (sid, lvl, unique) = if let Some(v) = entry.as_array() {
            if v.len() != 2 {
                return Err("Expected a unique skill ID and level".into());
            }
            (id(&v[0])?, id(&v[1])?, true)
        } else {
            (id(entry)?, 1, false)
        };
        skills.push((sid.to_string(), lvl, unique));
    }
    Ok(HorseInputSpec {
        speed: num(0)?,
        stamina: num(1)?,
        power: num(2)?,
        guts: num(3)?,
        wisdom: num(4)?,
        strategy_str: word(5)?,
        team_rank: 0,
        chara_id: num(6)? as i64,
        fans: num(7)?.max(0.),
        wins: num(8)?.max(0.),
        distance_aptitude_str: word(9)?,
        surface_aptitude_str: word(10)?,
        strategy_aptitude_str: word(11)?,
        skills,
        team_id: num(13)? as i64,
        gate_index: num(14)? as i32,
        mood: num(15)? as i32,
        popularity: num(16)? as i32,
    })
}
