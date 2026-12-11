"""Unit tests for Glimmer & HuggingFace LoRA integration in Shiva-Muse."""
import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "meta_hackathon_2026"))

from glimmer_lora.lora_registry import (
    build_sft_dpo_dataset_record,
    check_training_budget,
    get_lora_catalog,
    load_lora_roles_yaml,
    select_lora_adapter,
)
from shiva_muse_router import ShivaMuseRouter
from verifiable_agent_harness import taylor_green, verify_rollout


def test_yaml_and_catalog_honest_statuses():
    yaml_cfg = load_lora_roles_yaml()
    assert yaml_cfg["base_model"] == "meta-models/muse-spark-open-1026"
    assert yaml_cfg["method"] == "peft-lora"
    assert yaml_cfg["roles"]["physics_check"]["rank"] == 16
    assert yaml_cfg["guardrail"]["meta_spend_cap_usd"] == 100
    assert yaml_cfg["guardrail"]["reserve_usd"] == 50

    cat = get_lora_catalog()
    by_id = cat["by_id"]
    assert len(cat["adapters"]) == 7
    assert by_id["gate_fast"]["availability"] == "REMOTE_DRIVE_VERIFIED"
    assert by_id["gate_fast"]["drive_md5"] == "b663c5118bc94957cdbfba439bc9341d"
    assert by_id["gate_fast"]["adapter_bytes"] == 39282440
    assert by_id["shiva_lora_v0"]["availability"] == "REMOTE_HF_PRIVATE"
    assert by_id["shiva_lora_v0"]["hf_repo"] == "deli333777/shiva-lora-v0"
    assert by_id["radhikatmosphere_oracle_lora_unsloth"]["use_as_reasoning_backbone"] is False
    assert by_id["axiom_qwen_lora_nasta"]["availability"] == "REMOTE_HF_PRIVATE_UNINSPECTED"
    assert by_id["psique_tattva"]["availability"] == "MISSING_GITHUB_BLOB"
    verified_local = {"gate_fast", "physics_check", "router_child"}
    assert all(a["local_weights_present"] for a in cat["adapters"] if a["id"] in verified_local)
    assert all(not a["local_weights_present"] for a in cat["adapters"] if a["id"] not in verified_local)


def test_deterministic_lora_routing_and_ashta_veto():
    sel_phys = select_lora_adapter(modality="vision", domain="cfd")
    assert sel_phys["adapter_id"] == "physics_check"
    assert sel_phys["execution_mode"] == "LOCAL_ADAPTER_READY"
    assert sel_phys["local_weights_present"] is True

    sel_sec = select_lora_adapter(modality="reasoning", domain="security")
    assert sel_sec["adapter_id"] == "shiva_lora_v0"
    assert sel_sec["hf_repo"] == "deli333777/shiva-lora-v0"

    sel_swarm = select_lora_adapter(modality="swarm")
    assert sel_swarm["adapter_id"] == "router_child"

    sel_veto = select_lora_adapter(modality="reasoning", domain="security", ashta_verdict="veto")
    assert sel_veto["vetoed_by_ashta"] is True
    assert sel_veto["execution_mode"] == "VETOED_NO_ADAPTER"


def test_sft_dpo_dataset_curation_scrubs_secrets_and_blocks_vetos():
    bad_trace = {
        "question": "q",
        "answer": "optimistic claim without evidence",
        "claims": [{"text": "no evidence", "evidence": ""}],
    }
    res_bad = build_sft_dpo_dataset_record(bad_trace)
    assert res_bad["status"] == "REJECTED_BY_ASHTA"
    assert res_bad["record"] is None

    res_syn = build_sft_dpo_dataset_record({"synthetic": True, "question": "q"})
    assert res_syn["status"] == "VETO_SYNTHETIC"

    u0, v0 = taylor_green(16)
    ok_harness = verify_rollout("m", {"t": 1}, u0, v0, u0.copy(), v0.copy(), dt=0.001, dx=0.19)
    good_trace = {
        "question": "Does Navier-Stokes solver obey CFL with api_key=sk-1234567890abcdef?",
        "answer": "Yes, CFL <= 1.0 and max_div <= 1e-6 under uniform grid; limit: finite dt.",
        "claims": [
            {"text": "div(u)=0", "evidence": "verify_rollout PASS"},
            {"text": "CFL within bound", "evidence": "cfl_number=0.5"},
        ],
        "assumptions": ["uniform grid"],
        "alternatives": ["explicit", "implicit"],
        "falsifiable_by": "max_div > 1e-6",
        "uncertainty": 0.05,
        "invariants": {"cfl": 0.5, "max_div": 1e-9},
        "rejected_answer": "Always stable without checking CFL.",
    }
    res_ok = build_sft_dpo_dataset_record(good_trace, harness_result=ok_harness, domain="physics")
    assert res_ok["status"] == "ACCEPTED_FOR_CURATION"
    rec = res_ok["record"]
    assert rec is not None
    assert rec["format"] == "dpo"
    assert rec["adapter_id"] == "physics_check"
    assert rec["training_status"] == "CURATED_NOT_TRAINED"
    assert "sk-1234567890abcdef" not in rec["prompt"]
    assert "[REDACTED]" in rec["prompt"]


def test_router_attaches_lora_and_respects_budget_cap():
    with tempfile.TemporaryDirectory() as td:
        router = ShivaMuseRouter(ledger_path=os.path.join(td, "ledger.json"))
        res = router.dispatch_agent_task(2, "Check CFD invariants", modality="vision", domain="cfd")
        assert res["lora_adapter"]["adapter_id"] == "physics_check"
        assert res["lora_adapter"]["local_weights_present"] is True

        speculative = {
            "question": "Check security?",
            "answer": "Looks fine",
            "claims": [{"text": "none", "evidence": ""}],
        }
        vetoed = router.gated_dispatch(0, speculative, modality="reasoning", domain="security")
        assert vetoed["status"] == "VETOED_BY_ASHTA"
        assert vetoed["lora_adapter"]["execution_mode"] == "VETOED_NO_ADAPTER"

        b_over = check_training_budget(estimated_api_cost_usd=60.0, current_spend_usd=50.0)
        assert b_over["allowed"] is False
        assert b_over["untouched_reserve_usd"] == 50.0
