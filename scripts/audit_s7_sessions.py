"""Read-only audit of the completed S7 full / r2 empty-library sessions.

Replays deterministic code using the supplied configuration, never a model or
environment. A matching replay does not reconstruct missing runtime provenance
or establish a causal effect. Source journals/snapshots are never rewritten.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

if __package__:
    from scripts.diagnose_s7_gate import counts, diagnose
else:
    from diagnose_s7_gate import counts, diagnose
from skillevo.api_budget import _Reservation, _Usage
from skillevo.dynamic_skill import EMPTY_VIEW_DIGEST, build_dynamic_context, dynamic_view_id, select_history
from skillevo.evolution_loop import (
    StageRecord, TaskOutcome, _reserve_same_type_hits, _updated_snapshot, decide_gate, run_l1, validate_l0,
)
from skillevo.evolution_store import SessionStore
from skillevo.experience_store import read_experiences
from skillevo.experiment import load_s7_settings
from skillevo.experiment_retry import TECHNICAL, reconcile
from skillevo.experiment_runtime import atomic_json
from skillevo.retrieval import KeywordRetriever
from skillevo.runlog import read_task_runs

DIMENSIONS = ("d1", "d2", "d3", "d4", "d5")
RENDERED_FIELDS = ("skill_name", "applicable_conditions", "procedure", "pitfalls")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_models(path, model):
    return tuple(model.model_validate_json(line) for line in path.read_text(encoding="utf-8").splitlines()
                 if line.strip())


def unique(items, key):
    result = {}
    for item in items:
        value = key(item)
        require(value not in result, f"Duplicate evidence identity: {value}")
        result[value] = item
    return result


def payload_index(items, key):
    """Repeated embedded payloads are references, not extra model calls."""
    result = {}
    for item in items:
        value = key(item)
        require(value not in result or result[value] == item, f"Conflicting evidence identity: {value}")
        result[value] = item
    return result


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def changed_fields(before, after):
    left = before.model_dump(mode="json") if before is not None else {}
    right = after.model_dump(mode="json") if after is not None else {}
    return {key: {"before": left.get(key), "after": right.get(key)}
            for key in sorted(left.keys() | right.keys()) if left.get(key) != right.get(key)}


def review_metrics(gates):
    gates = tuple(gates)
    reviewed = tuple(g for g in gates if g.l2 is not None)
    return {
        "gate_records": len(gates), "l2_reviews": len(reviewed),
        "decisions": counts(g.decision for g in gates),
        "dimensions": {d: counts(getattr(g.l2, d).status for g in reviewed) for d in DIMENSIONS},
        "all_five_pass": sum(all(d.status == "PASS" for d in g.l2.dimensions) for g in reviewed),
        "d2_or_d3_not_pass": sum(g.l2.d2.status != "PASS" or g.l2.d3.status != "PASS" for g in reviewed),
        "l1_status": counts(c.status for g in gates for c in (g.l1 or ())),
    }


def learning_requests(root, expected_count):
    """Join recorded attempts to usage, keeping errors and unknown usage separate."""
    reservations = read_models(root / "api_budget.jsonl", _Reservation)
    usage = unique(read_models(root / "api_usage.jsonl", _Usage), lambda x: x.request_id)
    require(set(unique(reservations, lambda x: x.request_id)) == set(usage), "Unmatched API records")
    require(len(reservations) == expected_count and all(r.sequence == i for i, r in enumerate(reservations)),
            "API ledger count or ordering mismatch")
    require(len({r.settings_digest for r in reservations}) == 1, "API budget changed within session")
    result = {}
    for role in ("action", "generator", "reviewer"):
        rows = [usage[r.request_id] for r in reservations if r.role == role]
        result[role] = {
            "attempts": len(rows), "errors": counts(x.error_code for x in rows if x.error_code),
            "unknown_usage": sum(x.usage is None or x.usage.input_tokens is None
                                 or x.usage.output_tokens is None for x in rows),
            "known_input_tokens": sum(x.usage.input_tokens or 0 for x in rows if x.usage),
            "known_output_tokens": sum(x.usage.output_tokens or 0 for x in rows if x.usage),
        }
    return result


def history_replay(history, experiences, outcomes, config):
    """Compare the saved ordering with the current selector, without changing evidence."""
    rows = []
    for i, entry in enumerate(history):
        prior = history[:i]
        options = dict(session_id=entry.session_id, current=experiences[entry.experience_id],
                       current_task_text=entry.task_text, current_injected_skills=entry.injected_skills,
                       max_task_sequence=entry.task_sequence - 1, config=config)
        hits = select_history(entries=prior, **options)
        reserved = _reserve_same_type_hits(hits, prior, task_type=entry.task_type, limit=config.limit, **options)
        outcome = outcomes[entry.run_id]
        saved = outcome.history_task_instance_ids
        rows.append({"task_1based": outcome.task_index + 1, "reservation_changed_hits": reserved != hits,
                     "saved_equals_before_reservation": saved == tuple(h.entry.task_instance_id for h in hits),
                     "saved_equals_after_reservation": saved == tuple(h.entry.task_instance_id for h in reserved)})
    return rows


def revision_delta(original, revised, final_gate, final_skill=None):
    require(revised.revision_of == original.proposal_id, "Revision parent does not match P0")
    require(revised.update_id == original.update_id, "Revision changed logical update identity")
    changes = changed_fields(original.skill_draft, revised.skill_draft)
    rendered = sorted(set(changes) & set(RENDERED_FIELDS))
    retained = {}
    if final_gate.decision == "ACCEPT" and final_skill is not None and revised.skill_draft is not None:
        for field in rendered:
            current = getattr(final_skill, field)
            old, new = getattr(original.skill_draft, field), getattr(revised.skill_draft, field)
            retained[field] = {"final_equals_p0": current == old, "final_equals_p1": current == new}
            if isinstance(new, tuple):
                added = [x for x in new if x not in old]
                retained[field]["added_items"] = added
                retained[field]["added_items_still_exactly_present"] = [x for x in added if x in current]
    return {
        "update_id": original.update_id, "p0": original.proposal_id, "p1": revised.proposal_id,
        "skill_id": revised.skill_draft.skill_id if revised.skill_draft else revised.target_skill_id,
        "decision": final_gate.decision, "operation_before": original.operation,
        "operation_after": revised.operation, "draft_changes": changes,
        "rendered_fields_changed": rendered, "procedure_changed": "procedure" in changes,
        "observations_changed": original.observations != revised.observations,
        "final_exact_text_retention": retained,
        "note": "Exact text retention is not proof of semantic retention or causal influence.",
    }


def replay_gate(gate, proposal, settings, *, rechecked_l1=None):
    if gate.technical_error is not None:
        return None
    l1 = gate.l1 if rechecked_l1 is None else rechecked_l1
    return decide_gate(gate.gate_mode, gate.l0, proposal, l1=l1, l2=gate.l2,
                       revision_attempt=gate.revision_attempt,
                       l2_pass_threshold=settings.l2_pass_threshold,
                       blocking_dimensions=settings.blocking_dimensions)


def l1_verdict_changes(recorded, rechecked):
    """Compare determinate verdicts while allowing clearer evidence messages."""
    changes = []
    for before, after in zip(recorded, rechecked, strict=True):
        require((before.claim_id, before.kind, before.source_ids) == (after.claim_id, after.kind, after.source_ids),
                "Rechecked L1 changed claim identity")
        if (before.status, before.repairable, before.blocking) != (after.status, after.repairable, after.blocking):
            changes.append({"claim_id": before.claim_id, "kind": before.kind,
                            "recorded_status": before.status, "rechecked_status": after.status,
                            "rechecked_message": after.message})
    return changes


def retrieval_evidence(run, snapshot, session_id, config):
    context = build_dynamic_context(run.task, snapshot, session_id=session_id, config=config)
    hits = () if snapshot is None else KeywordRetriever(
        config.model_copy(update={"top_k": snapshot.skill_count})
    ).retrieve(run.task, snapshot)
    selected = [h for h in hits if h.skill.status == "active"][:config.top_k]
    return {
        "run_id": str(run.run_id), "task_type": run.task.task_type,
        "task_text": run.task.task_text, "snapshot_id": context.skill_snapshot_id,
        "recorded_ids": list(run.execution.injected_skill_ids),
        "replayed_ids": list(context.skill_ids),
        "selection_matches": context.skill_ids == run.execution.injected_skill_ids,
        "source_matches": context.source == run.execution.context_source,
        "first_matches_type": bool(selected) and run.task.task_type in selected[0].skill.task_types,
        "context": context.content, "context_characters": len(context.content),
        "rendered_body_digest": digest([{f: getattr(h.skill, f) for f in RENDERED_FIELDS} for h in selected]),
        "ranking": [{"skill_id": h.skill.skill_id, "version": h.skill.version,
                     "score": h.score, "matched_terms": list(h.matched_terms),
                     "declared_task_types": list(h.skill.task_types),
                     "selected": h in selected} for h in hits],
        "selected_declared_type_mismatches": [h.skill.skill_id for h in selected
            if h.skill.task_types and run.task.task_type not in h.skill.task_types],
    }


def historical_reference_checks(proposal, gate, runs, experiences, snapshots, empty_id):
    """Flag temporal version differences, without guessing a free-text claim's intent."""
    rows = []
    checks = {c.claim_id: c for c in (gate.l1 or ())}
    base = snapshots.get(proposal.base_snapshot_id)
    for observation in proposal.observations:
        if observation.kind != "skill_reference" or not observation.data:
            continue
        ids = {experiences[s].run_id if s in experiences else s for s in observation.source_ids}
        if len(ids) != 1 or next(iter(ids)) not in runs:
            continue
        run = runs[next(iter(ids))]
        sid = run.execution.skill_snapshot_id
        require(sid in snapshots or sid == empty_id, f"Missing cited run snapshot: {sid}")
        previous = snapshots.get(sid)
        skill_id = observation.data.get("skill_id")
        old = next((s for s in previous.skills if s.skill_id == skill_id), None) if previous else None
        now = next((s for s in base.skills if s.skill_id == skill_id), None) if base else None
        claimed = observation.data.get("version")
        if (old.version if old else None) != (now.version if now else None):
            rows.append({
                "proposal_id": proposal.proposal_id, "claim_id": observation.claim_id,
                "claim_text": observation.text, "run_id": str(run.run_id), "skill_id": skill_id,
                "claimed_version": claimed, "cited_run_snapshot": sid,
                "cited_run_version": old.version if old else None,
                "proposal_base_version": now.version if now else None,
                "recorded_l1": checks[observation.claim_id].status if observation.claim_id in checks else None,
                "cited_run_injected": skill_id in run.execution.injected_skill_ids,
                "note": "Interpret claim text before calling this a factual error; current and historical views differ.",
            })
    return rows


