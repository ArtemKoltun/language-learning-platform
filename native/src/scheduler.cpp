#include "llp/scheduler.hpp"

#include <algorithm>
#include <cmath>
#include <stdexcept>

namespace llp::study {
namespace {

bool finite_nonnegative(double value) {
    return std::isfinite(value) && value >= 0.0;
}

void validate_state(const CardState& state) {
    switch (state.phase) {
        case CardPhase::unseen:
        case CardPhase::learning:
            if (!state.strength.has_value()) {
                return;
            }
            break;
        case CardPhase::review:
        case CardPhase::relearning:
            if (state.strength.has_value() && finite_nonnegative(*state.strength)) {
                return;
            }
            break;
    }
    throw std::invalid_argument("Card phase and strength must be consistent");
}

}  // namespace

Scheduler::Scheduler(MemoryModel memory, SchedulerConfig config)
    : memory_(memory), config_(config) {
    if (!finite_nonnegative(config_.known_strength) ||
        !finite_nonnegative(config_.learned_strength) ||
        !finite_nonnegative(config_.success_gain) || !finite_nonnegative(config_.prediction_gain)) {
        throw std::invalid_argument("Initial strengths and gains must be finite and nonnegative");
    }
    if (!std::isfinite(config_.learning_step_days) || config_.learning_step_days <= 0.0 ||
        !std::isfinite(config_.min_interval_days) || config_.min_interval_days <= 0.0 ||
        !std::isfinite(config_.max_interval_days) ||
        config_.max_interval_days < config_.min_interval_days) {
        throw std::invalid_argument("Learning step and review interval bounds must be valid");
    }
    static_cast<void>(review_interval(config_.known_strength));
    static_cast<void>(review_interval(config_.learned_strength));
}

std::optional<ScheduleUpdate> Scheduler::record_attempt(
    const CardState& state, const Attempt& attempt) const {
    validate_state(state);
    if (!finite_nonnegative(attempt.elapsed_days) || !finite_nonnegative(attempt.quality) ||
        attempt.quality > 1.0) {
        throw std::invalid_argument("elapsed_days must be nonnegative and quality within [0, 1]");
    }
    switch (attempt.verdict) {
        case AnswerVerdict::correct:
        case AnswerVerdict::incorrect:
        case AnswerVerdict::dont_know:
            break;
        case AnswerVerdict::unverified:
            return std::nullopt;
        default:
            throw std::invalid_argument("Unknown answer verdict");
    }
    if (attempt.used_hint) {
        return std::nullopt;
    }

    const bool correct = attempt.verdict == AnswerVerdict::correct;
    const double learning_step = config_.learning_step_days;
    switch (state.phase) {
        case CardPhase::unseen:
            if (correct) {
                const double strength = config_.known_strength;
                return ScheduleUpdate{
                    {CardPhase::review, strength}, review_interval(strength), FirstRecall::remembered};
            }
            return ScheduleUpdate{
                {CardPhase::learning}, learning_step, FirstRecall::not_remembered};
        case CardPhase::learning:
            if (correct) {
                const double strength = config_.learned_strength;
                return ScheduleUpdate{{CardPhase::review, strength}, review_interval(strength)};
            }
            return ScheduleUpdate{state, learning_step};
        case CardPhase::review: {
            const double strength = *state.strength;
            const double prediction = memory_.retention(attempt.elapsed_days, strength);
            const double outcome = correct ? 1.0 : 0.0;
            const double gain = correct ? config_.success_gain * attempt.quality : 0.0;
            const double next_strength = std::max(
                0.0, strength + gain + config_.prediction_gain * (outcome - prediction));
            const CardPhase next_phase = correct ? CardPhase::review : CardPhase::relearning;
            const double interval = correct ? review_interval(next_strength) : learning_step;
            return ScheduleUpdate{{next_phase, next_strength}, interval, std::nullopt, prediction};
        }
        case CardPhase::relearning:
            if (correct) {
                return ScheduleUpdate{{CardPhase::review, state.strength},
                                      review_interval(*state.strength)};
            }
            return ScheduleUpdate{state, learning_step};
    }
    throw std::invalid_argument("Unknown card phase");
}

double Scheduler::review_interval(double strength) const {
    return std::clamp(memory_.interval_days(strength, config_.target_retention),
                      config_.min_interval_days, config_.max_interval_days);
}

}  // namespace llp::study
