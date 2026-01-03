"""
Text-to-speech using Cartesia AI adapted for Twilio (8kHz mulaw output).
"""

import logging
import asyncio
from typing import Optional, AsyncGenerator, Callable

from cartesia import Cartesia

from config.settings import get_config, TTSConfig
from .audio_converter import pcm_to_mulaw

logger = logging.getLogger(__name__)


class TTSHandler:
    """Text-to-speech handler using Cartesia AI for telephony."""
    
    def __init__(self, config: Optional[TTSConfig] = None):
        """
        Initializes Cartesia client for telephony audio.
        
        Parameters:
            config (TTSConfig): TTS configuration
        """
        self.config = config or get_config().tts
        self._client: Optional[Cartesia] = None
        self._is_speaking = False
        self._stop_requested = False
    
    @property
    def client(self) -> Cartesia:
        """Lazy initialization of Cartesia client."""
        if self._client is None:
            self._client = Cartesia(api_key=self.config.cartesia_api_key)
        return self._client
    
    async def synthesize(self, text: str) -> AsyncGenerator[bytes, None]:
        """
        Streams synthesized speech in Twilio-compatible format.
        
        Parameters:
            text (string): Text to synthesize
            
        Yields:
            bytes: Audio chunks in 8kHz mulaw format
        """
        if not text or not text.strip():
            return
        
        self._is_speaking = True
        self._stop_requested = False
        
        try:
            # Request audio from Cartesia in PCM format for conversion
            # Cartesia outputs at higher sample rate, we'll resample
            output_format = {
                "container": "raw",
                "encoding": "pcm_s16le",
                "sample_rate": 24000,  # Cartesia native
            }
            
            # Stream audio from Cartesia
            generator = self.client.tts.sse(
                model_id="sonic-english",
                transcript=text,
                voice_id=self.config.cartesia_voice_id,
                output_format=output_format,
                stream=True,
            )
            
            audio_buffer = b""
            
            for event in generator:
                if self._stop_requested:
                    logger.debug("TTS synthesis stopped by request")
                    break
                
                if hasattr(event, "audio") and event.audio:
                    # Accumulate audio
                    audio_buffer += event.audio
                    
                    # Process in chunks for streaming
                    # 24000 Hz * 2 bytes * 0.02s = 960 bytes per 20ms
                    chunk_size = 960 * 4  # ~80ms chunks
                    
                    while len(audio_buffer) >= chunk_size:
                        chunk = audio_buffer[:chunk_size]
                        audio_buffer = audio_buffer[chunk_size:]
                        
                        # Convert to 8kHz mulaw for Twilio
                        mulaw_audio = pcm_to_mulaw(chunk, source_rate=24000)
                        yield mulaw_audio
            
            # Process remaining audio
            if audio_buffer and not self._stop_requested:
                mulaw_audio = pcm_to_mulaw(audio_buffer, source_rate=24000)
                yield mulaw_audio
                
        except Exception as e:
            logger.error(f"TTS synthesis error: {e}")
            raise
        finally:
            self._is_speaking = False
    
    async def synthesize_and_stream(
        self,
        text: str,
        send_callback: Callable[[bytes], None]
    ):
        """
        Synthesizes and streams directly to callback for lowest latency.
        
        Parameters:
            text (string): Text to synthesize
            send_callback (async callable): Called with each audio chunk
        """
        async for audio_chunk in self.synthesize(text):
            if asyncio.iscoroutinefunction(send_callback):
                await send_callback(audio_chunk)
            else:
                send_callback(audio_chunk)
    
    def stop(self):
        """Stops current synthesis immediately (for barge-in)."""
        self._stop_requested = True
        logger.debug("TTS stop requested")
    
    def is_speaking(self) -> bool:
        """
        Returns True if currently synthesizing/streaming audio.
        
        Returns:
            bool: Speaking status
        """
        return self._is_speaking


class TTSHandlerAsync:
    """
    Alternative async TTS handler using Cartesia's async WebSocket.
    Lower latency for real-time applications.
    """
    
    def __init__(self, config: Optional[TTSConfig] = None):
        self.config = config or get_config().tts
        self._client: Optional[Cartesia] = None
        self._websocket = None
        self._is_speaking = False
        self._stop_requested = False
    
    @property
    def client(self) -> Cartesia:
        if self._client is None:
            self._client = Cartesia(api_key=self.config.cartesia_api_key)
        return self._client
    
    async def connect(self):
        """Establishes WebSocket connection for streaming TTS."""
        self._websocket = self.client.tts.websocket()
        await self._websocket.__aenter__()
        logger.info("Cartesia WebSocket connected")
    
    async def disconnect(self):
        """Closes WebSocket connection."""
        if self._websocket:
            await self._websocket.__aexit__(None, None, None)
            self._websocket = None
        logger.info("Cartesia WebSocket disconnected")
    
    async def synthesize(self, text: str) -> AsyncGenerator[bytes, None]:
        """Streams synthesized speech via WebSocket."""
        if not text or not text.strip():
            return
        
        if not self._websocket:
            await self.connect()
        
        self._is_speaking = True
        self._stop_requested = False
        
        try:
            output_format = {
                "container": "raw",
                "encoding": "pcm_s16le",
                "sample_rate": 24000,
            }
            
            # Send synthesis request
            response = self._websocket.send(
                model_id="sonic-english",
                transcript=text,
                voice_id=self.config.cartesia_voice_id,
                output_format=output_format,
                stream=True,
            )
            
            async for event in response:
                if self._stop_requested:
                    break
                
                if hasattr(event, "audio") and event.audio:
                    mulaw_audio = pcm_to_mulaw(event.audio, source_rate=24000)
                    yield mulaw_audio
                    
        except Exception as e:
            logger.error(f"WebSocket TTS error: {e}")
            # Reconnect on error
            await self.disconnect()
            raise
        finally:
            self._is_speaking = False
    
    def stop(self):
        self._stop_requested = True
    
    def is_speaking(self) -> bool:
        return self._is_speaking
