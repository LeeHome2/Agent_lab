//! Run with no network and a disposable AGENT_LAB_CODEX_AUDIT_DIR.

use std::io::BufRead;
use std::io::BufReader;
use std::io::Write;
use std::net::TcpListener;
use std::path::PathBuf;
use std::time::Duration;
use std::time::Instant;

use codex_http_client::HttpClient;

#[tokio::test]
async fn caps_inference_across_distinct_transport_connections() {
    let directory = PathBuf::from(std::env::var_os("AGENT_LAB_CODEX_AUDIT_DIR").unwrap());
    let audit = directory.join("requests");
    std::fs::File::create(&audit).unwrap();
    let proxy = TcpListener::bind("127.0.0.1:0").unwrap();
    let address = proxy.local_addr().unwrap();
    let observer = std::thread::spawn(move || {
        proxy.set_nonblocking(true).unwrap();
        let deadline = Instant::now() + Duration::from_secs(8);
        for _ in 0..2 {
            let mut stream = loop {
                match proxy.accept() {
                    Ok((stream, _)) => break stream,
                    Err(error) if error.kind() == std::io::ErrorKind::WouldBlock && Instant::now() < deadline => {
                        std::thread::sleep(Duration::from_millis(10));
                    }
                    result => panic!("Mock proxy did not receive its expected connection: {result:?}"),
                }
            };
            stream.set_nonblocking(false).unwrap();
            stream.set_read_timeout(Some(Duration::from_secs(2))).unwrap();
            let mut line = String::new();
            let mut headers = BufReader::new(&stream);
            headers.read_line(&mut line).unwrap();
            assert!(line.starts_with("CONNECT chatgpt.com:443 "));
            loop {
                line.clear();
                if headers.read_line(&mut line).unwrap() == 0 || line == "\r\n" {
                    break;
                }
            }
            drop(headers);
            // No real destination or credential is involved.
            stream.write_all(b"HTTP/1.1 502 Bad Gateway\r\nContent-Length: 0\r\n\r\n").unwrap();
        }
    });
    let client = HttpClient::new(
        reqwest::Client::builder()
            .proxy(reqwest::Proxy::all(format!("http://{address}")).unwrap())
            .timeout(Duration::from_secs(3))
            .build()
            .unwrap(),
    );
    let inference = "https://chatgpt.com/backend-api/codex/responses";
    assert!(client.get("https://chatgpt.com/backend-api/codex/models").send().await.is_err());
    assert!(client.post(inference).send().await.is_err());
    let denied = client.post(inference).send().await.unwrap();
    assert_eq!(denied.status(), http::StatusCode::FORBIDDEN);
    let api_url = client.post("https://api.openai.com/v1/responses").send().await.unwrap();
    assert_eq!(api_url.status(), http::StatusCode::FORBIDDEN);
    observer.join().unwrap();
    assert_eq!(
        std::fs::read_to_string(audit).unwrap(),
        "startup_allowed\ninference_admitted\ninference_blocked\nother_blocked\n"
    );
}
