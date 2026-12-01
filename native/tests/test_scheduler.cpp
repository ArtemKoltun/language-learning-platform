#include "llp/scheduler.hpp"

#include <cmath>
#include <exception>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <source_location>
#include <stdexcept>
#include <string>

namespace {

using namespace llp::study;

void check(bool condition, const std::source_location where = std::source_location::current()) {
    if (!condition) {
        throw std::runtime_error(std::string(where.file_name()) + ":" +
                                 std::to_string(where.line()) + ": check failed");
    }
}

void check_near(double actual, double expected,
                const std::source_location where = std::source_location::current()) {
    check(std::abs(actual - expected) <= 1e-10, where);
}

template <typename Function>
void check_invalid(Function function,
                   const std::source_location where = std::source_location::current()) {
    try {
        function();
    } catch (const std::invalid_argument&) {
        return;
    }
    check(false, where);
}

void memory_model() {
    const MemoryModel memory;
    check_near(memory.time_scale_days(0.0), 5.0);
    check_near(memory.retention(0.0, 0.0), 1.0);
    check_near(memory.retention(5.0, 0.0), 1.0 / std::sqrt(2.0));
    check(memory.retention(7.0, 0.0) < memory.retention(5.0, 0.0));
    check(memory.retention(7.0, 2.0) > memory.retention(7.0, 0.0));
    for (const double strength : {0.0, 1.0, 5.0}) {
        for (const double target : {0.30, 0.50, 0.90, 0.999999}) {
            const double interval = memory.interval_days(strength, target);
            check(interval > 0.0);
            check_near(memory.retention(interval, strength), target);
        }
    }

    const MemoryModel shifted({.a = 0.2, .b = 0.7});
    check_near(shifted.retention(0.0, 0.0), 0.9);
    check_near(shifted.retention(shifted.interval_days(1.0, 0.8), 1.0), 0.8);
    check(shifted.retention(100000.0, 0.0) > 0.2);
    check_invalid([&] { static_cast<void>(shifted.interval_days(0.0, 0.2)); });
    check_invalid([&] { static_cast<void>(shifted.interval_days(0.0, 0.9)); });

    const MemoryModel wide_scale({.c = 0.0008, .tau0_days = 1e-300, .alpha = 0.0});
    const double interval = wide_scale.interval_days(0.0, 0.5);
    check(std::isfinite(interval) && interval > 0.0);
    check_near(wide_scale.retention(interval, 0.0), 0.5);
}

void first_attempt_and_learning() {
    const Scheduler scheduler;
    const CardState unseen;
    const auto known = scheduler.record_attempt(unseen, {AnswerVerdict::correct}).value();
    check(known.first_recall == FirstRecall::remembered);
    check(known.state.phase == CardPhase::review);
    check(known.state.strength == 1.0);
    check_near(known.interval_days, 5.0 * std::pow(2.0, 0.7) * (1.0 / (0.9 * 0.9) - 1.0));
    check(!known.predicted_retention.has_value());

    for (const auto verdict : {AnswerVerdict::incorrect, AnswerVerdict::dont_know}) {
        const auto unknown = scheduler.record_attempt(unseen, {verdict}).value();
        check(unknown.first_recall == FirstRecall::not_remembered);
        check(unknown.state.phase == CardPhase::learning && !unknown.state.strength.has_value());
        check_near(unknown.interval_days, 10.0 / (24.0 * 60.0));

        const auto retry = scheduler.record_attempt(unknown.state, {verdict}).value();
        check(retry.state.phase == CardPhase::learning && !retry.first_recall.has_value());
        const auto learned =
            scheduler.record_attempt(retry.state, {AnswerVerdict::correct}).value();
        check(learned.state.phase == CardPhase::review && learned.state.strength == 0.0);
        check_near(learned.interval_days, 5.0 * (1.0 / (0.9 * 0.9) - 1.0));
        check(learned.interval_days < known.interval_days);
    }
}

void review_and_relearning() {
    const Scheduler scheduler;
    const CardState review{CardPhase::review, 1.0};
    const double elapsed = 7.0;
    const MemoryModel memory;
    const double prediction = memory.retention(elapsed, 1.0);
    const auto success =
        scheduler.record_attempt(review, {AnswerVerdict::correct, elapsed, 0.7}).value();
    const double expected_strength = 1.0 + 0.5 * 0.7 + 0.5 * (1.0 - prediction);
    check(success.state.phase == CardPhase::review);
    check_near(success.predicted_retention.value(), prediction);
    check_near(success.state.strength.value(), expected_strength);
    check_near(success.interval_days, memory.interval_days(expected_strength, 0.9));

    const auto failed = scheduler.record_attempt(review, {AnswerVerdict::incorrect, elapsed}).value();
    check(failed.state.phase == CardPhase::relearning);
    check_near(failed.state.strength.value(), 1.0 - 0.5 * prediction);
    check_near(failed.interval_days, 10.0 / (24.0 * 60.0));
    const auto still_learning =
        scheduler.record_attempt(failed.state, {AnswerVerdict::dont_know}).value();
    check(still_learning.state.phase == CardPhase::relearning);
    check(still_learning.state.strength == failed.state.strength);
    const auto recovered =
        scheduler.record_attempt(still_learning.state, {AnswerVerdict::correct}).value();
    check(recovered.state.phase == CardPhase::review);
    check(recovered.state.strength == failed.state.strength);
    check_near(recovered.interval_days, memory.interval_days(failed.state.strength.value(), 0.9));
    check(!recovered.predicted_retention.has_value());

    const auto floor = scheduler.record_attempt({CardPhase::review, 0.1},
                                                {AnswerVerdict::incorrect}).value();
    check(floor.state.strength == 0.0);
}

void boundaries_and_validation() {
    const Scheduler scheduler;
    const CardState unseen;
    check(!scheduler.record_attempt(unseen, {AnswerVerdict::unverified}));
    check(!scheduler.record_attempt(unseen, {AnswerVerdict::correct, 0.0, 1.0, true}));
    check(!scheduler.record_attempt({CardPhase::review, 2.0}, {AnswerVerdict::unverified}));

    const Scheduler bounded{MemoryModel{}, {.min_interval_days = 1.4, .max_interval_days = 1.5}};
    const auto upper = bounded.record_attempt(unseen, {AnswerVerdict::correct}).value();
    const auto lower = bounded.record_attempt({CardPhase::learning}, {AnswerVerdict::correct}).value();
    check_near(upper.interval_days, 1.5);
    check_near(lower.interval_days, 1.4);

    check_invalid([] { static_cast<void>(MemoryModel({.a = 0.5, .b = 0.9})); });
    check_invalid([] { static_cast<void>(MemoryModel({.c = 0.0})); });
    check_invalid([] { static_cast<void>(MemoryModel({.tau0_days = -1.0})); });
    check_invalid([] { static_cast<void>(MemoryModel({.alpha = -1.0})); });
    check_invalid([] { static_cast<void>(Scheduler(MemoryModel{}, {.target_retention = 1.0})); });
    check_invalid([&] {
        static_cast<void>(
            scheduler.record_attempt({CardPhase::review}, {AnswerVerdict::correct}));
    });
    check_invalid([&] {
        static_cast<void>(scheduler.record_attempt(unseen, {AnswerVerdict::correct, -1.0}));
    });
    check_invalid([&] {
        static_cast<void>(scheduler.record_attempt(unseen, {AnswerVerdict::correct, 0.0, 1.2}));
    });
    check_invalid([] {
        static_cast<void>(MemoryModel{}.retention(std::numeric_limits<double>::quiet_NaN(), 1.0));
    });
}

}  // namespace

int main() {
    try {
        memory_model();
        first_attempt_and_learning();
        review_and_relearning();
        boundaries_and_validation();
    } catch (const std::exception& error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
