"""Stream ChampSim instruction records as cache accesses."""

"""
    from cache_simulator import Cache, getIndex, getTag
    from data_loader import DataLoader

    trace = DataLoader(
        "data/champsim-dpc3/400.perlbench-41B.champsimtrace.xz",
        max_instructions=10,
    )
    instruction_cache = Cache(cacheSize=16, blockSize=64, associativity=4)
    data_cache = Cache(cacheSize=16, blockSize=64, associativity=4)

    for accessType, address in trace:
        cache = instruction_cache if accessType == 2 else data_cache
        print(accessType, hex(address), getIndex(address, cache), hex(getTag(address, cache)))
"""

"""
레코드마다 명령어 인출(`2`), 데이터 읽기(`0`), 데이터 쓰기(`1`) 순으로 반환한다.
값이 `0`인 주소는 건너뛰고, 나머지 주소는 원본 64비트 값으로 유지한다.
`max_instructions`는 반환한 접근 수가 아닌 처리할 명령어 레코드 수를 제한한다.
생략하면 파일 끝까지 순회한다. 압축 파일은 순회 중에 레코드 단위로 읽는다.
"""

import lzma
import struct


# ip, 건너뛸 분기·레지스터 필드, destination_memory 2개, source_memory 4개
_RECORD = struct.Struct("<Q8x2Q4Q")


class DataLoader:
    """Yield (accessType, address) pairs from one .champsimtrace.xz file."""

    def __init__(self, path, max_instructions=None):
        if max_instructions is not None and (
            not isinstance(max_instructions, int) or max_instructions < 0
        ):
            raise ValueError("max_instructions must be a non-negative integer or None.")
        
        self.path = path
        self.max_instructions = max_instructions

    def __iter__(self):
        instructions = 0
        with lzma.open(self.path, "rb") as trace:
            while self.max_instructions is None or instructions < self.max_instructions:
                record = trace.read(_RECORD.size)
                if not record:
                    break
                if len(record) != _RECORD.size:
                    raise ValueError(f"Incomplete ChampSim record at instruction {instructions + 1}.")

                ip, write0, write1, *source_memory = _RECORD.unpack(record)
                instructions += 1

                if ip:
                    yield 2, ip
                for address in source_memory:
                    if address:
                        yield 0, address
                for address in (write0, write1):
                    if address:
                        yield 1, address
