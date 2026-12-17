"""32-bit split I/D cache simulator, converted from the original C code."""

from dataclasses import dataclass, field

ADDRESS_BITS = 32


@dataclass
class Block:
    valid: int = 0
    tag: int = 0
    lastUsed: int = 0     # for LRU
    insertTime: int = 0   # for FIFO


@dataclass
class Set:
    index: int
    blocks: list[Block]


@dataclass
class Cache:
    cacheSize: int       # KB
    blockSize: int       # Byte
    associativity: int   # Way

    numBlocks: int = field(init=False)
    numSets: int = field(init=False)

    offsetBits: int = field(init=False)
    indexBits: int = field(init=False)
    tagBits: int = field(init=False)

    accessCnt: int = field(init=False, default=0)
    missCnt: int = field(init=False, default=0)

    sets: list[Set] = field(init=False)


    def __post_init__(self):
        if min(self.cacheSize, self.blockSize, self.associativity) <= 0:
            raise ValueError("Cache parameters must be positive.")
        
        capacity = self.cacheSize * 1024
        
        if capacity % (self.blockSize * self.associativity):
            raise ValueError("Cache size must be divisible by block size * associativity.")
        
        self.numBlocks = capacity // self.blockSize
        self.numSets = self.numBlocks // self.associativity
        
        # Offset, Index의 비트 수가 정수가 되도록 구성 검증
        if self.blockSize & (self.blockSize - 1) or self.numSets & (self.numSets - 1):
            raise ValueError("Block size and number of sets must be powers of two.")
        
        self.offsetBits = self.blockSize.bit_length() - 1
        self.indexBits = self.numSets.bit_length() - 1
        self.tagBits = ADDRESS_BITS - self.offsetBits - self.indexBits

        if self.tagBits < 0:
            raise ValueError("Cache configuration exceeds the address width.")
        initCache(self)

    @property
    def hitCnt(self):
        return self.accessCnt - self.missCnt

    @property
    def hitRate(self):
        return self.hitCnt / self.accessCnt if self.accessCnt else 0.0

    @property
    def missRate(self):
        return self.missCnt / self.accessCnt if self.accessCnt else 0.0


def getCacheInfo():
    # Cache 설정 입력
    def read_config(name):
        size = int(input(f"{name} cache size (KB) : "))
        block = int(input(f"{name} cache block size (B) : "))
        way = int(input(f"{name} associativity : "))
        return Cache(size, block, way)

    return read_config("Instruction"), read_config("Data")


def initCache(cache):
    #Set, Block 초기화 및 접근 통계 초기화
    cache.sets = [
        Set(index=i, blocks=[Block() for _ in range(cache.associativity)])
        for i in range(cache.numSets)
    ]
    cache.accessCnt = 0
    cache.missCnt = 0


def getIndex(address, cache):
    #32-bit 주소에서 Set Index 추출
    return (address >> cache.offsetBits) & (cache.numSets - 1)


def getTag(address, cache):
    #32-bit 주소에서 Tag 추출
    return address >> (cache.offsetBits + cache.indexBits)
