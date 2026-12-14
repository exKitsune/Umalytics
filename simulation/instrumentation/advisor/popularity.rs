// Pack immutable eligibility once per course. The engine still applies
// bonuses in checkout order, excluding the paired control's omitted skill.
use super::*;
use std::collections::HashMap;

struct Bonus {
    condition: usize,
    rows: Vec<(usize, f64, bool)>,
}
pub(super) struct Judges {
    bonuses: HashMap<i64, Bonus>,
    masks: Vec<Vec<u64>>,
}

fn number(v: &Value) -> Result<f64, String> {
    v.as_f64()
        .filter(|x| x.is_finite())
        .ok_or_else(|| "Invalid popularity input".into())
}
fn index(v: &Value) -> Result<usize, String> {
    number(v)
        .ok()
        .filter(|x| x.fract() == 0. && *x >= 0. && *x < 281474976710656.)
        .map(|x| x as usize)
        .ok_or_else(|| "Invalid bonus index".into())
}
fn list(v: &Value) -> Result<&[Value], String> {
    v.as_array()
        .map(Vec::as_slice)
        .ok_or_else(|| "Invalid popularity row".into())
}
impl Judges {
    pub(super) fn parse(src: &Value, n: usize) -> Result<Self, String> {
        let mut bonuses = HashMap::new();
        for value in src.get_array("bonuses")? {
            let [id, condition, entries] = list(value)? else {
                return Err("Invalid bonus".into());
            };
            let mut rows = Vec::new();
            for entry in list(entries)? {
                let [stat, amount, lot] = list(entry)? else {
                    return Err("Invalid bonus".into());
                };
                let j = index(stat)?;
                if j >= 3 {
                    return Err("Invalid bonus stat".into());
                }
                rows.push((
                    j,
                    number(amount)?,
                    lot.as_bool().ok_or("Invalid bonus type")?,
                ));
            }
            if bonuses
                .insert(
                    index(id)? as i64,
                    Bonus {
                        condition: index(condition)?,
                        rows,
                    },
                )
                .is_some()
            {
                return Err("Duplicate bonus".into());
            }
        }
        let mut masks = Vec::new();
        for value in src.get_array("courses")? {
            let mut table = Vec::new();
            for x in list(value)? {
                table.push(index(x)? as u64);
            }
            masks.push(table);
        }
        if masks.len() != n {
            return Err("Popularity schedule mismatch".into());
        }
        Ok(Self { bonuses, masks })
    }

