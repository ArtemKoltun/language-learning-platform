#include "llp/scheduler.hpp"

#include <pybind11/native_enum.h>
#include <pybind11/pybind11.h>
#include <pybind11/stl.h>

namespace py = pybind11;
using namespace pybind11::literals;
using namespace llp::study;

PYBIND11_MODULE(_core, module) {
    module.doc() = "Memory model and card scheduling rules";

    py::native_enum<CardPhase>(module, "CardPhase", "enum.Enum")
        .value("UNSEEN", CardPhase::unseen)
        .value("LEARNING", CardPhase::learning)
        .value("REVIEW", CardPhase::review)
        .value("RELEARNING", CardPhase::relearning)
        .finalize();

    py::native_enum<AnswerVerdict>(module, "AnswerVerdict", "enum.Enum")
        .value("CORRECT", AnswerVerdict::correct)
        .value("INCORRECT", AnswerVerdict::incorrect)
        .value("DONT_KNOW", AnswerVerdict::dont_know)
        .value("UNVERIFIED", AnswerVerdict::unverified)
        .finalize();

    py::native_enum<FirstRecall>(module, "FirstRecall", "enum.Enum")
        .value("REMEMBERED", FirstRecall::remembered)
        .value("NOT_REMEMBERED", FirstRecall::not_remembered)
        .finalize();

    constexpr MemoryParameters memory_defaults;
    py::class_<MemoryParameters>(module, "MemoryParameters")
        .def(py::init<double, double, double, double, double>(),
             "a"_a = memory_defaults.a, "b"_a = memory_defaults.b, "c"_a = memory_defaults.c,
             "tau0_days"_a = memory_defaults.tau0_days, "alpha"_a = memory_defaults.alpha);

    py::class_<MemoryModel>(module, "MemoryModel")
        .def(py::init<MemoryParameters>(), "parameters"_a = memory_defaults)
        .def("time_scale_days", &MemoryModel::time_scale_days, "strength"_a)
        .def("retention", &MemoryModel::retention, "elapsed_days"_a, "strength"_a)
        .def("interval_days", &MemoryModel::interval_days, "strength"_a, "target_retention"_a);

    py::class_<CardState>(module, "CardState")
        .def(py::init<CardPhase, std::optional<double>>(),
             "phase"_a = CardPhase::unseen, "strength"_a = py::none())
        .def_readonly("phase", &CardState::phase)
        .def_readonly("strength", &CardState::strength);

    py::class_<Attempt>(module, "Attempt")
        .def(py::init<AnswerVerdict, double, double, bool>(),
             "verdict"_a, "elapsed_days"_a = 0.0, "quality"_a = 1.0, "used_hint"_a = false);

    constexpr SchedulerConfig schedule_defaults;
    py::class_<SchedulerConfig>(module, "SchedulerConfig")
        .def(py::init<double, double, double, double, double, double, double, double>(),
             "target_retention"_a = schedule_defaults.target_retention,
             "known_strength"_a = schedule_defaults.known_strength,
             "learned_strength"_a = schedule_defaults.learned_strength,
             "learning_step_days"_a = schedule_defaults.learning_step_days,
             "min_interval_days"_a = schedule_defaults.min_interval_days,
             "max_interval_days"_a = schedule_defaults.max_interval_days,
             "success_gain"_a = schedule_defaults.success_gain,
             "prediction_gain"_a = schedule_defaults.prediction_gain);

    py::class_<ScheduleUpdate>(module, "ScheduleUpdate")
        .def_readonly("state", &ScheduleUpdate::state)
        .def_readonly("interval_days", &ScheduleUpdate::interval_days)
        .def_readonly("first_recall", &ScheduleUpdate::first_recall)
        .def_readonly("predicted_retention", &ScheduleUpdate::predicted_retention);

    py::class_<Scheduler>(module, "Scheduler")
        .def(py::init<MemoryModel, SchedulerConfig>(),
             "memory"_a = MemoryModel{}, "config"_a = schedule_defaults)
        .def("record_attempt", &Scheduler::record_attempt, "state"_a, "attempt"_a);
}
