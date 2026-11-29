# 조사 근거와 적용 범위

2026-11-05에 기존 EnterpriseTextToSQL 작업의 Firecrawl 조사 결과를 이어받아 공식 배포 이미지의 실제 파일과 대조했다. source HEAD와 NGC 배포 이미지는 같은 리비전으로 가정하지 않았다.

- 검토한 공식 소스: [`2a24f5d34ef6b6e168a7f22d308504d3ab36a198`](https://github.com/NVIDIA/auto-ontology/tree/2a24f5d34ef6b6e168a7f22d308504d3ab36a198).
- 실제 실행: NVIDIA Auto Ontology backend/frontend **1.1.0**. [Dockerfile](../docker/Dockerfile), [Compose](../compose.yaml)에 이미지 digest를 고정했다.
- 원천·카탈로그: PostgreSQL **17.11**, pgvector 이미지 digest 고정. Apache AGE는 설치하지 않았다.
- 실제 이미지의 SDK: langchain-openai 1.6.0, langchain-nvidia-ai-endpoints 1.4.3, OpenAI 3.6.0, NeMo Retriever 26.8.1, SQLGlot 30.17.0.

공식 [setup](https://github.com/NVIDIA/auto-ontology/blob/2a24f5d34ef6b6e168a7f22d308504d3ab36a198/skills/nvidia-ontology-setup/SKILL.md)과 [management](https://github.com/NVIDIA/auto-ontology/blob/2a24f5d34ef6b6e168a7f22d308504d3ab36a198/skills/nvidia-ontology-management/SKILL.md) 스킬을 읽고, 독립 배포·인증 게이트웨이·SQL 검증·import 후 readback 절차를 적용했다. 읽기 전용 MCP 대신 쓰기를 지원하는 공식 REST import/export를 사용했다. `replace=false`, `embed=false`이므로 기존 의미 모델의 파괴적 재설정이나 외부 embedding 호출이 필요하지 않았다.

## 도입 판단

Auto Ontology는 업무 용어와 물리 컬럼, 계산식, 조인 관계를 연결하는 의미 계층 애플리케이션이다. 기본 구조 자체가 PostgreSQL/pgvector를 지원하므로 그래프 DB를 추가할 이유가 없다. 이번 실행에서도 관계 3개가 공식 semantic graph API로 조회됐다. [공식 구성](https://github.com/NVIDIA/auto-ontology/blob/2a24f5d34ef6b6e168a7f22d308504d3ab36a198/README.md#software-components)

기존 DBDescGen·Wren을 곧바로 교체할 근거는 얻지 못했다. 기존 저장소에서는 먼저 `IBMS2-semantic-75`의 `6155a6735ef0e2d2d0fec74b24a142f028ece89d`를 pull하여 RLS 뷰 23개·관계 37개·코드값 컬럼 46개를 보존했다. 이번 별도 PoC는 그 운영 자산이나 Qwen 4B·Agentar 모델을 변경하지 않는다.

Auto Ontology에서 가져올 만한 방식은 **업무 정의와 물리 바인딩을 함께 기록하고 검증하는 것**이다. 예를 들어 “매출”이라는 이름만 저장하지 않고 `PAID` 모집단, 품목 단위 할인식, 주문일, KRW, 주문 수의 fanout 문제까지 함께 둔다. 공식 [modeling](https://github.com/NVIDIA/auto-ontology/blob/2a24f5d34ef6b6e168a7f22d308504d3ab36a198/skills/nvidia-ontology-management/references/modeling.md)·[publication](https://github.com/NVIDIA/auto-ontology/blob/2a24f5d34ef6b6e168a7f22d308504d3ab36a198/skills/nvidia-ontology-management/references/publication.md) 절차를 이번 PoC에서 실제 import/export 비교로 확인했다.

후속 CRM 비교는 같은 DB 스냅샷·RLS 사용자·질문·SQL 검증기를 유지해야 한다. Gold SQL을 모델 생성 입력이나 query-history 자산에 넣으면 평가가 오염된다. [공식 평가 도구](https://github.com/NVIDIA/auto-ontology-eval/tree/ec41b2c5b795637759297b90c1d19b42693200f9)는 참고할 수 있지만, 단일 프롬프트 대조군과 다단계 에이전트 처리군의 차이를 온톨로지 단독 효과로 해석하면 안 된다.

NVIDIA 소개의 90% 수치는 생성 시간 감소에 관한 공급자 주장이다. 이번 PoC의 SQL 정확도나 CRM 개선율이 아니다. [Agent Knowledge Foundation](https://developer.nvidia.com/topic/ai/agent-knowledge-foundation)

## OpenAI 호환 보정

배포 이미지 1.1.0은 `openai/`, `azure/`, `aws/` 접두어에만 ChatOpenAI를 선택한다. 실제 OpenAI endpoint의 bare GPT 모델 ID도 ChatOpenAI로 보내도록 분기 하나를 보정했다. 모델명에 임의의 `openai/` 접두어를 붙여 공급자에 전송하지 않는다.

NeMo의 shared HTTP embedding 함수는 NVIDIA용 `input_type`, `truncate`, `modality`를 보낸다. public OpenAI `/v1/embeddings`에 대해서만 이 세 필드를 제외했다. NIM의 passage/query 구분은 유지한다. 패치는 고정 이미지 파일의 예상 코드가 정확히 한 번 존재할 때만 적용되며, 변경 시 빌드를 실패시켜 재검토하도록 했다. [OpenAI 요청 문서](https://developers.openai.com/api/docs/guides/embeddings), [structured outputs](https://developers.openai.com/api/docs/guides/structured-outputs)

실제 SDK를 사용한 오프라인 계약 검사 3개는 통과했다. NIM 모델 discovery도 모의 응답이며, SDK 1.4.3은 Nemotron 3.5의 기능 메타데이터를 모른다는 경고를 냈다. 계정별 인증·쿼터·모델 접근과 structured output 지원, 자동 생성 품질, 실제 API 지연시간·비용은 아직 측정하지 않았다.
