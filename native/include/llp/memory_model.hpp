#pragma once

namespace llp::study {

struct MemoryParameters {
    double a = 0.0;
    double b = 1.0;
    double c = 0.5;
    double tau0_days = 5.0;
    double alpha = 0.7;
};

class MemoryModel {
public:
    explicit MemoryModel(MemoryParameters parameters = {});

    [[nodiscard]] double time_scale_days(double strength) const;
    [[nodiscard]] double retention(double elapsed_days, double strength) const;
    [[nodiscard]] double interval_days(double strength, double target_retention) const;

private:
    MemoryParameters parameters_;
};

}  // namespace llp::study