def audit_session(settings, group):
    session_id = f"s7-{group.lower()}"
    store = SessionStore.open(settings.session_root, session_id)
    root = store.session_dir
    stages = read_models(root / "stages.jsonl", StageRecord)
    outcomes = read_models(root / "outcomes.jsonl", TaskOutcome)
    unique(stages, lambda s: s.event_id)
    outcomes_by_index = unique(outcomes, lambda o: o.task_index)
    outcomes_by_run = unique(outcomes, lambda o: o.run_id)
    learning = tuple(read_task_runs(settings.output_dir / group / "learn"))
    runs = unique(learning, lambda r: str(r.run_id))
    experiences = unique(read_experiences(root / "experiences.jsonl"), lambda e: e.experience_id)
    require(set(outcomes_by_run) == set(runs), "Outcome / learning run set mismatch")
    requests = learning_requests(root, store.checkpoint().api_request_count)
    require(requests["action"]["attempts"] == sum(len(r.steps) for r in learning),
            "Learning steps / action ledger mismatch")
    require(requests["generator"]["attempts"] + requests["reviewer"]["attempts"]
            == sum(o.budget.llm_request_attempts for o in outcomes), "Update attempts / API ledger mismatch")
    for outcome in outcomes:
        require(runs[outcome.run_id].task.task_id == outcome.task_id, "Outcome task identity mismatch")
    history = store.read_history()
    provenance = store.read_provenance()
    updates = store.read_updates()
    require(set(unique(history, lambda h: h.run_id)) == {p.run_id for p in provenance}
            == {o.run_id for o in outcomes if o.experience_id}, "History / outcome run set mismatch")
    require({h.experience_id for h in history} == set(experiences)
            == {p.experience_id for p in provenance}, "Experience / history / provenance set mismatch")
    for stage in stages:
        outcome = outcomes_by_index[stage.task_index]
        require(stage.task_instance_id == outcome.task_id, "Stage task mismatch")
        if stage.run is not None:
            require(stage.run == runs[outcome.run_id], "Embedded TaskRun differs from raw journal")
        if stage.experience is not None:
            require(stage.experience == experiences[outcome.experience_id], "Embedded Experience mismatch")

    proposals = payload_index((s.proposal for s in stages if s.proposal), lambda p: p.proposal_id)
    gates = payload_index((s.gate_result for s in stages if s.gate_result), lambda g: g.gate_result_id)
    gate_by_proposal = unique(gates.values(), lambda g: g.proposal_id)
    require(set(gate_by_proposal) == set(proposals), "Proposal / gate set mismatch")
    expected_mode = "naive" if group == "C1" else settings.gate_mode
    require(all(g.gate_mode == expected_mode for g in gates.values()), "Unexpected recorded gate mode")
    proposal_stages = {s.proposal.proposal_id: s for s in stages if s.proposal}
    snapshots = {p.name: store.load_session_snapshot(p.name) for p in sorted(store.snapshots_dir.iterdir())
                 if p.is_dir() and (p / "manifest.json").is_file()}
    empty_id = dynamic_view_id(session_id)

    def snapshot_at(sid):
        require(sid == empty_id or sid in snapshots, f"Unknown snapshot: {sid}")
        return snapshots.get(sid)

    def snapshot_digest(sid):
        value = snapshot_at(sid)
        return value.digest if value else EMPTY_VIEW_DIGEST

    require(store.metadata().library_mode == "empty", "This historical audit currently expects empty-library sessions")
    snapshot_meta = {}
    for sid, snapshot in snapshots.items():
        meta = store.read_snapshot_meta(sid)
        require(meta.parent_snapshot_digest == snapshot_digest(meta.parent_snapshot_id), "Broken snapshot parent digest")
        proposal = proposals[meta.proposal_id]
        require(meta.update_id == proposal.update_id and meta.operation == proposal.operation, "Snapshot proposal mismatch")
        require(meta.gate_result_id == gate_by_proposal[meta.proposal_id].gate_result_id, "Snapshot gate mismatch")
        require(gate_by_proposal[meta.proposal_id].decision == "ACCEPT", "Published snapshot without acceptance")
        require(proposal.base_snapshot_id == meta.parent_snapshot_id, "Proposal / snapshot parent mismatch")
        rebuilt = _updated_snapshot(snapshot_at(meta.parent_snapshot_id), proposal, created_at=snapshot.created_at)
        require(rebuilt == snapshot, f"Published snapshot differs from deterministic proposal application: {sid}")
        snapshot_meta[sid] = meta
    # Follow the complete final parent chain, rejecting cycles and disconnected published snapshots.
    chain, cursor = [], store.active().snapshot_id
    while cursor != empty_id:
        require(cursor is not None and cursor not in chain, "Missing or cyclic active snapshot chain")
        chain.append(cursor)
        cursor = snapshot_meta[cursor].parent_snapshot_id
    require(set(chain) == set(snapshots), "Unaccounted snapshot outside active ancestor chain")
    require([u.to_snapshot_id for u in updates if u.status == "UPDATED"] == chain[::-1],
            "Published snapshot order differs from active chain")
    require(tuple(s.evolution for s in stages if s.evolution) == updates, "Stage / updates journal mismatch")
    publications = unique((s for s in stages if s.stage == "UPDATE"), lambda s: s.task_index)
    current = empty_id
    for i, outcome in enumerate(outcomes):
        run = runs[outcome.run_id]
        require(outcome.task_index == i and run.execution.skill_snapshot_id == current,
                "Run used a different snapshot from preceding outcome")
        require(outcome.injected_skill_ids == run.execution.injected_skill_ids, "Outcome / run injection mismatch")
        if i in publications:
            event = publications[i].evolution
            require((event.from_snapshot_id, event.proposal_id, event.status)
                    == (current, outcome.proposal_id, outcome.status), "Publication / outcome mismatch")
            current = event.to_snapshot_id or current
        else:
            require(outcome.status == "RUN_ERROR" and run.result.termination_reason in TECHNICAL,
                    "Missing update without a technical failure")
        require(outcome.active_snapshot_id == current, "Incorrect post-task active snapshot")
    for update in updates:
        gate = gates[update.gate_result_id]
        require(update.proposal_id == gate.proposal_id and update.decision == gate.decision
                and update.update_id == gate.update_id, "Update / gate mismatch")
        require(update.from_snapshot_digest == snapshot_digest(update.from_snapshot_id), "Update base digest mismatch")
        if update.to_snapshot_id is not None:
            require(update.to_snapshot_digest == snapshot_digest(update.to_snapshot_id), "Update output digest mismatch")
    for p in provenance:
        run = runs[p.run_id]
        require(p.experience_id == outcomes_by_run[p.run_id].experience_id
                and p.task_instance_id == run.task.task_id, "Provenance / outcome identity mismatch")
        require(p.base_snapshot_id == run.execution.skill_snapshot_id, "Provenance / run snapshot mismatch")
        require(p.base_snapshot_digest == snapshot_digest(p.base_snapshot_id), "Provenance digest mismatch")
        base = snapshot_at(p.base_snapshot_id)
        versions = {s.skill_id: s.version for s in base.skills} if base else {}
        require({x.skill_id: x.version for x in p.injected_skills}
                == {sid: versions[sid] for sid in run.execution.injected_skill_ids}, "Provenance injected version mismatch")
        require(p.context_source == run.execution.context_source, "Provenance context source mismatch")

    replay, temporal = [], []
    by_task = {e.task_id: e for e in experiences.values()}
    order_by_run = {o.run_id: o.task_index for o in outcomes}
    for gate in gates.values():
        proposal = proposals[gate.proposal_id]
        stage = proposal_stages[proposal.proposal_id]
        outcome = outcomes_by_index[stage.task_index]
        allowed = [experiences[outcome.experience_id],
                   *(by_task[t] for t in outcome.history_task_instance_ids)]
        allowed_runs = [runs[e.run_id] for e in allowed]
        require(all(order_by_run[str(r.run_id)] <= stage.task_index for r in allowed_runs), "Future experience leakage")
        require(all(e.dataset_split == "train" for e in allowed), "Non-training evidence")
        require((gate.update_id, gate.revision_attempt, gate.revision_of)
                == (proposal.update_id, proposal.revision_attempt, proposal.revision_of), "Gate identity mismatch")
        base = snapshot_at(proposal.base_snapshot_id)
        l0 = validate_l0(proposal, session_id=session_id, current_experience_id=outcome.experience_id,
                         snapshot=base, experiences=allowed, runs=allowed_runs,
                         forbid_instance_commands=settings.forbid_instance_commands)
        l1 = run_l1(
            proposal, snapshot=base, experiences=allowed, runs=allowed_runs,
            session_id=session_id, load_run_snapshot=snapshots.__getitem__,
        ) if gate.l1 is not None else None
        changes = l1_verdict_changes(gate.l1, l1) if gate.l1 is not None else []
        replay.append({"task_1based": stage.task_index + 1, "proposal_id": proposal.proposal_id,
                       "update_id": proposal.update_id, "revision_attempt": gate.revision_attempt,
                       "decision": gate.decision, "gate_mode": gate.gate_mode,
                       "l2_pass_count": sum(d.status == "PASS" for d in gate.l2.dimensions) if gate.l2 else None,
                       "l2_concerns": {d: getattr(gate.l2, d).model_dump(mode="json") for d in DIMENSIONS
                                       if gate.l2 and getattr(gate.l2, d).status != "PASS"},
                       "l1_contradictions": [c.claim_id for c in (gate.l1 or ()) if c.status == "CONTRADICTED"],
                       "gate_result_id": gate.gate_result_id, "l0_matches": l0 == gate.l0,
                       "l1_matches": not changes, "l1_verdict_changes": changes,
                       "decision_matches": replay_gate(gate, proposal, settings) == gate.decision,
                       "decision_with_rechecked_l1": replay_gate(gate, proposal, settings, rechecked_l1=l1)})
        for row in historical_reference_checks(proposal, gate, runs, experiences, snapshots, empty_id):
            temporal.append(dict(row, task_1based=stage.task_index + 1, revision_attempt=gate.revision_attempt))
    for outcome in outcomes:
        recorded = tuple(s.gate_result.decision for s in stages
                         if s.task_index == outcome.task_index and s.gate_result)
        require(recorded == outcome.gate_decisions, "Outcome gate sequence mismatch")

    final = store.load_active_snapshot()
    final_skills = {s.skill_id: s for s in final.skills}
    revisions = []
    for proposal in proposals.values():
        if proposal.revision_attempt:
            skill_id = proposal.skill_draft.skill_id if proposal.skill_draft else proposal.target_skill_id
            row = revision_delta(proposals[proposal.revision_of], proposal, gate_by_proposal[proposal.proposal_id],
                                 final_skills.get(skill_id))
            row["task_1based"] = proposal_stages[proposal.proposal_id].task_index + 1
            row["p0_l1_contradictions"] = [c.model_dump(mode="json") for c in
                (gate_by_proposal[proposal.revision_of].l1 or ()) if c.status == "CONTRADICTED"]
            revisions.append(row)
    final_origins = []
    for skill in final.skills:
        publisher = next(meta for sid in chain for meta in (snapshot_meta[sid],)
                         if proposals[meta.proposal_id].skill_draft is not None
                         and proposals[meta.proposal_id].skill_draft.skill_id == skill.skill_id)
        proposal = proposals[publisher.proposal_id]
        final_origins.append({"skill_id": skill.skill_id, "version": skill.version,
            "task_1based": proposal_stages[proposal.proposal_id].task_index + 1,
            "proposal_id": proposal.proposal_id, "revision_attempt": proposal.revision_attempt})

    originals = tuple(read_task_runs(settings.output_dir / group))
    retry_dir = settings.output_dir / f"{group}-retry"
    retries = tuple(read_task_runs(retry_dir)) if retry_dir.is_dir() else ()
    effective, _ = reconcile(originals, retries)
    retrieval = [retrieval_evidence(r, snapshot_at(r.execution.skill_snapshot_id), session_id, settings.retrieval)
                 for r in (*learning, *originals, *retries)]
    evaluation_ids = {str(r.run_id) for r in effective}
    evaluation = [r for r in retrieval if r["run_id"] in evaluation_ids]
    require(all(r.execution.skill_snapshot_id == final.snapshot_id for r in (*originals, *retries)),
            "Evaluation did not consistently reference the final snapshot")
    accepted_revisions = [r for r in revisions if r["decision"] == "ACCEPT"]
    first = next(s for s in stages if s.stage == "PROPOSAL")
    ordered = sorted(originals, key=lambda run: run.started_at)
    rank_extras = [hit for row in evaluation for hit in row["ranking"]
                   if hit["selected"] and hit["skill_id"] in row["selected_declared_type_mismatches"]]
    return {
        "session_directory": root.as_posix(), "stages": counts(s.stage for s in stages),
        "learning_requests": requests,
        "history_replay": history_replay(history, experiences, outcomes_by_run, settings.history),
        "first_proposal": {
            "task_1based": first.task_index + 1, "run_id": str(first.run.run_id),
            "task_and_steps_digest": digest(first.run.model_dump(mode="json", include={
                "task", "initial_observation", "model", "steps", "result"})),
            "draft": first.proposal.skill_draft.model_dump(mode="json") if first.proposal.skill_draft else None,
            "decision": gate_by_proposal[first.proposal.proposal_id].decision,
        },
        "original_evaluation": {str(r.run_id): {"sequence_1based": i, "termination": r.result.termination_reason}
                                for i, r in enumerate(ordered, 1)},
        "outcomes": counts(o.status for o in outcomes), "snapshot_count": len(snapshots),
        "final_snapshot": final.snapshot_id, "final_snapshot_digest": final.digest,
        "integrity": "schemas, embedded runs, journals, parent chain, publication and provenance verified",
        "replay": replay, "temporal_reference_candidates": temporal,
        "reviews": {"all": review_metrics(gates.values()),
                    "p0": review_metrics(g for g in gates.values() if g.revision_attempt == 0),
                    "p1": review_metrics(g for g in gates.values() if g.revision_attempt == 1),
                    "accepted": review_metrics(g for g in gates.values() if g.decision == "ACCEPT")},
        "revisions": revisions,
        "accepted_revision_effect": {"total": len(accepted_revisions),
            "draft_unchanged": sum(not r["draft_changes"] for r in accepted_revisions),
            "rendered_fields_changed": sum(bool(r["rendered_fields_changed"]) for r in accepted_revisions),
            "procedure_changed": sum(r["procedure_changed"] for r in accepted_revisions)},
        "final_skill_origins": final_origins,
        "final_skills": [s.model_dump(mode="json") for s in final.skills],
        "retrieval": retrieval,
        "effective_evaluation_retrieval": {"runs": len(evaluation),
            "selected_occurrences": sum(len(r["replayed_ids"]) for r in evaluation),
            "first_matches_type": sum(r["first_matches_type"] for r in evaluation),
            "declared_type_mismatch_occurrences": len(rank_extras),
            "mismatch_matching_put_only": sum(h["matched_terms"] == ["put"] for h in rank_extras),
            "runs_with_declared_type_mismatch": sum(bool(r["selected_declared_type_mismatches"]) for r in evaluation),
            "mean_context_characters": sum(r["context_characters"] for r in evaluation) / len(evaluation)},
        "generator_versions": counts(p.generator_prompt_version for p in proposals.values()),
        "reviewer_versions": counts(g.l2.reviewer_prompt_version for g in gates.values() if g.l2),
    }


