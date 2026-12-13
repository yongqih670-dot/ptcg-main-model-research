#pragma once
#include <array>
#include <source_location>

enum class ProofRead { Identity, Metadata, OwnPrizeWithoutLuckyBonus };
enum class ProofHidden { Visible, OwnPrize, OtherHidden };
inline thread_local std::array<ProofHidden, 128> proofHidden;
inline thread_local bool proofEnabled = false;
inline thread_local bool proofDeckHasNoLuckyBonus = false;
inline thread_local bool proofHandProjectionAccepted = false;
inline thread_local bool proofTurnEnded = false;
inline thread_local int proofIssue = 0;
inline thread_local std::source_location proofLocation;

inline void ProofIssue(int issue, std::source_location location) {
    if (proofEnabled && !proofIssue && !proofTurnEnded) {
        proofIssue = issue;
        proofLocation = location;
    }
}

inline void ProofCheck(int index, ProofRead mode, std::source_location location) {
    if (!proofEnabled || proofHidden.at(index) == ProofHidden::Visible || mode == ProofRead::Metadata) {
        return;
    }
    if (mode == ProofRead::OwnPrizeWithoutLuckyBonus && proofDeckHasNoLuckyBonus
        && proofHidden.at(index) == ProofHidden::OwnPrize) {
        return;
    }
    ProofIssue(1, location);
}

inline void ProofRandom(std::source_location location = std::source_location::current()) {
    ProofIssue(2, location);
}

inline bool ProofProjectHiddenHand(int index) {
    return proofEnabled && proofHandProjectionAccepted && proofHidden.at(index) != ProofHidden::Visible;
}
