// Catalog facts are immutable per SkillDef, including imported overrides.
// Retain the original per-skill errors, even on unused alternatives.
fn validate_retail(skill_id: &str, alternatives: &[SkillAlternative]) -> Result<(), String> {
    // An ineligible branch must not hide an unsupported reference mechanic.
    for (index, alternative) in alternatives.iter().enumerate() {
        for (column, expression) in [
            ("condition", alternative.condition.as_str()),
            (
                "precondition",
                alternative.precondition.as_deref().unwrap_or(""),
            ),
        ] {
            if expression
                .split(|c: char| !(c.is_ascii_alphanumeric() || c == '_'))
                .any(|token| token == "is_exist_skill_id")
            {
                return Err(format!(
                    "skill {skill_id} detail {index}: unsupported {column} token is_exist_skill_id"
                ));
            }
        }
        for effect in &alternative.effects {
            if valid_skill_type(effect.effect_type_raw).is_none() {
                return Err(format!(
                    "skill {skill_id} detail {index}: unsupported effect type {}",
                    effect.effect_type_raw
                ));
            }
        }
    }
    Ok(())
}

pub(crate) struct CatalogFacts {
    observers: (bool, bool, bool),
    pub(crate) roster: bool,
    invalid: Option<String>,
}
impl CatalogFacts {
    pub(crate) fn inspect(id: &str, alternatives: &[SkillAlternative]) -> Self {
        let mut observers = (false, false, false);
        let mut roster = false;
        for alt in alternatives {
            for expr in [
                alt.condition.as_str(),
                alt.precondition.as_deref().unwrap_or(""),
            ] {
                observers.0 |= expr.contains("order_rate_in") || expr.contains("order_rate_out");
                observers.1 |= expr.contains("overtake_target");
                observers.2 |= expr.contains("near_lane_time");
                roster |= expr.contains("same_skill_horse_count");
            }
        }
        Self {
            observers,
            roster,
            invalid: validate_retail(id, alternatives).err(),
        }
    }
}

pub(crate) fn checkout_observers(id: &str) -> Option<(bool, bool, bool)> {
    Some(skills_table().get(id)?.facts.observers)
}
