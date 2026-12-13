"""Opt-in CABT search over sampled opponent hands and future draws."""
import ctypes
import json

from .agents import ProtocolAgent, validate_action
from .hand_belief import HandBelief
from .learned_hand import PublicHistory, load_hand_model
from .replay_data import actor_observation


class NativeSearch:
    def __init__(self, library=None):
        if library is None:
            from kaggle_environments.envs.cabt.cg.sim import get_lib
            library = get_lib(2)
        self.lib = library
        pointer = ctypes.c_void_p
        ints = ctypes.POINTER(ctypes.c_int)
        self.lib.AgentStart.argtypes = []
        self.lib.AgentStart.restype = pointer
        self.lib.SearchBegin.argtypes = [
            pointer, ctypes.c_char_p, ctypes.c_int, *([ints] * 6), ctypes.c_int,
        ]
        self.lib.SearchBegin.restype = ctypes.c_char_p
        self.lib.SearchStep.argtypes = [pointer, ctypes.c_int64, ints, ctypes.c_int]
        self.lib.SearchStep.restype = ctypes.c_char_p
        self.lib.SearchEnd.argtypes = [pointer]
        self.lib.SearchEnd.restype = None
        self.lib.AllCard.argtypes = []
        self.lib.AllCard.restype = ctypes.c_char_p
        self.lib.AllAttack.argtypes = []
        self.lib.AllAttack.restype = ctypes.c_char_p
        self.cards = {card["cardId"]: card for card in json.loads(self.lib.AllCard())}
        self.attacks = {attack["attackId"]: attack for attack in json.loads(self.lib.AllAttack())}
        # The SDK keeps one reusable agent pointer for the process.
        if not getattr(self.lib, "_ptcg_search_agent", None):
            self.lib._ptcg_search_agent = self.lib.AgentStart()
        self.pointer = self.lib._ptcg_search_agent
        if not self.pointer:
            raise RuntimeError("CABT could not initialize search")

    @staticmethod
    def _state(payload):
        result = json.loads(payload)
        if result["error"]:
            raise ValueError(f'CABT search failed with error {result["error"]}')
        return result["state"]

    def begin(self, token, world):
        arrays = [(ctypes.c_int * len(cards))(*cards) for cards in world]
        return self._state(self.lib.SearchBegin(
            self.pointer, token, len(token), *arrays, 0,
        ))

    def step(self, state, action):
        validate_action(state["observation"], action)
        array = (ctypes.c_int * len(action))(*action)
        return self._state(self.lib.SearchStep(
            self.pointer, state["searchId"], array, len(action),
        ))

    def end(self):
        self.lib.SearchEnd(self.pointer)


OUTCOMES = (0.0, 0.5, 1.0)


def weighted_outcomes(distributions, weights):
    return [sum(weight * distribution[index]
                for weight, distribution in zip(weights, distributions))
            for index in range(len(OUTCOMES))]


def action_value(distribution, reference, conditional_values=(), weights=()):
    mean = sum(probability * value for probability, value in zip(distribution, OUTCOMES))
    if reference >= 0.65:
        return mean - 0.35 * sum(weight * max(0.0, 0.5 - value)
                                 for weight, value in zip(weights, conditional_values))
    if reference <= 0.35:
        return mean + 0.35 * sum(weight * max(0.0, value - 0.5)
                                 for weight, value in zip(weights, conditional_values))
    return mean


class Rollout:
    def __init__(self, engine):
        self.engine = engine

    def score(self, observation, option):
        current = observation["current"]
        seat = current["yourIndex"]
        actor, other = current["players"][seat], current["players"][1 - seat]
        kind = option["type"]
        if kind in (13, "Attack"):
            attack = self.engine.attacks.get(option.get("attackId"), {})
            target = next(iter(other["active"]), None)
            damage = attack.get("damage") or 0
            if target and damage >= target["hp"]:
                return 110 + damage / 1000
            return 45 + damage / 1000
        if kind in (7, "Play"):
            hand = actor.get("hand") or []
            index = option.get("index", -1)
            if 0 <= index < len(hand):
                card = self.engine.cards.get(hand[index]["id"], {})
                if card.get("basic"):
                    return 72
                return 65
        if kind in (8, 9, 10, "Attach", "Evolve", "Ability"):
            return 80 + (option.get("inPlayArea") in (4, "Active"))
        if kind in (3, "Card"):
            if option.get("playerIndex") == 1 - seat:
                board = other["bench"] if option.get("area") in (5, "Bench") else other["active"]
                index = option.get("index", -1)
                if 0 <= index < len(board) and board[index]:
                    target = board[index]
                    data = self.engine.cards.get(target["id"], {})
                    return 20 + 4 * bool(data.get("ex")) - target["hp"] / 100
            return 10
        return 0

    def choose(self, observation):
        selection = observation["select"]
        ranked = sorted(range(len(selection["option"])),
                        key=lambda index: -self.score(observation, selection["option"][index]))
        return ranked[:selection["minCount"]]

    def evaluate(self, state, steps, root_turn):
        for _ in range(steps):
            observation = state["observation"]
            current = observation["current"]
            if (current["result"] >= 0 or observation["select"] is None
                    or current["turn"] >= root_turn + 2):
                break
            state = self.engine.step(state, self.choose(observation))
        return state["observation"]


