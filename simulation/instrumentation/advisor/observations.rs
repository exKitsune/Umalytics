//! Private, packet-local rival summaries. A token identifies a real team,
//! independent of mood, gate order and the participant dictionary.
//! Never export frames, identities or separate per-tick activation events.
use super::*;

#[derive(Default)]
pub(super) struct FieldLog {
    // Gate order. A runner can have up to 100 purchases in the desktop.
    active: [u128; 12],
    delay: [f32; 12],
    early: [u32; 12],
    time: [f32; 12],
    // Pending details can be absent, repeated or reordered by the lottery.
    slots: [[u8; 32]; 12],
    sizes: [usize; 12],
}

fn index(horse: &HorseInputSpec, sid: i64) -> Option<usize> {
    horse.skills.iter().position(|entry| entry.0.parse::<i64>() == Ok(sid))
}

impl FieldLog {
    fn observe_casts(&mut self, field: &RaceField, spec: &RaceSpec) {
        for (i, cell) in field.solvers.iter().enumerate() {
            for &sid in &cell.borrow().activated_ids_this_tick {
                if let Some(k) = index(&spec.horses[i], sid) {
                    self.active[i] |= 1u128 << k;
                }
            }
        }
    }

    pub(super) fn layout(&mut self, src: &Start, spec: &RaceSpec) {
        for (i, horse) in spec.horses.iter().enumerate() {
            let e = &src.entry[i];
            // Map the numeric ID once per input skill instead of parsing
            // the entire inventory separately for each pending detail.
            let mut ids = [0; 100];
            for (v, skill) in ids.iter_mut().zip(&horse.skills) {
                *v = skill.0.parse::<i32>().unwrap_or(0);
            }
            for (slot,d) in self.slots[i].iter_mut().zip(&src.detail[e.begin as usize..e.end as usize]) {
                *slot = ids[..horse.skills.len()].iter().position(|&id| id == d.sid)
                    .map_or(0, |k| (k + 1) as u8);
            }
        }
    }

    pub(super) fn finish(&mut self, outcome: &Outcome, n: usize) {
        for i in 0..n {
            self.early[i] = outcome.early[i];
            self.time[i] = outcome.finish[i];
            let mut used = outcome.used[i];
            while used != 0 {
                let k = self.slots[i][used.trailing_zeros() as usize];
                if k != 0 {
                    self.active[i] |= 1u128 << (k - 1);
                }
                used &= used - 1;
            }
        }
    }
}

impl Job<'_> {
    pub(crate) fn native_program(&self) -> bool {
        self.src.is_some()
    }

    pub(crate) fn start_log(&mut self, field: &RaceField, spec: &RaceSpec) -> Result<(), String> {
        if self.batch.observe {
            let mut log = Box::<FieldLog>::default();
            for (i, horse) in spec.horses.iter().enumerate() {
                if horse.skills.len()>100 {
                    return Err("Oversize observed inventory".into());
                }
                log.sizes[i] = horse.skills.len();
                log.delay[i] = field.solvers[i].borrow().start_delay as f32;
            }
            log.observe_casts(field, spec);
            self.meta.runners = field.n;
            self.meta.log = Some(log);
        }
        Ok(())
    }

    pub(crate) fn log_tick(&mut self, field: &RaceField, spec: &RaceSpec, tick: usize) {
        if let Some(log) = &mut self.meta.log {
            log.observe_casts(field, spec);
            if tick == 150 {
                for i in 0..field.n {
                    log.early[i] = field.order_of(i) as u32;
                }
            }
        }
    }

    pub(crate) fn log_finish(&mut self, times: &[Option<f64>]) {
        if let Some(log) = &mut self.meta.log {
            for (i,time) in times.iter().enumerate() {
                log.time[i] = time.unwrap_or(0.) as f32;
            }
        }
    }
}

#[derive(Default)]
struct Runner {
    appearances: u32,
    wins: u32,
    team_wins: u32,
    rank: u32,
    early: u32,
    time: f64,
    gap: f64,
    delay: f64,
    good: u32,
    active: Vec<u32>,
}

