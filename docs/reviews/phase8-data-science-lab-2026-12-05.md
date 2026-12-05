# Review — phase8/data-science-lab (2026-12-05)

- Branch / commit: `phase8/data-science-lab` @ `2fae131` (base `main` @ `5431d67`, 커밋 1개)
- Scope reviewed: `data_lab/` 전체(코드·테스트·requirements·.gitignore), `.dockerignore`, `README.md`, `docs/CURRENT_STATE.md`, `docs/DATA_SCIENCE_LAB.md`, `docs/ROADMAP.md`. 브랜치를 체크아웃하지 않고 `git diff main...phase8/data-science-lab`, `git show`, `git archive`로 읽었다.

## Checks re-run by reviewer

모든 재실행은 Codex 워크트리와 공유 DB 밖에서 했다. `git archive phase8/data-science-lab data_lab`을 리뷰어 임시 디렉터리에 풀고, 그 안에 Python 3.12 venv를 따로 만들었다. Docker는 사용하지 않았다.

| 검사 | 명령 | 결과 |
| --- | --- | --- |
| 의존성 설치 | `py -3.12 -m venv p8venv` → `pip install -r data_lab/requirements.txt pytest` | 고정 버전 그대로 설치됨(scikit-learn 1.8.0, numpy 2.5.5, scipy 1.18.1, joblib 1.6.0, mlflow-skinny 3.18.0, SQLAlchemy 2.0.51), pytest 9.2.0 |
| Phase 8 테스트 | `python -m pytest data_lab -q -p no:cacheprovider` | **3 passed**, 경고 1건(opentelemetry 사용 중단 예고, 무해) |
| 원본 데이터 지문 | UCI 공개 아카이브 → `student.zip` → `student-mat.csv`, `sha256sum` | `e47f9ee2…5dec80`. 문서와 일치 |
| 기준 실험 재현 | `python -m data_lab.student_performance --csv <student-mat.csv> --output <tmp>` 2회 | 학습 316행 / 테스트 79행, split SHA `f279256f876d…`가 문서와 일치. MAE 3.620 / 3.463, RMSE 4.534 / 4.363으로 문서와 일치. 두 번 실행한 evidence(run_id 제외)가 동일 |
| 모델 아티팩트 동일성 | 두 Run의 `ridge.joblib` SHA-256 비교 | 두 파일이 바이트 단위로 같음(`8181dd8c…`) |
| 텔레메트리 차단 여부 | `MLFLOW_ENABLE_TELEMETRY=false`로 `import mlflow` 후 `get_telemetry_client()` 확인 | **텔레메트리 클라이언트가 켜짐**(아래 M1 참고). `MLFLOW_DISABLE_TELEMETRY=true`일 때만 꺼짐 |
| 커밋된 경로·자격 증명 | 변경 파일에서 로컬 경로·이메일 패턴 grep | 발견되지 않음. CSV와 `data_lab/local/`은 `.gitignore`·`.dockerignore`에 포함됨 |

리뷰어 주의: 재현 실험을 CLI로 2회 돌릴 때 M1 결함이 그대로 적용됐다. 그래서 리뷰어 환경에서도 MLflow 사용 통계가 외부로 나갔을 수 있다. 통계에는 데이터나 지표 값이 아니라 패키지·이벤트 정보만 담긴다.

## Checks claimed but not re-run

- 문서에 적힌 Run ID(`d950058d…`, `6a700f8b…`)는 Codex 로컬 SQLite 저장소에만 있어 확인하지 않았다. 같은 조건으로 새 Run 2개를 만들어 결과가 같은지만 확인했다.
- Docker Compose 기준 백엔드 회귀(`docker compose exec -T api python -m pytest -q`)는 다시 돌리지 않았다. 이 브랜치는 `app/`, `alembic/`, `tests/`, `compose.yaml`, `Dockerfile`을 바꾸지 않았다. CURRENT_STATE도 Phase 8의 Compose 결과를 주장하지 않는다.
- CI: 워크플로가 이 브랜치에서 실행되지 않는다(m1 참고). 그래서 CI 결과는 없다.

