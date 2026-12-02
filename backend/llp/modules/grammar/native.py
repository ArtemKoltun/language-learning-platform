from llp_native import GrammarConstruction, check_grammar, grammar_particle

from .practice import Diagnosis

_CONSTRUCTIONS = {
    "topic-wa-desu": GrammarConstruction.TOPIC_WA_DESU,
    "noun-no-noun": GrammarConstruction.NOUN_NO_NOUN,
}


class NativeGrammarChecker:
    def particle(self, construction_id: str) -> str | None:
        construction = _CONSTRUCTIONS.get(construction_id)
        return grammar_particle(construction) if construction is not None else None

    def check(
        self, construction_id: str, answer: str, before: str, after: tuple[str, ...]
    ) -> Diagnosis:
        result = check_grammar(_CONSTRUCTIONS[construction_id], answer, before, after)
        return Diagnosis[result.name]
