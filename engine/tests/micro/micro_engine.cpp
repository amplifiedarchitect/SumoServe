// tests/micro/micro_engine.cpp - LFM2.5-1.2B on the processor, so the whole app can be tested on a computer with no GPU engine.
//   sumoserve-micro --serve --native <LFM2.5 .gguf> --max-context <tokens> --threads <n>
// It speaks the engines' line protocol (terminal/serve/server.py, SumoServeEngine). Never shipped.
#include <algorithm>
#include <atomic>
#include <chrono>
#include <cmath>
#include <condition_variable>
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <iostream>
#include <map>
#include <mutex>
#include <optional>
#include <queue>
#include <sstream>
#include <stdexcept>
#include <string>
#include <thread>
#include <vector>

#include <fcntl.h>
#include <sys/mman.h>
#include <sys/stat.h>
#include <unistd.h>

#include "ggml-alloc.h"
#include "ggml-backend.h"
#include "ggml-cpp.h"
#include "ggml-cpu.h"
#include "ggml.h"
#include "gguf.h"

namespace {

constexpr int CHUNK = 256;              // prompt tokens read at a time: a STOP is seen between two chunks
constexpr size_t GRAPH_NODES = 2048;
constexpr int32_t CONTROL = 3;          // a control token's kind in a GGUF word list

/// A model file, mapped read-only: the system can drop its pages whenever something else needs the memory.
class File {
public:
    explicit File(const std::string& path) {
        const int fd = open(path.c_str(), O_RDONLY);
        struct stat info {};
        if (fd < 0 || fstat(fd, &info) != 0) throw std::runtime_error("cannot open " + path);
        size = size_t(info.st_size);
        data = static_cast<char*>(mmap(nullptr, size, PROT_READ, MAP_PRIVATE, fd, 0));
        close(fd);
        if (data == MAP_FAILED) throw std::runtime_error("cannot map " + path);
    }
    ~File() { munmap(data, size); }
    File(const File&) = delete;
    File& operator=(const File&) = delete;

    char* data;
    size_t size;
};

/// Each layer is either attention (q ... values) or a short convolution (conv_in ... tail).
struct Layer {
    ggml_tensor *attn_norm, *ffn_norm, *ffn_gate, *ffn_up, *ffn_down;
    ggml_tensor *q, *k, *v, *out, *q_norm, *k_norm;
    ggml_tensor *keys, *values;                 // what it remembers: every token's K and V ...
    ggml_tensor *conv_in, *conv, *conv_out;
    ggml_tensor *tail;                          // ... or the convolution's last inputs
};

class Model {
public:
    Model(const std::string& path, int max_context, int threads) : file_(path), backend_(ggml_backend_cpu_init()) {
        ggml_backend_cpu_set_n_threads(backend_.get(), threads);
        ggml_context* tensors = nullptr;
        gguf_.reset(gguf_init_from_file(path.c_str(), {/*no_alloc=*/true, &tensors}));
        weights_.reset(tensors);
        if (!gguf_ || gguf_get_val_str(gguf_.get(), key("general.architecture")) != std::string("lfm2"))
            throw std::runtime_error(path + " is not an LFM2 model");
        map_weights();
        heads_ = int(number("lfm2.attention.head_count"));
        eps_ = gguf_get_val_f32(gguf_.get(), key("lfm2.attention.layer_norm_rms_epsilon"));
        rope_base_ = gguf_get_val_f32(gguf_.get(), key("lfm2.rope.freq_base"));
        eos = int(number("tokenizer.ggml.eos_token_id"));
        embedding_ = weight("token_embd.weight");
        final_norm_ = weight("token_embd_norm.weight");
        head_dim_ = embedding_->ne[0] / heads_;
        find_layers(max_context);
        const int64_t list = key("tokenizer.ggml.token_type");
        const auto* kind = static_cast<const int32_t*>(gguf_get_arr_data(gguf_.get(), list));
        kinds_.assign(kind, kind + gguf_get_arr_n(gguf_.get(), list));
        galloc_.reset(ggml_gallocr_new(ggml_backend_get_default_buffer_type(backend_.get())));
    }

