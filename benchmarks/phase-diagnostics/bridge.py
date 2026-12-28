"""Add phase receipts to an isolated build of the pinned native bridge."""

import argparse
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def instrument(source, dense_gpu_layers=28):
    if dense_gpu_layers not in (28, 44):
        raise ValueError("Only the two measured dense GPU placements are supported")
    edits = (
        ("int position;", """int position;
using PhaseCallback = void (*)(const char *);
PhaseCallback phase_callback;
void phase(const char *name) { if (phase_callback) phase_callback(name); }"""),
        ('extern "C" {', """extern "C" {
void forge_phase_hook(PhaseCallback callback) {
    phase_callback = callback;
}
int forge_marker(const char *text, int size) {
    llama_token tokens[8];
    if (llama_tokenize(vocab, text, size, tokens, 8, false, true) != 1) return 0;
    return llama_vocab_is_eog(vocab, tokens[0]) ? 2 : 1;
}"""),
        ("    llama_backend_init();", """    phase("backend_start");
    llama_backend_init();
    phase("backend_done");"""),
        (
            "    opts.n_gpu_layers = -1;",
            f"    opts.n_gpu_layers = cpu_experts ? 24 : {dense_gpu_layers};",
        ),
        ("    model = llama_model_load_from_file(path, opts);", """    phase("weights_start");
    model = llama_model_load_from_file(path, opts);
    phase("weights_done");"""),
        ("    ctx = llama_init_from_model(model, config);", """    phase("context_start");
    ctx = llama_init_from_model(model, config);
    phase("context_done");"""),
        ("    if (reset) {", """    if (reset) {
        phase("prefill_start");"""),
        ("        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) return -3;", """        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) return -3;
        if (reset) phase("prefill_batch");"""),
        ("    *next = llama_sampler_sample(sampler, ctx, -1);", """    if (reset) phase("prefill_done");
    *next = llama_sampler_sample(sampler, ctx, -1);"""),
    )
    for before, after in edits:
        if source.count(before) != 1:
            raise ValueError("The native source no longer matches the pinned bridge")
        source = source.replace(before, after)
    return source


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("output", type=Path)
    cli.add_argument("--dense-gpu-layers", type=int, choices=(28, 44), default=28)
    opts = cli.parse_args()
    os.umask(0o077)
    source = (ROOT / "pilot/inference.cpp").read_text()
    with opts.output.open("x") as out:
        out.write(instrument(source, opts.dense_gpu_layers))


if __name__ == "__main__":
    main()
