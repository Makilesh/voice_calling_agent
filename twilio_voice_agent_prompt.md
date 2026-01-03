TWILIO VOICE CALLING AGENT - PROBLEM DESCRIPTION
=================================================

PROBLEM STATEMENT
-----------------

Build a production-ready voice calling agent using Twilio for telephony, adapted from the voice_engine_MVP(https://github.com/Makilesh/voice_engine_MVP) architecture. The system should:

1. Make outbound calls to customers using pre-configured Twilio phone numbers
2. Handle inbound calls from customers inquiring about services
3. Conduct natural voice conversations with low latency (under 800ms end-to-end)
4. Maintain conversation context and history across multiple calls with the same contact
5. Personalize responses based on previous interactions (what was discussed, interests, concerns)
6. Support call scheduling, callbacks, and campaign management
7. Log all interactions for analytics and compliance
8. Allow easy customization of scripts, personas, and service information

Architecture Adaptation from voice_engine_MVP:
- LLM Handler: Reuse multi-provider fallback (OpenAI to Gemini to Groq to Ollama)
- TTS: Adapt Cartesia engine for Twilio 8kHz mulaw format
- STT: Replace RealtimeSTT with Deepgram (optimized for telephony audio)
- Config: Extend existing config.py pattern for Twilio settings
- Context: Add persistent storage for cross-call memory

Target Performance:
- Call connection to first agent speech: under 2 seconds
- Response latency during conversation: under 800ms
- Call quality: Clear audio with minimal artifacts
- Context retrieval: under 100ms for contact history lookup


CORE REQUIREMENTS
-----------------

Twilio Integration:
- Outbound calling via Twilio REST API
- Inbound call handling via TwiML webhooks
- Real-time audio streaming via Twilio Media Streams (WebSocket)
- Call status callbacks for tracking
- Support for multiple Twilio phone numbers

Voice Processing:
- Real-time speech-to-text using Deepgram or AssemblyAI (optimized for telephony)
- Text-to-speech using ElevenLabs or Cartesia (natural voice quality)
- Audio format: 8kHz mulaw for Twilio compatibility
- Bidirectional audio streaming

Conversation Intelligence:
- LLM-powered response generation (OpenAI GPT-4o-mini primary)
- Multi-provider fallback (OpenAI to Gemini to Groq)
- Context-aware responses based on call history
- Service knowledge base integration
- Objection handling and script adherence

Contact and Context Management:
- SQLite database for contact information and call history
- Conversation summaries stored per contact
- Key information extraction (interests, concerns, preferences)
- Call outcome tracking (interested, callback, not interested, voicemail)

Campaign Management:
- Bulk calling campaigns with contact lists
- Call scheduling and retry logic
- Do-not-call list compliance
- Rate limiting to avoid Twilio throttling


FILE STRUCTURE
--------------

twilio_voice_agent/
    .env.example
    .env
    .gitignore
    requirements.txt
    README.md
    
    config/
        __init__.py
        settings.py
        twilio_config.py
    
    src/
        __init__.py
        main.py
        server.py
        
        twilio_integration/
            __init__.py
            call_manager.py
            media_stream_handler.py
            webhook_handler.py
        
        voice/
            __init__.py
            stt_handler.py
            tts_handler.py
            audio_converter.py
        
        llm/
            __init__.py
            llm_handler.py
            prompt_builder.py
        
        context/
            __init__.py
            context_manager.py
            contact_manager.py
        
        campaign/
            __init__.py
            campaign_manager.py
            dialer.py
        
        knowledge/
            __init__.py
            service_info.py
        
        database/
            __init__.py
            db_manager.py
            models.py
    
    data/
        contacts.db
        knowledge/
            services.json
            scripts.json
    
    scripts/
        make_call.py
        import_contacts.py
        test_connection.py


PURPOSE OF FILES AND IMPORTANT METHODS
--------------------------------------

CONFIG FILES
............

config/settings.py
    Purpose: Central configuration management following the pattern from voice_engine_MVP config.py
    
    class AppConfig
        Purpose: Main application configuration dataclass with validation
        Fields: twilio, llm, tts, stt, memory, debug_mode, log_level
    
    class TwilioConfig
        Fields: account_sid, auth_token, phone_numbers, webhook_base_url
    
    class LLMConfig
        Purpose: Reused from reference - multi-provider configuration
        Fields: openai_model, gemini_model, groq_model, ollama_model, max_tokens, temperature, max_retries
    
    class TTSConfig
        Fields: cartesia_api_key, cartesia_voice_id, sample_rate (8000 for Twilio)
    
    class STTConfig
        Fields: deepgram_api_key, model, language
    
    def load_config()
        Parameters: None
        Returns: AppConfig instance
        Description: Loads and validates all configuration from environment
    
    def get_config()
        Parameters: None
        Returns: AppConfig singleton
        Description: Returns current configuration instance

config/twilio_config.py
    Purpose: Twilio-specific settings and phone number management
    
    def get_available_number()
        Parameters: None
        Returns: string phone number
        Description: Returns next available Twilio number for outbound calls
    
    def validate_twilio_credentials()
        Parameters: None
        Returns: bool success
        Description: Validates Twilio credentials by making test API call


TWILIO INTEGRATION FILES
........................

src/twilio_integration/call_manager.py
    Purpose: Manages outbound calls and call lifecycle through Twilio API
    
    class CallManager
        def __init__(config)
            Parameters: config (TwilioConfig)
            Description: Initializes Twilio client with credentials
        
        async def make_call(to_number, contact_id, campaign_id=None)
            Parameters: to_number (string), contact_id (string), campaign_id (string or None)
            Returns: string call_sid
            Description: Initiates outbound call and returns Twilio call SID
        
        async def end_call(call_sid)
            Parameters: call_sid (string)
            Returns: bool success
            Description: Terminates active call
        
        def get_call_status(call_sid)
            Parameters: call_sid (string)
            Returns: dict with status, duration, timestamps
            Description: Retrieves current status of call from Twilio

src/twilio_integration/media_stream_handler.py
    Purpose: Handles real-time bidirectional audio via Twilio Media Streams WebSocket
    
    class MediaStreamHandler
        def __init__(stt_handler, tts_handler, llm_handler, context_manager)
            Parameters: All handler instances for voice processing pipeline
            Description: Initializes media stream with all components
        
        async def handle_websocket(websocket, call_sid, contact_id)
            Parameters: websocket (WebSocket), call_sid (string), contact_id (string)
            Returns: None
            Description: Main WebSocket handler - routes audio between Twilio and voice pipeline
        
        async def process_incoming_audio(audio_payload, stream_sid)
            Parameters: audio_payload (bytes in mulaw), stream_sid (string)
            Returns: None
            Description: Converts mulaw to PCM, sends to STT for transcription
        
        async def send_audio_to_caller(audio_bytes, stream_sid)
            Parameters: audio_bytes (bytes), stream_sid (string)
            Returns: None
            Description: Sends TTS audio back to caller via WebSocket media message
        
        def handle_stream_start(stream_sid, call_sid)
            Parameters: stream_sid (string), call_sid (string)
            Returns: None
            Description: Initializes state when Twilio media stream connects
        
        def handle_stream_stop(stream_sid)
            Parameters: stream_sid (string)
            Returns: None
            Description: Cleans up state and saves conversation when stream ends

src/twilio_integration/webhook_handler.py
    Purpose: Handles Twilio webhook callbacks for call events
    
    class WebhookHandler
        def __init__(app)
            Parameters: app (FastAPI instance)
            Description: Registers webhook routes with FastAPI server
        
        async def handle_incoming_call(request)
            Parameters: request (FastAPI Request)
            Returns: TwiML Response connecting to media stream
            Description: Handles incoming call, returns TwiML to connect WebSocket
        
        async def handle_outbound_call(request)
            Parameters: request (FastAPI Request)
            Returns: TwiML Response connecting to media stream
            Description: Handles outbound call answer, returns TwiML for media stream
        
        async def handle_call_status(call_sid, status, duration)
            Parameters: call_sid (string), status (string), duration (int)
            Returns: None
            Description: Processes call status webhook (completed, failed, busy, no-answer)


VOICE PROCESSING FILES
......................

src/voice/stt_handler.py
    Purpose: Real-time speech-to-text using Deepgram (optimized for telephony 8kHz audio)
    
    class STTHandler
        def __init__(config)
            Parameters: config (STTConfig)
            Description: Initializes Deepgram streaming client
        
        async def start_stream(call_sid)
            Parameters: call_sid (string)
            Returns: None
            Description: Opens Deepgram WebSocket for streaming transcription
        
        async def process_audio(audio_chunk)
            Parameters: audio_chunk (bytes - PCM 8kHz)
            Returns: string partial_transcript or None
            Description: Sends audio to Deepgram, returns interim results
        
        async def get_final_transcript()
            Parameters: None
            Returns: string final_transcript
            Description: Returns finalized transcript when utterance completes
        
        def set_transcript_callback(callback)
            Parameters: callback (async callable)
            Description: Sets callback for real-time transcript updates
        
        async def stop_stream()
            Parameters: None
            Returns: None
            Description: Closes Deepgram streaming connection

src/voice/tts_handler.py
    Purpose: Text-to-speech using Cartesia AI adapted for Twilio (8kHz mulaw output)
    
    class TTSHandler
        def __init__(config)
            Parameters: config (TTSConfig)
            Description: Initializes Cartesia client for telephony audio
        
        async def synthesize(text)
            Parameters: text (string)
            Returns: AsyncGenerator yielding audio chunks (8kHz mulaw)
            Description: Streams synthesized speech in Twilio-compatible format
        
        async def synthesize_and_stream(text, send_callback)
            Parameters: text (string), send_callback (async callable)
            Returns: None
            Description: Synthesizes and streams directly to callback for lowest latency
        
        def stop()
            Parameters: None
            Returns: None
            Description: Stops current synthesis immediately (for barge-in)
        
        def is_speaking()
            Parameters: None
            Returns: bool
            Description: Returns True if currently synthesizing/streaming audio

src/voice/audio_converter.py
    Purpose: Converts audio between Twilio format (8kHz mulaw) and processing format (PCM)
    
    def mulaw_to_pcm(mulaw_bytes)
        Parameters: mulaw_bytes (bytes)
        Returns: bytes (PCM 16-bit)
        Description: Converts 8kHz mulaw from Twilio to PCM for STT
    
    def pcm_to_mulaw(pcm_bytes, source_rate)
        Parameters: pcm_bytes (bytes), source_rate (int - typically 22050 from Cartesia)
        Returns: bytes (8kHz mulaw)
        Description: Converts PCM from TTS to 8kHz mulaw for Twilio
    
    def resample_audio(audio_bytes, source_rate, target_rate)
        Parameters: audio_bytes (bytes), source_rate (int), target_rate (int)
        Returns: bytes resampled audio
        Description: Resamples audio between sample rates


LLM HANDLER FILES
.................

src/llm/llm_handler.py
    Purpose: Handles LLM interactions - adapted from voice_engine_MVP with Twilio context
    
    class LLMHandler
        def __init__(config)
            Parameters: config (LLMConfig)
            Description: Initializes multi-provider LLM with fallback chain
        
        async def generate_response(user_message, context)
            Parameters: user_message (string), context (dict with contact_info, history, service_info)
            Returns: string response
            Description: Generates contextual agent response
        
        async def generate_response_streaming(user_message, context, chunk_callback)
            Parameters: user_message (string), context (dict), chunk_callback (async callable)
            Returns: string full_response
            Description: Streams response for lower latency first-word delivery
        
        async def extract_call_summary(conversation)
            Parameters: conversation (list of message dicts)
            Returns: dict with summary, outcome, key_points, next_steps
            Description: Extracts structured summary at end of call
        
        async def classify_intent(user_message)
            Parameters: user_message (string)
            Returns: string intent (inquiry, complaint, scheduling, general, farewell)
            Description: Quick intent classification for routing

src/llm/prompt_builder.py
    Purpose: Builds context-aware prompts for the LLM
    
    class PromptBuilder
        def __init__(service_info)
            Parameters: service_info (ServiceInfo instance)
            Description: Initializes with service knowledge base
        
        def build_system_prompt(persona, contact_context)
            Parameters: persona (string), contact_context (dict or None)
            Returns: string system prompt
            Description: Builds system prompt with persona and contact history
        
        def build_conversation_context(contact_info, call_history, current_call)
            Parameters: contact_info (dict), call_history (list), current_call (list)
            Returns: string formatted context
            Description: Formats context from contact info and previous calls
        
        def get_opening_message(contact_info, campaign_type)
            Parameters: contact_info (dict), campaign_type (string or None)
            Returns: string opening message
            Description: Returns personalized opening based on contact and campaign


CONTEXT MANAGEMENT FILES
........................

src/context/context_manager.py
    Purpose: Manages conversation context within and across calls
    
    class ContextManager
        def __init__(db_manager)
            Parameters: db_manager (DBManager instance)
            Description: Initializes context management with database
        
        async def get_call_context(contact_id)
            Parameters: contact_id (string)
            Returns: dict with contact_info, previous_calls, preferences, last_topics
            Description: Retrieves full context for personalized conversation
        
        def add_message(call_sid, role, content, timestamp)
            Parameters: call_sid (string), role (string), content (string), timestamp (datetime)
            Returns: None
            Description: Adds message to current call conversation
        
        def get_current_conversation(call_sid)
            Parameters: call_sid (string)
            Returns: list of message dicts
            Description: Returns messages from current call
        
        async def finalize_call(call_sid, outcome, summary)
            Parameters: call_sid (string), outcome (string), summary (dict)
            Returns: None
            Description: Saves call summary and updates contact record with learnings

src/context/contact_manager.py
    Purpose: Manages contact information and preferences
    
    class ContactManager
        def __init__(db_manager)
            Parameters: db_manager (DBManager instance)
            Description: Initializes contact management
        
        def get_contact(contact_id)
            Parameters: contact_id (string)
            Returns: dict contact info or None
            Description: Retrieves contact by ID
        
        def get_contact_by_phone(phone_number)
            Parameters: phone_number (string)
            Returns: dict contact info or None
            Description: Retrieves or creates contact by phone number
        
        def create_contact(phone_number, name=None, email=None, metadata=None)
            Parameters: phone_number (string), name (string), email (string), metadata (dict)
            Returns: string contact_id
            Description: Creates new contact record
        
        def update_contact(contact_id, updates)
            Parameters: contact_id (string), updates (dict)
            Returns: bool success
            Description: Updates contact information and preferences
        
        def add_to_do_not_call(contact_id, reason)
            Parameters: contact_id (string), reason (string)
            Returns: None
            Description: Adds contact to do-not-call list
        
        def get_call_history(contact_id)
            Parameters: contact_id (string)
            Returns: list of call summary dicts
            Description: Gets all previous call summaries with contact


CAMPAIGN MANAGEMENT FILES
.........................

src/campaign/campaign_manager.py
    Purpose: Manages calling campaigns and contact lists
    
    class CampaignManager
        def __init__(db_manager, call_manager)
            Parameters: db_manager (DBManager), call_manager (CallManager)
            Description: Initializes campaign management
        
        def create_campaign(name, contact_ids, script_type, schedule)
            Parameters: name (string), contact_ids (list), script_type (string), schedule (dict)
            Returns: string campaign_id
            Description: Creates new calling campaign
        
        async def start_campaign(campaign_id)
            Parameters: campaign_id (string)
            Returns: bool success
            Description: Starts campaign execution
        
        def pause_campaign(campaign_id)
            Parameters: campaign_id (string)
            Returns: bool success
            Description: Pauses active campaign
        
        def get_campaign_stats(campaign_id)
            Parameters: campaign_id (string)
            Returns: dict with total, called, answered, outcomes breakdown
            Description: Returns campaign statistics
        
        def get_next_contact(campaign_id)
            Parameters: campaign_id (string)
            Returns: dict contact info or None
            Description: Gets next uncalled contact in campaign

src/campaign/dialer.py
    Purpose: Handles automated dialing with rate limiting
    
    class Dialer
        def __init__(call_manager, config)
            Parameters: call_manager (CallManager), config (DialerConfig)
            Description: Initializes dialer with rate limiting
        
        async def start_dialing(campaign_id, callback)
            Parameters: campaign_id (string), callback (async callable for call completion)
            Returns: None
            Description: Starts automated dialing for campaign
        
        async def stop_dialing()
            Parameters: None
            Returns: None
            Description: Stops automated dialing
        
        def set_concurrent_calls(max_concurrent)
            Parameters: max_concurrent (int, 1-10)
            Returns: None
            Description: Sets maximum simultaneous outbound calls


KNOWLEDGE BASE FILES
....................

src/knowledge/service_info.py
    Purpose: Manages service information and FAQs for the agent
    
    class ServiceInfo
        def __init__(knowledge_path)
            Parameters: knowledge_path (string path to services.json)
            Description: Loads service knowledge from JSON
        
        def get_service_info(service_name)
            Parameters: service_name (string)
            Returns: dict with description, features, pricing or None
            Description: Returns info about specific service
        
        def get_all_services()
            Parameters: None
            Returns: list of service dicts
            Description: Returns all available services
        
        def search_services(query)
            Parameters: query (string)
            Returns: list of matching service dicts
            Description: Searches services by keyword
        
        def get_faq_answer(question)
            Parameters: question (string)
            Returns: string answer or None
            Description: Returns FAQ answer if question matches


DATABASE FILES
..............

src/database/db_manager.py
    Purpose: Manages SQLite database connections and operations
    
    class DBManager
        def __init__(db_path)
            Parameters: db_path (string)
            Description: Initializes database and creates tables if needed
        
        def execute(query, params=())
            Parameters: query (string), params (tuple)
            Returns: cursor result
            Description: Executes SQL query with parameters
        
        def fetch_one(query, params=())
            Parameters: query (string), params (tuple)
            Returns: dict row or None
            Description: Fetches single row as dictionary
        
        def fetch_all(query, params=())
            Parameters: query (string), params (tuple)
            Returns: list of dict rows
            Description: Fetches all matching rows
        
        def insert(table, data)
            Parameters: table (string), data (dict)
            Returns: int last_row_id
            Description: Inserts row and returns ID

src/database/models.py
    Purpose: Defines database schema
    
    Tables:
        contacts: id, phone_number, name, email, created_at, metadata_json, do_not_call
        calls: id, contact_id, call_sid, direction, started_at, ended_at, outcome, summary_json
        messages: id, call_id, role, content, timestamp
        campaigns: id, name, status, script_type, created_at, started_at
        campaign_contacts: id, campaign_id, contact_id, status, called_at


SERVER AND MAIN FILES
.....................

src/server.py
    Purpose: FastAPI server handling webhooks and WebSocket connections
    
    class VoiceAgentServer
        def __init__(config)
            Parameters: config (AppConfig)
            Description: Initializes FastAPI with all routes and handlers
        
        def setup_routes()
            Parameters: None
            Returns: None
            Description: Registers HTTP webhook and WebSocket routes
        
        Routes:
            POST /webhook/voice - Incoming call webhook
            POST /webhook/voice/outbound - Outbound call answer webhook
            POST /webhook/status - Call status callback
            WebSocket /media-stream - Twilio Media Stream connection
        
        def run(host, port)
            Parameters: host (string), port (int)
            Returns: None
            Description: Starts uvicorn server

src/main.py
    Purpose: Application entry point and CLI
    
    def main()
        Parameters: None
        Returns: None
        Description: Main entry point, parses arguments and starts appropriate mode
    
    async def start_server(config)
        Parameters: config (AppConfig)
        Returns: None
        Description: Starts the webhook server
    
    async def make_single_call(phone_number, contact_name=None)
        Parameters: phone_number (string), contact_name (string or None)
        Returns: string call_sid
        Description: Makes single outbound call
    
    async def run_campaign(campaign_id)
        Parameters: campaign_id (string)
        Returns: None
        Description: Runs campaign dialing mode


RUNNING COMMANDS
----------------

Installation:
    pip install -r requirements.txt

Environment Setup:
    cp .env.example .env
    
    Edit .env with your credentials:
        TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
        TWILIO_AUTH_TOKEN=your_auth_token
        TWILIO_PHONE_NUMBER=+1234567890
        WEBHOOK_BASE_URL=https://your-domain.com
        
        OPENAI_API_KEY=sk-your-openai-key
        GEMINI_API_KEY=your-gemini-key (optional fallback)
        GROQ_API_KEY=your-groq-key (optional fallback)
        
        DEEPGRAM_API_KEY=your-deepgram-key
        CARTESIA_API_KEY=sk_car_your-cartesia-key

Initialize Database:
    python -m src.database.db_manager --init

Test Twilio Connection:
    python scripts/test_connection.py

Start Server (Production):
    python -m src.main --mode server --host 0.0.0.0 --port 8000

Start Server (Development with ngrok):
    ngrok http 8000
    (Copy ngrok URL to WEBHOOK_BASE_URL in .env)
    python -m src.main --mode server --port 8000

Make Single Outbound Call:
    python scripts/make_call.py --to +1234567890

Make Call with Contact Name:
    python scripts/make_call.py --to +1234567890 --name "John Smith"

Import Contacts from CSV:
    python scripts/import_contacts.py --file contacts.csv

Run Campaign:
    python -m src.main --mode campaign --campaign-id camp_001

View Call History:
    python -m src.main --mode history --phone +1234567890


EXPECTED OUTPUT
---------------

Server Startup:
    ==================================================
    Twilio Voice Calling Agent v1.0
    ==================================================
    Loading configuration... Done
    Validating Twilio credentials... Connected
    Initializing database... Done
    Loading service knowledge... Done (8 services, 24 FAQs)
    
    LLM Providers: OPENAI -> GEMINI -> GROQ (with fallback)
    STT: Deepgram (telephony optimized)
    TTS: Cartesia AI (8kHz mulaw output)
    
    Webhook URL: https://abc123.ngrok.io/webhook/voice
    Media Stream: wss://abc123.ngrok.io/media-stream
    
    Server running on 0.0.0.0:8000
    Ready to handle calls!
    ==================================================

Outbound Call Session:
    [14:32:15] Initiating call to +1234567890
    [14:32:15] Contact: John Smith (3 previous calls)
    [14:32:15] Last call: 5 days ago - discussed AI services, interested in demo
    [14:32:16] Call SID: CA1234567890abcdef
    [14:32:18] Call answered
    [14:32:18] Media stream connected
    [14:32:19] Playing opening...
    [14:32:19] Agent: "Hi John! This is Alex from Shamla Tech. We spoke last week about our AI services. You mentioned wanting to schedule a demo - is now a good time to discuss that?"
    [14:32:25] User transcript: "Yes, I've been thinking about it. What's the pricing?"
    [14:32:26] Agent: "Great question! Our AI solutions start at $99 per month for the starter tier, which includes..."
    [14:32:45] User transcript: "That sounds reasonable. Can you send me the details?"
    [14:32:46] Agent: "Absolutely! I'll send that to your email right after this call. Should I also schedule a quick demo for later this week?"
    [14:33:02] User transcript: "Sure, Thursday afternoon works."
    [14:33:03] Agent: "Perfect! I've noted Thursday afternoon for your demo. You'll receive a calendar invite shortly. Anything else I can help with today?"
    [14:33:12] User transcript: "No, that's all. Thanks!"
    [14:33:13] Agent: "Thank you, John! Looking forward to the demo. Have a great day!"
    [14:33:18] Call ended (Duration: 1m 3s)
    
    Call Summary:
      Outcome: interested_demo_scheduled
      Key Points: Discussed pricing, scheduled Thursday demo
      Next Steps: Send pricing email, calendar invite for Thursday PM
      Contact Updated: demo_scheduled=true, preferred_time=afternoon

Inbound Call Session:
    [15:10:33] Incoming call from +1987654321
    [15:10:33] Contact lookup... Found: Jane Doe
    [15:10:33] Previous interactions: 2 calls, last discussed blockchain services
    [15:10:34] Call answered, media stream connected
    [15:10:35] Agent: "Hi Jane! Thanks for calling Shamla Tech. I see we've chatted before about blockchain. What can I help you with today?"
    [15:10:42] User transcript: "Hi! Yes, I wanted to follow up on the blockchain integration you mentioned."
    [15:10:43] Agent: "Of course! Last time we discussed how our blockchain service could help with your supply chain tracking..."

Campaign Progress Display:
    ==================================================
    Campaign: Q1 Customer Outreach
    Status: Running
    ==================================================
    Progress: 47/150 contacts (31%)
    
    Outcomes:
      Interested: 12 (26%)
      Callback Scheduled: 8 (17%)
      Not Interested: 15 (32%)
      No Answer: 9 (19%)
      Voicemail: 3 (6%)
    
    Active Calls: 2
    Avg Call Duration: 2m 15s
    ==================================================

Call Context Example (stored in database):
    Contact: John Smith
    Phone: +1234567890
    Total Calls: 4
    
    Learned Preferences:
      - Interested in: AI services, automation
      - Budget range: $100-200/month
      - Decision timeline: Q1
      - Preferred contact time: afternoons
      - Communication style: direct, data-focused
    
    Recent Call Summary (Jan 15):
      - Discussed AI pricing tiers
      - Scheduled demo for Thursday
      - Send pricing PDF to email
    
    Previous Call Summary (Jan 10):
      - Initial interest in AI solutions
      - Asked about integration options
      - Requested follow-up call


ENVIRONMENT VARIABLES
---------------------

Required - Twilio:
    TWILIO_ACCOUNT_SID=ACxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
    TWILIO_AUTH_TOKEN=your_auth_token_here
    TWILIO_PHONE_NUMBER=+1234567890
    WEBHOOK_BASE_URL=https://your-domain.com

Required - LLM (at least one):
    OPENAI_API_KEY=sk-your-openai-key

Optional - LLM Fallbacks:
    GEMINI_API_KEY=your-gemini-key
    GROQ_API_KEY=your-groq-key
    OLLAMA_ENABLED=false
    OLLAMA_BASE_URL=http://localhost:11434

Required - Voice:
    DEEPGRAM_API_KEY=your-deepgram-key
    CARTESIA_API_KEY=sk_car_your-cartesia-key

Optional - Settings:
    DATABASE_PATH=./data/contacts.db
    LOG_LEVEL=INFO
    DEBUG=false
    MAX_CONCURRENT_CALLS=5


DEPENDENCIES
------------

Core:
    fastapi>=0.100.0
    uvicorn>=0.23.0
    websockets>=11.0
    python-dotenv>=1.0.0
    httpx>=0.24.0

Twilio:
    twilio>=8.0.0

Voice - STT:
    deepgram-sdk>=3.0.0

Voice - TTS:
    cartesia>=1.0.0

LLM:
    openai>=1.0.0
    google-generativeai>=0.3.0

Audio Processing:
    audioop-lts>=0.2.0
    scipy>=1.10.0
    numpy>=1.24.0

Database:
    aiosqlite>=0.19.0

Utilities:
    pydantic>=2.0.0
    colorlog>=6.7.0


CUSTOMIZATION GUIDE
-------------------

To customize the agent persona:
    Edit data/knowledge/scripts.json
    Modify persona_name, tone, and speaking_style fields
    Update opening and closing messages for different scenarios

To add services:
    Edit data/knowledge/services.json
    Add service with name, description, features, pricing
    Add related FAQs

To modify conversation flow:
    Edit src/llm/prompt_builder.py
    Adjust build_system_prompt() for different personas
    Update context formatting in build_conversation_context()

To change voice:
    Update CARTESIA_VOICE_ID in .env
    Options: Brooke (warm female), Clyde (professional male), Eddie (casual male)

To adjust call timing:
    Edit config/settings.py
    Modify callable_hours_start, callable_hours_end
    Adjust retry_delays for callback scheduling

To add new call outcomes:
    Edit src/context/context_manager.py
    Add outcome type to VALID_OUTCOMES
    Update finalize_call() to handle new outcome


DATA FILES FORMAT
-----------------

services.json:
    {
        "services": [
            {
                "name": "AI Solutions",
                "description": "Cutting-edge artificial intelligence services",
                "features": ["Machine Learning", "NLP", "Computer Vision"],
                "pricing": {
                    "starter": "$99/month",
                    "professional": "$299/month",
                    "enterprise": "Custom"
                }
            }
        ],
        "faqs": [
            {
                "question": "What AI services do you offer?",
                "answer": "We offer machine learning, natural language processing, and computer vision solutions."
            }
        ]
    }

scripts.json:
    {
        "persona": {
            "name": "Alex",
            "company": "Shamla Tech",
            "tone": "warm and professional",
            "speaking_style": "conversational, uses contractions"
        },
        "openings": {
            "new_contact": "Hi! This is {persona_name} from {company}. How are you today?",
            "returning_contact": "Hi {contact_name}! Great to speak with you again. Last time we discussed {last_topic}.",
            "callback": "Hi {contact_name}, this is {persona_name} calling back as requested."
        },
        "closings": {
            "interested": "Wonderful! I'll send that information right over. Thanks for your time!",
            "not_interested": "No problem at all. Feel free to reach out if anything changes. Have a great day!",
            "callback_scheduled": "Perfect, I've noted that down. Talk to you then!"
        }
    }

contacts.csv (for import):
    phone_number,name,email,company,notes
    +1234567890,John Smith,john@example.com,Acme Inc,Interested in AI
    +1987654321,Jane Doe,jane@example.com,Tech Corp,Previous customer
