"""
Real-time speech-to-text using Deepgram (optimized for telephony 8kHz audio).
"""

import logging
import asyncio
from typing import Optional, Callable, Any

from deepgram import (
    DeepgramClient,
    DeepgramClientOptions,
    LiveTranscriptionEvents,
    LiveOptions,
)

from config.settings import get_config, STTConfig

logger = logging.getLogger(__name__)


class STTHandler:
    """Real-time speech-to-text using Deepgram streaming API."""
    
    def __init__(self, config: Optional[STTConfig] = None):
        """
        Initializes Deepgram streaming client.
        
        Parameters:
            config (STTConfig): STT configuration
        """
        self.config = config or get_config().stt
        self._client: Optional[DeepgramClient] = None
        self._connection = None
        self._transcript_callback: Optional[Callable] = None
        self._current_call_sid: Optional[str] = None
        self._buffer = ""
        self._is_final_pending = False
    
    @property
    def client(self) -> DeepgramClient:
        """Lazy initialization of Deepgram client."""
        if self._client is None:
            client_options = DeepgramClientOptions(
                options={"keepalive": "true"}
            )
            self._client = DeepgramClient(
                self.config.deepgram_api_key,
                client_options
            )
        return self._client
    
    async def start_stream(self, call_sid: str):
        """
        Opens Deepgram WebSocket for streaming transcription.
        
        Parameters:
            call_sid (string): Call identifier for tracking
        """
        self._current_call_sid = call_sid
        self._buffer = ""
        
        try:
            # Configure streaming options for telephony
            options = LiveOptions(
                model=self.config.model,
                language=self.config.language,
                encoding=self.config.encoding,
                sample_rate=self.config.sample_rate,
                channels=self.config.channels,
                punctuate=True,
                interim_results=True,
                utterance_end_ms=1000,  # End of utterance detection
                vad_events=True,  # Voice activity detection
                smart_format=True,
            )
            
            # Create live connection
            self._connection = self.client.listen.asynclive.v("1")
            
            # Set up event handlers
            self._connection.on(LiveTranscriptionEvents.Open, self._on_open)
            self._connection.on(LiveTranscriptionEvents.Transcript, self._on_transcript)
            self._connection.on(LiveTranscriptionEvents.UtteranceEnd, self._on_utterance_end)
            self._connection.on(LiveTranscriptionEvents.Error, self._on_error)
            self._connection.on(LiveTranscriptionEvents.Close, self._on_close)
            
            # Start the connection
            await self._connection.start(options)
            
            logger.info(f"Deepgram stream started for call {call_sid}")
            
        except Exception as e:
            logger.error(f"Failed to start Deepgram stream: {e}")
            raise
    
    async def process_audio(self, audio_chunk: bytes) -> Optional[str]:
        """
        Sends audio to Deepgram, returns interim results.
        
        Parameters:
            audio_chunk (bytes): PCM 8kHz audio
            
        Returns:
            string partial_transcript or None
        """
        if self._connection:
            try:
                await self._connection.send(audio_chunk)
            except Exception as e:
                logger.error(f"Error sending audio to Deepgram: {e}")
        
        return None  # Results come via callback
    
    async def get_final_transcript(self) -> str:
        """
        Returns finalized transcript when utterance completes.
        
        Returns:
            string final_transcript
        """
        # Return and clear buffer
        transcript = self._buffer
        self._buffer = ""
        return transcript
    
    def set_transcript_callback(self, callback: Callable):
        """
        Sets callback for real-time transcript updates.
        
        Parameters:
            callback (async callable): Called with final transcript
        """
        self._transcript_callback = callback
    
    async def stop_stream(self):
        """Closes Deepgram streaming connection."""
        if self._connection:
            try:
                await self._connection.finish()
            except Exception as e:
                logger.error(f"Error closing Deepgram stream: {e}")
            finally:
                self._connection = None
        
        self._current_call_sid = None
        logger.info("Deepgram stream stopped")
    
    async def _on_open(self, *args, **kwargs):
        """Called when connection opens."""
        logger.debug("Deepgram connection opened")
    
    async def _on_transcript(self, *args, **kwargs):
        """Called when transcript is received."""
        try:
            result = kwargs.get("result") or (args[1] if len(args) > 1 else None)
            if not result:
                return
            
            # Get transcript from result
            transcript = ""
            is_final = False
            
            if hasattr(result, "channel"):
                channel = result.channel
                if channel.alternatives:
                    transcript = channel.alternatives[0].transcript
                    is_final = result.is_final if hasattr(result, "is_final") else False
            
            if transcript:
                if is_final:
                    self._buffer += " " + transcript if self._buffer else transcript
                    logger.debug(f"Final transcript: {transcript}")
                    
                    # Trigger callback with final transcript
                    if self._transcript_callback and self._buffer.strip():
                        # Run callback in background
                        asyncio.create_task(
                            self._invoke_callback(self._buffer.strip())
                        )
                        self._buffer = ""
                else:
                    logger.debug(f"Interim transcript: {transcript}")
                    
        except Exception as e:
            logger.error(f"Error processing transcript: {e}")
    
    async def _on_utterance_end(self, *args, **kwargs):
        """Called when utterance ends (speaker finished talking)."""
        logger.debug("Utterance end detected")
        
        # Trigger callback with accumulated buffer
        if self._transcript_callback and self._buffer.strip():
            asyncio.create_task(
                self._invoke_callback(self._buffer.strip())
            )
            self._buffer = ""
    
    async def _on_error(self, *args, **kwargs):
        """Called on error."""
        error = kwargs.get("error") or (args[1] if len(args) > 1 else "Unknown error")
        logger.error(f"Deepgram error: {error}")
    
    async def _on_close(self, *args, **kwargs):
        """Called when connection closes."""
        logger.debug("Deepgram connection closed")
    
    async def _invoke_callback(self, transcript: str):
        """Invokes the transcript callback safely."""
        try:
            if asyncio.iscoroutinefunction(self._transcript_callback):
                await self._transcript_callback(transcript)
            else:
                self._transcript_callback(transcript)
        except Exception as e:
            logger.error(f"Error in transcript callback: {e}")
