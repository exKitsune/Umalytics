//! A live game must keep its capture proxy running.
pub fn exit_blocked(status: Option<&serde_json::Value>) -> bool {
    status.is_none_or(|status| status["update"]["gameActive"].as_bool() != Some(false))
}

pub fn exit_label(blocked: bool) -> &'static str {
    if blocked { "Exit Umalytics and stop collection (Close game first)" }
    else { "Exit Umalytics and stop collection" }
}

pub fn collector_label(status: &serde_json::Value) -> &'static str {
    let proxy = &status["proxy"];
    if proxy["collectionEnabled"] == false { "Collection paused" }
    else if proxy["state"] == "disabled" { "Local viewer" }
    else if status["certificate"]["trusted"] != true { "Certificate needed" }
    else if proxy["gameConnected"] == true { "Game connected" }
    else if proxy["listening"] == true || proxy["state"] == "running" {
        match proxy["gameRunning"].as_bool() {
            Some(true) => "Game running",
            Some(false) => "Waiting for game",
            None => "Collector ready",
        }
    }
    else if proxy["state"] == "starting" { "Starting collector" }
    else { "Collection stopped" }
}

/// Consume each career even when focus is off. Opting in later must
/// never steal focus midway through an existing shop.
pub fn new_shop(status: &serde_json::Value, previous: &mut String) -> bool {
    let Some(id) = status["advisorOpen"]["career"].as_str() else { return false };
    if id == previous.as_str() || id.len() != 24 || !id.bytes().all(|b| b.is_ascii_hexdigit()) {
        return false;
    }
    *previous = id.to_owned();
    status["advisorOpen"]["focus"].as_bool() == Some(true)
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::json;

    #[test]
    fn idle_game_is_distinct_from_live_traffic_and_updater_guard() {
        let mut s = json!({"proxy":{"state":"running","gameRunning":true},
                           "certificate":{"trusted":true},"update":{"gameActive":true}});
        assert_eq!(collector_label(&s), "Game running");
        s["proxy"]["gameConnected"] = json!(true);
        assert_eq!(collector_label(&s), "Game connected");
        s["proxy"]["gameConnected"] = json!(false);
        s["proxy"]["gameRunning"] = json!(false);
        assert_eq!(collector_label(&s), "Waiting for game");
        s["proxy"]["gameRunning"] = json!(null);
        assert_eq!(collector_label(&s), "Collector ready");
        s["proxy"]["state"] = json!("disabled");
        assert_eq!(collector_label(&s), "Local viewer");
        s["proxy"]["collectionEnabled"] = json!(false);
        assert_eq!(collector_label(&s), "Collection paused");
        assert!(exit_blocked(Some(&s)));
    }

    #[test]
    fn stays_in_background_by_default_and_consumes_the_shop() {
        let mut previous = String::new();
        let mut a = json!({"advisorOpen":{"career":"123456789abcdef123456789","openAdvisor":true}});
        assert!(!new_shop(&a, &mut previous));
        a["advisorOpen"]["focus"] = json!(true);
        assert!(!new_shop(&a, &mut previous));
        a["advisorOpen"]["career"] = json!("123456789abcdef123456780");
        a["advisorOpen"]["focus"] = json!(false);
        assert!(!new_shop(&a, &mut previous));
    }

    #[test]
    fn opens_each_career_once_even_across_health_interruptions() {
        let mut previous = String::new();
        let a = json!({"advisorOpen":{"career":"123456789abcdef123456789","focus":true}});
        assert!(new_shop(&a, &mut previous));
        assert!(!new_shop(&json!({}), &mut previous));
        assert!(!new_shop(&a, &mut previous));
        assert!(new_shop(&json!({"advisorOpen":{"career":"123456789abcdef123456788","focus":true,"openAdvisor":false}}), &mut previous));
    }

    #[test]
    fn live_game_blocks_exit_even_between_network_requests() {
        let active = json!({"update":{"gameActive":true},"proxy":{"activeGameConnections":0}});
        assert!(exit_blocked(Some(&active)));
        assert!(exit_label(true).ends_with("(Close game first)"));
    }

    #[test]
    fn game_close_enables_exit_and_unknown_state_cannot_stop_capture() {
        assert!(!exit_blocked(Some(&json!({"update":{"gameActive":false}}))));
        assert!(exit_blocked(None));
        assert!(exit_blocked(Some(&json!({}))));
        assert!(!exit_label(false).contains("Close game first"));
    }
}
