from abc import ABC, abstractmethod
from typing import List

class RepresentativeEmbeddingStrategy(ABC):
    @abstractmethod
    def generate_representative(self, embeddings: List[List[float]], quality_metadata: List[float]) -> List[float]:
        pass

class PendingRepresentativeStrategy(RepresentativeEmbeddingStrategy):
    """
    A safe pending strategy used because E3b (representative embedding aggregation) is NOT finalized.
    Prevents inventing an algorithm like naive averaging.
    """
    def generate_representative(self, embeddings: List[List[float]], quality_metadata: List[float]) -> List[float]:
        raise NotImplementedError("Representative strategy is pending E3b. Cannot generate the 16th embedding yet.")