## Findings

### Major

**M1 — MLflow 텔레메트리 차단 설정이 효과가 없음**
- 위치: `data_lab/student_performance.py:90`
- 문제: 코드는 `os.environ["MLFLOW_ENABLE_TELEMETRY"] = "false"`로 텔레메트리를 끄려 한다. 하지만 고정된 mlflow-skinny 3.18.0은 이 변수를 어디서도 읽지 않는다. 실제로 확인하는 값은 `MLFLOW_DISABLE_TELEMETRY`, `DO_NOT_TRACK`, CI 환경 변수(`PYTEST_CURRENT_TEST` 등)뿐이다(`mlflow/telemetry/utils.py` `is_telemetry_disabled`). 게다가 텔레메트리 클라이언트는 `import mlflow` 순간(`mlflow/__init__.py`의 `set_telemetry_client()`)에 만들어진다. 따라서 문서에 적힌 CLI 실행 방법대로 돌리면 사용 통계가 MLflow 수집 엔드포인트로 전송된다. 이는 "로컬 MLflow 증거", "Run locally"라는 문서 주장, 그리고 AGENTS.md의 승인 없는 외부 호출 금지 원칙과 맞지 않는다. 테스트는 pytest가 `PYTEST_CURRENT_TEST`를 설정하는 덕분에 우연히 차단되므로 이 결함을 잡지 못한다.
- 재현: `MLFLOW_ENABLE_TELEMETRY=false python -I -c "import mlflow.telemetry.client as c; print(c.get_telemetry_client() is not None)"` → `True`
- 수정 제안: `MLFLOW_DISABLE_TELEMETRY=true`와 `DO_NOT_TRACK=true`를 mlflow를 어떤 경로로든 import하기 **전에** 설정한다. 예: 모듈 최상단 또는 `main()` 진입 직후. 테스트에서 직접 `from mlflow import …` 하는 경로도 같이 막아야 한다. `PYTEST_CURRENT_TEST`를 지운 하위 프로세스에서 `get_telemetry_client() is None`을 확인하는 회귀 테스트를 추가한다. 이미 텔레메트리가 나간 기존 2회 실행은 CURRENT_STATE에 한계로 기록한다.

### Minor

**m1 — Phase 8 테스트가 CI와 문서화된 검증 경로 밖에 있음**
- 위치: `.github/workflows/ci.yml:5`, `docs/VERIFICATION.md:16`, `docs/VERIFICATION.md:78`
- 문제: 워크플로 트리거가 `main`과 `phase7/provider-canary`뿐이다. CI의 pytest는 `tests/`만 복사된 Compose 이미지 안에서 돈다. 따라서 `data_lab` 테스트는 어디서도 자동으로 실행되지 않는다. VERIFICATION.md에는 Phase 8 게이트 절이 없고, "Later gates"에 한 문장만 있다. 또 저장소 루트에서 Core 환경으로 `python -m pytest -q`를 돌리면 `data_lab` 테스트도 수집된다. 이때 scikit-learn이 없어 import 오류가 난다(testpaths 설정 없음).
- 수정 제안: VERIFICATION.md에 "Phase 8 gates" 절을 추가한다(별도 venv, `pytest data_lab -q`, 데이터 SHA·split SHA·지표 재현, 텔레메트리 차단 확인). CI에 Compose와 분리된 `data_lab` 잡을 추가하고 브랜치 트리거를 갱신한다. 루트 pytest 설정에 `testpaths = tests`를 두거나 `data_lab`을 명시적으로 제외한다.

