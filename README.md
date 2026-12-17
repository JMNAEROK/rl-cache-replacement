# rl-cache-replacement

RL-based CPU Replacement Policy

```text
.
├── cache_simulator.py
├── dataset.py
├── data/
│   └── champsim-dpc3/
│       ├── README.md
│       ├── 400.perlbench-41B.champsimtrace.xz
│       └── 403.gcc-17B.champsimtrace.xz
└── results/
```

- `cache_simulator.py`는 64비트 주소를 사용하는 I-cache와 D-cache의 자료구조와 주소 분해 함수를 제공한다.
- `dataset.py`는 ChampSim의 64바이트 레코드를 순서대로 읽어 `(accessType, address)`를 반환한다.
- `data/champsim-dpc3/`에는 공개 ChampSim trace 원본 두 개를 둔다. [다운로드 출처와 체크섬](data/champsim-dpc3/README.md)
- `results/`는 빈 출력 폴더다. 데이터 원본은 로컬에 보관하며 Git 추적에서 제외한다.

## 데이터셋 사용법

~~~python
from cache_simulator import Cache, getIndex, getTag
from dataset import TraceDataset

trace = TraceDataset(
    "data/champsim-dpc3/400.perlbench-41B.champsimtrace.xz",
    max_instructions=10,
)
instruction_cache = Cache(cacheSize=16, blockSize=64, associativity=4)
data_cache = Cache(cacheSize=16, blockSize=64, associativity=4)

for accessType, address in trace:
    cache = instruction_cache if accessType == 2 else data_cache
    print(accessType, hex(address), getIndex(address, cache), hex(getTag(address, cache)))
~~~

레코드마다 명령어 인출(`2`), 데이터 읽기(`0`), 데이터 쓰기(`1`) 순으로 반환한다. 값이 `0`인 주소는 건너뛰고, 나머지 주소는 원본 64비트 값으로 유지한다. `max_instructions`는 반환한 접근 수가 아닌 처리할 명령어 레코드 수를 제한한다. 생략하면 파일 끝까지 순회한다. 압축 파일은 순회 중에 레코드 단위로 읽는다.
