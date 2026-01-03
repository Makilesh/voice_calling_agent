"""
Handles Twilio webhook callbacks for call events.
"""

import logging
from typing import Optional

from fastapi import FastAPI, Request, Response, WebSocket
from twilio.twiml.voice_response import VoiceResponse, Connect, Stream

from config.settings import get_config

logger = logging.getLogger(__name__)


class WebhookHandler:
    """Handles Twilio webhooks and WebSocket connections."""
    
    def __init__(
        self,
        app: FastAPI,
        call_manager,
        media_stream_handler,
        context_manager,
        contact_manager
    ):
        """
        Registers webhook routes with FastAPI server.
        
        Parameters:
            app: FastAPI application instance
            call_manager: CallManager instance
            media_stream_handler: MediaStreamHandler instance
            context_manager: ContextManager instance
            contact_manager: ContactManager instance
        """
        self.app = app
        self.call_manager = call_manager
        self.media_stream_handler = media_stream_handler
        self.context_manager = context_manager
        self.contact_manager = contact_manager
        self.config = get_config()
        
        self._setup_routes()
    
    def _setup_routes(self):
        """Registers all webhook routes."""
        
        @self.app.post("/webhook/voice")
        async def handle_incoming_call(request: Request):
            return await self._handle_incoming_call(request)
        
        @self.app.post("/webhook/voice/outbound")
        async def handle_outbound_call(request: Request):
            return await self._handle_outbound_call(request)
        
        @self.app.post("/webhook/status")
        async def handle_call_status(request: Request):
            return await self._handle_call_status(request)
        
        @self.app.websocket("/media-stream/{call_sid}")
        async def websocket_endpoint(websocket: WebSocket, call_sid: str):
            await self._handle_media_stream(websocket, call_sid)
        
        @self.app.websocket("/media-stream")
        async def websocket_endpoint_default(websocket: WebSocket):
            await self._handle_media_stream(websocket, None)
    
    async def _handle_incoming_call(self, request: Request) -> Response:
        """
        Handles incoming call, returns TwiML to connect WebSocket.
        
        Parameters:
            request: FastAPI Request
            
        Returns:
            TwiML Response connecting to media stream
        """
        form_data = await request.form()
        call_sid = form_data.get("CallSid", "")
        from_number = form_data.get("From", "")
        to_number = form_data.get("To", "")
        
        logger.info(f"Incoming call {call_sid} from {from_number} to {to_number}")
        
        # Look up or create contact
        contact = self.contact_manager.get_contact_by_phone(from_number)
        if not contact:
            contact_id = self.contact_manager.create_contact(
                phone_number=from_number,
                metadata={"source": "inbound_call"}
            )
        else:
            contact_id = contact["id"]
            
            # Check do-not-call
            if contact.get("do_not_call"):
                logger.info(f"Contact {contact_id} is on do-not-call list")
                response = VoiceResponse()
                response.say("Thank you for calling. Goodbye.")
                response.hangup()
                return Response(content=str(response), media_type="application/xml")
        
        # Store call context
        self.call_manager.update_call_status(
            call_sid,
            status="answered",
            contact_id=contact_id,
            direction="inbound"
        )
        
        # Generate TwiML to connect media stream
        response = VoiceResponse()
        connect = Connect()
        
        base_url = self.config.twilio.webhook_base_url.rstrip("/")
        ws_url = base_url.replace("https://", "wss://").replace("http://", "ws://")
        
        stream = Stream(url=f"{ws_url}/media-stream/{call_sid}")
        stream.parameter(name="contact_id", value=contact_id)
        connect.append(stream)
        response.append(connect)
        
        return Response(content=str(response), media_type="application/xml")
    
    async def _handle_outbound_call(self, request: Request) -> Response:
        """
        Handles outbound call answer, returns TwiML for media stream.
        
        Parameters:
            request: FastAPI Request
            
        Returns:
            TwiML Response connecting to media stream
        """
        form_data = await request.form()
        call_sid = form_data.get("CallSid", "")
        call_status = form_data.get("CallStatus", "")
        answered_by = form_data.get("AnsweredBy", "human")
        
        logger.info(f"Outbound call {call_sid} answered by {answered_by}")
        
        # Get contact ID from active calls
        active_call = self.call_manager.get_active_call(call_sid)
        contact_id = active_call.get("contact_id", "") if active_call else ""
        
        # Handle answering machine
        if answered_by in ["machine_start", "machine_end_beep"]:
            logger.info(f"Call {call_sid} answered by machine")
            response = VoiceResponse()
            response.say("Hello, this is a message from Shamla Tech. Please call us back at your convenience.")
            response.hangup()
            
            # Update call outcome
            self.call_manager.update_call_status(call_sid, "voicemail")
            return Response(content=str(response), media_type="application/xml")
        
        # Human answered - connect media stream
        response = VoiceResponse()
        connect = Connect()
        
        base_url = self.config.twilio.webhook_base_url.rstrip("/")
        ws_url = base_url.replace("https://", "wss://").replace("http://", "ws://")
        
        stream = Stream(url=f"{ws_url}/media-stream/{call_sid}")
        stream.parameter(name="contact_id", value=contact_id)
        connect.append(stream)
        response.append(connect)
        
        return Response(content=str(response), media_type="application/xml")
    
    async def _handle_call_status(self, request: Request) -> Response:
        """
        Processes call status webhook (completed, failed, busy, no-answer).
        
        Parameters:
            request: FastAPI Request
        """
        form_data = await request.form()
        call_sid = form_data.get("CallSid", "")
        call_status = form_data.get("CallStatus", "")
        duration = form_data.get("CallDuration", "0")
        
        logger.info(f"Call {call_sid} status: {call_status}, duration: {duration}s")
        
        # Map Twilio status to our outcome
        status_mapping = {
            "completed": "completed",
            "busy": "busy",
            "no-answer": "no_answer",
            "failed": "failed",
            "canceled": "canceled",
        }
        
        outcome = status_mapping.get(call_status, call_status)
        
        # Update call manager
        self.call_manager.update_call_status(
            call_sid,
            status=outcome,
            duration=int(duration) if duration else 0
        )
        
        # Remove from active calls if terminal status
        if call_status in ["completed", "busy", "no-answer", "failed", "canceled"]:
            call_data = self.call_manager.remove_active_call(call_sid)
            
            if call_data and call_data.get("contact_id"):
                # Finalize in context if not already done via media stream
                await self.context_manager.finalize_call(
                    call_sid=call_sid,
                    outcome=outcome,
                    summary={"duration": duration, "status": call_status}
                )
        
        return Response(content="OK", media_type="text/plain")
    
    async def _handle_media_stream(
        self,
        websocket: WebSocket,
        call_sid: Optional[str]
    ):
        """
        Handles WebSocket connection for Twilio Media Streams.
        
        Parameters:
            websocket: WebSocket connection
            call_sid: Optional call SID from URL
        """
        # Get contact_id from call manager if we have call_sid
        contact_id = ""
        if call_sid:
            active_call = self.call_manager.get_active_call(call_sid)
            if active_call:
                contact_id = active_call.get("contact_id", "")
        
        # Delegate to media stream handler
        await self.media_stream_handler.handle_websocket(
            websocket=websocket,
            call_sid=call_sid or "unknown",
            contact_id=contact_id
        )
