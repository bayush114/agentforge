// Minimal binding for the pinned llama.cpp ABI, single model per sandbox process.
#include "llama.h"
#include <algorithm>
#include <cstdint>

namespace {
llama_model *model;
llama_context *ctx;
const llama_vocab *vocab;
llama_sampler *sampler;
llama_batch_ext *batch;
int position;
#ifndef FORGE_PREFILL_BATCH
#define FORGE_PREFILL_BATCH 128
#endif
constexpr int batch_size = FORGE_PREFILL_BATCH;
using PhaseCallback = void (*)(const char *);
PhaseCallback phase_callback;
void phase(const char *name) { if (phase_callback) phase_callback(name); }
}

extern "C" {
void forge_phase_hook(PhaseCallback hook) { phase_callback = hook; }
void forge_close() {
    if (sampler) llama_sampler_free(sampler);
    if (batch) llama_batch_ext_free(batch);
    if (ctx) llama_free(ctx);
    if (model) llama_model_free(model);
    sampler = nullptr;
    batch = nullptr;
    ctx = nullptr;
    model = nullptr;
    llama_backend_free();
}

int forge_load(const char *path, int cache_bits, int cpu_experts, int capacity) {
    if ((cache_bits != 8 && cache_bits != 16) || model || capacity < 512 || capacity > 12288) return 1;
    phase("backend");
    llama_backend_init();
    auto opts = llama_model_default_params();
#ifdef FORGE_GPU_LAYERS
    opts.n_gpu_layers = FORGE_GPU_LAYERS;
#else
    opts.n_gpu_layers = -1;
#endif
    opts.load_mode = LLAMA_LOAD_MODE_MMAP;
    opts.use_extra_bufts = false;
    static const llama_model_tensor_buft_override rules[] = {
        {"\\.ffn_.*_exps\\.", ggml_backend_cpu_buffer_type()}, {nullptr, nullptr}
    };
    if (cpu_experts) opts.tensor_buft_overrides = rules;
    phase("weights");
    model = llama_model_load_from_file(path, opts);
    if (!model) return 2;
    vocab = llama_model_get_vocab(model);
    auto config = llama_context_default_params();
    config.n_ctx = capacity;
    if (cache_bits == 8) {
        config.type_k = GGML_TYPE_Q8_0;
        config.type_v = GGML_TYPE_Q8_0;
    }
    config.n_batch = config.n_ubatch = batch_size;
    config.n_threads = config.n_threads_batch = 4;
    config.flash_attn_type = LLAMA_FLASH_ATTN_TYPE_ENABLED;
    phase("context");
    ctx = llama_init_from_model(model, config);
    if (!ctx) return 3;
    batch = llama_batch_ext_init(ctx);
    sampler = llama_sampler_init_greedy();
    return !batch || !sampler ? 4 : 0;
}

const char *forge_template() {
    return llama_model_chat_template(model, nullptr);
}

int forge_tokenize(const char *s, int n, int32_t *tokens, int cap) {
    return llama_tokenize(vocab, s, n, tokens, cap, false, true);
}

int forge_step(int32_t *tokens, int n, int reset, int32_t *next, char *piece, int size) {
    if (reset) {
        phase("prefill");
        llama_memory_clear(llama_get_memory(ctx), true);
        llama_sampler_reset(sampler);
        position = 0;
    }
    if (n <= 0 || n > int(llama_n_ctx(ctx)) - position) return -1;
    for (int start = 0; start < n; start += batch_size) {
        llama_batch_ext_clear(batch);
        const int end = std::min(n, start + batch_size);
        for (int i = start; i < end; ++i) {
            int j = llama_batch_ext_add_token(batch, 0, tokens[i]);
            if (j < 0 || !llama_batch_ext_set_pos(batch, j, &position)
                || !llama_batch_ext_set_output_logits(batch, j, i == end - 1)) return -2;
            ++position;
        }
        if (llama_process(ctx, LLAMA_PROCESS_TYPE_DECODE, batch)) return -3;
        if (reset) phase("prefill_progress");
    }
    *next = llama_sampler_sample(sampler, ctx, -1);
    if (llama_vocab_is_eog(vocab, *next)) return 0;
    int len = llama_token_to_piece(vocab, *next, piece, size, 0, true);
    return len > 0 ? len : -4;
}
}
