#!/usr/bin/env python3
"""
Glimmer & Hugging Face LoRA Registry + Fail-Closed SFT/DPO Dataset Builder.

Integrates all project LoRA adapters/specs into Shiva-Muse without pretending
remote or un-trained weights are loaded on disk:
  - Local specs in `glimmer_lora/lora_roles.yaml`: `gate_fast`, `physics_check`, `router_child`
  - Remote HF private/template assets: `deli333777/shiva-lora-v0`,
    `deli333777/radhikatmosphere-oracle-lora-unsloth` (template only),
    `deli333777/axiom-qwen-lora-nasta` (uninspected private)
  - Missing GitHub blob placeholder: `psique_tattva` (`work/lora-serve`)

Every LoRA selection and SFT/DPO dataset record is gated by Ashta-Gate,
scrubbed via `rtk_shim.redact`, and bounded by the $100 active / $50 reserve guardrail.
"""
from __future__ import annotations

import hashlib
import json
import os
import pathlib
import re
import sys
from typing import Any, Dict, List, Optional

_HERE = pathlib.Path(__file__).resolve().parent
_REPO_ROOT = _HERE.parent
_META_DIR = _REPO_ROOT / "meta_hackathon_2026"
_BOUNTY_SHIELD_DIR = pathlib.Path("/home/deli/bounty_shield")
if str(_META_DIR) not in sys.path:
    sys.path.insert(0, str(_META_DIR))

from rtk_shim import redact as rtk_redact  # noqa: E402


def _evaluate_ashta_portable(trace: Dict[str, Any]) -> Dict[str, Any]:
    """Use `meta_hackathon_2026.ashta_gate.evaluate`, falling back cleanly if numpy is absent."""
    try:
        from ashta_gate import evaluate as ashta_evaluate  # type: ignore

        return ashta_evaluate(trace)
    except ModuleNotFoundError:
        if str(_BOUNTY_SHIELD_DIR) not in sys.path:
            sys.path.insert(0, str(_BOUNTY_SHIELD_DIR))
        from ashta_anti_na_gate import evaluate_ashta  # type: ignore

        return evaluate_ashta(trace)

DEFAULT_ROLES_YAML = _HERE / "lora_roles.yaml"
DEFAULT_MANIFEST_JSON = _HERE / "lora_manifest.json"

DEFAULT_TOTAL_GRANTED_USD = 150.0
DEFAULT_SPEND_CAP_USD = 100.0
DEFAULT_RESERVE_USD = 50.0


def _strip_yaml_comment(line: str) -> str:
    in_quote: Optional[str] = None
    out: List[str] = []
    for ch in line:
        if ch in ("'", '"'):
            if in_quote == ch:
                in_quote = None
            elif in_quote is None:
                in_quote = ch
        elif ch == "#" and in_quote is None:
            break
        out.append(ch)
    return "".join(out).rstrip()


def _parse_scalar(val: str) -> Any:
    s = val.strip()
    if s in ("true", "True"):
        return True
    if s in ("false", "False"):
        return False
    if s in ("null", "None", "~"):
        return None
    if (s.startswith('"') and s.endswith('"')) or (s.startswith("'") and s.endswith("'")):
        return s[1:-1]
    if s.startswith("[") and s.endswith("]"):
        inner = s[1:-1].strip()
        if not inner:
            return []
        return [_parse_scalar(item) for item in inner.split(",")]
    if re.fullmatch(r"-?\d+", s):
        return int(s)
    if re.fullmatch(r"-?\d+\.\d+", s):
        return float(s)
    return s


