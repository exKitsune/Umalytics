// A draw schedule consumes the same rolls for unowned alternatives without
// equipping them. Both Advisor paths validate the IDs before decoding facts.
pub(crate) fn draw_schedule(value: &Value, limit: usize) -> Result<Value, String> {
    let keys = value.as_array().ok_or("Expected a skill draw schedule")?;
    if keys.is_empty() || keys.len() > limit {
        return Err("Invalid skill draw schedule length".into());
    }
    // Flat schedules already guarantee global uniqueness by numeric order.
    // Grouped slots are sorted on their lowest ID and may interleave.
    let mut seen = keys
        .iter()
        .any(|v| matches!(v, Value::Array(_)))
        .then(std::collections::HashSet::new);
    let mut id = |v: &Value, previous: i32| -> Result<i32, String> {
        let n = v.as_f64().ok_or("Expected a numeric skill ID")?;
        if !(n > previous as f64 && n <= i32::MAX as f64 && n.fract() == 0.) {
            return Err("Skill draw IDs must be positive, unique and sorted".into());
        }
        let n = n as i32;
        if let Some(ref mut used) = seen {
            if !used.insert(n) || used.len() > limit {
                return Err("Repeated skill or too many skill draw IDs".into());
            }
        }
        Ok(n)
    };
    let mut ids = Vec::with_capacity(keys.len());
    let mut previous = 0;
    for key in keys {
        if let Value::Array(members) = key {
            if !(2..=limit).contains(&members.len()) {
                return Err("Invalid skill tier slot length".into());
            }
            previous = id(&members[0], previous)?;
            let mut slot = Vec::with_capacity(members.len());
            slot.push(Value::String(previous.to_string()));
            let mut last = previous;
            for tier in &members[1..] {
                last = id(tier, last)?;
                slot.push(Value::String(last.to_string()));
            }
            ids.push(Value::Array(slot));
        } else {
            previous = id(key, previous)?;
            ids.push(Value::String(previous.to_string()));
        }
    }
    Ok(Value::Array(ids))
}

// Only one mutually exclusive tier gets the slot. When none is equipped,
// the first tier consumes its draws but contributes no effects or delay.
fn slot_skill<'a>(
    value: &'a Value,
    equipped: &[(String, i32, bool)],
    skills: &Value,
    facts: &mut SkillFactsCache,
) -> Result<(&'a String, bool, std::rc::Rc<SkillFacts>), String> {
    let ids = match value {
        Value::Array(ids) => ids.as_slice(),
        _ => std::slice::from_ref(value),
    };
    let Some(Value::String(first)) = ids.first() else {
        return Err("Expected validated skill ID".into());
    };
    let mut sid = first;
    let owns = |id: &String| equipped.iter().any(|s| &s.0 == id);
    let mut active = owns(sid);
    let mut f = facts.facts(skills, sid)?;
    for item in &ids[1..] {
        let Value::String(tier) = item else {
            return Err("Expected validated tier ID".into());
        };
        let other = facts.facts(skills, tier)?;
        if f.random_terms != other.random_terms || f.wisdom_checked != other.wisdom_checked {
            return Err("Tier lotteries differ".into());
        }
        if owns(tier) {
            if active {
                return Err("Conflicting equipped tiers".into());
            }
            active = true;
            sid = tier;
            f = other;
        }
    }
    Ok((sid, active, f))
}

#[cfg(test)]
mod schedule_tests {
    use super::*;

