// Capture only the predicates left dynamic by the real condition compiler.
// OR branches retain their sampled half-open windows. A header's op is the
// number of conjuncts. Unsupported terms make export decline the entire race.
#[derive(Clone, Default)]
pub(crate) struct Rules {
    pub(crate) terms: Vec<crate::checkout_state::Term>,
}

pub(crate) fn above(x: f64) -> f32 {
    let y = x as f32;
    if (y as f64) < x && y < 0. {
        f32::from_bits(y.to_bits() - 1)
    } else if (y as f64) < x {
        f32::from_bits(y.to_bits() + 1)
    } else {
        y
    }
}

impl Rules {
    fn add(&mut self, key: &str, op: CmpKind, arg: f64) {
        use crate::checkout_state::Term;
        let kind = crate::checkout_state::predicate_id(key);
        let kind = if arg as f32 as f64 == arg && arg.abs() <= 1_000_000. {
            kind
        } else {
            -1
        };
        self.terms.push(Term {
            kind,
            op: op as i32,
            arg: arg as f32,
            value: 0.,
        });
    }
    pub(crate) fn limits(&mut self, at: usize, ranges: &[Region]) {
        use crate::checkout_state::Term;
        let length = self.terms.len() - at;
        if ranges.is_empty() {
            self.terms.truncate(at);
            self.terms.push(Term {
                kind: 0,
                op: 0,
                arg: 0.,
                value: 0.,
            });
            return;
        }
        if ranges.len() == 1 {
            self.terms.insert(
                at,
                Term {
                    kind: 0,
                    op: length as i32,
                    arg: above(ranges[0].start),
                    value: above(ranges[0].end),
                },
            );
        } else {
            let tail = self.terms.split_off(at);
            for range in ranges {
                self.terms.push(Term {
                    kind: 0,
                    op: length as i32,
                    arg: above(range.start),
                    value: above(range.end),
                });
                self.terms.extend_from_slice(&tail);
            }
        }
    }
}
