# Running on SAP's generative AI hub (not tested)

> **Not tested.** This page was written on 2026-12-28 from the public documentation of LiteLLM and SAP. The project
> has only been run with local models in LM Studio; nobody has run it against an SAP AI Core account.

The app talks to its model in one way: OpenAI-style chat completions at `LLM_BASE_URL`, from two places
([copilot/llm.py](../copilot/llm.py) for answers, [copilot/decide/core.py](../copilot/decide/core.py) for the decision
gates). A gateway that speaks the same protocol therefore needs settings, not code.

## With a LiteLLM proxy

LiteLLM reaches the hub through SAP AI Core's orchestration service (provider route `sap/`). `litellm-config.yaml`:

```yaml
model_list:
  - model_name: hub-model                          # the name the app uses
    litellm_params:
      model: sap/anthropic--claude-4.5-sonnet      # any chat model your resource group may use
general_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```

```bash
# From the AI Core service key in the BTP cockpit; keep it in a vault or the shell, not in a file of this repo.
export AICORE_SERVICE_KEY='{"clientid": "...", "clientsecret": "...", "url": "...", "serviceurls": {"AI_API_URL": "..."}}'
export AICORE_RESOURCE_GROUP=default
export LITELLM_MASTER_KEY=sk-...
litellm --config litellm-config.yaml --host 127.0.0.1 --port 4000
```

Settings of the app (`.env`):

```
LLM_BASE_URL=http://127.0.0.1:4000/v1
LLM_MODEL=hub-model
LLM_API_KEY=<the value of LITELLM_MASTER_KEY>
LLM_REASONING_EFFORT=
```

## With SAP's own SDK

`sap-ai-sdk-gen` (SAP Cloud SDK for AI, Python) has a client with the OpenAI interface in
`gen_ai_hub.proxy.native.openai`. It would replace the client in `copilot/llm.py` (`_client()`); the decision gates
make their own HTTP request and would need the same change. The proxy above needs neither, so it is the first choice.

## Check before relying on it

| What | Why |
|---|---|
| JSON schema output (`response_format`) on the chosen model | Every structured answer uses it. An answer that is not JSON is an error in the chat, not a wrong ticket. |
| Token probabilities (`logprobs`, `top_logprobs`) | The gates read them, and not every hosted model returns them. Without them a typed approval creates no ticket (the buttons on the card still work) and the route check has no opinion. |
| Calibration | The fitted temperatures belong to the two local models. A new model needs `python -m copilot.decide.cli collect` and `calibrate`; until then stricter thresholds apply. |
| The evals (`python evals/run_evals.py`) | The published results are for the two local models only. |
| Data protection | Invoices and questions then leave the machine; with LM Studio they do not. |

## Sources

- LiteLLM, SAP Generative AI Hub: <https://docs.litellm.ai/docs/providers/sap>
- SAP Cloud SDK for AI (Python): <https://help.sap.com/doc/generative-ai-hub-sdk/CLOUD/en-US/_reference/README_sphynx.html>
