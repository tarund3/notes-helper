"""
Audio transcription using faster-whisper
"""
import os
from typing import List, Dict, Any
from faster_whisper import WhisperModel
from .schema import TranscriptSegment


class ASRProcessor:
    """Audio transcription processor using faster-whisper"""
    
    def __init__(self, model_size: str = None, compute_type: str = None, device: str = None):
        """
        Initialize the ASR processor
        
        Args:
            model_size: Whisper model size (tiny, base, small, medium, large)
            compute_type: Computation type (int8, float16, float32)
            device: Device to use (auto, cpu, cuda)
        """
        from .config import get_config
        config = get_config()
        whisper_config = config.get_whisper_config()
        
        self.model_size = model_size or whisper_config.get("size", "small")
        self.compute_type = compute_type or whisper_config.get("compute_type", "int8")
        self.device = device or whisper_config.get("device", "auto")
        self.model = None
    
    def _load_model(self):
        """Lazy load the Whisper model"""
        if self.model is None:
            self.model = WhisperModel(
                self.model_size, 
                compute_type=self.compute_type,
                device="auto"  # Automatically choose CPU/GPU
            )
    
    def transcribe(self, audio_path: str, vad_filter: bool = True, 
                   language: str = None, word_timestamps: bool = False) -> List[TranscriptSegment]:
        """
        Transcribe audio file to text segments with timestamps
        
        Args:
            audio_path: Path to audio file
            vad_filter: Enable voice activity detection
            language: Language code (e.g., 'en', 'es') or None for auto-detection
            word_timestamps: Include word-level timestamps
            
        Returns:
            List of TranscriptSegment objects
        """
        if not os.path.exists(audio_path):
            raise FileNotFoundError(f"Audio file not found: {audio_path}")
        
        self._load_model()
        
        # Transcribe with specified options
        segments, info = self.model.transcribe(
            audio_path,
            vad_filter=vad_filter,
            language=language,
            word_timestamps=word_timestamps
        )
        
        # Convert to our schema format
        transcript_segments = []
        for segment in segments:
            transcript_segments.append(TranscriptSegment(
                start=segment.start,
                end=segment.end,
                text=segment.text.strip(),
                speaker=None  # Will be added later if diarization is implemented
            ))
        
        return transcript_segments
    
    def transcribe_with_speaker_diarization(self, audio_path: str, 
                                          num_speakers: int = None) -> List[TranscriptSegment]:
        """
        Transcribe with speaker diarization (placeholder for future implementation)
        
        Args:
            audio_path: Path to audio file
            num_speakers: Number of speakers (None for auto-detection)
            
        Returns:
            List of TranscriptSegment objects with speaker labels
        """
        # For now, just do regular transcription
        # TODO: Implement speaker diarization using pyannote.audio or similar
        segments = self.transcribe(audio_path)
        
        # Placeholder: assign speakers based on time intervals
        # This is a simple heuristic - real diarization would be more sophisticated
        if num_speakers and num_speakers > 1:
            total_duration = max(seg.end for seg in segments) if segments else 0
            speaker_interval = total_duration / num_speakers
            
            for i, segment in enumerate(segments):
                speaker_id = min(int(segment.start / speaker_interval), num_speakers - 1)
                segment.speaker = f"S{speaker_id}"
        
        return segments
    
    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the loaded model"""
        self._load_model()
        return {
            "model_size": self.model_size,
            "compute_type": self.compute_type,
            "device": getattr(self.model, 'device', 'unknown')
        }


# Convenience function for direct use
def transcribe_audio(audio_path: str, model_size: str = "small", 
                    compute_type: str = "int8", **kwargs) -> List[TranscriptSegment]:
    """
    Convenience function to transcribe audio directly
    
    Args:
        audio_path: Path to audio file
        model_size: Whisper model size
        compute_type: Computation type
        **kwargs: Additional arguments passed to transcribe()
        
    Returns:
        List of TranscriptSegment objects
    """
    processor = ASRProcessor(model_size=model_size, compute_type=compute_type)
    return processor.transcribe(audio_path, **kwargs)
