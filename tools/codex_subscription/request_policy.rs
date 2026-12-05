//! A single inference budget at Codex's HTTP send boundary.

use std::fs::OpenOptions;
use std::io::Write;
use std::path::Path;
use std::sync::Mutex;

#[derive(Clone, Copy)]
enum RequestKind {
    Startup,
    Inference,
    Denied,
}

static STARTUP_COUNT: Mutex<u8> = Mutex::new(0);

pub(crate) fn active() -> bool {
    std::env::var_os("AGENT_LAB_CODEX_ONE_SHOT").as_deref() == Some(std::ffi::OsStr::new("1"))
}

fn classify(method: &str, origin: &str, path: &str, has_query: bool) -> RequestKind {
    if origin != "https://chatgpt.com" {
        return RequestKind::Denied;
    }
    match (method, path) {
        ("GET" | "HEAD", "/backend-api/codex/models" | "/backend-api/wham/config/bundle"
            | "/backend-api/wham/settings/user" | "/backend-api/wham/usage"
            | "/backend-api/wham/accounts/check" | "/backend-api/wham/profiles/me") => {
            RequestKind::Startup
        }
        ("POST", "/backend-api/codex/responses") if !has_query => RequestKind::Inference,
        _ => RequestKind::Denied,
    }
}

fn authorize(kind: RequestKind, audit_dir: &Path, startup_count: &Mutex<u8>) -> bool {
    // A missing audit directory or an unwritable receipt closes the gate.
    let Ok(mut audit) = OpenOptions::new().append(true).open(audit_dir.join("requests")) else {
        return false;
    };
    let Ok(mut count) = startup_count.lock() else {
        return false;
    };
    let (permitted, event) = match kind {
        RequestKind::Startup if *count < 16 => {
            *count += 1;
            (true, "startup_allowed")
        }
        RequestKind::Startup => (false, "startup_limit"),
        RequestKind::Inference => {
            if OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(audit_dir.join("inference-admitted"))
                .and_then(|receipt| receipt.sync_all())
                .is_ok()
            {
                (true, "inference_admitted")
            } else {
                (false, "inference_blocked")
            }
        }
        RequestKind::Denied => (false, "other_blocked"),
    };
    writeln!(audit, "{event}").is_ok() && permitted
}

pub(crate) fn permit(method: &str, origin: &str, path: &str, has_query: bool) -> bool {
    if !active() {
        return true;
    }
    std::env::var_os("AGENT_LAB_CODEX_AUDIT_DIR").is_some_and(|dir| {
        authorize(classify(method, origin, path, has_query), Path::new(&dir), &STARTUP_COUNT)
    })
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn distinguishes_startup_from_model_requests() {
        use RequestKind::*;
        let host = "https://chatgpt.com";
        assert!(matches!(classify("GET", host, "/backend-api/codex/models", true), Startup));
        assert!(matches!(classify("GET", host, "/backend-api/wham/usage", false), Startup));
        assert!(matches!(classify("POST", host, "/backend-api/codex/responses", false), Inference));
        for (method, origin, path, query) in [
            ("GET", host, "/backend-api/codex/responses", false),
            ("POST", host, "/backend-api/codex/responses", true),
            ("POST", host, "/backend-api/codex/responses/compact", false),
            ("POST", "https://api.openai.com", "/v1/responses", false),
            ("POST", "https://auth.openai.com", "/oauth/token", false),
        ] {
            assert!(matches!(classify(method, origin, path, query), Denied));
        }
    }

    #[test]
    fn separate_transports_cannot_spend_the_same_budget_twice() {
        let dir = std::env::temp_dir().join(format!(
            "agent-lab-codex-policy-{}",
            std::process::id()
        ));
        std::fs::create_dir(&dir).unwrap();
        let count = Mutex::new(0);
        assert!(!authorize(RequestKind::Inference, &dir, &count));
        assert!(!dir.join("inference-admitted").exists());
        std::fs::File::create(dir.join("requests")).unwrap();
        assert!(authorize(RequestKind::Startup, &dir, &count));
        assert!(authorize(RequestKind::Inference, &dir, &count));
        assert!(authorize(RequestKind::Startup, &dir, &count));
        assert!(!authorize(RequestKind::Inference, &dir, &Mutex::new(0)));
        assert_eq!(
            std::fs::read_to_string(dir.join("requests")).unwrap(),
            "startup_allowed\ninference_admitted\nstartup_allowed\ninference_blocked\n"
        );
        std::fs::remove_dir_all(dir).unwrap();
    }
}
