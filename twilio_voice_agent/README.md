# Twilio Voice Calling Agent

Production-ready voice calling agent using Twilio for telephony with LLM-powered conversations.

## Features

- **Outbound Calling**: Make automated calls using Twilio
- **Inbound Handling**: Handle incoming customer calls
- **Natural Conversations**: LLM-powered responses with low latency (<800ms)
- **Context Awareness**: Remembers previous interactions with contacts
- **Campaign Management**: Bulk calling with scheduling and tracking
- **Multi-Provider LLM**: Fallback chain (OpenAI → Gemini → Groq)

## Quick Start

### 1. Installation

```bash
pip install -r requirements.txt
```

### 2. Environment Setup

```bash
cp .env.example .env
# Edit .env with your credentials
```

### 3. Initialize Database

```bash
python -m src.database.db_manager --init
```

### 4. Test Connection

```bash
python scripts/test_connection.py
```

### 5. Start Server

**Development (with ngrok):**
```bash
ngrok http 8000
# Copy ngrok URL to WEBHOOK_BASE_URL in .env
python -m src.main --mode server --port 8000
```

**Production:**
```bash
python -m src.main --mode server --host 0.0.0.0 --port 8000
```

## Usage

### Make Single Call
```bash
python scripts/make_call.py --to +1234567890 --name "John Smith"
```

### Import Contacts
```bash
python scripts/import_contacts.py --file contacts.csv
```

### Run Campaign
```bash
python -m src.main --mode campaign --campaign-id camp_001
```

### View Call History
```bash
python -m src.main --mode history --phone +1234567890
```

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                    Twilio Voice Agent                        │
├─────────────────────────────────────────────────────────────┤
│  FastAPI Server                                              │
│  ├── Webhook Handler (incoming/outbound calls)              │
│  └── WebSocket Handler (media streams)                      │
├─────────────────────────────────────────────────────────────┤
│  Voice Pipeline                                              │
│  ├── STT: Deepgram (telephony optimized)                    │
│  ├── LLM: OpenAI → Gemini → Groq (fallback)                │
│  └── TTS: Cartesia AI (8kHz mulaw)                          │
├─────────────────────────────────────────────────────────────┤
│  Context Management                                          │
│  ├── Contact Manager (CRM-like)                             │
│  ├── Call History & Summaries                               │
│  └── Campaign Tracking                                       │
├─────────────────────────────────────────────────────────────┤
│  SQLite Database                                             │
│  ├── Contacts                                                │
│  ├── Calls & Messages                                        │
│  └── Campaigns                                               │
└─────────────────────────────────────────────────────────────┘
```

## Configuration

### Required Environment Variables

| Variable | Description |
|----------|-------------|
| `TWILIO_ACCOUNT_SID` | Twilio Account SID |
| `TWILIO_AUTH_TOKEN` | Twilio Auth Token |
| `TWILIO_PHONE_NUMBER` | Your Twilio phone number |
| `WEBHOOK_BASE_URL` | Public URL for webhooks |
| `OPENAI_API_KEY` | OpenAI API key |
| `DEEPGRAM_API_KEY` | Deepgram API key |
| `CARTESIA_API_KEY` | Cartesia API key |

### Optional Environment Variables

| Variable | Default | Description |
|----------|---------|-------------|
| `GEMINI_API_KEY` | - | Fallback LLM |
| `GROQ_API_KEY` | - | Fallback LLM |
| `DATABASE_PATH` | `./data/contacts.db` | SQLite path |
| `LOG_LEVEL` | `INFO` | Logging level |
| `MAX_CONCURRENT_CALLS` | `5` | Max simultaneous calls |

## Customization

### Change Agent Persona
Edit `data/knowledge/scripts.json`:
```json
{
  "persona": {
    "name": "Alex",
    "company": "Your Company",
    "tone": "warm and professional"
  }
}
```

### Add Services
Edit `data/knowledge/services.json`:
```json
{
  "services": [
    {
      "name": "Your Service",
      "description": "Service description",
      "pricing": {"starter": "$99/month"}
    }
  ]
}
```

### Change Voice
Update `CARTESIA_VOICE_ID` in `.env`

## Performance Targets

| Metric | Target |
|--------|--------|
| Call connection to first speech | < 2 seconds |
| Response latency | < 800ms |
| Context retrieval | < 100ms |

## License

MIT License
