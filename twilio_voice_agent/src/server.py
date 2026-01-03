"""
FastAPI server handling webhooks and WebSocket connections for Twilio Voice Agent.
"""

import logging
from typing import Optional

import uvicorn
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware

from config.settings import AppConfig, get_config
from src.database.db_manager import DBManager
from src.twilio_integration.call_manager import CallManager
from src.twilio_integration.media_stream_handler import MediaStreamHandler
from src.twilio_integration.webhook_handler import WebhookHandler
from src.voice.stt_handler import STTHandler
from src.voice.tts_handler import TTSHandler
from src.llm.llm_handler import LLMHandler
from src.llm.prompt_builder import PromptBuilder
from src.context.context_manager import ContextManager
from src.context.contact_manager import ContactManager
from src.knowledge.service_info import ServiceInfo
from src.campaign.campaign_manager import CampaignManager
from src.campaign.dialer import Dialer

logger = logging.getLogger(__name__)


class VoiceAgentServer:
    """Main server class for the Twilio Voice Calling Agent."""
    
    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initializes FastAPI with all routes and handlers.
        
        Parameters:
            config (AppConfig): Application configuration
        """
        self.config = config or get_config()
        
        # Initialize FastAPI app
        self.app = FastAPI(
            title="Twilio Voice Calling Agent",
            description="Production-ready voice calling agent with LLM-powered conversations",
            version="1.0.0"
        )
        
        # Add CORS middleware
        self.app.add_middleware(
            CORSMiddleware,
            allow_origins=["*"],
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )
        
        # Initialize components
        self._init_components()
        
        # Setup routes
        self._setup_routes()
        
        # Setup startup/shutdown events
        self._setup_events()
    
    def _init_components(self):
        """Initializes all server components."""
        # Database
        self.db_manager = DBManager(self.config.memory.database_path)
        
        # Knowledge base
        self.service_info = ServiceInfo()
        
        # Voice handlers
        self.stt_handler = STTHandler(self.config.stt)
        self.tts_handler = TTSHandler(self.config.tts)
        
        # LLM
        self.prompt_builder = PromptBuilder(self.service_info)
        self.llm_handler = LLMHandler(self.config.llm)
        
        # Context management
        self.context_manager = ContextManager(self.db_manager)
        self.contact_manager = ContactManager(self.db_manager)
        
        # Twilio integration
        self.call_manager = CallManager(self.config.twilio)
        self.media_stream_handler = MediaStreamHandler(
            stt_handler=self.stt_handler,
            tts_handler=self.tts_handler,
            llm_handler=self.llm_handler,
            context_manager=self.context_manager
        )
        
        # Campaign management
        self.campaign_manager = CampaignManager(self.db_manager, self.call_manager)
        self.dialer = Dialer(self.call_manager, self.config.dialer)
        self.dialer.set_campaign_manager(self.campaign_manager)
        
        # Webhook handler (registers routes)
        self.webhook_handler = WebhookHandler(
            app=self.app,
            call_manager=self.call_manager,
            media_stream_handler=self.media_stream_handler,
            context_manager=self.context_manager,
            contact_manager=self.contact_manager
        )
        
        logger.info("All components initialized")
    
    def _setup_routes(self):
        """Registers additional HTTP routes."""
        
        @self.app.get("/")
        async def root():
            return {
                "name": "Twilio Voice Calling Agent",
                "version": "1.0.0",
                "status": "running"
            }
        
        @self.app.get("/health")
        async def health_check():
            return {
                "status": "healthy",
                "components": {
                    "database": self.db_manager.table_exists("contacts"),
                    "llm": bool(self.config.llm.get_available_providers()),
                    "twilio": bool(self.config.twilio.account_sid),
                }
            }
        
        @self.app.get("/stats")
        async def get_stats():
            return {
                "active_calls": self.call_manager.get_active_calls_count(),
                "dialer_status": self.dialer.get_status(),
                "contacts_count": self.db_manager.count("contacts"),
                "calls_count": self.db_manager.count("calls"),
            }
        
        # Campaign routes
        @self.app.get("/api/campaigns")
        async def list_campaigns():
            return self.campaign_manager.list_campaigns()
        
        @self.app.get("/api/campaigns/{campaign_id}/stats")
        async def get_campaign_stats(campaign_id: str):
            return self.campaign_manager.get_campaign_stats(campaign_id)
        
        @self.app.post("/api/campaigns/{campaign_id}/start")
        async def start_campaign(campaign_id: str):
            success = await self.campaign_manager.start_campaign(campaign_id)
            return {"success": success}
        
        @self.app.post("/api/campaigns/{campaign_id}/pause")
        async def pause_campaign(campaign_id: str):
            success = self.campaign_manager.pause_campaign(campaign_id)
            return {"success": success}
        
        # Contact routes
        @self.app.get("/api/contacts")
        async def list_contacts(limit: int = 50):
            return self.db_manager.fetch_all(
                "SELECT * FROM contacts ORDER BY created_at DESC LIMIT ?",
                (limit,)
            )
        
        @self.app.get("/api/contacts/{contact_id}")
        async def get_contact(contact_id: str):
            return self.contact_manager.get_contact(contact_id)
        
        @self.app.get("/api/contacts/{contact_id}/history")
        async def get_contact_history(contact_id: str):
            return self.contact_manager.get_call_history(contact_id)
        
        # Call routes
        @self.app.post("/api/calls")
        async def make_call(request: Request):
            data = await request.json()
            phone_number = data.get("phone_number")
            contact_name = data.get("name")
            
            # Get or create contact
            contact = self.contact_manager.get_contact_by_phone(phone_number)
            if not contact:
                contact_id = self.contact_manager.create_contact(
                    phone_number=phone_number,
                    name=contact_name
                )
            else:
                contact_id = contact["id"]
            
            # Make call
            call_sid = await self.call_manager.make_call(
                to_number=phone_number,
                contact_id=contact_id
            )
            
            # Create call record
            self.contact_manager.create_call_record(
                contact_id=contact_id,
                call_sid=call_sid,
                direction="outbound"
            )
            
            return {"call_sid": call_sid, "contact_id": contact_id}
        
        @self.app.delete("/api/calls/{call_sid}")
        async def end_call(call_sid: str):
            success = await self.call_manager.end_call(call_sid)
            return {"success": success}
    
    def _setup_events(self):
        """Sets up startup and shutdown event handlers."""
        
        @self.app.on_event("startup")
        async def startup():
            logger.info("="*50)
            logger.info("Twilio Voice Calling Agent v1.0")
            logger.info("="*50)
            logger.info(f"Webhook URL: {self.config.twilio.webhook_base_url}/webhook/voice")
            logger.info(f"LLM Providers: {' -> '.join(self.config.llm.get_available_providers()).upper()}")
            logger.info(f"Database: {self.config.memory.database_path}")
            logger.info("="*50)
        
        @self.app.on_event("shutdown")
        async def shutdown():
            logger.info("Shutting down...")
            # Stop any active dialing
            await self.dialer.stop_dialing()
    
    def run(self, host: str = "0.0.0.0", port: int = 8000):
        """
        Starts uvicorn server.
        
        Parameters:
            host (string): Host to bind to
            port (int): Port to listen on
        """
        uvicorn.run(
            self.app,
            host=host,
            port=port,
            log_level=self.config.log_level.lower()
        )


def create_app(config: Optional[AppConfig] = None) -> FastAPI:
    """
    Factory function to create FastAPI app.
    
    Parameters:
        config: Optional AppConfig
        
    Returns:
        FastAPI application instance
    """
    server = VoiceAgentServer(config)
    return server.app


# For running with uvicorn directly: uvicorn src.server:app
app = create_app()
