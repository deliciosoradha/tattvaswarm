# Adapter weights are not stored in git

`adapter_model.safetensors` files are intentionally **not** committed:

- `physics_check` alone is 109 MB, over GitHub's 100 MB hard reject for regular
  blobs, and the account's Git LFS budget is exhausted.
- The canonical copy already lives on the remote drive, recorded per adapter in
  `../lora_manifest.json` (`drive_path`, `drive_md5`, `adapter_bytes`,
  `availability`).

To materialize the weights locally:

```bash
# Example for gate_fast; repeat per adapter using its manifest drive_path.
rclone copy \
  "destino5tb:Tattvaswarm-ShivaWonder-Lab/adapters2/gate_fast/adapter_model.safetensors" \
  glimmer_lora/adapters/gate_fast/ --progress
md5sum glimmer_lora/adapters/gate_fast/adapter_model.safetensors
# Compare against the manifest's drive_md5 before running inference.
```

Configs, tokenizers, chat templates and the registry stay in regular git.
Never commit fabricated or placeholder weights: the manifest's honesty policy
requires fail-closed status tags (`REMOTE_DRIVE_VERIFIED`, etc.).
