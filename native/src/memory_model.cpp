#include "llp/memory_model.hpp"

#include <cmath>
#include <stdexcept>

namespace llp::study {

MemoryModel::MemoryModel(MemoryParameters parameters) : parameters_(parameters) {
    const auto [a, b, c, tau0_days, alpha] = parameters_;
    if (!std::isfinite(a) || !std::isfinite(b) || a < 0.0 || b <= 0.0 ||
        a + b > 1.0 || a + b <= a) {
        throw std::invalid_argument("Memory parameters require 0 <= a < a + b <= 1");
    }
    if (!std::isfinite(c) || c <= 0.0 || !std::isfinite(tau0_days) || tau0_days <= 0.0 ||
        !std::isfinite(alpha) || alpha < 0.0) {
        throw std::invalid_argument("c and tau0_days must be positive, and alpha nonnegative");
    }
}

double MemoryModel::time_scale_days(double strength) const {
    if (!std::isfinite(strength) || strength < 0.0) {
        throw std::invalid_argument("strength must be finite and nonnegative");
    }
    const double scale = std::exp(
        std::log(parameters_.tau0_days) + parameters_.alpha * std::log1p(strength));
    if (!std::isfinite(scale)) {
        throw std::overflow_error("The memory time scale exceeds the representable range");
    }
    return scale;
}

double MemoryModel::retention(double elapsed_days, double strength) const {
    if (!std::isfinite(elapsed_days) || elapsed_days < 0.0) {
        throw std::invalid_argument("elapsed_days must be finite and nonnegative");
    }
    const double scale = time_scale_days(strength);
    const double log_growth = elapsed_days <= scale
        ? std::log1p(elapsed_days / scale)
        : std::log(elapsed_days) - std::log(scale) + std::log1p(scale / elapsed_days);
    return parameters_.a + parameters_.b * std::exp(-parameters_.c * log_growth);
}

double MemoryModel::interval_days(double strength, double target_retention) const {
    const double upper_retention = parameters_.a + parameters_.b;
    if (!std::isfinite(target_retention) || target_retention <= parameters_.a ||
        target_retention >= upper_retention) {
        throw std::invalid_argument("target_retention must be strictly between a and a + b");
    }
    const double gap = target_retention - parameters_.a;
    const double ratio = (upper_retention - target_retention) / gap;
    const double log_ratio = std::isfinite(ratio)
        ? std::log1p(ratio)
        : std::log(parameters_.b) - std::log(gap);
    const double exponent = log_ratio / parameters_.c;
    const double scale = time_scale_days(strength);
    // Combine scale and growth in log space so their product can remain in range.
    const double log_excess = exponent > 1.0
        ? exponent + std::log1p(-std::exp(-exponent))
        : std::log(std::expm1(exponent));
    return std::exp(std::log(scale) + log_excess);
}

}  // namespace llp::study
