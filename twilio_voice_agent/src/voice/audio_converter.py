"""
Converts audio between Twilio format (8kHz mulaw) and processing format (PCM).
"""

import audioop
import logging
from typing import Optional

import numpy as np
from scipy import signal

logger = logging.getLogger(__name__)


def mulaw_to_pcm(mulaw_bytes: bytes) -> bytes:
    """
    Converts 8kHz mulaw from Twilio to PCM for STT.
    
    Parameters:
        mulaw_bytes (bytes): Audio in 8-bit mulaw format
        
    Returns:
        bytes: PCM 16-bit audio
    """
    try:
        # Convert mulaw to linear PCM (16-bit)
        pcm_bytes = audioop.ulaw2lin(mulaw_bytes, 2)
        return pcm_bytes
    except Exception as e:
        logger.error(f"Error converting mulaw to PCM: {e}")
        return b""


def pcm_to_mulaw(pcm_bytes: bytes, source_rate: int = 24000) -> bytes:
    """
    Converts PCM from TTS to 8kHz mulaw for Twilio.
    
    Parameters:
        pcm_bytes (bytes): PCM 16-bit audio
        source_rate (int): Source sample rate (typically 22050 or 24000 from TTS)
        
    Returns:
        bytes: 8kHz mulaw audio
    """
    try:
        # Target rate for Twilio
        target_rate = 8000
        
        # Resample if needed
        if source_rate != target_rate:
            pcm_bytes = resample_audio(pcm_bytes, source_rate, target_rate)
        
        # Convert to mulaw
        mulaw_bytes = audioop.lin2ulaw(pcm_bytes, 2)
        return mulaw_bytes
        
    except Exception as e:
        logger.error(f"Error converting PCM to mulaw: {e}")
        return b""


def resample_audio(
    audio_bytes: bytes,
    source_rate: int,
    target_rate: int
) -> bytes:
    """
    Resamples audio between sample rates.
    
    Parameters:
        audio_bytes (bytes): Input audio
        source_rate (int): Source sample rate
        target_rate (int): Target sample rate
        
    Returns:
        bytes: Resampled audio
    """
    if source_rate == target_rate:
        return audio_bytes
    
    try:
        # Use audioop for simple resampling
        # ratecv handles the conversion
        converted, _ = audioop.ratecv(
            audio_bytes,
            2,  # 16-bit samples
            1,  # mono
            source_rate,
            target_rate,
            None
        )
        return converted
        
    except Exception as e:
        logger.error(f"Error resampling audio: {e}")
        # Fallback to scipy if audioop fails
        return _resample_scipy(audio_bytes, source_rate, target_rate)


def _resample_scipy(
    audio_bytes: bytes,
    source_rate: int,
    target_rate: int
) -> bytes:
    """
    Fallback resampling using scipy for better quality.
    
    Parameters:
        audio_bytes: Input audio bytes
        source_rate: Source sample rate
        target_rate: Target sample rate
        
    Returns:
        Resampled audio bytes
    """
    try:
        # Convert bytes to numpy array
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16)
        
        # Calculate number of output samples
        num_samples = int(len(audio_array) * target_rate / source_rate)
        
        # Resample using scipy
        resampled = signal.resample(audio_array, num_samples)
        
        # Convert back to int16
        resampled = np.clip(resampled, -32768, 32767).astype(np.int16)
        
        return resampled.tobytes()
        
    except Exception as e:
        logger.error(f"Error in scipy resampling: {e}")
        return audio_bytes


def normalize_audio(audio_bytes: bytes, target_db: float = -3.0) -> bytes:
    """
    Normalizes audio volume.
    
    Parameters:
        audio_bytes: Input audio
        target_db: Target dB level
        
    Returns:
        Normalized audio
    """
    try:
        # Get current RMS
        rms = audioop.rms(audio_bytes, 2)
        
        if rms == 0:
            return audio_bytes
        
        # Calculate current dB
        current_db = 20 * np.log10(rms / 32768)
        
        # Calculate gain needed
        gain_db = target_db - current_db
        gain_factor = 10 ** (gain_db / 20)
        
        # Apply gain
        normalized = audioop.mul(audio_bytes, 2, gain_factor)
        
        return normalized
        
    except Exception as e:
        logger.error(f"Error normalizing audio: {e}")
        return audio_bytes


def apply_low_pass_filter(
    audio_bytes: bytes,
    sample_rate: int,
    cutoff_freq: int = 3400
) -> bytes:
    """
    Applies low-pass filter (useful for telephony bandwidth limiting).
    
    Parameters:
        audio_bytes: Input audio
        sample_rate: Sample rate
        cutoff_freq: Cutoff frequency (3400 Hz for telephony)
        
    Returns:
        Filtered audio
    """
    try:
        # Convert to numpy
        audio_array = np.frombuffer(audio_bytes, dtype=np.int16).astype(np.float32)
        
        # Design filter
        nyquist = sample_rate / 2
        normalized_cutoff = cutoff_freq / nyquist
        b, a = signal.butter(4, normalized_cutoff, btype='low')
        
        # Apply filter
        filtered = signal.filtfilt(b, a, audio_array)
        
        # Convert back
        filtered = np.clip(filtered, -32768, 32767).astype(np.int16)
        
        return filtered.tobytes()
        
    except Exception as e:
        logger.error(f"Error applying low-pass filter: {e}")
        return audio_bytes


def mix_audio(audio1: bytes, audio2: bytes, ratio: float = 0.5) -> bytes:
    """
    Mixes two audio streams.
    
    Parameters:
        audio1: First audio stream
        audio2: Second audio stream
        ratio: Mix ratio (0.0-1.0, higher = more audio1)
        
    Returns:
        Mixed audio
    """
    try:
        # Ensure same length
        min_len = min(len(audio1), len(audio2))
        audio1 = audio1[:min_len]
        audio2 = audio2[:min_len]
        
        # Convert to arrays
        arr1 = np.frombuffer(audio1, dtype=np.int16).astype(np.float32)
        arr2 = np.frombuffer(audio2, dtype=np.int16).astype(np.float32)
        
        # Mix
        mixed = arr1 * ratio + arr2 * (1 - ratio)
        
        # Convert back
        mixed = np.clip(mixed, -32768, 32767).astype(np.int16)
        
        return mixed.tobytes()
        
    except Exception as e:
        logger.error(f"Error mixing audio: {e}")
        return audio1
