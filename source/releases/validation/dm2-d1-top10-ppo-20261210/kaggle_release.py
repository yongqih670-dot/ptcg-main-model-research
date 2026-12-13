"""Submit the sealed DM2 archive once and capture the latest two Kaggle ratings."""
import argparse
from collections import Counter
from contextlib import redirect_stderr, redirect_stdout
from datetime import datetime, timezone
from decimal import Decimal
import hashlib
import io
import json
import os
from pathlib import Path
import re
import sys
import time

from kaggle.api.kaggle_api_extended import KaggleApi
from requests.exceptions import RequestException


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
STAGE = ROOT / "research/autonomy/activations/DM2-D1-top10-ppo-20261210"
SLUG = "the-pokemon-company-ptcg-ai-battle-challenge-playground"
ARCHIVE = HERE / "submission.tar.gz"
SHA256 = "41f5f6fe0f74dbbc7d86c22082359e7337b3259844ab6b50ece4c082b3a0184f"
MARKER = "DM2_D1_ENERGY-20261210-41f5f6fe0f74"
RECEIPT = HERE / "KAGGLE_SUBMISSION_RECEIPT.json"


def now():
    return datetime.now(timezone.utc)


def read(path):
    return json.loads(path.read_bytes())


def write(path, value, *, new=False):
    payload = json.dumps(value, ensure_ascii=False, indent=2) + "\n"
    if new:
        with path.open("x", encoding="utf-8") as stream:
            stream.write(payload)
            stream.flush()
            os.fsync(stream.fileno())
    else:
        tmp = path.with_suffix(".json.partial")
        tmp.write_text(payload, encoding="utf-8")
        tmp.replace(path)


def verified_archive():
    with ARCHIVE.open("rb") as data:
        digest = hashlib.file_digest(data, "sha256").hexdigest()
    validated = read(HERE / "RELEASE_VALIDATION.json")
    closure = read(STAGE / "STAGE_CLOSURE.json")
    archive_ref = {"path": ARCHIVE.relative_to(ROOT).as_posix(), "sha256": SHA256}
    if (digest != SHA256 or validated["archive"] != archive_ref or closure["package"] != archive_ref
            or validated["selected"] != "DM2_D1_ENERGY" or not validated["complete"]
            or validated["size_bytes"] != ARCHIVE.stat().st_size):
        raise ValueError("The on-disk archive is not the accepted DM2 release")
    return archive_ref


def submissions(api):
    rows = [row.to_dict() for row in api.competition_submissions(SLUG, page_size=100) or [] if row]
    return sorted(rows, key=lambda row: (row["date"], int(row["ref"])), reverse=True)


def competition(api):
    response = api.competitions_list(search="PTCG", page_size=20).to_dict()
    record = next(row for row in response["competitions"] if row["ref"].rstrip("/").endswith("/" + SLUG))
    fields = ("ref", "deadline", "title", "maxDailySubmissions", "teamCount", "userRank")
    return {k: record.get(k) for k in fields}


def slot_rule(api):
    pages = [page.to_dict() for page in api.competition_list_pages(SLUG)]
    evaluation = next(p for p in pages if p["name"].lower() == "evaluation")
    flat = re.sub(r"\s+", " ", re.sub(r"<[^>]*>", " ", evaluation["content"]))
    match = re.search(r"we only track the latest 2 submissions and use those for final submissions", flat, re.I)
    if not match:
        raise ValueError("Could not corroborate the competition's latest-two tracking rule")
    return {"page": f"https://www.kaggle.com/competitions/{SLUG}/overview/evaluation",
            "excerpt": match.group(), "rank_source": "Kaggle competitions_list userRank"}


def completed_public_episodes(episodes):
    public = {}
    for episode in episodes:
        if episode.get("type") == "EPISODE_TYPE_PUBLIC" and episode.get("state") == "COMPLETED":
            ident = episode["id"]
            if public.setdefault(ident, episode) != episode:
                raise ValueError("Conflicting Kaggle records have the same public episode ID")
    return list(public.values())


def seat_summary(episodes, submission_id):
    public = completed_public_episodes(episodes)
    seats = [Counter(), Counter()]
    ambiguous = 0
    for episode in public:
        matches = [a for a in episode.get("agents", []) if str(a.get("submissionId")) == str(submission_id)]
        if len(matches) != 1 or matches[0].get("index", 0) not in (0, 1):
            ambiguous += 1
            continue
        agent = matches[0]
        reward = agent.get("reward", 0)
        seats[agent.get("index", 0)]["win" if reward > 0 else "loss" if reward < 0 else "draw"] += 1
    return {"episode_scope": "official endpoint's returned sample of completed public episodes",
            "episodes_returned": len(episodes), "completed_public_in_sample": len(public),
            "ambiguous_seat_records": ambiguous,
            "by_physical_seat": {str(i): {k: c[k] for k in ("win", "draw", "loss")} for i, c in enumerate(seats)}}


