# GomAutoOntology

NVIDIA Auto Ontology를 PostgreSQL RDB 위에서 실행하는 독립 PoC다. **이번 실행은 Codex 익스텐션이 스키마를 읽고 온톨로지·SQL을 직접 작성했으며, 별도 모델 API 키를 사용하지 않았다.** 작성한 모델을 NVIDIA 서비스에 실제로 저장하고 재조회한 뒤, PostgreSQL 실행 결과를 확인했다.

후속 개발자는 NVIDIA NIM 또는 OpenAI GPT API 키를 설정해 공식 ingestion·온톨로지 자동 생성·질의 기능을 실행할 수 있다. 두 방식의 실행 경로와 결과를 구분한다.

| 항목 | 이번 직접 실행 | 후속 API 실행 |
| --- | --- | --- |
| 의미 정의·SQL 작성 | Codex 익스텐션 | NVIDIA 파이프라인 + NIM 또는 GPT |
| 원천 DB | 합성 PostgreSQL, 읽기 계정 | 별도 볼륨의 같은 합성 PostgreSQL |
| 카탈로그 | NVIDIA Auto Ontology 1.1.0 | 동일 이미지와 OpenAI 호환 보정 |
| 임베딩 | 생성하지 않음 | NIM embedding 또는 OpenAI embedding |
| UI | `http://localhost:19300` | `http://localhost:19310` |
| 확인 범위 | 실제 import/export, SQL, 권한 | 오프라인 요청 형식 테스트, 설정 준비 |

## 이번 실행 결과

- 테이블 4개, 컬럼 16개, 물리 FK 3개를 실제 DB에서 확인했다.
- Term 4개, Column Attribute 16개, Semantic FK 3개, SQL Attribute 1개를 저장했다.
- 공식 semantic graph API에서 **노드 4개·관계 3개**를 확인했다.
- 원본 모델과 export의 전체 속성·참조를 비교했다. 서버가 처음 부여한 ID는 대응표로 보존하고, 재가져오기에서는 기존 ID가 유지되는지 확인한다.
- 직접 작성한 SQL **8/8건**이 예상 결과와 일치했다. 총매출 73,000원, 1월 40,000원, 2월 33,000원이다.
- SQL Attribute 검증, 없는 컬럼 거부, 읽기 계정의 UPDATE·카탈로그 DB 접근 거부, 비로그인 export 차단을 확인했다.
- 보조 코드 테스트 5개와 공급자 요청 형식 테스트 3개가 통과했다. 후자는 네트워크를 끈 컨테이너에서 응답을 모의했다.

[실행 기록](results/codex-direct.json), [저장된 모델](results/model-readback.json), [그래프](results/semantic-graph.json), [질문·SQL·예상값](fixtures/cases.json).

이 수치는 합성 데이터에서 직접 작성한 정의와 질의가 맞물리는지 확인한 결과다. 블라인드 Text-to-SQL 정확도나 NVIDIA 자동 생성 품질·기존 Wren 대비 개선율로 해석하지 않는다.

## 직접 실행 재현

