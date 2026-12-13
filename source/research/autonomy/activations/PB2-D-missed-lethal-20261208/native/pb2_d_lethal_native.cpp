// Offline certification wrapper. The original SDK state and ABI are preserved.
#include "Export.cpp"

extern "C" {
GAME_API int PB2ProofBegin(ApiData* data, const int* deck, int count) {
    if (data == nullptr || data->apiDataType != 2 || data->search.lastSearchId() != 0 || count != 60) {
        return 1;
    }
    const State& s = data->search.lastState();
    if (!s.isPlayerTurn() || s.selectDeck || !s.looking.empty()) {
        return 2;
    }
    const PlayerState& me = s.players[s.selectPlayer];
    const PlayerState& other = s.players[1 - s.selectPlayer];
    proofHidden.fill(ProofHidden::Visible);
    auto mask = [](const CardList& cards, ProofHidden group) {
        for (CardRef card : cards) {
            proofHidden.at(card.cardIndex) = group;
        }
    };
    mask(me.deck, ProofHidden::OtherHidden);
    mask(me.prize, ProofHidden::OwnPrize);
    mask(other.deck, ProofHidden::OtherHidden);
    mask(other.prize, ProofHidden::OtherHidden);
    mask(other.hand, ProofHidden::OtherHidden);
    proofDeckHasNoLuckyBonus = true;
    for (int i = 0; i < count; ++i) {
        auto card = CardTable.find(deck[i]);
        if (card == CardTable.end()) {
            return 3;
        }
        if (card->second.ability != nullptr && card->second.ability->luckyBonus) {
            proofDeckHasNoLuckyBonus = false;
        }
    }
    return 0;
}

GAME_API const char8_t* PB2ProofStep(ApiData* data, long long id, int* select, int count) {
    proofIssue = 0;
    proofEnabled = true;
    SearchInfo info;
    try {
        info = ApiSearchStep(data, id, select, count);
    } catch (...) {
        info = SearchInfo::error(99);
    }
    proofEnabled = false;
    return JsonResult(data, info);
}

GAME_API int PB2ProofIssue() {
    return proofIssue;
}

GAME_API const char* PB2ProofFile() {
    return proofIssue ? proofLocation.file_name() : "";
}

GAME_API int PB2ProofLine() {
    return proofIssue ? proofLocation.line() : 0;
}
}
