// Training-only adapter for the provided competition simulator source.
// A native branch root copies the board but shares the search RNG. Reset it
// before each candidate so paired branches start with the same random stream.
#include "Export.cpp"
#include <cstdint>

extern "C" GAME_API int HS3ResetSearchRng(ApiData* data, std::uint32_t seed) {
  if (data == nullptr || data->apiDataType != 2) {
    return 1;
  }
  data->game.config.deviceRand = false;
  data->game.rng.seed(seed);
  return 0;
}
