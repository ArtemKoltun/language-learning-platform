#pragma once

#include <string>
#include <string_view>
#include <vector>

namespace llp::grammar {

enum class Construction { topic_wa_desu, noun_no_noun };
enum class Diagnosis { correct, missing_particle, wrong_particle, missing_desu, incorrect };

[[nodiscard]] std::string_view particle(Construction construction);

// The caller supplies normalized UTF-8 fragments and allowed continuations.
[[nodiscard]] Diagnosis check(
    Construction construction,
    std::string_view submitted,
    std::string_view before_particle,
    const std::vector<std::string>& after_particle);

}  // namespace llp::grammar
