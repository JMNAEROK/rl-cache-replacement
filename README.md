# rl-cache-replacement

DQN-based Cache Replacement Policy

## 문제 정의

ChampSim DPC-3의 메모리 접근을 순서대로 재생해 캐시 교체 정책을 비교한다. Trace의 접근 순서는 고정되어 있지만, 어떤 블록을 버리느냐에 따라 캐시 내부 상태와 미래 보상이 달라진다. 예를 들어 지금 블록 A를 교체하면 다음 A 요청은 미스가 되고, A를 남겨두면 그 요청은 적중할 수 있다. 현재 교체 선택이 이후 결과에 영향을 주므로 순차적 의사결정 문제다.

현재 저장소는 64비트 캐시 자료구조, 주소 분해, DPC-3 로더를 제공한다. 아래의 교체 정책 실행·학습과 성능 측정은 **구현 예정인 설계**다.

## 강화학습 환경과 MDP

| 요소 | 설계 |
| --- | --- |
| 환경 (Environment) | Cache Simulator + ChampSim DPC-3 Trace Dataset. 64비트 주소를 사용하며 명령어 인출은 I-cache, 읽기·쓰기는 D-cache로 보낸다. 환경의 한 스텝은 메모리 접근 한 건이다. |
| 에이전트 (Agent) | DQN 계열 캐시 교체 정책. 기본 DQN과 Double DQN을 평가한다. |
| 상태 (State) | 전체 캐시의 블록 정보(유효 여부, 태그, 마지막 접근·삽입 시점, 적중 횟수)와 현재 요청 유형·주소, trace의 현재 위치. |
| 관측 (Observation) | 요청 유형의 3차원 원-핫 벡터와 대상 세트의 블록별 특징을 사용한다. 블록마다 마지막 접근 이후 경과 요청 수, 삽입 이후 경과 요청 수, 적중 횟수를 사용하므로 N-way의 관측 차원은 `3 + 3N`이다. |
| 행동 (Action) | 미스가 발생하고 대상 세트에 빈 블록이 없을 때 교체할 블록 하나를 선택한다. N-way의 행동은 `0`부터 `N-1`까지다. 적중과 빈 블록 적재는 환경이 처리한다. |
| 보상 (Reward) | 캐시 적중은 `0`, 캐시 미스는 `-1`이다. 교체 결정 사이에 발생한 접근의 보상도 학습에 반영한다. |
| 상태 전이 (State Transition) | 적중 시 블록의 접근 기록을 갱신한다. 미스 시 빈 블록에 적재하거나 선택된 블록을 교체하고, 다음 trace 요청으로 진행한다. |
| 에피소드 (Episode) | 빈 캐시에서 시작해 지정된 trace 구간의 마지막 접근까지 처리하면 종료한다. |

## 비교 정책

- **LRU · FIFO**는 기준선이다. LRU는 가장 오래전에 접근한 블록을, FIFO는 가장 먼저 삽입된 블록을 교체한다.
- **DQN**은 기본 학습 정책이다. 교체 후보별 Q값을 추정하고, 리플레이 버퍼에서 추출한 경험으로 모델을 갱신한다. 학습 타깃에는 타깃 네트워크가 추정한 다음 관측의 최대 Q값을 사용한다. [DQN 논문](https://www.nature.com/articles/nature14236)
- **Double DQN**은 학습 타깃을 계산할 때 온라인 네트워크로 다음 행동을 선택하고, 타깃 네트워크로 그 행동의 Q값을 평가한다. 행동 선택과 평가를 분리해 Q값 과대추정을 줄이는 방식이다. [Double DQN 논문](https://arxiv.org/abs/1509.06461)

## 캐시 구성과 실험 목적

캐시 크기, 블록 크기, 연관도는 독립변수다. 아래 설정은 I-cache와 D-cache 각각에 적용한다.

| 독립변수 | 설정값 | 분석 목적 |
| --- | --- | --- |
| Cache Size | 16, 32, 64, 128 KiB | 데이터 수용량과 교체 빈도 변화 |
| Block Size | 16, 32, 64, 128 B | 공간 지역성 활용과 교체 정책 성능 변화 |
| Associativity | 2, 4, 8, 16-way | 교체 후보 수와 강화학습 정책의 상대 성능 변화 |

기준 구성은 **32 KiB, 64 B, 4-way**다. 먼저 기준 구성에서 기본 DQN을 LRU·FIFO와 비교하고, 같은 조건에서 Double DQN을 시험한다. 이후 나머지 두 변수를 기준값에 두고 한 변수씩 바꿔 네 정책을 비교한다. 변수 간 상호작용을 확인할 필요가 있으면 둘 이상의 변수를 함께 바꾼다.

각 캐시 구성에서 네 정책에 동일한 평가 trace 구간을 적용한다. DQN과 Double DQN에는 평가와 분리된 동일한 학습 trace 구간과 메모리 접근 수를 사용하고, 모델 구조와 공통 하이퍼파라미터를 맞춰 학습 타깃 계산 방식의 영향을 비교한다.

## 평가 지표

| 지표 | 측정 방법 |
| --- | --- |
| Cache Miss Rate | 미스 수 ÷ 전체 접근 수 |
| Total Runtime | 평가 구간 전체를 재생하는 데 걸린 시간 |
| Replacement Decision Time | 교체가 필요한 미스에서 관측 생성부터 후보 선택까지 걸린 건당 평균 시간 |
| Computational Overhead | 동일한 캐시 구성과 trace에서 LRU 대비 총 실행 시간 증가율 |
| DQN·Double DQN 학습 시간 | 동일한 학습 접근 수를 기준으로 경험 수집과 모델 갱신에 걸린 총 시간 |

같은 실행 환경에서 캐시 구성별로 LRU·FIFO 대비 미스율 변화와 추가 실행 비용을 비교한다. Double DQN은 기본 DQN 대비 미스율과 학습 시간의 변화를 확인한다.

## 파일 구조

```text
.
├── cache_simulator.py
├── data_loader.py
├── data/
│   └── champsim-dpc3/
│       ├── README.md
│       ├── 400.perlbench-41B.champsimtrace.xz
│       └── 403.gcc-17B.champsimtrace.xz
└── results/
```

- `cache_simulator.py`는 64비트 주소를 사용하는 I-cache와 D-cache의 자료구조와 주소 분해 함수를 제공한다.
- `data_loader.py`는 ChampSim의 64바이트 레코드를 순서대로 읽어 `(accessType, address)`를 반환한다.
- `data/champsim-dpc3/`에는 공개 ChampSim trace 원본 두 개를 둔다. [다운로드 출처와 체크섬](data/champsim-dpc3/README.md)
- `results/`는 빈 출력 폴더다. 데이터 원본은 로컬에 보관하며 Git 추적에서 제외한다.
