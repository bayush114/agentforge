# Compare larger models on a budget

Prices checked December 26, 2026. These are public USD list rates and planning estimates. Confirm the model, region, available capacity and actual price before authorizing a run.

| Host | VRAM | Rate | 2 hours | 4 hours |
|---|---:|---:|---:|---:|
| Lambda A6000 | 48 GB | $1.09/hr | $2.18 | $4.36 |
| Lambda A100 PCIe | 40 GB | $1.99/hr | $3.98 | $7.96 |
| Runpod Secure H100 PCIe | 80 GB | $2.89/hr | $5.78 | $11.56 |
| Lambda H100 PCIe | 80 GB | $3.79/hr | $7.58 | $15.16 |

[Lambda instance pricing](https://lambda.com/pricing) · [Runpod GPU pricing](https://www.runpod.io/pricing)

Two to four hours is an allocation for setup, model download, one pass per configuration and cleanup. It is not a measured inference runtime. The first rental should aim to answer one question about capability, such as whether a stronger 27–35B model at a less aggressive quantization improves the open-ended score enough to justify GPU time. Start by checking the exact weight size, context cache, runtime overhead and expected concurrency. A 48 GB instance offers a useful first tier for many 27–35B quantized models. An 80 GB tier adds room for higher precision or larger models. Weight size alone does not establish fit. Record the model revision, file digest, quantization, context, reasoning setting, GPU and runtime build before collecting outputs.

For a short Runpod comparison, 100 GB of running local volume storage at $0.10/GB-month adds roughly $0.06 for four hours if prorated over a 730-hour month. A retained 100 GB network volume at $0.07/GB-month is $7 per month. Keep download and setup within the allocated time and include tax, egress or extra storage if applicable. A reasonable initial estimate is **$3–$6 for 48 GB** or **$7–$17 for 80 GB** for this scope, with no persistent disk. [Runpod storage pricing](https://docs.runpod.io/pods/storage/types)

## Independent Claude comparison

Anthropic lists Claude Sonnet 5.6 at $2 per million input tokens and $10 per million output tokens. Opus 5.6 is $4 and $20. For 12 cases at an illustrative 2,000 input and 1,536 billed output tokens each, estimate **$0.23 Sonnet** and **$0.47 Opus** per pass. Actual output, thinking usage, selected model, taxes and account terms determine the bill. Set explicit effort and output settings and record the returned model and usage. [Anthropic model and pricing announcement](https://www.anthropic.com/claude-opus-5-6-and-sonnet-5-6) · [Messages API](https://platform.claude.com/docs/en/api/messages/create)

Use the same exported messages for separate model runs. An independent operator should get prompts only and a separate reviewer should score anonymized responses using a frozen rubric. Start a fresh request for every case. Record truncation and unavailable cases. Treat a chat-product comparison as a separate configuration when model IDs, prompts or limits cannot be locked. Use a new sealed set for claims about generalization, since this repository publishes the current one.

## Run boundary

The public harness exports messages, can call an explicitly started loopback server, and can ingest already-collected visible responses from an independent operator. Only send the synthetic dataset to another machine. Use a dedicated ephemeral instance, no private project checkout, no bind mount of a home directory, and no endpoint exposed to the public internet. Download pinned weights, track GPU memory and total billed time, collect synthetic predictions, then terminate the instance and remove any separately billed storage. No instances were rented and no paid provider endpoints were called in this phase. [Benchmark commands](../benchmarks/practical/README.md)
