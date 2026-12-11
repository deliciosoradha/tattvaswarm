# Formulario Cerebral Valley — campos pre-llenados (SUBMIT-02)

**Proyecto:** Shiva-Muse: Verifiable Multimodal Agent Router for Exascale GPU Physics
**Track:** Push the Frontier
**Modelos Meta usados:** Muse Spark, meta-models/muse-spark-open-1026
(Muse Spark Open), Muse Glimmer, SAM 3.1, Muse Voice Transcribe,
Muse Wonder, Muse Image, Muse Code.

## What did you build during the Hackathon? (Oct 27 – Nov 4, New Work Only)

Durante el hackathon construimos desde cero el paquete
`meta_hackathon_2026/`: (1) el orquestador combinatorio determinista
**Shiva-Muse Router**, que estratifica agentes por paridad de Hamming
sobre hipercubos bipartitos Q_n y enruta entre Muse Spark (API de Meta,
con ledger) y el modelo open-weight `meta-models/muse-spark-open-1026`
+ Muse Glimmer (Baseten, $0); (2) el inyector geométrico
**SAM 3.1 Physics Boundary Injector**, que segmenta frentes de choque e
inyecta máscaras de contorno en memoria GPU; (3) el arnés de agentes
verificables (Agents 102) con certificados SHA-256 encadenados por paso
que bloquea condiciones que violan estabilidad CFL o divergencia cero
antes de ejecutar; (4) un cortafuegos presupuestal con hard cap de
$100.00 USD activos y $50.00 USD de reserva intocable sobre los $150 de
créditos, con desborde automático a open-weights; y (5) el paper formal
de verificación compilado con Tectonic
(`paper_shiva_muse_verification.pdf`) con la tabla de deslinde
New Work Only frente a la infraestructura base preexistente
(kernels Triton SM120, 6 DOIs Zenodo previos).

## Links
- Repo: `https://github.com/deliciosoradha/tattvaswarm` (branch `hackathon-submit` — ejecutar `./push_to_github.sh` tras cambios locales de `glimmer_lora`)
- Video demo ≤3:00: `[USER_INPUT_NEEDED: grabar según DEMO_SCRIPT.md y pegar URL tras META-05]`
- Paper: `meta_hackathon_2026/paper_shiva_muse_verification.pdf`

## Estado de verificación (honesto, para notas internas — no enviar)
- Tests Python (`pytest -v tests/` en venv `r3-tools`): suite extendida con `test_lora_integration.py` (incluye `gate_fast`, `physics_check`, `router_child`, `deli333777/shiva-lora-v0`, `radhikatmosphere-oracle-lora-unsloth`, `axiom-qwen-lora-nasta`, `psique_tattva` estrictamente fail-closed).
- Inferencia en vivo contra Baseten/Meta: `[USER_INPUT_NEEDED: añadir META_API_KEY / BASETEN_API_KEY por env para obtener request_id real; sin request_id reales NO reclamar premio Open Weights]`.
- Ledger: hard cap `$100.00` activos / `$50.00` reserva implementado y probado por test en Python y Rust (`jayah-core`).