**m2 — 새 저장소·의존성 경계에 대한 ADR이 없음**
- 위치: `docs/decisions/`(신규 없음), `docs/ARCHITECTURE.md` "Storage and transport"
- 문제: ARCHITECTURE는 "PostgreSQL is canonical"을 전제로 한다. 이번 변경은 그와 별도로 MLflow SQLite 추적 저장소, 독립 의존성 세트(`data_lab/requirements.txt`), joblib(pickle) 모델 아티팩트, Agent Core 큐와의 분리를 들여왔다. AGENTS.md는 아키텍처 변경을 `docs/decisions/`에 기록하도록 요구한다. 다음 단계가 "Data Science task를 Agent Core에 연결"이므로 저장소 경계를 먼저 정해 두는 편이 좋다.
- 수정 제안: ADR 017에 다음을 기록한다. MLflow 로컬 저장소 선택, Core PostgreSQL과의 관계(참조·체크섬만 Core에 둘지 여부), pickle 아티팩트의 신뢰 경계, 데이터셋을 커밋하지 않는 정책.

**m3 — 테스트 픽스처가 `schoolsup` 범주를 하나만 다룸**
- 위치: `data_lab/test_student_performance.py:13`
- 문제: 픽스처 행이 모두 `schoolsup=yes`이다. 그래서 DictVectorizer가 `schoolsup=no` 열을 만들지 않는다. StandardScaler도 상수 열만 보게 된다. 범주형 인코딩과 미지 범주 처리, `schoolsup` 값 검증(`yes`/`no` 외 값 거부)이 테스트되지 않는다. 행 단위 검증 실패 경로도 G3 범위 초과 하나만 확인한다.
- 수정 제안: 픽스처에 `no`를 섞는다. `schoolsup=maybe`, 누락 컬럼, 중복 헤더, 5행 미만에 대한 거부 테스트를 추가한다.

**m4 — 재현성 고정이 직접 의존성에만 걸려 있음**
- 위치: `data_lab/requirements.txt`
- 문제: 직접 의존성 7개만 `==`로 고정했다. mlflow-skinny가 끌어오는 전이 의존성(fastapi, opentelemetry 등)은 고정하지 않았고 해시 잠금도 없다. 모델 바이트 동일성은 이번에 재현됐지만, 시간이 지나면 설치 결과가 달라질 수 있다.
- 수정 제안: `pip-compile --generate-hashes` 또는 `pip freeze` 기반 잠금 파일을 추가한다. 실행 evidence에 잠금 파일 SHA를 기록한다.

### Nits

- `data_lab/student_performance.py:126` — `set_terminated(..., "FAILED")`가 다시 예외를 내면 원래 예외가 가려진다. 내부 try로 감싸면 원래 오류를 보존할 수 있다.
- `data_lab/student_performance.py:134` — `--output` 기본값이 현재 디렉터리 기준 상대 경로다. 다만 `-m data_lab.…` 실행 자체가 저장소 루트를 요구하므로 실제 영향은 작다.
- 커밋 작성자 이메일이 `your-email@example.com` 자리표시자다. Codex 워크트리의 `git config user.email` 설정을 확인할 필요가 있다.

## Document mismatches

- `docs/DATA_SCIENCE_LAB.md` "Run locally", `README.md`, `docs/CURRENT_STATE.md`: "로컬 MLflow"라고 서술하지만 M1 때문에 CLI 실행 시 외부 텔레메트리가 나간다. M1을 고치거나 한계로 명시해야 한다.
- `docs/VERIFICATION.md:16`: 여전히 "active Phase 7 branch"라고 쓰여 있다. 현재 활성 단계는 Phase 8이다.
- CURRENT_STATE의 수치 주장(316/79, MAE·RMSE, split SHA, 아티팩트 동일, 테스트 3건 통과)은 리뷰어 재실행 결과와 **모두 일치**한다. 원본 Run ID 두 개만 확인하지 못했다.
- ROADMAP의 Phase 8 종료 게이트("Reproducible Student Performance experiments, leakage checks, MLflow evidence") 중 재현성과 누수 검사는 충족했다. 누수 검사 내역은 G1/G2 제외, 학습 분할에만 fit한 scaler, 테스트 라벨 변경 시 모델 불변이다. Phase 8 자체가 끝난 것은 아니므로(Core 연결 미완) CURRENT_STATE의 "8.1" 표기는 적절하다.