    #[test]
    fn draw_schedule_is_bounded_and_canonical() {
        for text in [
            "[]",
            "[1,2,3]",
            "[1,1]",
            "[9,8]",
            "[0]",
            "[1.1]",
            "[2147483648]",
            "[\"1\"]",
            "true",
        ] {
            assert!(
                draw_schedule(&crate::json::parse(text).unwrap(), 2).is_err(),
                "{text}"
            );
        }
        let ids = draw_schedule(&crate::json::parse("[7,210001111]").unwrap(), 2).unwrap();
        assert_eq!(crate::json::to_string(&ids), r#"["7","210001111"]"#);
    }

    #[test]
    fn tier_slots_are_disjoint_and_bounded_by_total_members() {
        let parse = |s| draw_schedule(&crate::json::parse(s).unwrap(), 4);
        for text in [
            "[[]]",
            "[[1]]",
            "[[2,1]]",
            "[[1,1]]",
            "[[1,2],2]",
            "[[1,4],[2,4]]",
            "[2,[1,3]]",
            "[[1,3],2,4,5]",
            "[[1,[2,3]]]",
        ] {
            assert!(parse(text).is_err(), "{text}");
        }
        let ids = parse("[[1,4],2,3]").unwrap();
        assert_eq!(crate::json::to_string(&ids), r#"[["1","4"],"2","3"]"#);
    }

    #[test]
    fn tier_uses_its_own_effect_and_cannot_hide_a_second_purchase() {
        let skills = crate::json::parse(r#"{
            "1":{"wisdomCheck":1,"alternatives":[{"condition":"always==1","effects":[]}]},
            "2":{"wisdomCheck":1,"alternatives":[{"condition":"always==1","effects":[{"type":10,"target":1,"modifier":5000}]}]},
            "3":{"wisdomCheck":0,"alternatives":[{"condition":"always==1","effects":[]}]},
            "4":{"wisdomCheck":1,"alternatives":[{"condition":"corner_random==1","effects":[]}]}
        }"#).unwrap();
        let mut cache = SkillFactsCache::default();
        let pair = crate::json::parse(r#"["1","2"]"#).unwrap();
        let (id, active, f) = slot_skill(&pair, &[], &skills, &mut cache).unwrap();
        assert_eq!(id, "1");
        assert!(!active && f.delay_factors.is_empty());
        let owned = [("2".to_string(), 1, false), ("1".to_string(), 1, false)];
        let (id, active, f) = slot_skill(&pair, &owned[..1], &skills, &mut cache).unwrap();
        assert_eq!(id, "2");
        assert!(active && f.delay_factors == [0.5]);
        assert!(slot_skill(&pair, &owned, &skills, &mut cache).is_err());
        for text in [r#"["1","3"]"#, r#"["1","4"]"#] {
            let mismatch = crate::json::parse(text).unwrap();
            assert!(slot_skill(&mismatch, &[], &skills, &mut cache).is_err());
        }
    }
}

impl PreparedInitialization {
    pub(crate) fn for_checkout(
        horses: &[crate::HorseInputSpec],
        course: &'static Value,
        skills: &Value,
        parameters: &Value,
        facts: &mut SkillFactsCache,
        player: usize,
        rolls: Option<&Value>,
    ) -> Result<Self, String> {
        let styles = ["", "RunningOut", "Proceding", "Insertion", "Chasing"];
        let mut prepared = Vec::with_capacity(horses.len());
        for (slot, h) in horses.iter().enumerate() {
            let mut row = PreparedHorse {
                triggers: Vec::new(),
                skills: Vec::with_capacity(h.skills.len()),
                delay_modifiers: Vec::new(),
                wisdom_chance: (100.
                    - 9000.
                        / crate::race_solver_builder::ranked_base_stat(
                            h.wisdom,
                            h.mood,
                            h.team_rank,
                        ))
                .max(20.),
                force_coefficient: 0.,
            };
            let style = crate::Strategy::parse_str(&h.strategy_str)?.base_running_style();
            if (1..=4).contains(&style) {
                row.force_coefficient = number(
                    parameters,
                    &format!("forceInMoveTargetSpeedAdd{}", styles[style as usize]),
                )?;
            }
            // Share the focal runner's trigger windows and Wit checks for
            // comparisons. Only actual purchases reach delay, popularity and
            // the solver. Rivals always use their real skill inventories.
            let mut draw = |sid: &String, purchased: bool, f: &SkillFacts| {
                for &(alternative, column, ref name, argument) in &f.random_terms {
                    row.triggers.push(PreparedTrigger {
                        skill_id: sid.clone(),
                        alternative,
                        field: column.into(),
                        name: name.clone(),
                        argument,
                    });
                }
                row.skills.push((sid.clone(), f.wisdom_checked));
                if purchased && !f.delay_factors.is_empty() {
                    row.delay_modifiers
                        .push((sid.clone(), f.delay_factors.clone()));
                }
            };
            if let Some(schedule) = rolls.filter(|_| slot == player) {
                let mut purchased = 0;
                for value in schedule.as_array().ok_or("Expected skill draw schedule")? {
                    let (sid, active, f) = slot_skill(value, &h.skills, skills, facts)?;
                    draw(sid, active, &f);
                    purchased += usize::from(active);
                }
                if purchased != h.skills.len() {
                    return Err("Draw schedule omits a purchase".into());
                }
            } else {
                for (sid, _, _) in &h.skills {
                    draw(sid, true, facts.facts(skills, sid)?.as_ref());
                }
            }
            prepared.push(row);
        }
        Ok(Self {
            horses: prepared,
            course: std::borrow::Cow::Borrowed(course),
            force_span: number(parameters, "forceInMoveTargetSpeedAddRandomRange")?,
            start_delay_max: number(parameters, "startDelayMax")?,
        })
    }
}