def paired_contexts(trajectory, sessions):
    """Pair by verified TaskSpec and seed, retaining both first and effective results."""
    selected = {g: unique(a["retrieval"], lambda r: r["run_id"]) for g, a in sessions.items()}
    original_ids = {g: {row["retry_run_id"]: row["original_run_id"] for row in item["retry_mapping"]}
                    for g, item in trajectory["groups"].items()}
    rows = []
    for pair in trajectory["paired"]:
        row = {k: pair[k] for k in ("task_id", "task_type", "seed", "different_success")}
        technical = []
        for group in ("C1", "C2"):
            rid = pair[group]["run_id"]
            oid = original_ids[group].get(rid, rid)
            first = sessions[group]["original_evaluation"][oid]
            if first["termination"] in TECHNICAL:
                technical.append(group)
            row[group] = {"run_id": rid, "original_run_id": oid, "original": first,
                          "success": pair[group]["result"]["success"],
                          "skills_in_order": [f"{h['skill_id']}@v{h['version']}"
                                              for h in selected[group][rid]["ranking"] if h["selected"]]}
        row["initial_technical_failures"] = technical
        row["rendered_body_equal"] = (selected["C1"][row["C1"]["run_id"]]["rendered_body_digest"]
                                      == selected["C2"][row["C2"]["run_id"]]["rendered_body_digest"])
        rows.append(row)
    return rows