## Verdict

**Changes requested.** 데이터 분할, 누수 방지, 지표, 아티팩트 재현성은 리뷰어가 독립적으로 재현했다. 실험 설계도 견고하다. 다만 M1이 "로컬 전용 실행"이라는 핵심 주장과 외부 호출 금지 원칙을 깨므로 병합 전에 고쳐야 한다. m1–m4는 이번 브랜치나 바로 다음 증분에서 처리하기를 권한다.


## Re-review — 2026-12-05

아래는 Claude Pro 독립 검토 결과다. 최초 Changes requested 판정은 당시 기록으로 보존한다. 최종 재검토 판정은 APPROVE이며, 대상은 1a9fd52다.

VERDICT: APPROVE

## 독립 재검토 (Claude) — `5431d67..1a9fd52`

### 요약
M1과 m1–m4는 코드와 문서에서 모두 해소된 것으로 판단한다. 새로 들어온 Data Lab 큐, 마이그레이션, Worker, 콘솔 변경에서는 병합을 막을 결함을 찾지 못했다. 아래 새 지적은 모두 비차단이다. 79행 홀드아웃은 Ridge의 우월성을 뒷받침하지 못한다. 다만 이 변경은 모델 우월성이 아니라 재현 가능한 기준선 워크플로를 승인하는 것이므로 판정에는 영향을 주지 않는다.

### 검토 범위와 미실행 항목
- **검토한 것**: 30개 파일의 전체 패치(락 해시 제외)와 제공된 비변경 컨텍스트(`app/probe_lease.py`, `app/worker_queue.py`, `app/db.py`, 0011 마이그레이션, 락 핀 목록)를 읽었다.
- **보지 못한 것**:
  - `app/queue.py`의 `_claim` 본문과 `app/distributed_queue.py`의 claim/만료 로직
  - `console.js` 중 변경 hunk 밖의 부분
  - Core Dockerfile과 Compose anchor 정의
  - 커밋 메타데이터와 락 해시
- **직접 재실행하지 않은 것**: 모든 테스트. 구체적으로 Core 88 passed, Data Lab 16 passed, Alembic drift, Chrome/Compose 왕복, CI run 47508110645(PostgreSQL, Windows/Linux Data Lab), 벤치마크 재현, 부트스트랩이 해당한다.
- 이들은 구현자가 제공한 증거로만 취급했다. 통계 수치는 제공값끼리의 산술 일관성만 점검했다.

### 이전 지적 처리 상태
| 항목 | 판단 | 근거 |
| --- | --- | --- |
| M1 텔레메트리 | 해소 | `local_tracking_client`가 `import mlflow` 앞에서 `MLFLOW_DISABLE_TELEMETRY`와 `DO_NOT_TRACK`을 설정한다. 자식 프로세스 env에도 같은 값이 들어간다. 회귀 테스트는 CI·pytest 변수를 제거하고, import 시점 플래그를 확인하며, 소켓을 차단하고, 클라이언트가 None인지 검사한다. 이전 Run의 실제 외부 전송 여부는 미측정이라고 문서에 한계로 적었다. |
| m1 CI·검증 경로 | 해소 | Windows/Linux `data-lab` 잡, phase8 트리거, `pytest.ini`의 `testpaths = tests`, VERIFICATION의 "Phase 8 gates" 절이 추가됐다. |
| m2 ADR | 해소 | ADR 017이 저장소 경계, pickle 신뢰 경계, 두 저장소의 독립 커밋을 기록한다. |
| m3 픽스처 | 해소 | 픽스처에 `yes`/`no`가 섞였다. `maybe`, 누락·중복 헤더, 5행 미만 거부 테스트가 있다. |
| m4 재현성 | 해소 | 해시 고정 `requirements.lock`, `.gitattributes`의 `eol=lf`, 락 SHA를 MLflow 파라미터로 기록하는 변경이 들어갔다. |
| Nit `set_terminated` | 해소 | `suppress(Exception)`으로 원래 예외가 보존된다. |
| Nit 상대 경로 | 잔존 | 영향이 작아 무시해도 된다. |
| Nit 작성자 이메일 | 확인 불가 | 패치로는 알 수 없다. 앞으로 noreply를 쓰고 과거 이력은 보존한다는 방침은 적절하다. |

