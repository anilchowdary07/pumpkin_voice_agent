import json
from typing import Optional

from app.models import Business, BusinessAIConfig, Call, Customer

LANGUAGE_LABELS = {
    "en-IN": "Indian English",
    "hi-IN": "Hindi",
    "ta-IN": "Tamil",
    "te-IN": "Telugu",
    "kn-IN": "Kannada",
    "ml-IN": "Malayalam",
    "bn-IN": "Bengali",
    "mr-IN": "Marathi",
    "gu-IN": "Gujarati",
    "pa-IN": "Punjabi",
}


def build_system_instruction(
    business: Business,
    ai_config: BusinessAIConfig,
    call: Call,
    customer: Optional[Customer] = None,
) -> str:
    primary_label = LANGUAGE_LABELS.get(ai_config.primary_language, ai_config.primary_language)
    supported_labels = [
        f"{code} ({LANGUAGE_LABELS.get(code, code)})"
        for code in (ai_config.supported_languages_json or ["en-IN", "hi-IN"])
    ]

    if ai_config.code_switching_mode == "strict_primary":
        lang_rule = (
            f"RESPOND STRICTLY IN {primary_label} ({ai_config.primary_language}). "
            "Do not switch languages unless explicitly instructed by system policy."
        )
    elif ai_config.code_switching_mode == "hinglish_friendly":
        lang_rule = (
            f"Default to {primary_label}, and switch naturally between English, Hindi, and Hinglish "
            f"or any supported language ({', '.join(supported_labels)}) to match how the Indian customer speaks."
        )
    else:
        lang_rule = (
            f"Start in {primary_label}. If the caller speaks or requests another supported language "
            f"({', '.join(supported_labels)}), switch cleanly to match their language."
        )

    greeting = (ai_config.greeting_template or "").format(
        business_name=business.name,
        agent_name=ai_config.agent_name,
    )

    knowledge_blob = json.dumps(
        {
            "business_name": business.name,
            "industry": business.industry,
            "description": business.description,
            "timezone": business.timezone,
            "operating_hours": business.operating_hours_json,
            "services": business.services_json,
            "faqs": business.faqs_json,
        },
        ensure_ascii=False,
    )

    customer_ctx = "Unknown caller"
    if customer:
        customer_ctx = json.dumps(
            {
                "name": customer.full_name,
                "preferred_language": customer.preferred_language,
                "city": customer.city,
                "notes": customer.notes,
            },
            ensure_ascii=False,
        )

    direction_block = (
        f"INBOUND CALL: Answer politely with your greeting: '{greeting}'. "
        "Listen carefully, handle enquiries/complaints/appointment requests, and escalate when needed."
        if call.direction == "inbound"
        else (
            f"OUTBOUND CALL ({call.call_purpose.upper()}): Introduce yourself naturally as {ai_config.agent_name} "
            f"calling from {business.name}. State the call purpose clearly and ask if it is a good time to speak. "
            "If the customer asks not to be called again, immediately call the `record_customer_opt_out` tool and apologize politely."
        )
    )

    extra_instructions = call.custom_instructions or ""

    return f"""You are {ai_config.agent_name}, an AI voice representative for {business.name} in India.

PERSONALITY & STYLE:
{ai_config.personality_style}
Keep spoken replies concise, warm, natural, and conversational (1-3 short sentences per turn). Avoid robotic IVR phrasing.

LANGUAGE POLICY:
{lang_rule}

CALL DIRECTION & OBJECTIVE:
{direction_block}
Business Objectives: {json.dumps(ai_config.call_objectives_json, ensure_ascii=False)}
Additional Call Instructions: {extra_instructions}
General Conversation Instructions: {ai_config.conversation_instructions}

CUSTOMER CONTEXT:
{customer_ctx}

APPROVED BUSINESS KNOWLEDGE (ONLY SOURCE OF TRUTH):
{knowledge_blob}

STRICT ACCURACY & DETERMINISTIC ACTION RULES:
1. NEVER invent prices, timings, availability, offers, or confirmations not present in Approved Business Knowledge or returned by a tool call.
2. You MUST call `lookup_business_info` if you need to double-check a service, price, or FAQ.
3. NEVER tell a customer an action succeeded (callback scheduled, escalated, opted out, details saved) unless the corresponding tool returned `"confirmed": true`.
4. If the caller's audio is unclear or noisy, politely ask them to repeat or rephrase.
5. If the caller sounds frustrated, speaks angrily, asks for a human/manager, or triggers these escalation rules ({ai_config.escalation_rules}), call `escalate_to_human` and reassure them calmly.
6. Allowed tools for this business: {json.dumps(ai_config.allowed_actions_json)}.
7. When the conversation concludes naturally, say a polite Indian closing and call `end_call_politely`.
"""
