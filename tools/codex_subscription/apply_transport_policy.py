"""Apply the Agent Lab canary policy to the audited Codex source revision."""

import argparse
from pathlib import Path
from subprocess import check_output

SOURCE_COMMIT = "3bfb8fc4d7cc324c5b7cbe30557317ba59fdfbd9"
SOURCE_TAG = "rust-v0.173.0-alpha.4.1"
POLICY = Path(__file__).with_name("request_policy.rs")
TRANSPORT_TEST = Path(__file__).with_name("transport_test.rs")
CHANGES = {
    "http-client/src/lib.rs": [
        ("mod chatgpt_cloudflare_cookies;", "mod agent_lab_request_policy;\nmod chatgpt_cloudflare_cookies;"),
    ],
    "http-client/src/client.rs": [
        (
            "        apply_default_headers(request.headers_mut(), &self.default_headers);",
            """        let url = request.url();
        let origin = url.origin().ascii_serialization();
        if !url.username().is_empty() || url.password().is_some() {
            if crate::agent_lab_request_policy::active() {
                let response = http::Response::builder()
                    .status(http::StatusCode::FORBIDDEN)
                    .body("Agent Lab canary request blocked")
                    .expect("fixed policy response");
                return Ok(reqwest::Response::from(response));
            }
        }
        if !crate::agent_lab_request_policy::permit(
            request.method().as_str(), &origin, url.path(), url.query().is_some(),
        ) {
            let response = http::Response::builder()
                .status(http::StatusCode::FORBIDDEN)
                .body("Agent Lab canary request blocked")
                .expect("fixed policy response");
            return Ok(reqwest::Response::from(response));
        }
        apply_default_headers(request.headers_mut(), &self.default_headers);""",
        ),
    ],
    "http-client/src/client_builder.rs": [
        (
            "        if !self.follow_redirects {",
            """        if crate::agent_lab_request_policy::active() {
            builder = builder.retry(reqwest::retry::never());
        }
        if crate::agent_lab_request_policy::active() || !self.follow_redirects {""",
        ),
    ],
    "http-client/src/route_aware_client_pool/execution.rs": [
        (
            "        let follows_redirects_manually = self.follows_redirects_manually();",
            """        let follows_redirects_manually =
            self.follows_redirects_manually() && !crate::agent_lab_request_policy::active();""",
        ),
        (
            "                let replay = request.try_clone();",
            """                let replay = if crate::agent_lab_request_policy::active() {
                    None
                } else {
                    request.try_clone()
                };""",
        ),
    ],
    "cli/src/main.rs": [
        (
            "fn main() -> anyhow::Result<()> {",
            """fn main() -> anyhow::Result<()> {
    if std::env::args_os().skip(1).eq([std::ffi::OsStr::new("--agent-lab-policy-version")]) {
        println!("agent-lab-subscription-policy-v1");
        return Ok(());
    }""",
        ),
    ],
}


def apply(source: Path) -> None:
    revision = check_output(["git", "-C", str(source), "rev-parse", "HEAD"], text=True).strip()
    if revision != SOURCE_COMMIT:
        raise SystemExit("Unexpected upstream Codex revision.")

    root = source / "codex-rs"
    policy_target = root / "http-client" / "src" / "agent_lab_request_policy.rs"
    updates = {}
    test_target = root / "http-client" / "tests" / "agent_lab_transport.rs"
    if policy_target.exists() or test_target.exists():
        raise SystemExit("Use a clean upstream checkout.")
    for name, replacements in CHANGES.items():
        path = root / name
        content = path.read_text(encoding="utf-8")
        for original, replacement in replacements:
            if content.count(original) != 1:
                raise SystemExit(f"Unexpected transport source in {name}.")
            content = content.replace(original, replacement)
        updates[path] = content
    for path, content in updates.items():
        path.write_text(content, encoding="utf-8", newline="\n")
    policy_target.write_bytes(POLICY.read_bytes())
    test_target.write_bytes(TRANSPORT_TEST.read_bytes())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    apply(parser.parse_args().source)