def audit(settings, config_path):
    files = {config_path}
    for group in ("C1", "C2"):
        root = settings.session_root / f"s7-{group.lower()}"
        files.update(p for p in root.rglob("*") if p.is_file() and p.suffix in (".json", ".jsonl"))
        for directory in (settings.output_dir / group, settings.output_dir / group / "learn",
                          settings.output_dir / f"{group}-retry"):
            files.update(directory.glob("*/run.jsonl"))
    before = {p.as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(files)}
    report = {"trajectory_analysis": diagnose(settings),
              "session_analysis": {g: audit_session(settings, g) for g in ("C1", "C2")}}
    report["paired_contexts"] = paired_contexts(report["trajectory_analysis"], report["session_analysis"])
    after = {p: hashlib.sha256(Path(p).read_bytes()).hexdigest() for p in before}
    require(after == before, "Source files changed during audit")
    report["source_files_sha256"] = before
    report["limitations"] = [
        "Replay uses supplied repository configuration; historical code/environment versions remain null.",
        "Reviewer text/status is historical model output, not independent human semantic ground truth.",
        "Decisions with rechecked L1 reuse recorded L2, which originally saw the old L1. This is not a new review.",
        "Type mismatch flags declared scope, not demonstrated causal distraction.",
        "Reconstructed injection content was not saved as a historical API request; IDs/order/source are checked.",
        "No new model requests or environment rollouts; paired outcomes do not establish causal gate effects.",
    ]
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=Path("configs/s7-full.yaml"))
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    settings = load_s7_settings(args.config)
    if args.out.exists() or any(args.out.resolve().is_relative_to(p.resolve())
                               for p in (settings.output_dir, settings.session_root, settings.snapshot_root)):
        parser.error("Use a new output outside historical source directories")
    report = audit(settings, args.config)
    atomic_json(args.out, report)
    print(json.dumps({g: {"snapshots": a["snapshot_count"], "outcomes": a["outcomes"],
        "recorded_replay_mismatches": sum(not (r["l0_matches"] and r["decision_matches"]) for r in a["replay"]),
        "l1_verdict_change_count": sum(len(r["l1_verdict_changes"]) for r in a["replay"]),
        "decisions_changed_with_recorded_l2": sum(r["decision_with_rechecked_l1"] != r["decision"] for r in a["replay"]),
        "history_order_mismatches": sum(not r["saved_equals_after_reservation"] for r in a["history_replay"]),
        "retrieval_mismatches": sum(not (r["selection_matches"] and r["source_matches"]) for r in a["retrieval"]),
        "accepted_revision_effect": a["accepted_revision_effect"],
        "evaluation_retrieval": a["effective_evaluation_retrieval"]}
        for g, a in report["session_analysis"].items()}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
