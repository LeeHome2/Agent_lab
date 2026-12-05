# Agent Living Lab

FastAPI가 프로젝트와 작업을 등록합니다. 별도 Mock Worker 프로세스가 PostgreSQL 큐에서 작업을 가져와 실행하고, Task 상태와 Run 실행 결과, Event 이력을 저장합니다.

## 현재 개발 상태

Phase 7에서 감독형 Codex·Claude 구독 합성 작업을 각각 검증했습니다. Phase 8은 UCI Student Performance 기준 실험의 재현성과 로컬 MLflow 기록을 확인하고, 전용 Worker로 콘솔에서 등록·조회까지 검증했습니다. Agent Core의 로컬 기본 실행은 Mock Worker를 사용합니다.

- [현재 상태 및 검증 결과](docs/CURRENT_STATE.md)
- [로드맵](docs/ROADMAP.md)
- [Data Science Lab 기준 실험](docs/DATA_SCIENCE_LAB.md)
- [시스템 아키텍처](docs/ARCHITECTURE.md)
- [Codex 실행 경계와 검증 기록](docs/decisions/015-count-subscription-inference-at-transport.md)

## Windows에서 실행

Docker Desktop을 시작하고 Linux 엔진이 준비되면 VS Code의 PowerShell 터미널에서 저장소 루트로 이동해 실행합니다.

```powershell
docker compose up -d --build
docker compose ps -a
Invoke-RestMethod http://127.0.0.1:8000/health
```

