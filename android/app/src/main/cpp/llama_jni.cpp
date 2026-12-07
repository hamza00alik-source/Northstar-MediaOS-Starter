#include <jni.h>
#include <android/log.h>
#include <algorithm>
#include <cstdint>
#include <memory>
#include <mutex>
#include <string>
#include <vector>
#include "llama.h"

#define NS_LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "NorthstarLlama", __VA_ARGS__)

namespace {
std::once_flag backend_once;

struct Session {
    llama_model * model = nullptr;
    llama_context * context = nullptr;
    const llama_vocab * vocab = nullptr;
    ~Session() {
        if (context) llama_free(context);
        if (model) llama_model_free(model);
    }
};

void throwJava(JNIEnv * env, const char * message) {
    jclass type = env->FindClass("java/lang/IllegalStateException");
    if (type) env->ThrowNew(type, message);
}

std::string jstringToUtf8(JNIEnv * env, jstring value) {
    if (!value) return {};
    const char * chars = env->GetStringUTFChars(value, nullptr);
    if (!chars) return {};
    std::string result(chars);
    env->ReleaseStringUTFChars(value, chars);
    return result;
}
}

extern "C" JNIEXPORT jstring JNICALL
Java_ai_northstar_mediaos_NorthstarLlamaRuntime_nativeEngineInfo(JNIEnv * env, jclass) {
#if defined(__aarch64__)
    return env->NewStringUTF("llama.cpp CPU backend · Android arm64-v8a");
#elif defined(__arm__)
    return env->NewStringUTF("llama.cpp CPU backend · Android armeabi-v7a");
#elif defined(__x86_64__)
    return env->NewStringUTF("llama.cpp CPU backend · Android x86_64");
#else
    return env->NewStringUTF("llama.cpp CPU backend · Android unknown ABI");
#endif
}

extern "C" JNIEXPORT jlong JNICALL
Java_ai_northstar_mediaos_NorthstarLlamaRuntime_nativeLoadModel(
    JNIEnv * env, jclass, jstring modelPath, jint contextSize, jint threadCount
) {
    try {
        const std::string path = jstringToUtf8(env, modelPath);
        if (path.empty()) {
            throwJava(env, "A local GGUF model path is required.");
            return 0;
        }
        std::call_once(backend_once, [] { llama_backend_init(); });

        auto session = std::make_unique<Session>();
        auto modelParams = llama_model_default_params();
        modelParams.n_gpu_layers = 0; // CPU-only by design.
        session->model = llama_model_load_from_file(path.c_str(), modelParams);
        if (!session->model) {
            throwJava(env, "llama.cpp could not load this GGUF model. Check its format and available RAM.");
            return 0;
        }

        auto contextParams = llama_context_default_params();
        const uint32_t safeContext = static_cast<uint32_t>(std::clamp(contextSize, 256, 4096));
        contextParams.n_ctx = safeContext;
        contextParams.n_batch = std::min<uint32_t>(safeContext, 512);
        contextParams.n_ubatch = std::min<uint32_t>(contextParams.n_batch, 256);
        contextParams.n_threads = std::clamp(threadCount, 1, 8);
        contextParams.n_threads_batch = std::clamp(threadCount, 1, 8);
        session->context = llama_init_from_model(session->model, contextParams);
        if (!session->context) {
            throwJava(env, "llama.cpp could not allocate the inference context. Try a smaller model or context.");
            return 0;
        }
        session->vocab = llama_model_get_vocab(session->model);
        if (!session->vocab) {
            throwJava(env, "The model has no readable tokenizer vocabulary.");
            return 0;
        }
        return reinterpret_cast<jlong>(session.release());
    } catch (const std::exception & error) {
        throwJava(env, error.what());
        return 0;
    } catch (...) {
        throwJava(env, "Unknown native model loading error.");
        return 0;
    }
}