def _parse_inline_map(text: str) -> Dict[str, Any]:
    inner = text.strip()
    if not (inner.startswith("{") and inner.endswith("}")):
        raise ValueError(f"Expected inline YAML map, got: {text!r}")
    body = inner[1:-1].strip()
    items: Dict[str, Any] = {}
    if not body:
        return items
    parts: List[str] = []
    buf: List[str] = []
    depth = 0
    quote: Optional[str] = None
    for ch in body:
        if ch in ("'", '"'):
            quote = None if quote == ch else (ch if quote is None else quote)
        elif quote is None:
            if ch in ("[", "{"):
                depth += 1
            elif ch in ("]", "}"):
                depth = max(0, depth - 1)
            elif ch == "," and depth == 0:
                parts.append("".join(buf).strip())
                buf = []
                continue
        buf.append(ch)
    if buf:
        parts.append("".join(buf).strip())
    for part in parts:
        if ":" not in part:
            continue
        k, v = part.split(":", 1)
        items[k.strip()] = _parse_scalar(v)
    return items


def load_lora_roles_yaml(yaml_path: Optional[pathlib.Path | str] = None) -> Dict[str, Any]:
    """
    Parse `glimmer_lora/lora_roles.yaml` without requiring external PyYAML.
    Preserves top-level keys (`base_model`, `method`, `roles`, `training`, `guardrail`).
    """
    path = pathlib.Path(yaml_path) if yaml_path else DEFAULT_ROLES_YAML
    if not path.exists():
        raise FileNotFoundError(f"LoRA roles YAML not found: {path}")

    parsed: Dict[str, Any] = {"roles": {}, "training": {}, "guardrail": {}}
    current_section: Optional[str] = None
    for raw_line in path.read_text(encoding="utf-8").splitlines():
        line = _strip_yaml_comment(raw_line)
        if not line.strip():
            continue
        indent = len(line) - len(line.lstrip(" "))
        stripped = line.strip()
        if ":" not in stripped:
            continue
        key, rest = stripped.split(":", 1)
        key = key.strip()
        rest = rest.strip()
        if indent == 0:
            if not rest:
                parsed.setdefault(key, {})
                current_section = key
            elif rest.startswith("{"):
                parsed[key] = _parse_inline_map(rest)
                current_section = None
            else:
                parsed[key] = _parse_scalar(rest)
                current_section = None
        elif current_section:
            section = parsed.setdefault(current_section, {})
            if rest.startswith("{"):
                section[key] = _parse_inline_map(rest)
            else:
                section[key] = _parse_scalar(rest)
    return parsed


def _load_manifest_adapters(manifest_path: Optional[pathlib.Path | str] = None) -> List[Dict[str, Any]]:
    path = pathlib.Path(manifest_path) if manifest_path else DEFAULT_MANIFEST_JSON
    data = json.loads(path.read_text(encoding="utf-8"))
    return list(data.get("adapters", []))


LORA_ADAPTER_CATALOG: List[Dict[str, Any]] = _load_manifest_adapters()


def get_lora_catalog(
    yaml_path: Optional[pathlib.Path | str] = None,
    manifest_path: Optional[pathlib.Path | str] = None,
) -> Dict[str, Any]:
    """
    Merge `glimmer_lora/lora_roles.yaml` and `glimmer_lora/lora_manifest.json`
    into a unified fail-closed LoRA inventory.
    """
    yaml_spec = load_lora_roles_yaml(yaml_path)
    adapters = _load_manifest_adapters(manifest_path)
    yaml_roles = yaml_spec.get("roles", {})
    by_id: Dict[str, Dict[str, Any]] = {}
    for entry in adapters:
        item = dict(entry)
        role = item.get("role")
        if role in yaml_roles:
            y = yaml_roles[role]
            item["base_model"] = yaml_spec.get("base_model", item.get("base_model"))
            item["method"] = yaml_spec.get("method", item.get("method"))
            item["rank"] = y.get("rank", item.get("rank"))
            item["alpha"] = y.get("alpha", item.get("alpha"))
            item["target_modules"] = y.get("target", item.get("target_modules", []))
            item["task"] = y.get("task", item.get("task"))
            item["yaml_verified"] = True
        else:
            item["yaml_verified"] = False
        by_id[item["id"]] = item

    guardrail = dict(yaml_spec.get("guardrail", {}))
    guardrail.setdefault("meta_spend_cap_usd", DEFAULT_SPEND_CAP_USD)
    guardrail.setdefault("reserve_usd", DEFAULT_RESERVE_USD)
    guardrail.setdefault("total_granted_usd", DEFAULT_TOTAL_GRANTED_USD)

    return {
        "base_model": yaml_spec.get("base_model"),
        "method": yaml_spec.get("method"),
        "training": yaml_spec.get("training", {}),
        "guardrail": guardrail,
        "adapters": list(by_id.values()),
        "by_id": by_id,
    }


