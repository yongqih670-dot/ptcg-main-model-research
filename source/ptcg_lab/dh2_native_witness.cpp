// Diagnostic-only access to the RNG of the supplied native battle engine.
#include "Export.cpp"
#include <cstdint>

extern "C" GAME_API int DH2SeedBattle(ApiData* battle, std::uint32_t seed) {
    if (!battle || battle->apiDataType != 1) return 1;
    battle->game.config.deviceRand = false;
    battle->game.rng.seed(seed);
    return 0;
}

extern "C" GAME_API int DH2CopyBattleRng(const ApiData* battle, ApiData* search) {
    if (!battle || !search || battle->apiDataType != 1 || search->apiDataType != 2 || battle->game.config.deviceRand) return 1;
    search->game.config.deviceRand = false;
    search->game.rng = battle->game.rng;
    return 0;
}

extern "C" GAME_API ApiData* DH2CloneBattle(const ApiData* original) {
    if (!original || original->apiDataType != 1 || original->game.config.deviceRand) return nullptr;
    ApiData* clone = new ApiData();
    clone->apiDataType = 1;
    clone->game = original->game;
    clone->game.pushResponseFunc = {};
    clone->state = original->state;
    clone->state.game = &clone->game;
    return clone;
}