def list_episodes(api, submission_id):
    return [e.to_dict() for e in api.competition_list_episodes(int(submission_id)) or [] if e]


def snapshot(api, rows, meta, rule, *, include_episodes=False, episode_samples=None):
    fields = ("ref", "date", "description", "publicScore", "status", "fileName", "teamName", "totalBytes")
    slots = []
    for i, row in enumerate(rows[:2], 1):
        item = {"slot_by_recency": i, **{k: row.get(k) for k in fields}}
        if episode_samples is not None:
            episodes = episode_samples[int(row["ref"])]
            item["episode_sample"] = seat_summary(episodes, row["ref"])
            item["completed_public_episodes"] = completed_public_episodes(episodes)
        elif include_episodes:
            try:
                episodes = list_episodes(api, row["ref"])
                item["episode_sample"] = seat_summary(episodes, row["ref"])
                item["latest_returned_episodes"] = sorted(episodes, key=lambda e: e.get("endTime") or e.get("createTime") or "",
                                                         reverse=True)[:5]
            except Exception as ex:
                item["episode_query_error_type"] = type(ex).__name__
        slots.append(item)
    return {"checked_at": now().isoformat(), "competition": meta, "tracking_rule": rule,
            "tracked_slots": slots, "account_submission_count": len(rows)}


def find_release(rows):
    matches = [r for r in rows if MARKER == r.get("description")]
    if len(matches) > 1:
        raise ValueError("Multiple Kaggle submissions have the same release marker")
    if matches and matches[0].get("totalBytes") != ARCHIVE.stat().st_size:
        raise ValueError("The platform marker matches a different number of bytes")
    return matches[0] if matches else None


def submit(api):
    archive_ref = verified_archive()
    if RECEIPT.exists():
        raise RuntimeError("Submission already attempted; use the read-only follow command for reconciliation")
    rows = submissions(api)
    meta = competition(api)
    rule = slot_rule(api)
    if find_release(rows):
        raise RuntimeError("This release marker is already on Kaggle")
    at = now()
    deadline = datetime.fromisoformat(meta["deadline"].replace("Z", "+00:00"))
    today = sum(datetime.fromisoformat(r["date"].replace("Z", "+00:00")).date() == at.date() for r in rows)
    if at >= deadline or today >= int(meta["maxDailySubmissions"]):
        raise RuntimeError("The competition deadline or official daily quota prohibits a submission")
    before = HERE / "PLATFORM_SCORE_SNAPSHOT_BEFORE.json"
    if not before.exists():
        write(before, snapshot(api, rows, meta, rule), new=True)
    receipt = {"competition": SLUG, "archive": archive_ref, "variant": "DM2_D1_ENERGY",
               "marker": MARKER, "status": "upload_started", "started_at": now().isoformat(),
               "latest_user_authorization": "直接将已就绪的 submission.tar.gz（DM2_D1_ENERGY）上传 Kaggle，并拉取现役双席位的最新分数快照存档。",
               "one_upload_only": True, "official_daily_used_before": today,
               "official_daily_limit": meta["maxDailySubmissions"],
               "score_snapshot_before": before.name}
    write(RECEIPT, receipt, new=True)
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            response = api.competition_submit(str(ARCHIVE), MARKER, SLUG, quiet=True).to_dict()
        if int(response.get("ref") or 0) <= 0:
            raise RuntimeError("The Kaggle response did not include a submission ID")
    except Exception as ex:
        receipt.update(status="upload_outcome_requires_reconciliation", error_type=type(ex).__name__,
                       error_at=now().isoformat())
        write(RECEIPT, receipt)
        print(json.dumps({"status": receipt["status"], "error_type": receipt["error_type"]}), flush=True)
        return 1
    receipt.update(status="upload_response_received", response=response, response_at=now().isoformat())
    write(RECEIPT, receipt)
    print(json.dumps({"status": receipt["status"], "submission_id": response["ref"], "marker": MARKER}), flush=True)
    return 0