def check_training_budget(
    estimated_api_cost_usd: float,
    current_spend_usd: float = 0.0,
    ledger_cap: float = DEFAULT_SPEND_CAP_USD,
    reserve: float = DEFAULT_RESERVE_USD,
) -> Dict[str, Any]:
    """Fail closed if API training/eval cost would touch the $50 reserve floor."""
    if estimated_api_cost_usd < 0 or current_spend_usd < 0:
        raise ValueError("Budget values must be non-negative.")
    projected = round(current_spend_usd + estimated_api_cost_usd, 6)
    allowed = projected <= ledger_cap
    return {
        "allowed": allowed,
        "projected_spend_usd": projected,
        "hard_spend_cap_usd": ledger_cap,
        "untouched_reserve_usd": reserve,
        "overflow_mode": None if allowed else "LOCAL_OR_BASETEN_OPEN_WEIGHTS_ZERO_META_COST",
    }


def select_lora_adapter(
    modality: str = "reasoning",
    domain: str = "general",
    role_override: Optional[str] = None,
    ashta_verdict: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Deterministically select the target LoRA adapter metadata for a task.
    Never fabricates loaded safetensors weights: always reports real availability.
    """
    catalog = get_lora_catalog()
    by_id = catalog["by_id"]

    if role_override and role_override in by_id:
        chosen = dict(by_id[role_override])
        reason = f"explicit_role:{role_override}"
    elif role_override:
        raise ValueError(f"Unknown LoRA role_override: {role_override!r}")
    else:
        dom = (domain or "general").strip().lower()
        mod = (modality or "reasoning").strip().lower()
        if dom in ("security", "cybersec", "bounty", "defi_audit", "moa"):
            chosen = dict(by_id["shiva_lora_v0"])
            reason = f"domain:{dom}->deli333777/shiva-lora-v0"
        elif dom in ("physics", "cfd", "pde", "taylor_green", "earth2") or mod in ("vision", "creative"):
            chosen = dict(by_id["physics_check"])
            reason = f"modality_or_domain:({mod},{dom})->physics_check"
        elif dom in ("swarm", "meru", "router") or mod == "swarm":
            chosen = dict(by_id["router_child"])
            reason = f"modality_or_domain:({mod},{dom})->router_child"
        else:
            chosen = dict(by_id["gate_fast"])
            reason = f"default_fast_gate:({mod},{dom})->gate_fast"

    vetoed = ashta_verdict is not None and ashta_verdict != "pass"
    execution_mode = "VETOED_NO_ADAPTER" if vetoed else (
        "SPEC_ONLY_METADATA_ATTACHED"
        if not chosen.get("local_weights_present")
        else "LOCAL_ADAPTER_READY"
    )

    spec_payload = json.dumps(
        {
            "id": chosen["id"],
            "base_model": chosen["base_model"],
            "hf_repo": chosen.get("hf_repo"),
            "rank": chosen.get("rank"),
            "alpha": chosen.get("alpha"),
            "availability": chosen["availability"],
        },
        sort_keys=True,
    )

    return {
        "adapter_id": chosen["id"],
        "role": chosen["role"],
        "hf_repo": chosen.get("hf_repo"),
        "base_model": chosen["base_model"],
        "method": chosen["method"],
        "rank": chosen["rank"],
        "alpha": chosen["alpha"],
        "target_modules": chosen["target_modules"],
        "availability": chosen["availability"],
        "local_weights_present": bool(chosen["local_weights_present"]),
        "use_as_reasoning_backbone": bool(chosen["use_as_reasoning_backbone"]),
        "execution_mode": execution_mode,
        "vetoed_by_ashta": vetoed,
        "selection_reason": reason,
        "next_action": chosen["next_action"],
        "guardrail": catalog["guardrail"],
        "adapter_fingerprint": hashlib.sha256(spec_payload.encode("utf-8")).hexdigest(),
    }


def _scrub_trace(trace: Dict[str, Any]) -> Dict[str, Any]:
    clean = dict(trace)
    for k in ("question", "answer", "falsifiable_by", "limits", "rejected_answer"):
        if isinstance(clean.get(k), str):
            clean[k] = rtk_redact(clean[k])
    if isinstance(clean.get("claims"), list):
        clean["claims"] = [
            {
                "text": rtk_redact(str(c.get("text", ""))),
                "evidence": rtk_redact(str(c.get("evidence", ""))),
            }
            for c in clean["claims"]
        ]
    for list_key in ("assumptions", "alternatives"):
        if isinstance(clean.get(list_key), list):
            clean[list_key] = [rtk_redact(str(item)) for item in clean[list_key]]
    return clean


def build_sft_dpo_dataset_record(
    trace: Dict[str, Any],
    harness_result: Optional[Dict[str, Any]] = None,
    domain: str = "general",
    role_override: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Gate and sanitize a trace into an SFT (or DPO if rejected_answer supplied) record.
    Rejects ungrounded/synthetic traces or failed physics harness checks.
    """
    scrubbed = _scrub_trace(trace)
    if scrubbed.get("synthetic"):
        return {
            "status": "VETO_SYNTHETIC",
            "reasons": ["synthetic_marker_present"],
            "ashta_gate": None,
            "record": None,
        }

    gate = _evaluate_ashta_portable(scrubbed)
    if gate["verdict"] != "pass":
        return {
            "status": "REJECTED_BY_ASHTA",
            "reasons": gate["reasons"],
            "ashta_gate": gate,
            "record": None,
        }

    if harness_result is not None and harness_result.get("status") != "PASS":
        return {
            "status": "REJECTED_BY_HARNESS",
            "reasons": [f"harness_status={harness_result.get('status')}"],
            "ashta_gate": gate,
            "record": None,
        }

    adapter = select_lora_adapter(
        modality="vision" if harness_result is not None else "reasoning",
        domain=domain,
        role_override=role_override,
        ashta_verdict=gate["verdict"],
    )
    record: Dict[str, Any] = {
        "format": "dpo" if scrubbed.get("rejected_answer") else "sft",
        "adapter_id": adapter["adapter_id"],
        "base_model": adapter["base_model"],
        "prompt": scrubbed.get("question", ""),
        "chosen": scrubbed.get("answer", ""),
        "claims": scrubbed.get("claims", []),
        "falsifiable_by": scrubbed.get("falsifiable_by", ""),
        "ashta_certificate": gate["certificate"],
        "ashta_weighted_mean": gate["weighted_mean"],
        "harness_certificate": harness_result.get("verification_certificate") if harness_result else None,
        "training_status": "CURATED_NOT_TRAINED",
    }
    if scrubbed.get("rejected_answer"):
        record["rejected"] = scrubbed["rejected_answer"]

    return {
        "status": "ACCEPTED_FOR_CURATION",
        "reasons": [],
        "ashta_gate": gate,
        "adapter": adapter,
        "record": record,
    }


if __name__ == "__main__":
    print(json.dumps(get_lora_catalog(), indent=2, ensure_ascii=False))
