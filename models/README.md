# Models directory

This directory is intentionally empty in the POLO v1.0.0 Render package.

POLO does not include model weights. Its optional Deep Brain uses a separately
installed Ollama service. The default model tag is `qwen3.5:4b`, but the model
must be installed and reachable from the machine running Ollama. Configure the
endpoint with `OLLAMA_URL`, set the exact installed tag with `POLO_MODEL`, and
set `POLO_DEEP_BRAIN_ENABLED=true` only after that service is reachable.

Model weights are not copied into this repository because they are large,
runtime-specific artifacts and may have separate distribution terms. Do not
put API keys, credentials, or private model access tokens in this directory.
