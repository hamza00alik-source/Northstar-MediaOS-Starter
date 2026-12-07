package ai.northstar.mediaos

import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.io.File

/**
 * Shared CPU ONNX runtime for compact vision, OCR, audio and embedding specialists.
 * This inspector validates that a downloaded ONNX graph can be opened and exposes
 * its tensor contract; task-specific preprocessing/postprocessing is still required.
 */
object NorthstarOnnxRuntime {
    private val environment: OrtEnvironment by lazy { OrtEnvironment.getEnvironment() }

    fun engineInfo(): String = "ONNX Runtime Android · CPU · 1.32.0"

    fun inspectModel(modelPath: String, cpuThreads: Int): String {
        val model = File(modelPath)
        require(model.isFile && model.length() > 0L) { "ONNX model file is missing or empty." }
        val options = OrtSession.SessionOptions()
        options.setIntraOpNumThreads(cpuThreads.coerceIn(1, 4))
        options.setInterOpNumThreads(1)
        options.setExecutionMode(OrtSession.SessionOptions.ExecutionMode.SEQUENTIAL)
        options.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        try {
            environment.createSession(model.absolutePath, options).use { session ->
                val inputs = session.inputNames.sorted().joinToString().ifBlank { "(none)" }
                val outputs = session.outputNames.sorted().joinToString().ifBlank { "(none)" }
                return "ONNX graph opened successfully. Inputs: $inputs. Outputs: $outputs. This is a load/graph check, not a task inference test."
            }
        } finally {
            options.close()
        }
    }
}
