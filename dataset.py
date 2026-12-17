"""Stream ChampSim instruction records as cache accesses."""

import lzma
import struct


# ip, 건너뛸 분기·레지스터 필드, destination_memory 2개, source_memory 4개
_RECORD = struct.Struct("<Q8x2Q4Q")


class Dataset:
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
