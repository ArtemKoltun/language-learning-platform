#include "llp/grammar.hpp"

#include <iostream>

int main() {
    using llp::grammar::Construction;
    using llp::grammar::Diagnosis;
    using llp::grammar::check;

    const std::vector<std::string> book{"本です", "ほんです"};
    const std::vector<std::string> bag{"鞄です", "かばんです"};
    constexpr auto topic = Construction::topic_wa_desu;
    constexpr auto possessive = Construction::noun_no_noun;
    if (check(topic, "これは本です", "これ", book) != Diagnosis::correct ||
        check(topic, "これはほんです", "これ", book) != Diagnosis::correct ||
        check(topic, "これわ本です", "これ", book) != Diagnosis::wrong_particle ||
        check(topic, "これ本です", "これ", book) != Diagnosis::missing_particle ||
        check(topic, "これは本", "これ", book) != Diagnosis::missing_desu ||
        check(topic, "それは本です", "これ", book) != Diagnosis::incorrect ||
        check(possessive, "これは田中さんのかばんです", "これは田中さん", bag) != Diagnosis::correct ||
        check(possessive, "これは田中さんが鞄です", "これは田中さん", bag) != Diagnosis::wrong_particle ||
        check(possessive, "これは田中さん鞄です", "これは田中さん", bag) != Diagnosis::missing_particle ||
        check(possessive, "これは田中さんの本です", "これは田中さん", bag) != Diagnosis::incorrect) {
        std::cerr << "Unexpected grammar diagnosis\n";
        return 1;
    }
    return 0;
}