### 새 변경 점검 결과 (문제 없음으로 판단한 부분)
- **라우팅·접근**
  - `claim_data_lab`은 capability와 project로 이중 필터한다.
  - `TaskIn` 검증기가 data_lab에 비어 있지 않은 payload를 거부한다.
  - 테스트가 레거시·probe·타 프로젝트 claim 불가를 확인한다.
- **마이그레이션 호환**
  - 0012의 revision 체인이 0011과 맞고 모델의 CheckConstraint와 일치한다.
  - Alembic drift 없음은 제공 증거다.
- **PID 정리·시간 한계**
  - 모든 return/예외 경로에서 `finally`가 kill 후 `communicate`를 호출한다.
  - 60초 상한은 단조 시계 기준이다.
  - 부모가 강제 종료될 때만 자식이 남을 수 있다. 이 경우에도 자식 실행은 최대 60초이고 컨테이너는 `init: true`다.
- **Lease 소유권**
  - 결과는 `lease.active()` 확인 뒤 `queue.finish`로 쓴다. 토큰 검증은 DB가 한다.
  - lease 상실이나 취소 시 결과를 게시하지 않고 `stopped`로 끝낸다.
  - 자식 env에는 DB URL을 넘기지 않는다.
- **Artifact 계보**
  - 자식이 MLflow 상태, 메트릭, 파일 해시를 다시 읽어 확인한다.
  - 부모가 영수증 필드를 allowlist와 정규식으로 검증한다.
  - `agent_lab.core_run_id` 태그로 두 저장소를 연결한다.
- **고정 공개 입력**
  - 자식이 128 KiB 상한을 두고 읽은 바이트의 SHA-256을 고정값과 비교한다. 해시 계산과 평가가 같은 바이트를 쓰므로 TOCTOU가 없다.
  - 경로, 명령, 추적 URI는 오퍼레이터만 지정한다.
- **파일시스템**
  - CSV 바인드는 읽기 전용이고 `create_host_path: false`다.
  - 쓰기 볼륨은 UID 65534 소유다. `/data` 생성과 chown이 볼륨 마운트 전에 이뤄져 초기 소유권이 유지된다.
  - SQLite URL은 `URL.create`로 만든다.
- **콘솔**
  - 결과는 `textContent` 계열 `element()`로 렌더링한다.
  - 비한정 값은 `Number.isFinite`로 방어한다.
  - Mock 옵션 숨김 전환과 data_lab 본문 분기가 일관된다.

### 새 지적 (모두 비차단)
1. **Minor — Worker 흐름의 자동 테스트 공백** (`data_lab/test_queue_worker.py`)
   - 자동 테스트는 `verify_receipt`와 타임아웃/kill 하나뿐이다.
   - `run_once`, 종료 코드 2 매핑, 용량 초과, lease 상실 시 `finish` 미호출, 취소, `finish`의 `LeaseExpired`/`RunCancelled` 처리는 자동 검증이 없다. 성공 경로 종단 검증은 수동 Chrome/Compose 증거에만 있다.
   - `tests/test_distributed_queue.py`는 레거시·probe·타 프로젝트 claim만 확인한다. 등록된 분산 게이트웨이 Worker가 data_lab을 claim하지 못한다는 단언은 없다. 해당 코드는 diff에 없어 확인하지 못했다.
   - 권장: fake queue/lease로 `run_once`를 검증하고, 분산 claim 거부 단언을 추가한다.
