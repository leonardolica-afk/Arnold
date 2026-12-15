# L1: Laya Technical Inspection & Setup Plan

## 1. Technical Inspection

### Runtime Requirements
- **Python**: 3.10 or newer (Environment: 3.14.7).
- **Dependencies**: 
  - `torch >= 2.14` (Current environment lacks torch; will require installation in L2).
  - `transformers >= 5.x`.
  - `huggingface_hub >= 1.x`.
- **Platform**: Windows 11 Pro (x64) is supported.
- **CPU Feasibility**: 
  - Machine: Intel Core i5-12400 (Gen 12) with 32GB RAM.
  - Laya (150M-421M) is highly feasible for CPU inference. 
  - README identifies specific CPU optimizations: packed decision-head projections and SDPA with selective outputs.

### Selected Checkpoint Candidate
- **Identifier**: `convaiinnovations/laya-typed-decisions`
- **Rationale**: This checkpoint is specifically fine-tuned for "typed decisions" (choice, score, yes/no), which directly aligns with Arnold's B7 reasoning proposals and B9 task runner validation logic. It offers the best accuracy/latency trade-off (421M params) for structured browser actions.
- **License**: Apache-2.0.
- **Revision**: `main` (current stable).
- **Required Files**:
  - `model.safetensors` (~843 MB)
  - `rl_agent_config.json`
  - `config.json`
  - Tokenizer files (`tokenizer_config.json`, etc.)
- **Input Format**: JSON-structured "questions" dictionary defining `type` (choice, score, noul), `instructions`, and `criteria`.

### Serving & Interface
- **Interface**: `laya.Agent` (Python SDK) for direct integration or `laya[serve]` for HTTP.
- **Mechanism**: Non-autoregressive single forward pass. Does not use GGUF or llama.cpp.

## 2. Setup Plan (L2)

### Installation Approach
1. **Environment Preparation**:
   - Ensure `.venv` is active and upgraded to support 2026-era dependencies.
   - Install base package: `pip install laya[onnx,serve]`.
2. **Model Registration**:
   - Use `laya.Agent("convaiinnovations/laya-typed-decisions")` to trigger initial download and registration in the local `HF_HUB_CACHE`.
3. **Integration Boundary**:
   - Create `src/arnold/decision/laya_adapter.py`.
   - Implement `LayaDecisionModel` class following the Arnold `DecisionModel` interface.
   - Configure independent state/settings to avoid interference with the Chat router.

## 3. Compatibility & Blockers
- **Python 3.14**: Laya 0.3.7+ explicitly fixed a model-construction crash on Windows + Python 3.14. Current environment (3.14.7) should be compatible.
- **Missing Torch**: The current `.venv` lacks `torch` and `transformers`. These must be installed as part of the implementation (L2), which may require substantial disk space (~2-4GB).
- **Internet Access**: Initial model download requires connectivity to Hugging Face.

## 4. Status Checkpoint
- **State**: Technical inspection complete. 
- **Recommendation**: Proceed to L2 implementation using the `typed-decisions` checkpoint.
