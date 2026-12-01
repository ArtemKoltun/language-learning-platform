#pragma once

#include "llp/memory_model.hpp"

#include <optional>

namespace llp::study {

enum class CardPhase { unseen, learning, review, relearning };
enum class AnswerVerdict { correct, incorrect, dont_know, unverified };
enum class FirstRecall { remembered, not_remembered };

struct CardState {
    CardPhase phase = CardPhase::unseen;
    std::optional<double> strength = std::nullopt;
};

struct Attempt {
    AnswerVerdict verdict;
    double elapsed_days = 0.0;
    double quality = 1.0;
    bool used_hint = false;
};

struct SchedulerConfig {
    double target_retention = 0.90;
    double known_strength = 1.0;
    double learned_strength = 0.0;
    double learning_step_days = 10.0 / (24.0 * 60.0);
    double min_interval_days = 1.0 / 24.0;
    double max_interval_days = 365.0;
    double success_gain = 0.5;
    double prediction_gain = 0.5;
};

struct ScheduleUpdate {
    CardState state;
    double interval_days;
    std::optional<FirstRecall> first_recall = std::nullopt;
    std::optional<double> predicted_retention = std::nullopt;
};

class Scheduler {
public:
    explicit Scheduler(MemoryModel memory = MemoryModel{}, SchedulerConfig config = {});

    // An unverified or hinted attempt provides no new scheduling evidence.
    [[nodiscard]] std::optional<ScheduleUpdate> record_attempt(
        const CardState& state, const Attempt& attempt) const;

private:
    [[nodiscard]] double review_interval(double strength) const;

    MemoryModel memory_;
    SchedulerConfig config_;
};

}  // namespace llp::study