def follow(api, seconds):
    receipt = read(RECEIPT)
    if receipt["archive"] != verified_archive() or receipt["marker"] != MARKER:
        raise ValueError("The submission receipt does not identify this release")
    deadline = time.monotonic() + seconds
    while True:
        rows = submissions(api)
        matched = find_release(rows)
        if matched and receipt.get("response") and int(receipt["response"]["ref"]) != int(matched["ref"]):
            raise ValueError("Kaggle receipt ID and published listing disagree")
        if matched and (matched.get("status") in {"COMPLETE", "ERROR", "CANCELLED", "FAILED"}
                        or time.monotonic() >= deadline):
            break
        if time.monotonic() >= deadline:
            break
        time.sleep(min(25, max(0, deadline - time.monotonic())))
    rules = read(HERE / receipt["score_snapshot_before"])["tracking_rule"]
    result = snapshot(api, rows, competition(api), rules, include_episodes=True)
    result["release_submission_id"] = int(matched["ref"]) if matched else receipt.get("response", {}).get("ref")
    result["release_visible_in_listing"] = matched is not None
    result["release_in_tracked_slots"] = any(x["ref"] == result["release_submission_id"] for x in result["tracked_slots"])
    result["archive_sha256"] = SHA256
    stamped = HERE / f"PLATFORM_SCORE_SNAPSHOT-{now():%Y%m%dT%H%M%S%fZ}.json"
    write(stamped, result, new=True)
    write(HERE / "PLATFORM_SCORE_SNAPSHOT.json", result)
    if matched:
        receipt.update(status="submission_reconciled", submission_id=int(matched["ref"]),
                       kaggle_status=matched.get("status"), latest_snapshot=stamped.name, reconciled_at=now().isoformat())
        write(RECEIPT, receipt)
    print(json.dumps(result, ensure_ascii=False), flush=True)
    return 0 if matched else 2


def rating_delta(later, earlier):
    return float(Decimal(str(later)) - Decimal(str(earlier))) if later is not None and earlier is not None else None


def compare_slots(slots):
    first, second = slots
    rates = {}
    for seat in ("0", "1"):
        counts = [s["episode_sample"]["by_physical_seat"][seat] for s in slots]
        sizes = [sum(c.values()) for c in counts]
        win_rates = [c["win"] / n if n else None for c, n in zip(counts, sizes)]
        rates[seat] = {"sample_sizes": sizes, "strict_win_rates": win_rates,
                       "strict_win_rate_delta_slot_1_minus_slot_2": (
                           win_rates[0] - win_rates[1] if None not in win_rates else None)}
    ratings = [s["publicScore"] for s in slots]
    return {"slot_submission_ids": [first["ref"], second["ref"]],
            "public_rating_delta_slot_1_minus_slot_2": rating_delta(*ratings),
            "by_physical_seat": rates,
            "interpretation": "Descriptive samples of completed public episodes returned at capture time, with separate opponents and sample sizes."}


def compare_with_snapshot(result, baseline_path):
    raw = baseline_path.read_bytes()
    before = json.loads(raw)
    if (before["release_submission_id"] != result["release_submission_id"]
            or before["archive_sha256"] != result["archive_sha256"]
            or before["competition"]["ref"] != result["competition"]["ref"]
            or datetime.fromisoformat(before["checked_at"]) >= datetime.fromisoformat(result["checked_at"])):
        raise ValueError("The earlier snapshot does not identify the same release and competition")
    earlier = {s["ref"]: s for s in before["tracked_slots"]}
    comparisons = []
    for slot in result["tracked_slots"]:
        if slot["ref"] not in earlier:
            comparisons.append({"submission_id":slot["ref"],"present_in_baseline":False})
            continue
        old = earlier[slot["ref"]]
        prior_ids = {ep["id"] for ep in old["completed_public_episodes"]}
        current_ids = {ep["id"] for ep in slot["completed_public_episodes"]}
        old_counts = old["episode_sample"]["by_physical_seat"]
        new_counts = slot["episode_sample"]["by_physical_seat"]
        changes = {}
        for seat in ("0", "1"):
            changes[seat] = {"before":old_counts[seat], "after":new_counts[seat],
                             "delta":{k:new_counts[seat][k]-old_counts[seat][k] for k in ("win","draw","loss")}}
        comparisons.append({"submission_id":slot["ref"],"present_in_baseline":True,
                            "rating_before":old["publicScore"],"rating_after":slot["publicScore"],
                            "rating_delta":rating_delta(slot["publicScore"],old["publicScore"]),
                            "public_completed_before":len(prior_ids),"public_completed_after":len(current_ids),
                            "new_public_episode_ids":sorted(current_ids-prior_ids),
                            "prior_episode_ids_absent_from_current_response":sorted(prior_ids-current_ids),
                            "by_physical_seat":changes})
    rank_before, rank_after = [x["competition"]["userRank"] for x in (before, result)]
    return {"baseline":{"file":baseline_path.name,"sha256":hashlib.sha256(raw).hexdigest(),
                        "checked_at":before["checked_at"]},
            "team_rank_before":rank_before,"team_rank_after":rank_after,
            "rank_places_gained":rank_before-rank_after if rank_before and rank_after else None,
            "team_count_before":before["competition"]["teamCount"],"team_count_after":result["competition"]["teamCount"],
            "departed_submission_ids":sorted(set(earlier)-{s["ref"] for s in result["tracked_slots"]}),
            "submissions":comparisons}