    /// Reads `n` more tokens and returns the likeliest next one: text, or the end. Of its control tokens the model would use the
    /// two that mark a tool call in its own notation; without them it writes the call the way the chat template asks for.
    int read(const int32_t* ids, int n) {
        ggml_context_ptr ctx(ggml_init({GRAPH_NODES * ggml_tensor_overhead() + ggml_graph_overhead_custom(GRAPH_NODES, false),
                                        nullptr, /*no_alloc=*/true}));
        ctx_ = ctx.get();
        graph_ = ggml_new_graph_custom(ctx_, GRAPH_NODES, false);
        ggml_tensor* tokens = ggml_new_tensor_1d(ctx_, GGML_TYPE_I32, n);
        positions_ = ggml_new_tensor_1d(ctx_, GGML_TYPE_I32, n);
        mask_ = ggml_new_tensor_2d(ctx_, GGML_TYPE_F16, past_ + n, n);

        ggml_tensor* x = ggml_get_rows(ctx_, embedding_, tokens);
        for (const Layer& layer : layers_) {
            ggml_tensor* in = norm(x, layer.attn_norm);
            x = ggml_add(ctx_, x, layer.keys ? attention(layer, in) : convolution(layer, in));
            x = ggml_add(ctx_, x, feed_forward(layer, norm(x, layer.ffn_norm)));
        }
        x = ggml_view_2d(ctx_, x, x->ne[0], 1, x->nb[1], size_t(n - 1) * x->nb[1]);
        ggml_tensor* scores = ggml_mul_mat(ctx_, embedding_, norm(x, final_norm_));
        ggml_build_forward_expand(graph_, scores);

        if (!ggml_gallocr_alloc_graph(galloc_.get(), graph_)) throw std::runtime_error("not enough memory");
        ggml_backend_tensor_set(tokens, ids, 0, ggml_nbytes(tokens));
        set_positions_and_mask(n);
        if (ggml_backend_graph_compute(backend_.get(), graph_) != GGML_STATUS_SUCCESS) throw std::runtime_error("the engine failed");
        past_ += n;
        const float* score = ggml_get_data_f32(scores);
        int best = eos;
        for (int id = 0; id < int(kinds_.size()); ++id)
            if (score[id] > score[best] && kinds_[id] != CONTROL) best = id;
        return best;
    }

    void forget() {
        for (const Layer& l : layers_)
            if (l.tail) ggml_set_zero(l.tail);
        past_ = 0;
    }

    int eos;

private:
    int64_t key(const char* name) const {
        const int64_t id = gguf_find_key(gguf_.get(), name);
        if (id < 0) throw std::runtime_error(std::string("the model file has no ") + name);
        return id;
    }
    uint32_t number(const char* name) const { return gguf_get_val_u32(gguf_.get(), key(name)); }

    ggml_tensor* weight(const std::string& name) const {
        ggml_tensor* t = ggml_get_tensor(weights_.get(), name.c_str());
        if (!t) throw std::runtime_error("the model file has no " + name);
        return t;
    }

    void map_weights() {
        char* data = file_.data + gguf_get_data_offset(gguf_.get());
        weights_buffer_.reset(ggml_backend_cpu_buffer_from_ptr(data, size_t(file_.data + file_.size - data)));
        for (int64_t i = 0; i < gguf_get_n_tensors(gguf_.get()); ++i)
            ggml_backend_tensor_alloc(weights_buffer_.get(), weight(gguf_get_tensor_name(gguf_.get(), i)),
                                      data + gguf_get_tensor_offset(gguf_.get(), i));
    }

