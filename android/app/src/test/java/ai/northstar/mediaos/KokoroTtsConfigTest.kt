package ai.northstar.mediaos

import com.k2fsa.sherpa.onnx.getOfflineTtsConfig
import org.junit.Assert.assertEquals
import org.junit.Test
import java.io.File

class KokoroTtsConfigTest {
    @Test
    fun configResolvesMultilingualKokoroAssetsAndRules() {
        val modelDir = File("/tmp/northstar-kokoro-model")
        val rules = listOf("phone-zh.fst", "date-zh.fst", "number-zh.fst")
            .joinToString(",") { File(modelDir, it).absolutePath }
        val config = getOfflineTtsConfig(
            modelDir = modelDir.absolutePath,
            modelName = "model.int8.onnx",
            voices = "voices.bin",
            lexicon = "lexicon-us-en.txt,lexicon-zh.txt",
            dataDir = File(modelDir, "espeak-ng-data").absolutePath,
            dictDir = File(modelDir, "dict").absolutePath,
            ruleFsts = rules,
            numThreads = 2,
        )

        assertEquals(File(modelDir, "model.int8.onnx").absolutePath, config.model.kokoro.model)
        assertEquals(File(modelDir, "voices.bin").absolutePath, config.model.kokoro.voices)
        assertEquals(File(modelDir, "tokens.txt").absolutePath, config.model.kokoro.tokens)
        assertEquals(
            File(modelDir, "lexicon-us-en.txt").absolutePath + "," +
                File(modelDir, "lexicon-zh.txt").absolutePath,
            config.model.kokoro.lexicon,
        )
        assertEquals(rules, config.ruleFsts)
        assertEquals(2, config.model.numThreads)
    }
}
