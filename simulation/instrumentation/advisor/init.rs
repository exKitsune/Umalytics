// The compact packet has already been decoded and validated by the engine.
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
            // screening. Only actual purchases reach delay, popularity and
            // the solver. Rivals always use their real skill inventories.
            let mut draw = |sid: &String, purchased: bool| -> Result<(), String> {
                let f = facts.facts(skills, sid)?;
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
                Ok(())
            };
            if let Some(schedule) = rolls.filter(|_| slot == player) {
                let mut purchased = 0;
                for value in schedule.as_array().ok_or("Expected skill draw schedule")? {
                    let Value::String(sid) = value else {
                        return Err("Expected validated skill ID".into());
                    };
                    let active = h.skills.iter().any(|s| &s.0 == sid);
                    draw(sid, active)?;
                    purchased += usize::from(active);
                }
                if purchased != h.skills.len() {
                    return Err("Draw schedule omits a purchase".into());
                }
            } else {
                for (sid, _, _) in &h.skills {
                    draw(sid, true)?;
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
