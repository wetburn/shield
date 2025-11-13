from typing import List, Optional, TypedDict

ChainId = str  # 'solana'

class TokenProfile(TypedDict, total=False):
    url: str
    chainId: ChainId
    tokenAddress: str
    icon: str
    header: str
    description: str

class DexPairToken(TypedDict):
    address: str
    name: str
    symbol: str

class DexPair(TypedDict, total=False):
    chainId: ChainId
    dexId: str
    url: str
    pairAddress: str
    baseToken: DexPairToken
    quoteToken: DexPairToken
    pairCreatedAt: int

class BubbleCluster(TypedDict, total=False):
    share: float      # 0..1
    amount: float
    holder_count: int
    holders: List[str]

class BubbleMapData(TypedDict, total=False):
    decentralization_score: Optional[float]
    clusters: List[BubbleCluster]

class WatchTarget(TypedDict, total=False):
    chain: ChainId
    tokenAddress: str
    pairAddress: str
    symbol: str
    name: str
    topCluster: Optional[BubbleCluster]