    void find_layers(int max_context) {
        const int64_t head_counts = key("lfm2.attention.head_count_kv");       // 0: a convolution layer
        const auto* kv_heads = static_cast<const int32_t*>(gguf_get_arr_data(gguf_.get(), head_counts));
        layers_.resize(number("lfm2.block_count"));
        memory_.reset(ggml_init({2 * layers_.size() * ggml_tensor_overhead(), nullptr, /*no_alloc=*/true}));
        for (size_t i = 0; i < layers_.size(); ++i) {
            const auto w = [&](const char* name) { return weight("blk." + std::to_string(i) + "." + name + ".weight"); };
            Layer& l = layers_[i];
            l = {};
            l.attn_norm = w("attn_norm");
            l.ffn_norm = w("ffn_norm");
            l.ffn_gate = w("ffn_gate");
            l.ffn_up = w("ffn_up");
            l.ffn_down = w("ffn_down");
            if (kv_heads[i]) {
                l.q = w("attn_q");
                l.k = w("attn_k");
                l.v = w("attn_v");
                l.out = w("attn_output");
                l.q_norm = w("attn_q_norm");
                l.k_norm = w("attn_k_norm");
                l.keys = ggml_new_tensor_3d(memory_.get(), GGML_TYPE_F16, head_dim_, kv_heads[i], max_context);
                l.values = ggml_dup_tensor(memory_.get(), l.keys);
            } else {
                l.conv_in = w("shortconv.in_proj");
                l.conv = w("shortconv.conv");
                l.conv_out = w("shortconv.out_proj");
                l.tail = ggml_new_tensor_2d(memory_.get(), GGML_TYPE_F32, l.conv->ne[0] - 1, l.conv->ne[1]);
            }
        }
        memory_buffer_.reset(ggml_backend_alloc_ctx_tensors(memory_.get(), backend_.get()));
        if (!memory_buffer_) throw std::runtime_error("not enough memory for this context");
        forget();
    }

    void set_positions_and_mask(int n) {
        std::vector<int32_t> positions(n);
        std::vector<ggml_fp16_t> mask(size_t(past_ + n) * n, ggml_fp32_to_fp16(0.0f));
        for (int i = 0; i < n; ++i) {
            positions[i] = past_ + i;
            const auto row = mask.begin() + ptrdiff_t(past_ + n) * i;
            std::fill(row + past_ + i + 1, row + past_ + n, ggml_fp32_to_fp16(-INFINITY));       // no token sees a later one
        }
        ggml_backend_tensor_set(positions_, positions.data(), 0, ggml_nbytes(positions_));
        ggml_backend_tensor_set(mask_, mask.data(), 0, ggml_nbytes(mask_));
    }

    ggml_tensor* norm(ggml_tensor* x, ggml_tensor* scale) { return ggml_mul(ctx_, ggml_rms_norm(ctx_, x, eps_), scale); }

    ggml_tensor* feed_forward(const Layer& l, ggml_tensor* x) {
        ggml_tensor* gate = ggml_silu(ctx_, ggml_mul_mat(ctx_, l.ffn_gate, x));
        return ggml_mul_mat(ctx_, l.ffn_down, ggml_mul(ctx_, gate, ggml_mul_mat(ctx_, l.ffn_up, x)));
    }

