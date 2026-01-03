"""
Handles LLM interactions - adapted from voice_engine_MVP with multi-provider fallback.
"""

import logging
import asyncio
from typing import Optional, Dict, Any, List, Callable

from openai import AsyncOpenAI
import google.generativeai as genai
from groq import AsyncGroq

from config.settings import get_config, LLMConfig
from .prompt_builder import PromptBuilder

logger = logging.getLogger(__name__)


class LLMHandler:
    """Multi-provider LLM handler with fallback chain."""
    
    def __init__(self, config: Optional[LLMConfig] = None):
        """
        Initializes multi-provider LLM with fallback chain.
        
        Parameters:
            config (LLMConfig): LLM configuration
        """
        self.config = config or get_config().llm
        self._openai_client: Optional[AsyncOpenAI] = None
        self._groq_client: Optional[AsyncGroq] = None
        self._prompt_builder: Optional[PromptBuilder] = None
        
        # Configure Gemini if available
        if self.config.gemini_api_key:
            genai.configure(api_key=self.config.gemini_api_key)
    
    @property
    def openai_client(self) -> Optional[AsyncOpenAI]:
        """Lazy initialization of OpenAI client."""
        if self._openai_client is None and self.config.openai_api_key:
            self._openai_client = AsyncOpenAI(api_key=self.config.openai_api_key)
        return self._openai_client
    
    @property
    def groq_client(self) -> Optional[AsyncGroq]:
        """Lazy initialization of Groq client."""
        if self._groq_client is None and self.config.groq_api_key:
            self._groq_client = AsyncGroq(api_key=self.config.groq_api_key)
        return self._groq_client
    
    @property
    def prompt_builder(self) -> PromptBuilder:
        """Lazy initialization of prompt builder."""
        if self._prompt_builder is None:
            self._prompt_builder = PromptBuilder()
        return self._prompt_builder
    
    async def generate_response(
        self,
        user_message: str,
        context: Dict[str, Any]
    ) -> str:
        """
        Generates contextual agent response with fallback.
        
        Parameters:
            user_message (string): User's transcribed speech
            context (dict): Contains contact_info, history, service_info
            
        Returns:
            string: Generated response
        """
        providers = self.config.get_available_providers()
        
        if not providers:
            raise ValueError("No LLM providers configured")
        
        # Build messages
        system_prompt = self.prompt_builder.build_system_prompt(
            persona="default",
            contact_context=context.get("contact_info")
        )
        
        messages = self._build_messages(system_prompt, user_message, context)
        
        # Try each provider in order
        for provider in providers:
            try:
                if provider == "openai":
                    return await self._generate_openai(messages)
                elif provider == "gemini":
                    return await self._generate_gemini(messages)
                elif provider == "groq":
                    return await self._generate_groq(messages)
                elif provider == "ollama":
                    return await self._generate_ollama(messages)
            except Exception as e:
                logger.warning(f"Provider {provider} failed: {e}")
                continue
        
        raise RuntimeError("All LLM providers failed")
    
    async def generate_response_streaming(
        self,
        user_message: str,
        context: Dict[str, Any],
        chunk_callback: Callable[[str], None]
    ) -> str:
        """
        Streams response for lower latency first-word delivery.
        
        Parameters:
            user_message (string): User's transcribed speech
            context (dict): Context information
            chunk_callback (async callable): Called with each text chunk
            
        Returns:
            string: Full response
        """
        providers = self.config.get_available_providers()
        
        if not providers:
            raise ValueError("No LLM providers configured")
        
        system_prompt = self.prompt_builder.build_system_prompt(
            persona="default",
            contact_context=context.get("contact_info")
        )
        
        messages = self._build_messages(system_prompt, user_message, context)
        
        # Try streaming with each provider
        for provider in providers:
            try:
                if provider == "openai":
                    return await self._stream_openai(messages, chunk_callback)
                elif provider == "groq":
                    return await self._stream_groq(messages, chunk_callback)
                else:
                    # Fallback to non-streaming for others
                    response = await self.generate_response(user_message, context)
                    await chunk_callback(response)
                    return response
            except Exception as e:
                logger.warning(f"Streaming with {provider} failed: {e}")
                continue
        
        raise RuntimeError("All LLM providers failed")
    
    async def extract_call_summary(
        self,
        conversation: List[Dict[str, str]]
    ) -> Dict[str, Any]:
        """
        Extracts structured summary at end of call.
        
        Parameters:
            conversation (list): List of message dicts with role and content
            
        Returns:
            dict: Contains summary, outcome, key_points, next_steps
        """
        # Format conversation for analysis
        conv_text = "\n".join([
            f"{msg['role'].upper()}: {msg['content']}"
            for msg in conversation
        ])
        
        prompt = f"""Analyze this phone conversation and extract:
1. A brief summary (2-3 sentences)
2. Call outcome (one of: interested, callback_requested, not_interested, needs_info, voicemail, completed)
3. Key points discussed (list)
4. Next steps if any (list)
5. Any preferences or concerns mentioned

Conversation:
{conv_text}

Respond in JSON format:
{{
    "summary": "...",
    "outcome": "...",
    "key_points": ["..."],
    "next_steps": ["..."],
    "preferences": {{}},
    "concerns": []
}}"""
        
        messages = [
            {"role": "system", "content": "You are an expert at analyzing conversations and extracting key information. Respond only with valid JSON."},
            {"role": "user", "content": prompt}
        ]
        
        try:
            response = await self._generate_openai(messages) if self.openai_client else await self._generate_groq(messages)
            
            # Parse JSON response
            import json
            # Clean up response if needed
            response = response.strip()
            if response.startswith("```json"):
                response = response[7:]
            if response.startswith("```"):
                response = response[3:]
            if response.endswith("```"):
                response = response[:-3]
            
            return json.loads(response)
            
        except Exception as e:
            logger.error(f"Error extracting call summary: {e}")
            return {
                "summary": "Call completed",
                "outcome": "completed",
                "key_points": [],
                "next_steps": [],
                "preferences": {},
                "concerns": []
            }
    
    async def classify_intent(self, user_message: str) -> str:
        """
        Quick intent classification for routing.
        
        Parameters:
            user_message (string): User's message
            
        Returns:
            string: Intent (inquiry, complaint, scheduling, general, farewell)
        """
        prompt = f"""Classify the intent of this message into one category:
- inquiry: Asking questions about products/services
- complaint: Expressing dissatisfaction
- scheduling: Requesting appointments or callbacks
- farewell: Ending conversation
- general: Other

Message: "{user_message}"

Respond with just the category name."""
        
        messages = [
            {"role": "system", "content": "You are an intent classifier. Respond with only one word."},
            {"role": "user", "content": prompt}
        ]
        
        try:
            response = await self._generate_openai(messages) if self.openai_client else await self._generate_groq(messages)
            intent = response.strip().lower()
            valid_intents = ["inquiry", "complaint", "scheduling", "farewell", "general"]
            return intent if intent in valid_intents else "general"
        except Exception as e:
            logger.error(f"Error classifying intent: {e}")
            return "general"
    
    def _build_messages(
        self,
        system_prompt: str,
        user_message: str,
        context: Dict[str, Any]
    ) -> List[Dict[str, str]]:
        """Builds message list for LLM."""
        messages = [{"role": "system", "content": system_prompt}]
        
        # Add conversation history
        current_conversation = context.get("current_conversation", [])
        for msg in current_conversation[-10:]:  # Last 10 messages for context
            messages.append({
                "role": msg.get("role", "user"),
                "content": msg.get("content", "")
            })
        
        # Add current user message
        messages.append({"role": "user", "content": user_message})
        
        return messages
    
    async def _generate_openai(
        self,
        messages: List[Dict[str, str]]
    ) -> str:
        """Generates response using OpenAI."""
        response = await self.openai_client.chat.completions.create(
            model=self.config.openai_model,
            messages=messages,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
        )
        return response.choices[0].message.content
    
    async def _stream_openai(
        self,
        messages: List[Dict[str, str]],
        chunk_callback: Callable[[str], None]
    ) -> str:
        """Streams response using OpenAI."""
        stream = await self.openai_client.chat.completions.create(
            model=self.config.openai_model,
            messages=messages,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            stream=True,
        )
        
        full_response = ""
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                content = chunk.choices[0].delta.content
                full_response += content
                if asyncio.iscoroutinefunction(chunk_callback):
                    await chunk_callback(content)
                else:
                    chunk_callback(content)
        
        return full_response
    
    async def _generate_gemini(
        self,
        messages: List[Dict[str, str]]
    ) -> str:
        """Generates response using Google Gemini."""
        model = genai.GenerativeModel(self.config.gemini_model)
        
        # Convert messages format for Gemini
        chat = model.start_chat(history=[])
        
        # Add system context to first message
        system_content = messages[0]["content"] if messages[0]["role"] == "system" else ""
        user_messages = [m for m in messages if m["role"] == "user"]
        
        if user_messages:
            prompt = f"{system_content}\n\n{user_messages[-1]['content']}"
            response = await asyncio.to_thread(chat.send_message, prompt)
            return response.text
        
        return ""
    
    async def _generate_groq(
        self,
        messages: List[Dict[str, str]]
    ) -> str:
        """Generates response using Groq."""
        response = await self.groq_client.chat.completions.create(
            model=self.config.groq_model,
            messages=messages,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
        )
        return response.choices[0].message.content
    
    async def _stream_groq(
        self,
        messages: List[Dict[str, str]],
        chunk_callback: Callable[[str], None]
    ) -> str:
        """Streams response using Groq."""
        stream = await self.groq_client.chat.completions.create(
            model=self.config.groq_model,
            messages=messages,
            max_tokens=self.config.max_tokens,
            temperature=self.config.temperature,
            stream=True,
        )
        
        full_response = ""
        async for chunk in stream:
            if chunk.choices[0].delta.content:
                content = chunk.choices[0].delta.content
                full_response += content
                if asyncio.iscoroutinefunction(chunk_callback):
                    await chunk_callback(content)
                else:
                    chunk_callback(content)
        
        return full_response
    
    async def _generate_ollama(
        self,
        messages: List[Dict[str, str]]
    ) -> str:
        """Generates response using Ollama (local)."""
        import httpx
        
        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{self.config.ollama_base_url}/api/chat",
                json={
                    "model": self.config.ollama_model,
                    "messages": messages,
                    "stream": False,
                },
                timeout=30.0
            )
            response.raise_for_status()
            return response.json()["message"]["content"]