Docker와 Docker Compose **2.24.4 이상**, Python **3.10 이상**이 필요하다. API용 포트 교체는 Compose의 [`!override`](https://docs.docker.com/reference/compose-file/merge/#replace-value)를 사용한다. 호스트 Python 의존성을 추가하지 않는다. YAML 처리는 NVIDIA 이미지에 설치된 PyYAML을 사용한다. 새 볼륨에서 시작하는 절차도 [확인했다](results/fresh-start.json).

```bash
python3 scripts/poc.py init
docker compose up -d --build --wait
python3 scripts/poc.py import-model
python3 scripts/poc.py verify
```

`init`은 무작위 DB·로그인 비밀번호와 인증 secret을 `.env`에 권한 `0600`으로 생성한다. 기존 파일은 덮어쓰지 않는다. UI의 로그인 이메일은 `admin@gom.example`, 비밀번호는 로컬 `.env`의 `AUTO_ONTOLOGY_ADMIN_PASSWORD`다.

`import-model`은 `replace=false&embed=false`로 공식 인증 게이트웨이를 사용한다. 가져오기 전 백업은 `.runtime/before-*.yaml`에 남긴다. 다른 원천 DB가 있는 카탈로그에는 적용하지 않는다. 모델 변경이 export에 반영되지 않으면 실패 처리하며, 기존 모델의 삭제·재설정은 수행하지 않는다.

`verify`는 이 직접 실행 전용이다. `.env.api`가 있으면 API 실험과 혼동하지 않도록 중단한다. 검증 결과에는 이번 실행의 실제 ID와 시각이 기록되므로 재현 시 `results/` 파일이 갱신된다.

서비스는 `gom-auto-ontology-poc` Compose 프로젝트와 전용 볼륨을 사용한다. UI만 loopback에 열고, 원천 DB·카탈로그·backend는 Docker 내부에 둔다. 원천 연결은 `gom_reader` 계정이며 SELECT만 허용한다. 이번 합성 데이터에는 사용자별 RLS가 없으므로 기존 CRM의 RLS를 검증한 결과는 아니다.

## NIM 또는 GPT API로 실행

기존 직접 실행 결과를 보존하려면 이 저장소를 **별도 디렉터리에 clone**하여 진행한다. 새 디렉터리에서 `init`을 실행하고 아래 템플릿 중 하나를 선택한다.

```bash
python3 scripts/poc.py init

# NIM을 사용할 때
install -m 600 config/nim.env.example .env.api

# GPT를 사용할 때는 위 명령 대신 이것을 실행
# install -m 600 config/openai.env.example .env.api
```

`.env.api`를 로컬 편집기로 열어 `REPLACE_WITH_...`를 키로 바꾼다. NIM은 같은 키를 chat·embedding·rerank에, OpenAI는 같은 키를 chat·embedding에 넣을 수 있다. 서비스 권한과 모델 가용성은 계정에 따라 다르다. 키 파일은 Git에서 제외한다.

```bash
python3 scripts/poc.py api-check
docker compose -p gom-auto-ontology-api --profile api \
  -f compose.yaml -f compose.api.yaml up -d --build --wait
```

`api-check`는 설정 누락만 확인하며 외부 요청을 하지 않는다. 그 다음 Compose 명령은 ingestion worker를 시작하므로 모델 API 호출이 발생할 수 있다.

1. `http://localhost:19310`에 새 디렉터리 `.env`의 관리자 계정으로 로그인한다.
2. 원천 연결 `gom_demo`의 ingestion 완료를 확인한다. 환경변수의 읽기 계정 연결을 사용하므로 같은 DB 연결을 UI에 중복 등록하지 않는다.
3. 설정의 **Semantic Compilation**을 활성화한다. backend의 `GET /api/semantic-compilation/status`와 UI에서 생성 상태를 확인한다.
4. 생성한 Term·관계·금액 정의를 검토하고 채팅에서 “2026년 월별 결제 완료 매출은?” 등을 질의한다. 반환 SQL과 행을 [기대 결과](fixtures/cases.json)와 비교한다.

자동 생성 실험에서는 **`import-model`을 실행하지 않는다.** 이미 수동 Term이 있으면 자동 compilation이 해당 테이블을 건너뛸 수 있다. 새로운 Compose 프로젝트의 빈 카탈로그에서 시작한다. API 실험은 `gom-auto-ontology-api` 전용 볼륨을 사용한다.

현재 예제는 NIM에 Nemotron 3.5 Lightning와 전용 embedding/rerank, OpenAI에 GPT-5.4 Mini와 `text-embedding-3-small`을 지정한다. 모델명과 엔드포인트는 환경변수로 바꿀 수 있다. [NVIDIA 설정 근거](https://github.com/NVIDIA/auto-ontology/blob/2a24f5d34ef6b6e168a7f22d308504d3ab36a198/.env.example), [GPT 모델 문서](https://developers.openai.com/api/docs/models/gpt-5.4-mini), [OpenAI 임베딩 문서](https://developers.openai.com/api/docs/guides/embeddings).

OpenAI 설정은 별도의 NIM 키를 요구하지 않는다. 공식 이미지가 bare GPT 모델명을 NVIDIA 클라이언트로 보내는 분기와, 임베딩 요청에 NVIDIA 전용 필드를 붙이는 부분을 [작은 빌드 패치](docker/enable-openai.py)로 보정했다. NIM 요청의 기존 필드는 유지한다. 실제 유료 엔드포인트 호출은 이번에 하지 않았다.

이 합성 스키마에는 순수 FK bridge 테이블이 없다. GPT 설정의 reranker는 비활성 값으로 둔다. 다른 데이터에 순수 bridge가 생기면 지원되는 reranker를 별도로 설정해야 한다. OpenAI chat/embedding 엔드포인트를 reranker로 사용하지 않는다. 임베딩 공급자를 바꾸면 기존 벡터를 혼용하지 말고 별도 프로젝트에서 다시 생성한다.

API 작업을 멈출 때는 같은 파일·프로젝트 옵션으로 `stop`을 실행한다. 볼륨은 유지된다.

```bash
docker compose -p gom-auto-ontology-api --profile api \
  -f compose.yaml -f compose.api.yaml stop
```

## PostgreSQL과 Apache AGE

원천 데이터, 의미 카탈로그, pgvector를 PostgreSQL에 둔다. 현재 FK와 의미 관계는 공식 relational catalog와 그래프 API로 표현된다. 따라서 이번 PoC에 AGE나 다른 그래프 DB를 추가하지 않았다. 가변 깊이 탐색·경로 패턴 등 SQL/공식 API로 해결하기 어려운 요구가 확인되면 **같은 PostgreSQL 계열의 Apache AGE**를 검토한다. AGE 도입은 현재 기능의 필수 조건이 아니다.

```mermaid
flowchart LR
  C[Customer] -->|1:N| O[Order]
  O -->|1:N| I[OrderItem]
  P[Product] -->|1:N| I
```

의미 계약은 [ontology/CONTRACT.md](ontology/CONTRACT.md), 기존 DBDescGen·Wren 적용 판단과 조사 출처는 [docs/RESEARCH.md](docs/RESEARCH.md)에 있다.

## 코드 검증

```bash
python3 -m unittest discover -s tests -p test_poc.py -v
docker run --rm --network none --entrypoint python -e PYTHONPATH=/app \
  -v "$PWD/tests:/checks:ro" gom-auto-ontology:1.1.0-openai \
  /checks/test_provider_contract.py -v
```

후자는 실제 SDK를 사용해 NIM/GPT structured output 요청·응답과 NIM/OpenAI의 passage/query 임베딩 요청을 검사하되 HTTP 응답을 모의한다. 이미지의 NVIDIA SDK는 Nemotron 3.5의 기능 메타데이터를 모른다는 경고를 낸다. 실제 API 인증, 모델 가용성과 기능 지원, 자동 생성 정확도, 실 CRM 데이터 성능은 검증하지 않았다.

## 내장 스킬: session-context

이 PoC의 직접 실행은 에이전트 세션이 스키마를 읽고 모델과 SQL을 작성한 결과다. 에이전트가 한 일을 나중에 확인하려면 요약이 아니라 세션 원본 기록에서 무엇을 요청했고, 무엇을 실행했고, 무엇을 실제로 검증했는지를 되짚어야 한다. 그때 쓰는 스킬 `session-context`를 이 저장소에 함께 넣었다. 스킬의 지시문은 [skills/session-context/SKILL.md](skills/session-context/SKILL.md)에 있다.

- Codex 세션 기록(`$CODEX_HOME/sessions`)과 Claude Code 대화 기록(`~/.claude/projects`)의 JSONL을 읽는다. 줄마다 형식을 판별하므로 두 종류를 한 번에 넣어도 된다.
- 검색어, 기간, 기록 종류(사용자 발화, 도구 호출, 도구 출력 등)로 좁혀 일치한 기록과 앞뒤 문맥만 Markdown으로 뽑는다.
- 뽑은 기록마다 원본 파일, 줄 번호, 시각을 남긴다. 원본 파일은 고치지 않는다.
- Python 표준 라이브러리만 쓴다.

```bash
python3 skills/session-context/scripts/session_context.py --self-test
python3 skills/session-context/scripts/session_context.py \
  --query "auto ontology" --match-label user --match-label assistant \
  --since 2026-11-01 --context 2 --output /tmp/session-context.md
```

Claude Code에서는 플러그인으로 설치한다.

```text
/plugin marketplace add thuygom/GomAutoOntology
/plugin install gom-auto-ontology@gom-auto-ontology
```

**주의.** 세션 기록에는 소스 코드, 내부 경로, 고객 자료, 접속 정보가 그대로 들어 있다. 스크립트는 이름이 붙은 비밀값(`api_key=`, `password=`, `token=` 등), Bearer 토큰, 개인 키 블록을 가린다. 이름 없이 적힌 토큰, DB 접속 문자열, 개인정보는 가리지 못한다. 결과 파일은 원본 세션과 같은 등급으로 다루고, 공유하기 전에 직접 읽어 확인한다. `--show-secrets`는 가림을 끈다. 도구 호출 기록은 시도했다는 증거이고 성공했다는 증거가 아니므로, 그 출력이나 현재 상태로 다시 확인한다.

## 감사와 출처

이 PoC는 [NVIDIA Auto Ontology](https://github.com/NVIDIA/auto-ontology)(Apache-2.0) 위에서 동작한다. 의미 카탈로그, 모델 가져오기·내보내기, 그래프 API는 모두 NVIDIA가 만든 기능이다. 이 저장소는 그것을 PostgreSQL 합성 예제에 연결하고 OpenAI 호환 설정 두 곳을 보정한 실험이다. 공개해 준 NVIDIA 팀에 감사한다. NVIDIA의 제품이나 NVIDIA가 보증하는 배포판이 아니다. 구성 요소별 고지는 [THIRD_PARTY.md](THIRD_PARTY.md)에 있다.

## 라이선스

이 저장소의 자체 코드와 문서, 내장 스킬은 [MIT](LICENSE)다. NVIDIA Auto Ontology(Apache-2.0)를 비롯해 컨테이너에 들어 있는 구성 요소는 각 원저작자의 라이선스를 따른다. 이 저장소는 NVIDIA의 소스나 이미지를 담지 않으며, 공식 이미지를 받아 `docker/enable-openai.py`의 보정 두 군데만 적용한다. 구성 요소별 고지는 [THIRD_PARTY.md](THIRD_PARTY.md)에 있다.
