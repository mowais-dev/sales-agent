import os
import sys
import time
import numpy as np
import scipy.signal
import onnxruntime as ort
from transformers import WhisperFeatureExtractor

def get_model_path():
    if getattr(sys, 'frozen', False) and hasattr(sys, '_MEIPASS'):
        base = sys._MEIPASS
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    cand1 = os.path.join(base, "models", "smart-turn-v3.2-cpu.onnx")
    cand2 = os.path.join(base, "smart-turn-v3.2-cpu.onnx")
    return cand1 if os.path.exists(cand1) else cand2

MODEL_PATH = get_model_path()

class SmartTurnDetector:
    """
    Audio-native conversational turn-detection engine powered by Pipecat Smart Turn v3.2.
    Analyzes raw 16kHz audio waveforms in ~40ms on CPU to determine if a speaker
    has finished their turn or is merely pausing mid-sentence.
    """
    def __init__(self, model_path: str = None, threshold: float = 0.40):
        self.model_path = model_path or MODEL_PATH
        self.threshold = threshold
        self.fe = WhisperFeatureExtractor(chunk_length=8)
        
        # Optimize ONNX runtime for ultra-fast local CPU inference without starving audio threads
        so = ort.SessionOptions()
        so.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        so.intra_op_num_threads = 1
        so.inter_op_num_threads = 1
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        
        self.session = ort.InferenceSession(self.model_path, sess_options=so, providers=["CPUExecutionProvider"])
        print(f"✓ Smart Turn v3.2 ONNX loaded successfully (threshold={self.threshold})")

    @staticmethod
    def _pad_or_truncate_8s(audio: np.ndarray, sample_rate: int = 16000) -> np.ndarray:
        max_samples = 8 * sample_rate
        if len(audio) > max_samples:
            return audio[-max_samples:]
        elif len(audio) < max_samples:
            padding = max_samples - len(audio)
            return np.pad(audio, (padding, 0), mode="constant", constant_values=0)
        return audio

    def predict(self, audio_16k: np.ndarray) -> tuple[bool, float, float]:
        """
        Takes 16kHz mono float32 audio array and returns:
        (is_complete, probability, latency_ms)
        """
        if len(audio_16k) < 1600: # Less than 100ms
            return False, 0.0, 0.0

        audio_8s = self._pad_or_truncate_8s(audio_16k, sample_rate=16000)
        inputs = self.fe(
            audio_8s,
            sampling_rate=16000,
            return_tensors="np",
            padding="max_length",
            max_length=8 * 16000,
            truncation=True,
            do_normalize=True,
        )
        input_features = inputs.input_features.squeeze(0).astype(np.float32)
        input_features = np.expand_dims(input_features, axis=0)

        t0 = time.perf_counter()
        outputs = self.session.run(None, {"input_features": input_features})
        latency_ms = (time.perf_counter() - t0) * 1000

        prob = float(outputs[0][0].item())
        is_complete = bool(prob >= self.threshold)
        return is_complete, prob, latency_ms
