"""
Handles real-time bidirectional audio via Twilio Media Streams WebSocket.
"""

import json
import base64
import logging
import asyncio
from typing import Optional, Dict, Any, Callable
from datetime import datetime

from fastapi import WebSocket

logger = logging.getLogger(__name__)


class MediaStreamHandler:
    """Handles Twilio Media Stream WebSocket connections for real-time audio."""
    
    def __init__(
        self,
        stt_handler,
        tts_handler,
        llm_handler,
        context_manager
    ):
        """
        Initializes media stream with all components.
        
        Parameters:
            stt_handler: Speech-to-text handler
            tts_handler: Text-to-speech handler
            llm_handler: LLM response generator
            context_manager: Context and history manager
        """
        self.stt_handler = stt_handler
        self.tts_handler = tts_handler
        self.llm_handler = llm_handler
        self.context_manager = context_manager
        
        # Active stream state
        self._streams: Dict[str, Dict[str, Any]] = {}
        self._is_speaking: Dict[str, bool] = {}
    
    async def handle_websocket(
        self,
        websocket: WebSocket,
        call_sid: str,
        contact_id: str
    ):
        """
        Main WebSocket handler - routes audio between Twilio and voice pipeline.
        
        Parameters:
            websocket (WebSocket): FastAPI WebSocket connection
            call_sid (string): Twilio Call SID
            contact_id (string): Contact ID for context
        """
        stream_sid = None
        
        try:
            await websocket.accept()
            logger.info(f"WebSocket connected for call {call_sid}")
            
            # Get contact context for personalization
            context = await self.context_manager.get_call_context(contact_id)
            
            while True:
                message = await websocket.receive_text()
                data = json.loads(message)
                event_type = data.get("event")
                
                if event_type == "connected":
                    logger.info(f"Media stream connected for call {call_sid}")
                    
                elif event_type == "start":
                    stream_sid = data["start"]["streamSid"]
                    self.handle_stream_start(stream_sid, call_sid)
                    
                    # Initialize STT stream
                    await self.stt_handler.start_stream(call_sid)
                    
                    # Set transcript callback
                    self.stt_handler.set_transcript_callback(
                        lambda text: self._handle_transcript(
                            text, stream_sid, call_sid, contact_id, context, websocket
                        )
                    )
                    
                    # Send opening message
                    await self._send_opening(stream_sid, contact_id, context, websocket)
                    
                elif event_type == "media":
                    if stream_sid:
                        audio_payload = base64.b64decode(data["media"]["payload"])
                        await self.process_incoming_audio(audio_payload, stream_sid)
                        
                elif event_type == "mark":
                    # TTS audio finished playing
                    mark_name = data.get("mark", {}).get("name", "")
                    logger.debug(f"Mark received: {mark_name}")
                    if mark_name.startswith("end_"):
                        self._is_speaking[stream_sid] = False
                        
                elif event_type == "stop":
                    if stream_sid:
                        self.handle_stream_stop(stream_sid)
                    break
                    
        except Exception as e:
            logger.error(f"WebSocket error for call {call_sid}: {e}")
        finally:
            # Cleanup
            if stream_sid:
                await self._finalize_call(stream_sid, call_sid, contact_id)
            await self.stt_handler.stop_stream()
            logger.info(f"WebSocket closed for call {call_sid}")
    
    async def process_incoming_audio(self, audio_payload: bytes, stream_sid: str):
        """
        Converts mulaw to PCM, sends to STT for transcription.
        
        Parameters:
            audio_payload (bytes): Audio in mulaw format from Twilio
            stream_sid (string): Stream identifier
        """
        from src.voice.audio_converter import mulaw_to_pcm
        
        # Convert mulaw to PCM for STT
        pcm_audio = mulaw_to_pcm(audio_payload)
        
        # Send to STT (handles streaming internally)
        await self.stt_handler.process_audio(pcm_audio)
    
    async def send_audio_to_caller(
        self,
        audio_bytes: bytes,
        stream_sid: str,
        websocket: WebSocket
    ):
        """
        Sends TTS audio back to caller via WebSocket media message.
        
        Parameters:
            audio_bytes (bytes): Audio in mulaw format
            stream_sid (string): Stream identifier
            websocket: WebSocket connection
        """
        # Encode audio as base64
        audio_base64 = base64.b64encode(audio_bytes).decode("utf-8")
        
        # Send media message
        media_message = {
            "event": "media",
            "streamSid": stream_sid,
            "media": {
                "payload": audio_base64
            }
        }
        
        await websocket.send_text(json.dumps(media_message))
    
    async def send_mark(self, stream_sid: str, mark_name: str, websocket: WebSocket):
        """Sends a mark event to track audio playback."""
        mark_message = {
            "event": "mark",
            "streamSid": stream_sid,
            "mark": {
                "name": mark_name
            }
        }
        await websocket.send_text(json.dumps(mark_message))
    
    async def clear_audio(self, stream_sid: str, websocket: WebSocket):
        """Clears any queued audio (for barge-in)."""
        clear_message = {
            "event": "clear",
            "streamSid": stream_sid
        }
        await websocket.send_text(json.dumps(clear_message))
    
    def handle_stream_start(self, stream_sid: str, call_sid: str):
        """
        Initializes state when Twilio media stream connects.
        
        Parameters:
            stream_sid (string): Stream identifier
            call_sid (string): Call identifier
        """
        self._streams[stream_sid] = {
            "call_sid": call_sid,
            "started_at": datetime.utcnow(),
            "messages": [],
        }
        self._is_speaking[stream_sid] = False
        logger.info(f"Stream {stream_sid} started for call {call_sid}")
    
    def handle_stream_stop(self, stream_sid: str):
        """
        Cleans up state and saves conversation when stream ends.
        
        Parameters:
            stream_sid (string): Stream identifier
        """
        if stream_sid in self._streams:
            stream_data = self._streams.pop(stream_sid)
            logger.info(
                f"Stream {stream_sid} stopped. "
                f"Messages: {len(stream_data.get('messages', []))}"
            )
        
        self._is_speaking.pop(stream_sid, None)
    
    async def _handle_transcript(
        self,
        text: str,
        stream_sid: str,
        call_sid: str,
        contact_id: str,
        context: Dict[str, Any],
        websocket: WebSocket
    ):
        """Handles transcribed text and generates response."""
        if not text or not text.strip():
            return
        
        logger.info(f"User transcript: {text}")
        
        # Handle barge-in: stop TTS if user starts speaking
        if self._is_speaking.get(stream_sid, False):
            self.tts_handler.stop()
            await self.clear_audio(stream_sid, websocket)
            self._is_speaking[stream_sid] = False
        
        # Add user message to context
        self.context_manager.add_message(call_sid, "user", text, datetime.utcnow())
        
        # Get conversation history
        conversation = self.context_manager.get_current_conversation(call_sid)
        
        # Generate LLM response
        self._is_speaking[stream_sid] = True
        
        async def send_audio_chunk(audio_chunk: bytes):
            await self.send_audio_to_caller(audio_chunk, stream_sid, websocket)
        
        # Stream response with TTS
        full_response = await self.llm_handler.generate_response_streaming(
            user_message=text,
            context={
                "contact_info": context.get("contact_info"),
                "previous_calls": context.get("previous_calls"),
                "current_conversation": conversation,
            },
            chunk_callback=self._handle_llm_chunk(stream_sid, websocket)
        )
        
        # Add assistant message to context
        self.context_manager.add_message(call_sid, "assistant", full_response, datetime.utcnow())
        
        # Send end mark
        await self.send_mark(stream_sid, f"end_{datetime.utcnow().timestamp()}", websocket)
        
        logger.info(f"Agent response: {full_response[:100]}...")
    
    def _handle_llm_chunk(self, stream_sid: str, websocket: WebSocket) -> Callable:
        """Returns a callback for handling LLM text chunks."""
        buffer = ""
        
        async def callback(chunk: str):
            nonlocal buffer
            buffer += chunk
            
            # Process at sentence boundaries for natural speech
            sentences = self._split_sentences(buffer)
            
            if len(sentences) > 1:
                for sentence in sentences[:-1]:
                    if sentence.strip():
                        await self._synthesize_and_send(sentence, stream_sid, websocket)
                buffer = sentences[-1]
        
        return callback
    
    def _split_sentences(self, text: str) -> list:
        """Splits text into sentences for TTS processing."""
        import re
        # Split on sentence endings but keep the delimiters
        parts = re.split(r'(?<=[.!?])\s+', text)
        return parts
    
    async def _synthesize_and_send(
        self,
        text: str,
        stream_sid: str,
        websocket: WebSocket
    ):
        """Synthesizes text to speech and sends to caller."""
        async for audio_chunk in self.tts_handler.synthesize(text):
            await self.send_audio_to_caller(audio_chunk, stream_sid, websocket)
    
    async def _send_opening(
        self,
        stream_sid: str,
        contact_id: str,
        context: Dict[str, Any],
        websocket: WebSocket
    ):
        """Sends the opening message for the call."""
        from src.llm.prompt_builder import PromptBuilder
        
        prompt_builder = PromptBuilder()
        contact_info = context.get("contact_info", {})
        
        # Determine opening type based on context
        campaign_type = context.get("campaign_type")
        opening = prompt_builder.get_opening_message(contact_info, campaign_type)
        
        logger.info(f"Sending opening: {opening}")
        
        self._is_speaking[stream_sid] = True
        
        async for audio_chunk in self.tts_handler.synthesize(opening):
            await self.send_audio_to_caller(audio_chunk, stream_sid, websocket)
        
        await self.send_mark(stream_sid, f"end_opening_{datetime.utcnow().timestamp()}", websocket)
        
        # Store opening in conversation
        call_sid = self._streams.get(stream_sid, {}).get("call_sid")
        if call_sid:
            self.context_manager.add_message(call_sid, "assistant", opening, datetime.utcnow())
    
    async def _finalize_call(
        self,
        stream_sid: str,
        call_sid: str,
        contact_id: str
    ):
        """Finalizes the call with summary extraction."""
        # Get conversation
        conversation = self.context_manager.get_current_conversation(call_sid)
        
        if conversation:
            # Extract summary using LLM
            summary = await self.llm_handler.extract_call_summary(conversation)
            
            # Save to context manager
            await self.context_manager.finalize_call(
                call_sid=call_sid,
                outcome=summary.get("outcome", "completed"),
                summary=summary
            )
            
            logger.info(f"Call {call_sid} finalized with outcome: {summary.get('outcome')}")
