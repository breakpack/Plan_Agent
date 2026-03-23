# Plan Team

`Plan Team`은 여러 AI 에이전트가 역할을 나눠서 하나의 기획 회의를 수행하는 Python 기반 멀티 에이전트 도구입니다.  
조사, 전략 수립, 비평, 수정, 최종 정리를 순차적으로 수행하고 결과를 Markdown/JSON으로 저장합니다.

현재 프로젝트는 다음 실행 모드를 제공합니다.

- `CLI`: 단일 명령으로 회의 실행
- `GUI`: 브라우저 기반 제어 화면
- `TUI`: 터미널 기반 인터페이스

## 핵심 기능

- `Manager / Researcher / Strategist / Critic / Synthesizer` 5개 에이전트 협업
- OpenAI, Anthropic, Gemini, OpenRouter, Ollama, LM Studio, vLLM 지원
- GUI에서 API 키 저장
- GUI에서 OpenAI / Claude 연결 테스트
- GUI에서 이전 회의 Markdown 미리보기 불러오기
- 프로젝트 이력 관리
- 결과물 Markdown / JSON 저장
- 토론 라운드 / 비평 라운드 수동 입력 또는 자동 판단

## 워크플로

기본 흐름은 아래와 같습니다.

1. `Manager`가 주제를 해석하고 핵심 질문을 생성
2. `Researcher`가 자료 조사 및 근거 정리
3. `Strategist`가 초안 전략 제시
4. `Critic`이 약점, 누락, 리스크 지적
5. `Strategist`가 피드백 반영 수정안 작성
6. `Synthesizer`가 최종 Markdown 보고서 작성

`discussion_rounds`는 전체 토론 라운드 수, `critic_rounds`는 각 라운드 안에서 비평-수정 반복 횟수입니다.

## 설치

### 요구사항

- Python 3.9+
- `uv` 또는 `pip`

### 설치 명령

```bash
# 권장
uv pip install -e .

# 개발 의존성 포함
uv pip install -e ".[dev]"

# 또는 pip
pip install -e .
```

## 설정

기본 설정 파일은 [config/settings.yaml](/Users/chawonje/Desktop/Workspace/Workspace/test/PlaningDiscussionAgent/config/settings.yaml) 입니다.

API 키는 두 방식 중 하나로 넣을 수 있습니다.

- `.env` 파일 사용
- GUI 설정 화면에서 직접 저장

예시:

```bash
cp .env.example .env
```

`.env`에 넣을 수 있는 값 예:

```env
OPENAI_API_KEY=...
ANTHROPIC_API_KEY=...
GEMINI_API_KEY=...
OPENROUTER_API_KEY=...
OLLAMA_BASE_URL=http://localhost:11434
LMSTUDIO_BASE_URL=http://localhost:1234
VLLM_BASE_URL=http://localhost:8000
```

## Usage - 기본적으로 GUI 실행을 추천합니다.

### 1. CLI

가장 기본 실행:

```bash
plan-team run --topic "한국 SaaS 시장 진출 전략"
```

설정 파일 지정:

```bash
plan-team run \
  --topic "쿠버네티스 런타임 SBOM 발표자료 구성" \
  --config config/settings.yaml
```

라운드 수 지정:

```bash
plan-team run \
  --topic "신규 서비스 기획" \
  --rounds 3 \
  --critic-rounds 2
```

에이전트 모델 오버라이드:

```bash
plan-team run \
  --topic "시장 분석" \
  --set agents.critic.provider=ollama \
  --set agents.critic.model=qwen2.5:14b
```

기타 명령:

```bash
plan-team list-models
plan-team health-check
plan-team print-prompts
plan-team tui
plan-team gui
```

### 2. GUI

GUI 실행:

```bash
plan-team gui
```

브라우저에서 다음 작업이 가능합니다.

- 회의 주제 / 브리프 입력
- 프로젝트 선택 또는 생성
- 출력 폴더 지정
- API 키 저장
- OpenAI / Claude 연결 테스트
- 토론 라운드 / 비평 라운드 직접 입력
- 라운드 입력이 비어 있으면 자동 판단
- 이전 회의 이력 클릭 후 Markdown 미리보기 로드
- 자동조사 레퍼런스 접기/펼치기

GUI 라운드 규칙:

- `토론 라운드`, `비평 라운드`를 비우면 자동 계산
- 숫자를 입력하면 입력값 그대로 사용
- 허용 범위는 `1~5`

자동 판단은 주제/브리프 길이와 복잡도 키워드를 바탕으로 GUI 실행 직전에 계산됩니다.

### 3. TUI

```bash
plan-team tui
```

터미널에서 라운드 진행과 에이전트 응답을 실시간으로 볼 수 있습니다.

## 지원 Provider

| Provider | 타입 | 비고 |
|---|---|---|
| OpenAI | API | `OPENAI_API_KEY` 필요 |
| Anthropic | API | `ANTHROPIC_API_KEY` 필요 |
| Gemini | API | `GEMINI_API_KEY` 필요 |
| OpenRouter | API | `OPENROUTER_API_KEY` 필요 |
| Ollama | Local | 기본 `http://localhost:11434` |
| LM Studio | Local | 기본 `http://localhost:1234` |
| vLLM | Local | 기본 `http://localhost:8000` |

## 출력물

결과물은 기본적으로 `~/Downloads`에 저장됩니다.  
CLI에서 `--output`을 주거나 GUI에서 출력 폴더를 입력하면 해당 경로를 사용합니다.

생성 파일:

- `{timestamp}_{topic}.md`
- `{timestamp}_{topic}.json`

프로젝트 이력 정보는 `projects/` 아래에 저장됩니다.

## 프로젝트 구조

```text
PlaningDiscussionAgent/
├── app/
│   ├── agents/
│   ├── cli/
│   ├── config/
│   ├── gui/
│   ├── orchestration/
│   ├── projects/
│   ├── prompts/
│   ├── providers/
│   ├── research/
│   ├── schemas/
│   ├── tui/
│   └── utils/
├── config/
├── tests/
├── pyproject.toml
└── README.md
```

## 테스트

전체 테스트:

```bash
pytest tests -v
```

GUI 관련 테스트만:

```bash
pytest tests/test_gui.py -v
```

## GitHub 업로드 전 체크

- `.env` 파일이 커밋되지 않았는지 확인
- `config/settings.yaml` 안 실제 API 키가 없는지 확인
- `logs/`, `outputs/`, `projects/` 같은 실행 산출물이 제외되는지 확인
- 로컬 가상환경 `.venv/`가 제외되는지 확인

## 라이선스

필요한 라이선스 정책에 맞게 추가하면 됩니다.
