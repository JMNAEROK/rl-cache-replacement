# rl-cache-replacement

RL-based CPU Replacement Policy

```text
.
├── cache_simulator.py
├── data/
│   └── champsim-dpc3/
│       ├── README.md
│       ├── 400.perlbench-41B.champsimtrace.xz
│       └── 403.gcc-17B.champsimtrace.xz
└── results/
```

- `cache_simulator.py`는 32비트 I-cache와 D-cache의 자료구조와 주소 분해 함수를 제공한다.
- `data/champsim-dpc3/`에는 공개 ChampSim trace 원본 두 개를 둔다. [다운로드 출처와 체크섬](data/champsim-dpc3/README.md)
- `results/`는 빈 출력 폴더다. 데이터 원본은 로컬에 보관하며 Git 추적에서 제외한다.