2. **Minor (문서) — 통계 한계 미표기** (`docs/DATA_SCIENCE_LAB.md` "Verified baseline" 표, 콘솔 `dataLabSummary`)
   - 두 점수만 나열한다. 쌍체 차이의 불확실성과 G3=0 행의 해석 한계가 없다. 표 옆에 "차이는 우월성의 근거가 아님"이라는 한 줄과 아래 두 한계를 요약해 두길 권한다.
   - 같은 절의 "Three tests passed"는 현재 16개와 달라 이력임을 명시하거나 갱신하는 편이 좋다.
3. **Nit — 자식이 Core/DB 모듈을 import** (`data_lab/queued_experiment.py:9`)
   - `FIXTURE_SHA256`, `HASH_FIELDS`를 `queue_worker`에서 가져와 자식 프로세스가 `app.db`와 `app.queue`까지 로드한다. 상수를 작은 공용 모듈로 옮기면 경계가 깔끔해진다.
4. **Nit — 다운그레이드 실패 가능** (`alembic/versions/0012_local_data_lab.py:18-22`)
   - `data_lab` 행이 남아 있으면 제약 재생성이 위반으로 실패한다. PostgreSQL의 트랜잭션 DDL로 롤백되어 안전하지만, 사전 정리 안내가 필요하다.
5. **Nit — 런타임 락에 pytest 포함** (`data_lab/requirements.txt`)
   - Worker 이미지가 락 전체를 설치하므로 pytest도 들어간다. 개발용 목록 분리를 고려한다.

### 홀드아웃과 통계 한계 (탐색적 평가, 승인 조건 아님)
제공된 수치(Median 3.6203, Ridge 3.4634, 차이 0.1568)는 반올림 범위에서 일관된다. 제공값끼리 산술 점검도 맞았다. 79행 합 약 286.0에서 74행 합 약 231.0을 빼면 G3=0 5행에서 약 55.0, 즉 행당 약 11이다. 이는 중앙값 예측값과 부합한다. Ridge도 273.6에서 222.4를 빼면 약 51.2로 비슷하다.

1. **우월성은 입증되지 않는다.** 79행 단일 홀드아웃에서 쌍체 개선 0.1568의 95% 구간 [-0.1929, 0.5041]이 0을 포함한다. 이 부트스트랩은 고정된 학습 분할을 조건으로 하므로 학습 표본이나 분할 변동은 반영하지 못한다. 따라서 점추정 차이는 "Ridge가 낫다"는 근거가 아니다. 이 변경은 기준선 워크플로의 재현성을 보이는 것이다.
2. **G3=0 해석이 근거 없이 결과를 좌우한다.** G3=0은 38/395행(학습 33, 테스트 5)이다. 공식 문서는 이를 결측이나 중도 이탈로 해석할 근거를 주지 않는다. 테스트 5행이 중앙값 MAE 합의 약 19%를 차지한다. 0 제외 민감도 점검(재학습 없음: 3.1216 대 3.0055, 학습 0 제거 후 재학습: 3.1216 대 2.8321)에서 격차가 달라진다. 이 값은 모두 구현자가 낸 탐색용 수치이고 직접 재실행하지 않았다. 따라서 어느 쪽 격차도 일반화 주장으로 쓰면 안 된다.

### 결론
M1과 m1–m4는 모두 해소됐다. 큐 라우팅, lease 소유권, 프로세스 정리, 고정 입력 검증, 계보 설계는 코드상 타당하다. 위 새 지적은 후속 증분에서 처리하면 충분하다고 판단해 승인한다. 이 승인은 CI와 로컬 실행 결과를 직접 재현한 것이 아니라, 코드 검토와 제공 증거를 근거로 한 독립 판단이다.

### 기록 참고 (Codex)

Claude 본문의 프로세스 한계 설명은 정상적으로 살아 있는 부모 Worker가 감시하는 경우에 해당한다. 부모만 강제 종료되는 경우 자식의 독립적인 60초 타이머는 구현되어 있지 않다. 병합 대상은 init을 사용하는 로컬 Compose 경로에서 검증했다.