extern "C" JNIEXPORT jstring JNICALL
Java_ai_northstar_mediaos_NorthstarLlamaRuntime_nativeGenerateChatMl(
    JNIEnv * env, jclass, jlong handle, jstring userPrompt, jint maxTokens
) {
    auto * session = reinterpret_cast<Session *>(handle);
    if (!session || !session->context || !session->vocab) {
        throwJava(env, "Load a verified local model before generating.");
        return nullptr;
    }
    try {
        const std::string user = jstringToUtf8(env, userPrompt);
        if (user.empty()) {
            throwJava(env, "Prompt cannot be empty.");
            return nullptr;
        }
        // Standard ChatML message boundary tokens.
        const std::string prompt =
            "<|im_start|>system\nYou are Northstar, a concise creative production assistant. "
            "Give practical, accurate answers. Do not claim to browse or publish. "
            "<|im_end|>\n<|im_start|>user\n" + user +
            "<|im_end|>\n<|im_start|>assistant\n";

        const int32_t capacity = 8192;
        std::vector<llama_token> tokens(capacity);
        const int32_t tokenCount = llama_tokenize(
            session->vocab, prompt.c_str(), static_cast<int32_t>(prompt.size()),
            tokens.data(), capacity, true, true
        );
        if (tokenCount <= 0 || tokenCount >= capacity) {
            throwJava(env, "Prompt tokenization failed or exceeded the safe prompt limit.");
            return nullptr;
        }
        tokens.resize(tokenCount);

        const uint32_t contextLimit = llama_n_ctx(session->context);
        if (tokens.size() + 8 >= contextLimit) {
            throwJava(env, "Prompt is too long for this model's configured context.");
            return nullptr;
        }

        llama_batch batch = llama_batch_init(static_cast<int32_t>(tokens.size()), 0, 1);
        if (!batch.token || !batch.pos || !batch.n_seq_id || !batch.seq_id || !batch.logits) {
            llama_batch_free(batch);
            throwJava(env, "Unable to allocate the inference batch.");
            return nullptr;
        }

        for (int32_t i = 0; i < tokenCount; ++i) {
            batch.token[i] = tokens[i];
            batch.pos[i] = i;
            batch.n_seq_id[i] = 1;
            batch.seq_id[i][0] = 0;
            batch.logits[i] = (i == tokenCount - 1) ? 1 : 0;
        }
        batch.n_tokens = tokenCount;
        const int decodeResult = llama_decode(session->context, batch);
        if (decodeResult != 0) {
            llama_batch_free(batch);
            throwJava(env, "Prompt evaluation failed on this device.");
            return nullptr;
        }

        llama_sampler * sampler = llama_sampler_init_greedy();
        if (!sampler) {
            llama_batch_free(batch);
            throwJava(env, "Unable to initialize token sampler.");
            return nullptr;
        }

        std::string output;
        const int limit = std::clamp(maxTokens, 1, 256);
        for (int i = 0; i < limit; ++i) {
            const llama_token next = llama_sampler_sample(sampler, session->context, -1);
            if (llama_vocab_is_eog(session->vocab, next)) break;

            char piece[1024];
            const int32_t pieceLength = llama_token_to_piece(
                session->vocab, next, piece, sizeof(piece), 0, true
            );
            if (pieceLength > 0) output.append(piece, pieceLength);

            llama_sampler_accept(sampler, next);
            batch.n_tokens = 1;
            batch.token[0] = next;
            batch.pos[0] = tokenCount + i;
            batch.n_seq_id[0] = 1;
            batch.seq_id[0][0] = 0;
            batch.logits[0] = 1;
            if (llama_decode(session->context, batch) != 0) break;
        }

        llama_sampler_free(sampler);
        llama_batch_free(batch);
        return env->NewStringUTF(output.c_str());
    } catch (const std::exception & error) {
        throwJava(env, error.what());
        return nullptr;
    } catch (...) {
        throwJava(env, "Unknown native generation error.");
        return nullptr;
    }
}

extern "C" JNIEXPORT void JNICALL
Java_ai_northstar_mediaos_NorthstarLlamaRuntime_nativeCloseModel(JNIEnv *, jclass, jlong handle) {
    delete reinterpret_cast<Session *>(handle);
}