impl Runner {
    fn report(self) -> Value {
        let num = json::num;
        let mut values = vec![num(self.appearances as f64),num(self.wins as f64),
            num(self.team_wins as f64),num(self.rank as f64),num(self.early as f64),
            num((self.time*1000.).round()),num((self.gap*1000.).round()),
            num((self.delay*1000000.).round()),num(self.good as f64)];
        values.extend(self.active.into_iter().map(|count| num(count as f64)));
        Value::Array(values)
    }
}

pub(super) struct Panel {
    start: usize,
    teams: usize,
    labels: Vec<usize>,
    rows: std::collections::HashMap<usize,[Runner;3]>,
}

impl Panel {
    pub(super) fn parse(value: Option<Value>, n: usize, nine: bool, twelve: bool)
        -> Result<Option<Self>,String> {
        let Some(value) = value else { return Ok(None) };
        let input = value.as_array().ok_or("Missing observation labels")?;
        let number = |v: &Value| v.as_f64().filter(|x| (0.0..=65535.).contains(x) && x.fract()==0.)
            .map(|x| x as usize).ok_or("Invalid observation label");
        let teams = if nine { 2 } else { 1 };
        if (!nine && !twelve) || input.len()!=1+n*teams {
            return Err("Invalid observation count".into());
        }
        let start = number(&input[0])?;
        if !(1..=3).contains(&start) || (nine && start!=3) {
            return Err("Invalid opponent slots".into());
        }
        let labels = input[1..].iter().map(number).collect::<Result<Vec<_>,_>>()?;
        Ok(Some(Self { start, teams, labels, rows: Default::default() }))
    }

    pub(super) fn add(&mut self, row: usize, meta: &Meta, margins: Option<&mut Value>) -> Result<(),String> {
        let log = meta.log.as_ref().ok_or("Missing opponent observations")?;
        let n = meta.runners;
        let mut slots = [0;12];
        let mut winner = 0;
        for i in 0..n {
            if !log.time[i].is_finite() || log.time[i]<=0. || !(1..=n).contains(&(log.early[i] as usize)) {
                return Err("Incomplete observed field".into());
            }
            slots[meta.perm[i]] = i;
            if log.time[i]<log.time[winner] { winner = i; }
        }
        // For screening, retain just two signed gaps. Always use original
        // lineup slots after restoring gate order. A tie still uses the
        // worker's adjudicated places, never a rounded gap.
        if let Some(summary) = margins {
            let Value::Array(values) = summary else {
                return Err("Margins require a compact CM summary".into());
            };
            let finish = log.time[slots[0]];
            let fastest = |runners: &[usize]| {
                let time = runners.iter().map(|&j| log.time[j]).fold(f32::INFINITY, f32::min);
                json::num(((time - finish) as f64 * 10000.).round())
            };
            values.push(fastest(&slots[3..n]));
            values.push(fastest(&slots[1..3]));
        }
        for team in 0..self.teams {
            let token = self.labels[row*self.teams+team];
            let base = self.start+3*team;
            let team_win = (base..base+3).contains(&meta.perm[winner]);
            let entries = self.rows.entry(token).or_default();
            for (member, runner) in entries.iter_mut().enumerate() {
                let i = slots[base+member];
                let time = log.time[i];
                if runner.appearances==0 { runner.active.resize(log.sizes[i],0); }
                if runner.active.len()!=log.sizes[i] { return Err("Changed opponent inventory".into()); }
                runner.appearances += 1;
                runner.wins += u32::from(winner==i);
                runner.team_wins += u32::from(team_win);
                runner.rank += 1+(0..n).filter(|&j| log.time[j]<time || (j<i && log.time[j]==time)).count() as u32;
                runner.early += log.early[i];
                runner.time += time as f64;
                runner.gap += (time-log.time[winner]) as f64;
                runner.delay += log.delay[i] as f64;
                runner.good += u32::from((log.delay[i] as f64)<0.02);
                let mut active = log.active[i];
                while active!=0 {
                    runner.active[active.trailing_zeros() as usize] += 1;
                    active &= active-1;
                }
            }
        }
        Ok(())
    }

    pub(super) fn report(self) -> Value {
        let mut rows: Vec<_> = self.rows.into_iter().collect();
        rows.sort_unstable_by_key(|(id,_)| *id);
        Value::Array(rows.into_iter().map(|(key,team)| {
            let mut row = vec![json::num(key as f64)];
            row.extend(team.into_iter().map(Runner::report));
            Value::Array(row)
        }).collect())
    }
}