    // Rank the original lineup before the engine puts it in gate order.
    pub(super) fn places(
        &self,
        horses: &[Value],
        course: usize,
        omit: Option<&str>,
    ) -> Result<[i32; 12], String> {
        let mut gates = [0; 12];
        let mut gut = [0.; 12];
        let mut wit = [0.; 12];
        let mut x = [[0.; 12]; 3];
        let masks = self.masks.get(course).ok_or("Missing popularity course")?;
        let skip = omit
            .map(|v| v.parse::<i64>())
            .transpose()
            .map_err(|_| "Invalid omission")?;
        let n = horses.len();
        if !matches!(n, 9 | 12) {
            return Err("Invalid popularity roster".into());
        }
        for (i, horse) in horses.iter().enumerate() {
            let h = list(horse)?;
            if h.len() != 17 {
                return Err("Invalid popularity participant".into());
            }
            let style = match h[5].as_str() {
                Some("Nige" | "Oonige") => 0,
                Some("Senkou") => 1,
                Some("Sasi") => 2,
                Some("Oikomi") => 3,
                _ => return Err("Invalid popularity strategy".into()),
            };
            gates[i] = index(&h[14])?;
            if gates[i] >= n {
                return Err("Invalid gate".into());
            }
            let bit = 1u64 << (12 * style + gates[i]);
            gut[i] = number(&h[3])?;
            wit[i] = number(&h[4])?;
            let chance = (1. - 90. / wit[i].max(1.)).max(0.2);
            let mut bonus = [0.; 3];
            for s in list(&h[12])? {
                let id = index(s.as_array().and_then(|a| a.first()).unwrap_or(s))? as i64;
                if i == 0 && skip == Some(id) {
                    continue;
                }
                let b = self.bonuses.get(&id).ok_or("Missing skill bonus")?;
                if masks.get(b.condition).ok_or("Missing skill eligibility")? & bit != 0 {
                    for &(j, v, lot) in &b.rows {
                        bonus[j] += v * (if lot { chance } else { 1. });
                    }
                }
            }
            let grade = |j: usize| {
                h[j].as_str()
                    .filter(|s| s.len() == 1)
                    .and_then(|s| "SABCDEFG".find(s))
                    .ok_or("Invalid grade")
            };
            let dist = grade(9)?;
            let ground = grade(10)?;
            let mood = 1. + number(&h[15])? * 0.02;
            x[0][i] =
                (number(&h[0])? + bonus[0]) * mood * [1.05, 1., 0.9, 0.8, 0.6, 0.4, 0.2, 0.1][dist];
            x[1][i] = (number(&h[1])? + bonus[1]) * mood;
            x[2][i] = (number(&h[2])? + bonus[2])
                * mood
                * [1., 1., 1., 1., 1., 0.6, 0.5, 0.4][dist]
                * [1.05, 1., 0.9, 0.8, 0.7, 0.5, 0.3, 0.1][ground];
        }
        standardize(&mut gut[..n])?;
        standardize(&mut wit[..n])?;
        for i in 0..n {
            x[0][i] *= gut[i].sqrt();
            x[1][i] = x[1][i] * gut[i].powf(0.8) * wit[i].powf(0.6);
            x[2][i] *= wit[i].sqrt();
        }
        for values in &mut x {
            standardize(&mut values[..n])?;
        }
        let mut totals = [1.; 12];
        for values in &x {
            let places = rank(values, &gates, n)?;
            for i in 0..n {
                let high = x[0][i] > 70. || x[1][i] > 70. || x[2][i] > 70.;
                let v = values[i];
                let power = if v > 55. {
                    v
                } else if high {
                    v.powf(0.8)
                } else {
                    v.powf(v - 54.)
                };
                let add = match places[i] {
                    1 => 2.,
                    2 => 1.,
                    3 => 0.5,
                    4 | 5 => 0.2,
                    _ => 0.,
                };
                totals[i] *= power + add;
            }
        }
        rank(&totals, &gates, n)
    }
}

// Match CPython 3.12+'s compensated sum on the desktop host.
fn sum(values: impl Iterator<Item = f64>) -> f64 {
    let (mut hi, mut lo) = (0.0_f64, 0.);
    for x in values {
        let total = hi + x;
        lo += if hi.abs() >= x.abs() {
            (hi - total) + x
        } else {
            (x - total) + hi
        };
        hi = total;
    }
    hi + lo
}
fn standardize(x: &mut [f64]) -> Result<(), String> {
    let mean = sum(x.iter().copied()) / x.len() as f64;
    let sd = (sum(x.iter().map(|v| (v - mean).powf(2.))) / x.len() as f64).sqrt();
    if !sd.is_finite() {
        return Err("Invalid popularity statistics".into());
    }
    for v in x {
        *v = if sd > 1e-10 {
            50. + 10. * (*v - mean) / sd
        } else {
            50.
        };
    }
    Ok(())
}
fn rank(values: &[f64; 12], gates: &[usize; 12], n: usize) -> Result<[i32; 12], String> {
    if !values[..n].iter().all(|x| x.is_finite()) {
        return Err("Invalid popularity totals".into());
    }
    let mut indices: [usize; 12] = std::array::from_fn(|i| i);
    indices[..n].sort_unstable_by(|&i, &j| {
        values[j]
            .partial_cmp(&values[i])
            .unwrap()
            .then_with(|| (gates[i], i).cmp(&(gates[j], j)))
    });
    let mut ranks = [0; 12];
    for (i, &j) in indices[..n].iter().enumerate() {
        ranks[j] = i as i32 + 1;
    }
    Ok(ranks)
}
