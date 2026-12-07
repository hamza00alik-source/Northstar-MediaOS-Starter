#include <jni.h>
#include <android/log.h>
#include <cstdint>
#include <fstream>
#include <string>
#include <vector>
#include <algorithm>
#include "whisper.h"

#define LOGE(...) __android_log_print(ANDROID_LOG_ERROR, "NorthstarWhisper", __VA_ARGS__)

static std::string jstring_to_utf8(JNIEnv* env, jstring value) {
    if (!value) return {};
    const char* chars = env->GetStringUTFChars(value, nullptr);
    if (!chars) return {};
    std::string out(chars);
    env->ReleaseStringUTFChars(value, chars);
    return out;
}

static uint32_t u32(const unsigned char* p) {
    return uint32_t(p[0]) | (uint32_t(p[1]) << 8) | (uint32_t(p[2]) << 16) | (uint32_t(p[3]) << 24);
}
static uint16_t u16(const unsigned char* p) {
    return uint16_t(p[0]) | (uint16_t(p[1]) << 8);
}

static bool read_pcm_wav_16k_mono(const std::string& path, std::vector<float>& samples, std::string& error) {
    std::ifstream in(path, std::ios::binary);
    if (!in) { error = "Cannot open audio file"; return false; }
    unsigned char header[12];
    if (!in.read(reinterpret_cast<char*>(header), 12) ||
        std::string(reinterpret_cast<char*>(header), 4) != "RIFF" ||
        std::string(reinterpret_cast<char*>(header + 8), 4) != "WAVE") {
        error = "Audio must be WAV (RIFF/WAVE), PCM16 mono, 16000 Hz";
        return false;
    }
    uint16_t format = 0, channels = 0, bits = 0;
    uint32_t rate = 0;
    std::vector<unsigned char> pcm;
    while (in && !in.eof()) {
        unsigned char chunk[8];
        if (!in.read(reinterpret_cast<char*>(chunk), 8)) break;
        const uint32_t size = u32(chunk + 4);
        const std::string id(reinterpret_cast<char*>(chunk), 4);
        if (size > 512u * 1024u * 1024u) { error = "WAV chunk is too large"; return false; }
        if (id == "fmt ") {
            std::vector<unsigned char> fmt(size);
            if (!in.read(reinterpret_cast<char*>(fmt.data()), size) || size < 16) { error = "Invalid WAV format chunk"; return false; }
            format = u16(fmt.data()); channels = u16(fmt.data() + 2); rate = u32(fmt.data() + 4); bits = u16(fmt.data() + 14);
        } else if (id == "data") {
            pcm.resize(size);
            if (!in.read(reinterpret_cast<char*>(pcm.data()), size)) { error = "Truncated WAV data"; return false; }
        } else {
            in.seekg(size, std::ios::cur);
        }
        if (size & 1u) in.seekg(1, std::ios::cur);
        if (!pcm.empty() && format != 0) break;
    }
    if (format != 1 || channels != 1 || rate != 16000 || bits != 16 || pcm.empty() || pcm.size() % 2 != 0) {
        error = "Unsupported WAV. Required: PCM signed 16-bit, mono, 16000 Hz.";
        return false;
    }
    samples.resize(pcm.size() / 2);
    for (size_t i = 0; i < samples.size(); ++i) {
        const int16_t value = static_cast<int16_t>(u16(pcm.data() + i * 2));
        samples[i] = std::max(-1.0f, value / 32768.0f);
    }
    return true;
}

extern "C" JNIEXPORT jstring JNICALL
Java_ai_northstar_mediaos_WhisperRuntime_transcribeNative(
    JNIEnv* env, jobject /* thiz */, jstring modelPath, jstring wavPath, jint threads) {
    const std::string model = jstring_to_utf8(env, modelPath);
    const std::string wav = jstring_to_utf8(env, wavPath);
    std::vector<float> samples;
    std::string error;
    if (!read_pcm_wav_16k_mono(wav, samples, error)) {
        return env->NewStringUTF(("ERROR: " + error).c_str());
    }
    whisper_context_params cparams = whisper_context_default_params();
    cparams.use_gpu = false;
    whisper_context* ctx = whisper_init_from_file_with_params(model.c_str(), cparams);
    if (!ctx) return env->NewStringUTF("ERROR: Could not load Whisper model weights");
    whisper_full_params params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.n_threads = std::max(1, std::min(threads, 4));
    params.print_progress = false;
    params.print_realtime = false;
    params.print_timestamps = false;
    params.single_segment = false;
    params.language = "auto";
    params.detect_language = true;
    const int rc = whisper_full(ctx, params, samples.data(), static_cast<int>(samples.size()));
    std::string result;
    if (rc != 0) {
        result = "ERROR: Whisper inference failed (" + std::to_string(rc) + ")";
    } else {
        const int count = whisper_full_n_segments(ctx);
        for (int i = 0; i < count; ++i) {
            const char* segment = whisper_full_get_segment_text(ctx, i);
            if (segment) result += segment;
        }
        if (result.empty()) result = "No speech detected.";
    }
    whisper_free(ctx);
    return env->NewStringUTF(result.c_str());
}
