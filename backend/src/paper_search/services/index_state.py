"""Single-process publication boundary for the active repository and its search index."""

from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from threading import Lock
from time import perf_counter_ns
from typing import TypeVar

from .documents import Document
from .index import SearchIndex, build_index
from .terms import TermAnalyzer


T = TypeVar("T")


class PublishConflict(RuntimeError):
    """The repository should recheck expected versions before restaging a batch."""


@dataclass(frozen=True, slots=True)
class ActiveSnapshot:
    generation: int
    index: SearchIndex


@dataclass(frozen=True, slots=True)
class PreparedBatch:
    base: ActiveSnapshot
    next_snapshot: ActiveSnapshot
    rebuild_count: int
    rebuild_ms: float


class IndexState:
    def __init__(self, documents: Iterable[Document], analyzer: TermAnalyzer):
        self._lock = Lock()
        self._active = ActiveSnapshot(0, build_index(documents, analyzer))

    def capture(self) -> ActiveSnapshot:
        """Capture before staging changes based on the current repository view."""
        with self._lock:
            return self._active

    def read_index(self) -> SearchIndex:
        return self.capture().index

    def read_consistently(self, read_repository: Callable[[], T]) -> T:
        """Materialize a committed repository read under the same publication lock."""
        with self._lock:
            return read_repository()

    def _require_current(self, base: ActiveSnapshot):
        if self._active is not base:
            raise PublishConflict("活动快照已更新，请核对源记录后重试")

    def prepare_batch(self, base: ActiveSnapshot, changes: Mapping[int, Document | None]) -> PreparedBatch:
        """Build once for all changes; a None value removes that document from the active view."""
        with self._lock:
            self._require_current(base)

        documents = dict(base.index.documents)
        for paper_id, replacement in changes.items():
            current = documents.get(paper_id)
            if replacement is None:
                documents.pop(paper_id, None)
                continue
            if replacement.paper_id != paper_id:
                raise ValueError("批次编号与文献编号不一致")
            if current is not None and replacement.version < current.version:
                raise PublishConflict(f"不能发布文献 {paper_id} 的较旧版本")
            if current is not None and replacement.version == current.version and (
                replacement.segments != current.segments or replacement.record_number != current.record_number
            ):
                raise PublishConflict(f"文献 {paper_id} 的同一版本存在不同正文或位置")
            documents[paper_id] = replacement

        if documents == base.index.documents:
            return PreparedBatch(base, base, 0, 0.0)

        start = perf_counter_ns()
        new_index = build_index(documents.values(), base.index.analyzer)
        elapsed_ms = (perf_counter_ns() - start) / 1_000_000
        return PreparedBatch(base, ActiveSnapshot(base.generation + 1, new_index), 1, elapsed_ms)

    def publish(self, batch: PreparedBatch, commit_active_changes: Callable[[], None]) -> ActiveSnapshot:
        """Commit one repository transaction, then publish while readers share the same lock.

        The callback must check expected repository versions/revisions and return immediately
        after successful commit, or roll back and raise. It must not reenter this state.
        Identical active batches skip both the commit callback and the index swap.
        """
        with self._lock:
            self._require_current(batch.base)
            if batch.next_snapshot is batch.base:
                return self._active
            commit_active_changes()
            self._active = batch.next_snapshot
            return self._active


class DatabaseIndexState:
    """Share a complete search index across readers of the same committed library revision."""

    def __init__(
        self,
        read_revision: Callable[[], tuple[str, int]],
        load_snapshot: Callable[[], tuple[tuple[str, int], list[dict]]],
        analyzer: TermAnalyzer,
    ):
        self._read_revision = read_revision
        self._load_snapshot = load_snapshot
        self._analyzer = analyzer
        self._build_lock = Lock()
        self._active: tuple[tuple[str, int], SearchIndex] | None = None

    def read_index(self) -> SearchIndex:
        active = self._active
        if active is not None and active[0] == self._read_revision():
            return active[1]
        # Another reader may have completed the rebuild while we waited. Writers never take this lock.
        with self._build_lock:
            active = self._active
            if active is not None and active[0] == self._read_revision():
                return active[1]
            while True:
                revision, records = self._load_snapshot()
                documents = (Document.from_record(record) for record in records)
                candidate = build_index(documents, self._analyzer)
                # A writer may have committed while tokenization ran outside the read transaction.
                if self._read_revision() == revision:
                    self._active = (revision, candidate)
                    return candidate