`migrate`가 Alembic 마이그레이션을 완료한 뒤 API와 Worker가 시작됩니다. `migrate`의 정상 상태는 `Exited (0)`입니다. `/health`는 DB에 연결할 수 있으면 `{"status":"ok"}`, DB 연결에 실패하면 HTTP 503을 반환합니다. [Swagger UI](http://127.0.0.1:8000/docs)에서 요청을 보낼 수 있습니다.

API는 호스트의 `127.0.0.1:8000`에 게시합니다. PostgreSQL은 Compose 네트워크 안에서 접근합니다. `pgdata` 볼륨에 데이터를 저장하므로 `docker compose down` 후 다시 실행해도 기록이 유지됩니다.

## 로컬 운영 화면

[운영 화면](http://127.0.0.1:8000/console/)에서 프로젝트를 등록하거나 선택하고, Mock 작업을 추가할 수 있습니다. 상태별 건수를 누르면 작업 목록이 필터링됩니다. **제목 검색**을 입력하면 상태 필터 안에서 일치하는 작업을 찾을 수 있습니다. **CSV 다운로드**로 적용된 조건에 맞는 전체 목록을 저장할 수 있습니다. 작업을 선택하면 Run과 Event 이력을 볼 수 있으며, 조건을 충족한 실패 작업은 상세 화면에서 재시도할 수 있습니다. 대기 및 실행 중인 작업은 상세 화면에서 취소할 수 있습니다. 탭이 보이는 동안 상태별 건수, 현재 작업 페이지, 선택 작업의 Run과 Event를 3초마다 갱신합니다. 조회하던 필터, 페이지, 작업 및 펼쳐 둔 Run 결과는 유지합니다. 탭이 숨겨지면 자동 조회를 멈추고 돌아오면 다시 시작합니다.

## Mock 작업 실행과 Worker 재시작

```powershell
$api = 'http://127.0.0.1:8000'
docker compose stop worker
Invoke-RestMethod "$api/health"

$project = Invoke-RestMethod "$api/projects" -Method Post -ContentType 'application/json' -Body (
    @{ name = 'Local Lab' } | ConvertTo-Json
)
$task = Invoke-RestMethod "$api/projects/$($project.id)/tasks" -Method Post -ContentType 'application/json' -Body (
    @{ title = 'Mock hello'; payload = @{ message = 'hello'; delay_ms = 200 } } | ConvertTo-Json -Depth 4
)
$taskUrl = "$api/tasks/$($task.id)"
(Invoke-RestMethod $taskUrl).status  # queued
docker compose start worker

$deadline = (Get-Date).AddSeconds(15)
do {
    $current = Invoke-RestMethod $taskUrl
    if ($current.status -in @('completed', 'failed')) { break }
    Start-Sleep -Milliseconds 200
} while ((Get-Date) -lt $deadline)
if ($current.status -ne 'completed') { throw "Expected completed, got $($current.status)" }
Invoke-RestMethod "$taskUrl/runs"
Invoke-RestMethod "$taskUrl/events"
```

`payload`는 선택 사항입니다. `delay_ms`는 0~5000 사이의 정수이며 기본값은 0입니다. `fail`을 JSON 불리언 `true`로 보내면 Task와 Run이 `failed`로 끝납니다. 성공 시 Run의 `result.echo`에 받은 payload가 저장됩니다.

| 메서드 | 경로 | 동작 |
| --- | --- | --- |
| GET | `/health` | API와 DB 연결 확인 |
| POST | `/projects` | `name`으로 프로젝트 등록 |
| GET | `/projects` | 등록된 프로젝트 목록 조회 |
| POST | `/projects/{project_id}/tasks` | `title`과 선택적 `payload`로 작업 접수 |
| GET | `/projects/{project_id}/tasks` | 작업 목록, 상태 필터, 제목 검색, 마지막 Run, 시도 횟수 조회 |
| GET | `/projects/{project_id}/tasks/summary` | 전체 작업 수와 상태별 작업 수 조회 |
| GET | `/projects/{project_id}/tasks/export` | `status`와 `q` 조건에 맞는 전체 작업을 CSV로 다운로드 |
| GET | `/tasks/{task_id}` | 작업의 현재 상태 조회 |
| POST | `/tasks/{task_id}/cancel` | 대기 또는 실행 중 작업을 취소하고 `cancelled` Event 기록 |
| POST | `/tasks/{task_id}/retry` | 마지막으로 실패한 Run을 지정해 수동 재시도 접수 |
| GET | `/tasks/{task_id}/runs` | 시도 번호순 실행 기록 조회 |
| GET | `/tasks/{task_id}/events` | 저장 순서대로 상태 변경 이력 조회 |

## 프로젝트 목록과 작업 집계

`GET /projects`는 최신 등록 순서로 프로젝트를 반환합니다. 기본 페이지 크기는 20이며 1~100 범위의 `limit`을 지정할 수 있습니다. 응답의 `next_cursor`가 있으면 다음 요청의 `cursor`로 사용합니다. 프로젝트별 집계는 각 Task의 현재 상태를 한 번씩 셉니다.

```powershell
$api = 'http://127.0.0.1:8000'
$projects = Invoke-RestMethod "$api/projects"
$projects.items | Select-Object id, name, created_at
$project = $projects.items | Select-Object -First 1
if ($project) { Invoke-RestMethod "$api/projects/$($project.id)/tasks/summary" }
```

## 작업 목록 및 수동 재시도

작업 목록은 생성 시각과 ID 내림차순으로 정렬합니다. `status`로 상태를 선택하고 `limit`으로 페이지 크기를 지정합니다. 기본값은 20이고 허용 범위는 1~100입니다. 다음 페이지가 있으면 응답의 `next_cursor`를 다음 요청의 `cursor`에 전달합니다. 페이지를 넘길 때 동일한 상태 필터와 검색어를 사용합니다. `q`는 제목 일부를 대소문자 구분 없이 찾습니다. `%`와 `_`는 입력한 문자 그대로 검색하며, 프로젝트 집계는 전체 작업을 기준으로 표시합니다.

```powershell
$api = 'http://127.0.0.1:8000'
$page = Invoke-RestMethod "$api/projects/$($project.id)/tasks?status=failed&limit=20"
$page.items | Select-Object id, title, status, last_run_status, attempt_count

# 위 목록에서 재시도할 항목을 선택합니다.
$task = $page.items | Select-Object -First 1
if ($task) {
    Invoke-RestMethod "$api/tasks/$($task.id)/retry" -Method Post -ContentType 'application/json' -Body (
        @{ run_id = $task.last_run_id } | ConvertTo-Json
    )
}
```

재시도 접수는 HTTP 202를 반환하고 기존 Task를 `queued`로 바꿉니다. Worker가 선점하면 다음 번호의 Run을 만들며, 이전 Run과 Event는 조회할 수 있습니다. 실패 상태가 바뀌었거나 지정한 Run이 최신 실패 Run이 아니거나 총 3회를 소진했으면 HTTP 409를 반환합니다. 새 Run은 같은 payload를 사용합니다.

CSV는 UTF-8 BOM을 포함합니다. 작업 ID, 프로젝트 ID, 제목, 상태, 생성·갱신 시각, 마지막 Run의 ID·상태와 시도 횟수를 포함합니다. 수식처럼 시작하는 제목은 스프레드시트에서 텍스트로 읽히도록 앞에 작은따옴표를 붙입니다.

## 작업 취소

`POST /tasks/{task_id}/cancel`은 `queued` 또는 `running` Task를 `cancelled`로 바꾸고 같은 트랜잭션에서 Event를 저장합니다. 실행 중이었다면 활성 Run도 `cancelled`로 종료하고 Event에 그 Run ID를 기록합니다. Mock Worker는 실행을 기다리는 동안 250ms 간격으로 취소를 확인합니다. 완료가 먼저 저장됐으면 취소는 HTTP 409를 반환하고, 취소가 먼저면 Worker의 늦은 결과를 거부합니다. 같은 취소 요청을 다시 보내면 HTTP 200과 현재 취소 상태를 반환합니다.

## 검증

```powershell
docker compose config --quiet
docker compose run --rm --no-deps api python -m pytest -q
docker compose exec -T db psql -U living_lab -d living_lab -c "SELECT status, count(*) FROM tasks GROUP BY status; SELECT status, count(*) FROM runs GROUP BY status; SELECT status, count(*) FROM events GROUP BY status;"
docker compose logs worker
```

pytest는 실제 PostgreSQL에 테스트마다 임시 스키마를 만들고 Alembic을 적용합니다. HTTP 테스트는 실제 Uvicorn 서버와 DB 설정이 없는 별도 Worker 프로세스를 사용합니다. 별도 Worker 프로세스의 완료·실패 기록, Worker 중단 중 접수와 재시작 후 처리, 잠금된 작업 건너뛰기, 트랜잭션 롤백, API 입력 검증을 검사합니다. 이미 실행 중인 PostgreSQL에서 직접 테스트할 때는 `requirements-test.txt`를 설치하고 스키마 생성 권한이 있는 `TEST_DATABASE_URL`을 설정한 다음 `python -m pytest -q`를 실행합니다.

## 동작과 범위

Worker는 `FOR UPDATE SKIP LOCKED`로 가장 오래된 선점 가능한 작업을 선택합니다. 선점 트랜잭션은 Task를 `running`으로 바꾸고 Run과 Event를 함께 저장합니다. Mock 실행은 트랜잭션 밖에서 수행하고, 완료 트랜잭션에서 Task·Run·Event를 함께 갱신합니다. Task에 여러 Run을 연결할 수 있으며, `(task_id, attempt)`로 시도를 구분합니다.

Worker는 `WorkerQueue`의 `claim`과 `finish`를 호출합니다. 기본 백엔드는 PostgreSQL이며 `http`를 선택하면 HTTP Pull을 사용합니다. 정상 종료 요청을 받으면 Worker는 현재 Mock 실행을 마친 뒤 멈춥니다. Worker가 강제 종료되면 실행 기한인 30초가 지난 뒤, 다음에 큐를 확인하는 Worker가 이전 Run을 `failed`로 기록합니다. Compose의 Worker 서비스는 비정상 종료 후 재시작하도록 설정됩니다. 작업당 최대 3회 실행하며, 시도가 남아 있으면 다시 `queued` Event를 기록하고 새 Run을 시작합니다. 세 번째 실행도 만료되면 Task는 `failed` 상태로 끝납니다. 기한이 지난 Run의 늦은 결과는 거부합니다. `fail: true`로 요청한 Mock 실패는 첫 시도에서 끝납니다.

## HTTP Pull Worker

PowerShell에서 아래 설정을 추가한 다음 Compose를 다시 실행하면 Worker가 API를 통해 작업을 가져옵니다.

```powershell
$env:WORKER_API_TOKEN = [guid]::NewGuid().ToString('N')
$env:WORKER_QUEUE_BACKEND = 'http'
docker compose up -d --build
```

`WORKER_API_TOKEN`이 비어 있으면 Worker API는 HTTP 404를 반환합니다. 활성화하면 `Authorization: Bearer <token>`을 요구합니다. 이 토큰은 큐를 사용할 수 있는 Worker끼리 공유합니다.

| 메서드 | 경로 | 응답 |
| --- | --- | --- |
| POST | `/worker/claim` | `worker_id`를 받고 작업이 있으면 200과 Task ID, Run ID, payload를 반환합니다. 빈 큐에는 204를 반환합니다. |
| GET | `/worker/runs/{run_id}/cancellation` | `task_id`의 Run이 취소됐는지 반환합니다. |
| POST | `/worker/runs/{run_id}/finish` | `task_id`와 `result` 또는 `error`를 받습니다. 성공과 동일 결과 재전송은 204, 취소되거나 만료된 실행과 충돌하는 결과는 409를 반환합니다. |

별도 Windows 터미널에서 HTTP Worker를 실행하려면 Compose의 기본 Worker를 중단하고 Python 3.12에서 `requirements.txt`를 설치합니다. 같은 토큰과 아래 환경 변수로 실행합니다. 이 프로세스에는 `DATABASE_URL`이 필요 없습니다.

```powershell
$env:WORKER_QUEUE_BACKEND = 'http'
$env:WORKER_API_URL = 'http://127.0.0.1:8000'
python -m app.worker
```

Compose의 API 포트는 호스트 loopback에 게시됩니다. HTTP Worker는 `WORKER_API_URL`에 HTTPS 주소도 사용할 수 있습니다.