    ggml_tensor* attention(const Layer& l, ggml_tensor* x) {
        const int n = int(x->ne[1]);
        const auto heads = [&](ggml_tensor* w) {
            return ggml_reshape_3d(ctx_, ggml_mul_mat(ctx_, w, x), head_dim_, w->ne[1] / head_dim_, n);
        };
        const auto rotate = [&](ggml_tensor* t) {
            return ggml_rope_ext(ctx_, t, positions_, nullptr, int(head_dim_), GGML_ROPE_TYPE_NEOX, 0, rope_base_, 1, 0, 1, 0, 0);
        };
        const auto remember = [&](ggml_tensor* all, ggml_tensor* t) {          // adds t; gives every token's, one head after another
            const auto part = [&](int from, int count) {
                return ggml_view_3d(ctx_, all, all->ne[0], all->ne[1], count, all->nb[1], all->nb[2], size_t(from) * all->nb[2]);
            };
            ggml_build_forward_expand(graph_, ggml_cpy(ctx_, t, part(past_, n)));
            return ggml_permute(ctx_, part(0, past_ + n), 0, 2, 1, 3);
        };
        ggml_tensor* q = ggml_permute(ctx_, rotate(norm(heads(l.q), l.q_norm)), 0, 2, 1, 3);
        ggml_tensor* k = remember(l.keys, rotate(norm(heads(l.k), l.k_norm)));
        ggml_tensor* v = remember(l.values, heads(l.v));
        ggml_tensor* y = ggml_flash_attn_ext(ctx_, q, k, v, mask_, 1 / std::sqrt(float(head_dim_)), 0, 0);
        return ggml_mul_mat(ctx_, l.out, ggml_reshape_2d(ctx_, y, x->ne[0], n));
    }

    ggml_tensor* convolution(const Layer& l, ggml_tensor* x) {
        const int64_t width = x->ne[0], n = x->ne[1];
        ggml_tensor* in = ggml_mul_mat(ctx_, l.conv_in, x);                    // three parts: two factors of the input, and a gate
        const auto third = [&](int i) { return ggml_view_2d(ctx_, in, width, n, in->nb[1], size_t(i * width) * ggml_element_size(in)); };
        ggml_tensor* steps = ggml_concat(ctx_, l.tail, ggml_cont(ctx_, ggml_transpose(ctx_, ggml_mul(ctx_, third(0), third(2)))), 0);
        ggml_tensor* last = ggml_view_2d(ctx_, steps, l.tail->ne[0], width, steps->nb[1], size_t(n) * steps->nb[0]);
        ggml_build_forward_expand(graph_, ggml_cpy(ctx_, last, l.tail));
        steps = ggml_reshape_3d(ctx_, steps, steps->ne[0], width, 1);
        ggml_tensor* y = ggml_mul(ctx_, third(1), ggml_reshape_2d(ctx_, ggml_ssm_conv(ctx_, steps, l.conv), width, n));
        return ggml_mul_mat(ctx_, l.conv_out, y);
    }

    File file_;
    ggml_backend_ptr backend_;
    gguf_context_ptr gguf_;
    ggml_context_ptr weights_, memory_;
    ggml_backend_buffer_ptr weights_buffer_, memory_buffer_;
    ggml_gallocr_ptr galloc_;
    std::vector<Layer> layers_;
    std::vector<int32_t> kinds_;                   // each token's kind
    ggml_tensor *embedding_, *final_norm_;
    int64_t head_dim_;
    int heads_, past_ = 0;
    float eps_, rope_base_;

    ggml_context* ctx_ = nullptr;                    // the graph read() is building
    ggml_cgraph* graph_ = nullptr;
    ggml_tensor *positions_ = nullptr, *mask_ = nullptr;
};

/// The server's lines, read beside the work so that a STOP reaches a running answer.
class Input {
public:
    Input() : reader_([this] { pump(); }) {}
    ~Input() { reader_.join(); }

    std::optional<std::string> next() {
        std::unique_lock lock(mutex_);
        ready_.wait(lock, [&] { return !lines_.empty() || ended_; });
        if (lines_.empty()) return std::nullopt;
        std::string line = std::move(lines_.front());
        lines_.pop();
        return line;
    }

    std::atomic<bool> stop{false};

private:
    void pump() {
        std::string line;
        while (std::getline(std::cin, line) && line != "QUIT") {
            stop = line == "STOP";
            if (stop) continue;
            std::lock_guard lock(mutex_);
            lines_.push(line);
            ready_.notify_one();
        }
        stop = true;                                 // the server has gone: end the answer too
        std::lock_guard lock(mutex_);
        ended_ = true;
        ready_.notify_one();
    }

