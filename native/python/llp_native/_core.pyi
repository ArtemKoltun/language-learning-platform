from typing import ClassVar

class CardPhase:
    UNSEEN: ClassVar[CardPhase]
    LEARNING: ClassVar[CardPhase]
    REVIEW: ClassVar[CardPhase]
    RELEARNING: ClassVar[CardPhase]

class AnswerVerdict:
    CORRECT: ClassVar[AnswerVerdict]
    INCORRECT: ClassVar[AnswerVerdict]
    DONT_KNOW: ClassVar[AnswerVerdict]
    UNVERIFIED: ClassVar[AnswerVerdict]

class FirstRecall:
    REMEMBERED: ClassVar[FirstRecall]
    NOT_REMEMBERED: ClassVar[FirstRecall]

class MemoryParameters:
    def __init__(
        self,
        a: float = ...,
        b: float = ...,
        c: float = ...,
        tau0_days: float = ...,
        alpha: float = ...,
    ) -> None: ...

class MemoryModel:
    def __init__(self, parameters: MemoryParameters = ...) -> None: ...
    def time_scale_days(self, strength: float) -> float: ...
    def retention(self, elapsed_days: float, strength: float) -> float: ...
    def interval_days(self, strength: float, target_retention: float) -> float: ...

class CardState:
    def __init__(self, phase: CardPhase = ..., strength: float | None = ...) -> None: ...
    @property
    def phase(self) -> CardPhase: ...
    @property
    def strength(self) -> float | None: ...

class Attempt:
    def __init__(
        self,
        verdict: AnswerVerdict,
        elapsed_days: float = ...,
        quality: float = ...,
        used_hint: bool = ...,
    ) -> None: ...

class SchedulerConfig:
    def __init__(
        self,
        target_retention: float = ...,
        known_strength: float = ...,
        learned_strength: float = ...,
        learning_step_days: float = ...,
        min_interval_days: float = ...,
        max_interval_days: float = ...,
        success_gain: float = ...,
        prediction_gain: float = ...,
    ) -> None: ...

class ScheduleUpdate:
    @property
    def state(self) -> CardState: ...
    @property
    def interval_days(self) -> float: ...
    @property
    def first_recall(self) -> FirstRecall | None: ...
    @property
    def predicted_retention(self) -> float | None: ...

class Scheduler:
    def __init__(self, memory: MemoryModel = ..., config: SchedulerConfig = ...) -> None: ...
    def record_attempt(self, state: CardState, attempt: Attempt) -> ScheduleUpdate | None: ...
