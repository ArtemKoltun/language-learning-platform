#include "llp/grammar.hpp"

#include <algorithm>
#include <array>
#include <stdexcept>

namespace llp::grammar {

std::string_view particle(Construction construction) {
    switch (construction) {
        case Construction::topic_wa_desu:
            return "は";
        case Construction::noun_no_noun:
            return "の";
    }
    throw std::invalid_argument("Unsupported grammar construction");
}

Diagnosis check(
    Construction construction,
    std::string_view submitted,
    std::string_view before_particle,
    const std::vector<std::string>& after_particle) {
    constexpr std::string_view polite_ending = "です";
    constexpr std::array<std::string_view, 10> particles{
        "は", "の", "が", "を", "に", "で", "へ", "と", "も", "わ"};
    const auto expected = particle(construction);
    if (!submitted.starts_with(before_particle)) {
        return Diagnosis::incorrect;
    }

    submitted.remove_prefix(before_particle.size());
    Diagnosis diagnosis = Diagnosis::incorrect;
    for (const std::string_view ending : after_particle) {
        if (submitted.ends_with(ending)) {
            const auto used = submitted.substr(0, submitted.size() - ending.size());
            if (used == expected) {
                return Diagnosis::correct;
            }
            if (used.empty()) {
                diagnosis = Diagnosis::missing_particle;
            } else if (diagnosis != Diagnosis::missing_particle &&
                       std::ranges::find(particles, used) != particles.end()) {
                diagnosis = Diagnosis::wrong_particle;
            }
        }
        if (diagnosis == Diagnosis::incorrect && ending.ends_with(polite_ending) &&
            submitted.starts_with(expected) &&
            submitted.substr(expected.size()) ==
                ending.substr(0, ending.size() - polite_ending.size())) {
            diagnosis = Diagnosis::missing_desu;
        }
    }
    return diagnosis;
}

}  // namespace llp::grammar