    std::mutex mutex_;
    std::condition_variable ready_;
    std::queue<std::string> lines_;
    bool ended_ = false;
    std::thread reader_;
};

double ms_since(std::chrono::steady_clock::time_point t) {
    return std::chrono::duration<double, std::milli>(std::chrono::steady_clock::now() - t).count();
}

class Server {
public:
    Server(Model& model, int max_context) : model_(model), max_context_(max_context) {}

    void run() {
        std::cout << "READY " << max_context_ << " stop" << std::endl;
        while (const auto line = input_.next()) {
            std::istringstream words(*line);
            std::string word;
            int max_new = 0;
            words >> word >> max_new;
            if (word != "GEN") {
                std::cout << "ERR unknown command " << word << std::endl;
                continue;
            }
            while (words >> word && word.find('=') != std::string::npos) {}    // always the likeliest token: a test wants one answer
            answer(max_new, numbers(word));
        }
    }

private:
    static std::vector<int32_t> numbers(const std::string& list) {
        std::vector<int32_t> out;
        std::istringstream in(list);
        for (std::string id; std::getline(in, id, ',');) out.push_back(std::stoi(id));
        return out;
    }

    /// Keeps what was read when the prompt goes on from it, else starts over. The convolution's state has no way back.
    size_t reuse(const std::vector<int32_t>& ids) {
        if (seen_.size() < ids.size() && std::equal(seen_.begin(), seen_.end(), ids.begin())) return seen_.size();
        model_.forget();
        seen_.clear();
        return 0;
    }

    int read(const int32_t* ids, int n) {
        seen_.insert(seen_.end(), ids, ids + n);
        return model_.read(ids, n);
    }

    void answer(int max_new, const std::vector<int32_t>& ids) {
        if (ids.empty() || ids.size() >= size_t(max_context_)) {
            std::cout << "ERR the prompt has " << ids.size() << " tokens; this engine takes 1 to " << max_context_ - 1 << std::endl;
            return;
        }
        const size_t start = reuse(ids);
        std::cout << "RESUME " << start << std::endl;
        auto clock = std::chrono::steady_clock::now();
        int next = model_.eos;
        for (size_t at = start; at < ids.size() && !input_.stop;) {
            const int n = int(std::min<size_t>(CHUNK, ids.size() - at));
            next = read(&ids[at], n);
            at += n;
            std::cout << "PP " << at << ' ' << ids.size() << ' ' << ms_since(clock) << std::endl;
        }
        const double prompt_ms = ms_since(clock);

        clock = std::chrono::steady_clock::now();
        const int room = std::min<int>(max_new, max_context_ - int(ids.size()));
        const char* finish = "length";
        int made = 0;
        while (made < room) {
            if (input_.stop) { finish = "cancel"; break; }
            std::cout << "T " << next << std::endl;
            ++made;
            if (next == model_.eos) { finish = "stop"; break; }
            if (made < room) next = read(&next, 1);
        }
        std::cout << "DONE " << made << ' ' << ids.size() << ' ' << prompt_ms << ' ' << ms_since(clock) << ' ' << finish
                  << " 0 0 " << start << std::endl;
    }

    Model& model_;
    int max_context_;
    std::vector<int32_t> seen_;                      // the tokens the model has read
    Input input_;
};

}  // namespace

int main(int argc, char** argv) try {
    std::map<std::string, std::string> options;
    for (int i = 1; i < argc; ++i) {
        const std::string name = argv[i];
        if (name == "--serve") continue;
        if (i + 1 == argc) throw std::runtime_error("no value for " + name);
        options[name] = argv[++i];
    }
    const int max_context = std::stoi(options.at("--max-context"));
    Model model(options.at("--native"), max_context, std::stoi(options.at("--threads")));
    Server(model, max_context).run();
} catch (const std::exception& e) {
    std::cerr << "sumoserve-micro: " << e.what() << std::endl;
    return 1;
}
