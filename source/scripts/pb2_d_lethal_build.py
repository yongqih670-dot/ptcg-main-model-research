"""Build a fail-closed diagnostic adapter from the preserved CABT source."""
from pathlib import Path
import os
import shutil
import subprocess
import time

from pb2_d_lethal_scan import ROOT, STUDY, reference, read_json, atomic_json, utcnow

SDK = ROOT/'data/competition/ptcg_engine_playground/ptcgProgram 22'
ADAPTER = ROOT/'ptcg_lab/pb2_d_lethal_native.cpp'

AUDIT_HEADER = r"""#pragma once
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
"""


def replace(text, old, new, n=1):
    if text.count(old) != n:
        raise ValueError(f'Native audit patch site changed: {old}')
    return text.replace(old, new)


def annotated(name, original):
    if name == 'State.h':
        text = replace(original, '#pragma once', '#pragma once\n#include "PublicProofAudit.h"')
        signature = 'getCard(CardRef ref)'
        audit_args = ('getCard(CardRef ref, ProofRead mode = ProofRead::Identity, '
                      'std::source_location location = std::source_location::current())')
        text = replace(text, signature, audit_args, 2)
        text = replace(text, 'return allCard.at(ref.cardIndex);',
                       'ProofCheck(ref.cardIndex, mode, location);\n\t\treturn allCard.at(ref.cardIndex);', 2)
        text = replace(text, 'ref.moveCounter = getCard(card).moveCounter;', 
                       'ref.moveCounter = getCard(card, ProofRead::Metadata).moveCounter;')
        text = replace(text, 'const Card& card = getCard(ref);\n\t\tint areaIndex = currentAreaIndex(card.playerIndex, card.area, ref);',
                       'const Card& card = getCard(ref, ProofRead::Metadata);\n\t\tint areaIndex = currentAreaIndex(card.playerIndex, card.area, ref);')
        text = replace(text, 'const Card& card = getCard(ref.card);\n\t\tif (card.moveCounter != ref.moveCounter)',
                       'const Card& card = getCard(ref.card, ProofRead::Metadata);\n\t\tif (card.moveCounter != ref.moveCounter)')
        text = replace(text, 'void cardMoved(CardRef ref, AreaType newArea, bool reverse = false, bool eraseTrigger = true) {\n\t\tCard& card = getCard(ref);',
                       'void cardMoved(CardRef ref, AreaType newArea, bool reverse = false, bool eraseTrigger = true) {\n\t\tCard& card = getCard(ref, ProofRead::Metadata);')
        return replace(text, 'bool cannotToHand(CardRef ref) const {\n\t\tconst Card& card = getCard(ref);',
                       'bool cannotToHand(CardRef ref) const {\n\t\tconst Card& card = getCard(ref, ProofRead::Metadata);')
    if name == 'SelectProc.h':
        text = replace(original,
                       'const Card& card = state.getCard(ref.card);\n\t\tconst Skill* ability = state.getAbility(card, card.getMaster());',
                       'const Card& card = state.getCard(ref.card, ProofRead::OwnPrizeWithoutLuckyBonus);\n\t\tconst Skill* ability = state.getAbility(card, card.getMaster());')
        return replace(text, 'auto r = (state.game->config.deviceRand ? std::random_device()() : state.game->rng());',
                       'ProofRandom();\n\t\tauto r = (state.game->config.deviceRand ? std::random_device()() : state.game->rng());', 2)
    if name == 'CardMove.h':
        text = replace(original, 'int moveCounter = state.getCard(ref).moveCounter;\n\tAreaType area = toArea;',
                       'int moveCounter = state.getCard(ref, ProofRead::Metadata).moveCounter;\n\tAreaType area = toArea;')
        text = replace(text, 'const Card& card = state.getCard(ref);\n\t\t\tif (state.isPlayerTurn() && state.activePlayerIndex() == card.playerIndex)',
                       'const Card& card = state.getCard(ref, ProofRead::Metadata);\n\t\t\tif (state.isPlayerTurn() && state.activePlayerIndex() == card.playerIndex)')
        return replace(text, 'state.changed = true;\n\t\tif (state.game->config.deviceRand)',
                       'state.changed = true;\n\t\tProofRandom();\n\t\tif (state.game->config.deviceRand)')
    if name == 'AddLog.h':
        text = replace(original,
                       'Log& log = state.addLog(LogType::MoveCard);\n\t\tlog.add(playerIndex);\n\t\tlog.add(state.getCardId(ref));',
                       'Log& log = state.addLog(LogType::MoveCard);\n\t\tlog.add(playerIndex);\n\t\tlog.add(state.getCard(ref, ProofRead::Metadata).cardId);')
        text = replace(text, 'inline void LogTurnEnd(State& state, int playerIndex) {',
                       'inline void LogTurnEnd(State& state, int playerIndex) {\n\tif (proofEnabled) proofTurnEnded = true;')
        return text
    if name == 'EffectProc.h':
        text = replace(original, 'if (effect.randomSelect) {\n\t\t\tstd::shuffle', 'if (effect.randomSelect) {\n\t\t\tProofRandom();\n\t\t\tstd::shuffle')
        text = replace(text, 'for (CardRef ref : ps.hand) {\n\t\t\tstate.getCard(ref).continualState = {};',
                       'for (CardRef ref : ps.hand) {\n\t\t\tstate.getCard(ref, ProofRead::Metadata).continualState = {};')
        return replace(text, 'for (CardRef ref : ps.hand) {\n\t\t\tfunc(ref);',
                       'for (CardRef ref : ps.hand) {\n\t\t\tif (!ProofProjectHiddenHand(ref.cardIndex)) func(ref);')
    if name == 'EffectInstant.h':
        return replace(original, 'case EffectType::ToDeckBottomClose:\n\t\tif (state.targetList.size() >= 2) {',
                       'case EffectType::ToDeckBottomClose:\n\t\tif (state.targetList.size() >= 2) {\n\t\t\tProofRandom();')
    if name == 'Search.h':
        return replace(original, 'card.area = area;\n\t\t\t\t\t\tbreak;',
                       'card.area = area;\n\t\t\t\t\t\tcard.reverse = area == AreaType::Prize;\n\t\t\t\t\t\tbreak;')
    if name == 'GameProc.h':
        return replace(original, 'auto inPlayPokemon = ps.getInPlayPokemon();\n\tfor (int i : range(ps.hand)) {\n\t\tCardRef ref = ps.hand[i];',
                       'auto inPlayPokemon = ps.getInPlayPokemon();\n\tfor (int i : range(ps.hand)) {\n\t\tCardRef ref = ps.hand[i];\n\t\tif (ProofProjectHiddenHand(ref.cardIndex)) continue;')
    if name == 'SatisfyCondition.h':
        return replace(original, 'const Card& card = state.getCard(ref.card);\n\t\t\tcounts[card.playerIndex]++;',
                       'const Card& card = state.getCard(ref.card, ProofRead::Metadata);\n\t\t\tcounts[card.playerIndex]++;')
    return original


