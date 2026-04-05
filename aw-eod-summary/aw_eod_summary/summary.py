import logging

import google.generativeai as genai

from .collector import DayData
from .prompt import SYSTEM_PROMPT, build_user_message

logger = logging.getLogger(__name__)


def generate_summary(data: DayData, model: str) -> str:
    """Generate an EOD summary using the Google Gemini API."""
    user_message = build_user_message(data)

    logger.info(f"Sending {len(user_message)} chars to {model}")

    gemini = genai.GenerativeModel(
        model_name=model,
        system_instruction=SYSTEM_PROMPT,
    )
    response = gemini.generate_content(user_message)

    return response.text