def wait_for_public(api, seconds, minimum_public=1, baseline_path=None):
    receipt = read(RECEIPT)
    if receipt["archive"] != verified_archive() or receipt["marker"] != MARKER:
        raise ValueError("The submission receipt does not identify this release")
    submission_id = int(receipt["submission_id"])
    end = time.monotonic() + seconds
    last_count = None
    while True:
        try:
            candidate_episodes = list_episodes(api, submission_id)
            summary = seat_summary(candidate_episodes, submission_id)
            count = summary["completed_public_in_sample"]
            if count >= minimum_public:
                rows = submissions(api)
                matched = find_release(rows)
                if not matched or int(matched["ref"]) != submission_id:
                    raise ValueError("The watched submission does not match the official listing")
                samples = {submission_id: candidate_episodes}
                for item in rows[:2]:
                    sid = int(item["ref"])
                    if sid not in samples:
                        samples[sid] = list_episodes(api, sid)
                rules = read(HERE / receipt["score_snapshot_before"])["tracking_rule"]
                result = snapshot(api, rows, competition(api), rules, episode_samples=samples)
                result.update(release_submission_id=submission_id, release_visible_in_listing=True,
                              release_in_tracked_slots=any(int(s["ref"]) == submission_id for s in result["tracked_slots"]),
                              archive_sha256=SHA256, release_public_episode_summary=summary,
                              minimum_completed_public_episodes=minimum_public,
                              comparison=compare_slots(result["tracked_slots"]))
                if baseline_path:
                    result["comparison_to_previous_snapshot"] = compare_with_snapshot(result, baseline_path)
                stamped = HERE / f"PLATFORM_SCORE_SNAPSHOT-{now():%Y%m%dT%H%M%S%fZ}.json"
                write(stamped, result, new=True)
                write(HERE / "PLATFORM_SCORE_SNAPSHOT.json", result)
                receipt.update(latest_snapshot=stamped.name, public_results_observed_at=result["checked_at"])
                write(RECEIPT, receipt)
                print(json.dumps({"snapshot":stamped.name,"checked_at":result["checked_at"],
                                  "release_submission_id":submission_id,"competition":result["competition"],
                                  "slots":[{k:s[k] for k in ("ref","description","publicScore","status","episode_sample")}
                                           for s in result["tracked_slots"]],"comparison":result["comparison"],
                                  "comparison_to_previous_snapshot":result.get("comparison_to_previous_snapshot")},
                                 ensure_ascii=False), flush=True)
                return 0
            if count!=last_count:
                print(json.dumps({"status":"waiting_for_public_results","submission_id":submission_id,
                                  "completed_public":count,"target_completed_public":minimum_public}), flush=True)
                last_count = count
        except Exception as ex:
            status=getattr(getattr(ex,"response",None),"status_code",None)
            if status in (401,403,404) or (isinstance(ex,(ValueError,OSError)) and not isinstance(ex,RequestException)):
                raise
            print(json.dumps({"status":"read_retry","error_type":type(ex).__name__}), flush=True)
        remaining = end - time.monotonic()
        if remaining <= 0:
            print(json.dumps({"status":"still_waiting_for_public_result","submission_id":submission_id,
                              "minimum_completed_public_episodes":minimum_public}), flush=True)
            return 2
        time.sleep(min(60, remaining))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("submit", "follow", "public"))
    parser.add_argument("--seconds", type=int, default=600)
    parser.add_argument("--min-public", type=int, default=1)
    parser.add_argument("--baseline", type=Path)
    args = parser.parse_args()
    if args.min_public<1:
        parser.error("--min-public must be positive")
    if args.baseline and (args.command!="public" or args.baseline.name!=str(args.baseline)):
        parser.error("--baseline must be a snapshot filename in the release directory")
    api = KaggleApi()
    api.authenticate()
    if args.command == "submit":
        sys.exit(submit(api))
    if args.command == "public":
        sys.exit(wait_for_public(api, max(0, args.seconds), args.min_public,
                                 HERE/args.baseline if args.baseline else None))
    sys.exit(follow(api, max(0, args.seconds)))