def build():
    import psutil
    psutil.Process().nice(psutil.BELOW_NORMAL_PRIORITY_CLASS)
    start, cpu = time.monotonic(), time.process_time()
    protocol = read_json(STUDY/'NATIVE_PROOF_PROTOCOL_V3.json')
    if reference(ADAPTER) != protocol['adapter_source'] or reference(Path(__file__).resolve()) != protocol['audit_build_script']:
        raise ValueError('Native build differs from the registered source')
    stage = STUDY/'native-v3'
    stage.mkdir(exist_ok=False)
    (stage/'PublicProofAudit.h').write_text(AUDIT_HEADER, encoding='utf-8')
    patches = []
    for source in sorted(SDK.iterdir()):
        if source.suffix not in ('.h', '.cpp'):
            continue
        original = source.read_text(encoding='utf-8-sig')
        audited = annotated(source.name, original)
        saved = stage/source.name
        saved.write_text(audited, encoding='utf-8')
        if original != audited:
            patches.append({'original': reference(source), 'audited': reference(saved)})
    shutil.copyfile(ADAPTER, stage/ADAPTER.name)
    toolset = Path('C:/Program Files/Microsoft Visual Studio/18/Community/VC/Auxiliary/Build/vcvars64.bat')
    batch = stage/'BUILD.cmd'
    batch.write_text(f'@echo off\ncall "{toolset}"\nif errorlevel 1 exit /b 1\n'
                     f'cl /nologo /std:c++20 /O2 /EHsc /LD /utf-8 {ADAPTER.name} /link /OUT:lethal_native.dll\n',
                     encoding='ascii')
    with (stage/'BUILD.log').open('xb') as log:
        code = subprocess.run(['cmd.exe', '/d', '/c', batch.name], cwd=stage, stdout=log, stderr=log,
                              timeout=300, creationflags=subprocess.BELOW_NORMAL_PRIORITY_CLASS).returncode
    result = {'at': utcnow(), 'exit': code, 'native_audit_diff': patches, 'batch': reference(batch),
              'log': reference(stage/'BUILD.log'), 'adapter': reference(ADAPTER),
              'audit_header': reference(stage/'PublicProofAudit.h'),
              'original_SDK_sources': [reference(p) for p in sorted(SDK.iterdir()) if p.suffix in ('.h','.cpp')],
              'wall_seconds': time.monotonic()-start, 'python_process_cpu_seconds': time.process_time()-cpu}
    if code == 0:
        result['library'] = reference(stage/'lethal_native.dll')
    atomic_json(STUDY/'NATIVE_BUILD_V3.json', result)
    if code:
        raise RuntimeError(f'CABT proof adapter build failed with exit {code}')


if __name__ == '__main__':
    build()