def rollout_choice(heuristic, observation, seat, turn, responder=None):
    """Change only the opponent's choices through the end of its next turn."""
    current = observation['current']
    if responder is not None and current['yourIndex'] != seat and current['turn'] < turn + 2:
        return responder.choose(observation)
    return heuristic.choose(observation)


class OpponentHandSearchAgent(ProtocolAgent):
    def __init__(self, base, spec, seat, seed):
        super().__init__("first", base.deck, seat, seed)
        self.name = spec.get("id", "opponent-hand-search")
        self.base = base
        self.belief = HandBelief(spec["opponent_deck_priors"])
        self.history = PublicHistory()
        if spec.get('hand_model_format')=='HS2_ordered_hand_outcome_v1':
            from .hs2_predictor import load
            self.model=load(spec['hand_model'])
        else:self.model = load_hand_model(spec["hand_model"])
        self.samples = spec.get("samples", 8)
        self.candidates = spec.get("candidates", 6)
        self.steps = spec.get("rollout_steps", 24)
        if any(type(value) is not int or not 1 <= value <= limit
               for value, limit in zip((self.samples, self.candidates, self.steps), (32, 16, 64))):
            raise ValueError("Invalid CABT search budget")
        self.engine = None
        self.diagnostics = []
        self.stats = {"searched": 0, "changed": 0, "incompatible_prior": 0,
                      "missing_search_token": 0, "engine_errors": 0}

    def choose(self, obs):
        public = actor_observation(obs)
        if public["select"] is not None:
            self.belief.update(public)
            self.history.update(public)
        base_input = {**public, "search_begin_input": None}
        if "remainingOverageTime" in obs:
            base_input["remainingOverageTime"] = obs["remainingOverageTime"]
        baseline = self.base.choose(base_input)
        selection = public["select"]
        if selection is None or public["current"]["turn"] <= 0:
            return baseline
        if len(selection["option"]) == selection["minCount"]:
            return baseline
        token = obs.get("search_begin_input")
        if not token:
            self.stats["missing_search_token"] += 1
            return baseline
        worlds = self.belief.sample(public, self.deck, self.rng, self.samples)
        if not worlds:
            self.stats["incompatible_prior"] += 1
            return baseline
        if self.engine is None:
            self.engine = NativeSearch()
        rollout = Rollout(self.engine)
        actions = self.candidate_actions(public, baseline, rollout)
        if len(actions) == 1:
            return baseline
        weights = self.model.posterior(public, self.history.events, worlds)

        turn = public["current"]["turn"]
        leaves = [[] for _ in actions]
        for world in worlds:
            try:
                root = self.engine.begin(token.encode("ascii"), world)
                if root["observation"]["select"] != selection:
                    raise ValueError("Search root options differ from the public options")
                for action, outcomes in zip(actions, leaves):
                    state = self.engine.step(root, action)
                    outcomes.append(rollout.evaluate(state, self.steps, turn))
            except ValueError as error:
                self.stats["engine_errors"] += 1
                self.stats["last_engine_error"] = str(error)
                return baseline
            finally:
                self.engine.end()
        by_world = self.outcome_distributions(leaves)
        distributions = [weighted_outcomes(probabilities, weights) for probabilities in by_world]
        reference = sum(p * value for p, value in zip(distributions[0], OUTCOMES))

        def score(index):
            conditional_values = [sum(p * value for p, value in zip(probabilities, OUTCOMES))
                                  for probabilities in by_world[index]]
            return action_value(distributions[index], reference, conditional_values, weights)

        best = max(range(len(actions)), key=score)
        self.stats["searched"] += 1
        self.stats["changed"] += best != 0
        return actions[best]

    def outcome_distributions(self, leaves):
        unfinished = [obs for outcomes in leaves for obs in outcomes if obs["current"]["result"] < 0]
        predictions = iter(self.model.leaf(unfinished, self.seat))
        distributions = []
        for outcomes in leaves:
            probabilities = []
            for obs in outcomes:
                result = obs["current"]["result"]
                if result < 0:
                    probabilities.append(next(predictions))
                elif result == 2:
                    probabilities.append([0.0, 1.0, 0.0])
                else:
                    win = float(result == self.seat)
                    probabilities.append([1.0 - win, 0.0, win])
            distributions.append(probabilities)
        return distributions

    def candidate_actions(self, public, baseline, rollout):
        selection = public["select"]
        minimum, maximum = selection["minCount"], selection["maxCount"]
        ranked = sorted(range(len(selection["option"])), key=lambda index:
                        -rollout.score(public, selection["option"][index]))
        if selection["context"] == 0 and minimum == maximum == 1:
            return [baseline] + [[index] for index in ranked if [index] != baseline]

        actions = [baseline]

        def add(action):
            if action not in actions and len(actions) < self.candidates:
                actions.append(action)

        if len(baseline) > minimum:
            add(baseline[:-1])
        for index in ranked:
            if len(actions) >= self.candidates:
                break
            if index in baseline:
                continue
            if len(baseline) < maximum:
                add([*baseline, index])
            if baseline:
                add([*baseline[:-1], index])
        return actions

    def close(self):
        self.base.close()
        self.diagnostics.extend(getattr(self.base, "diagnostics", []))
        self.diagnostics.append(dict(self.stats))
        self.belief.round = None
        self.history.round = None
