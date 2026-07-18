"""
llm_client.py
--------------
Every LLM call in this app — for every agent — goes through this one module.

Originally written against the Anthropic Messages API; now rewritten against
Groq's OpenAI-compatible Chat Completions API (free tier, no card required —
see https://console.groq.com/keys). No other file in this project changed to
make this swap: agents.py, workflow.py, and dashboard.py only ever call the
functions below, never a provider SDK directly. That isolation was a
deliberate architecture decision from the first build (see ARCHITECTURE.md),
and this rewrite is what actually put it to the test.

Bootcamp concepts demonstrated here:
  Week 1  (LLMs and APIs)          -> get_client(), call_llm()
  Week 2  (Prompting)              -> system/user prompt separation used by every agent
  Week 3  (Handling API Keys)      -> get_client() key resolution order
  Week 5  (Agentic AI - Tools)     -> call_with_tools() implements an OpenAI-style
                                       tool-use loop, so an agent can decide *for
                                       itself* whether and how many times to call a tool.
  Week 5  (Multimodal AI)          -> call_llm_vision_json() sends resume page images
                                       straight to a vision-capable Groq model when a
                                       PDF has no text layer.
"""

import os
import re
import json
import base64
import time

import streamlit as st
from groq import Groq, RateLimitError
from json_repair import repair_json

# ---------------------------------------------------------------------------
# Model selection
# ---------------------------------------------------------------------------
# Groq's model lineup changes often, and several previously-common models
# (llama-3.3-70b-versatile, llama-3.1-8b-instant, qwen/qwen3-32b,
# meta-llama/llama-4-scout-17b-16e-instruct) were deprecated in mid-2026 on
# the free/developer tier. The two below are Groq's current recommended
# production models. If you see a "model decommissioned" error, check
# https://console.groq.com/docs/models for the current lineup and update
# the strings below — every agent in agents.py is unaffected either way.
MODEL_OPTIONS = {
    "GPT-OSS 120B (best quality)": "openai/gpt-oss-120b",
    "GPT-OSS 20B (fastest / lightest)": "openai/gpt-oss-20b",
}
DEFAULT_MODEL_LABEL = "GPT-OSS 120B (best quality)"

# Vision-capable model, used only by call_llm_vision_json() for the scanned-PDF
# fallback. As of writing, Groq's vision lineup runs through "Preview" models
# (evaluation-only, can change with little notice per Groq's own docs) rather
# than a Production-tier vision model — see ARCHITECTURE.md for the trade-off.
VISION_MODEL = "qwen/qwen3.6-27b"


def current_model() -> str:
    label = st.session_state.get("model_label", DEFAULT_MODEL_LABEL)
    return MODEL_OPTIONS.get(label, MODEL_OPTIONS[DEFAULT_MODEL_LABEL])


# ---------------------------------------------------------------------------
# Client / key handling
# ---------------------------------------------------------------------------
def _get_secret(name: str):
    try:
        return st.secrets[name]
    except Exception:
        return None


def get_client() -> Groq:
    """
    Resolves the API key in priority order:
      1. Streamlit secrets (used on Streamlit Community Cloud)
      2. Local environment variable / .env file (used for local dev)
    This app runs on the deployer's own key, set once, rather than asking
    each visitor to bring their own. Get a free key (no card required) at
    https://console.groq.com/keys
    """
    api_key = _get_secret("GROQ_API_KEY") or os.environ.get("GROQ_API_KEY")
    if not api_key:
        raise RuntimeError(
            "No Groq API key found. Set GROQ_API_KEY in a .env file for local "
            "use, or in Streamlit secrets once deployed. Free keys: "
            "https://console.groq.com/keys"
        )
    return Groq(api_key=api_key)


def _with_retry(fn, max_retries: int = 3):
    """
    Groq's free tier has real per-minute rate limits, and one resume analysis
    fires several sequential agent calls — so a plain exponential backoff on
    RateLimitError meaningfully improves reliability. Deliberately simple
    (fixed backoff, not parsed retry-after headers) since that's a pattern
    that's easy to get right without a live account to test error responses
    against; see ARCHITECTURE.md.
    """
    for attempt in range(max_retries):
        try:
            return fn()
        except RateLimitError:
            if attempt == max_retries - 1:
                raise
            time.sleep(2 ** (attempt + 1))


# ---------------------------------------------------------------------------
# Basic text calls
# ---------------------------------------------------------------------------
def call_llm(system: str, user: str, max_tokens: int = 1500, temperature: float = 0.4, json_mode: bool = False) -> str:
    client = get_client()
    kwargs = dict(
        model=current_model(),
        max_completion_tokens=max_tokens,
        temperature=temperature,
        messages=[
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ],
    )
    if json_mode:
        kwargs["response_format"] = {"type": "json_object"}
    resp = _with_retry(lambda: client.chat.completions.create(**kwargs))
    return resp.choices[0].message.content or ""


def extract_json(text: str) -> dict:
    """
    Pulls a JSON object out of a model response.

    Uses json_repair as the actual parser instead of a strict json.loads().
    A real user hit a parse failure during testing: the model quoted a
    project name with an unescaped double quote inside a JSON string value,
    which breaks a strict parser but not a forgiving one. json_repair
    handles that along with the other common LLM JSON mistakes (trailing
    commas, missing commas, stray markdown fences) without needing this
    function to guess at regex fixes for each one. See ARCHITECTURE.md.
    """
    text = text.strip()
    if not text:
        raise ValueError("Empty response from the model, nothing to parse as JSON.")
    result = repair_json(text, return_objects=True)
    if not isinstance(result, dict):
        raise ValueError(f"Response did not contain a JSON object: {text[:200]!r}")
    return result


def call_llm_json(system: str, user: str, max_tokens: int = 2000, temperature: float = 0.3) -> dict:
    """
    Calls the LLM expecting a JSON object back.

    Three layers of defense, the first two added after the real parse
    failure above: response_format=json_object constrains Groq's own
    generation to valid JSON at the source; extract_json() parses with a
    forgiving repair-based parser rather than a strict one; and up to two
    self-repair retries remain on top of both, now with the exact parser
    error included so the model knows specifically what broke instead of
    guessing at it a second time.
    """
    strict_system = system + "\n\nRespond with ONLY a valid JSON object. No markdown fences, no commentary."
    raw = call_llm(strict_system, user, max_tokens, temperature, json_mode=True)

    for _ in range(2):
        try:
            return extract_json(raw)
        except (json.JSONDecodeError, ValueError) as e:
            fix_prompt = (
                f"Your previous response could not be parsed as JSON. The exact "
                f"parser error was: {e}\n\nYour previous response was:\n\n{raw}\n\n"
                "Return ONLY the corrected, valid JSON object. Nothing else."
            )
            raw = call_llm(strict_system, fix_prompt, max_tokens, temperature, json_mode=True)

    return extract_json(raw)


# ---------------------------------------------------------------------------
# Multimodal (vision) calls — used for scanned/image-only resume PDFs
# ---------------------------------------------------------------------------
def call_llm_vision_json(system: str, user_text: str, images: list, max_tokens: int = 2000) -> dict:
    client = get_client()
    content = [{"type": "text", "text": user_text}]
    for img_bytes in images:
        b64 = base64.b64encode(img_bytes).decode("utf-8")
        content.append({"type": "image_url", "image_url": {"url": f"data:image/png;base64,{b64}"}})

    strict_system = system + "\n\nRespond with ONLY a valid JSON object. No markdown fences, no commentary."
    # response_format=json_object is deliberately not added here. VISION_MODEL
    # is Groq's Preview tier (see the note near its definition above), and
    # this build has no way to confirm that parameter is fully supported on
    # it without a live key. This path still gets the extract_json() upgrade
    # above, which is provider-agnostic and doesn't depend on that support.
    resp = _with_retry(
        lambda: client.chat.completions.create(
            model=VISION_MODEL,
            max_completion_tokens=max_tokens,
            messages=[
                {"role": "system", "content": strict_system},
                {"role": "user", "content": content},
            ],
        )
    )
    raw = resp.choices[0].message.content or ""
    return extract_json(raw)


# ---------------------------------------------------------------------------
# Agentic tool-use loop (Week 5: Tools)
# ---------------------------------------------------------------------------
def _to_groq_tool(tool: dict) -> dict:
    """
    agents.py defines tools once, in a provider-neutral shape
    (name/description/input_schema). This is the one place that translates
    to the OpenAI-compatible shape Groq's API expects — the reason
    agents.py itself never had to change when the provider did.
    """
    return {
        "type": "function",
        "function": {
            "name": tool["name"],
            "description": tool["description"],
            "parameters": tool["input_schema"],
        },
    }


def call_with_tools(
    system: str,
    user: str,
    tools: list,
    tool_executor,
    max_tokens: int = 2500,
    max_turns: int = 6,
) -> str:
    """
    Runs an OpenAI-style tool-use loop against Groq. The model decides on its
    own whether to call a tool, which tool, with what input, and how many
    times — this is the core difference between "an LLM call with a RAG step
    glued on" and an actually agentic step.

    tool_executor(tool_name: str, tool_input: dict) -> str
        Executes a single tool call and returns its result as a string.
    """
    client = get_client()
    groq_tools = [_to_groq_tool(t) for t in tools]
    messages = [
        {"role": "system", "content": system},
        {"role": "user", "content": user},
    ]

    for _ in range(max_turns):
        resp = _with_retry(
            lambda: client.chat.completions.create(
                model=current_model(),
                max_completion_tokens=max_tokens,
                messages=messages,
                tools=groq_tools,
                tool_choice="auto",
            )
        )
        message = resp.choices[0].message
        messages.append(message)

        if not message.tool_calls:
            return message.content or ""

        for tool_call in message.tool_calls:
            try:
                tool_input = json.loads(tool_call.function.arguments)
            except json.JSONDecodeError:
                tool_input = {}
            result_text = tool_executor(tool_call.function.name, tool_input)
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tool_call.id,
                    "name": tool_call.function.name,
                    "content": result_text,
                }
            )

    # Ran out of turns — ask once, plainly, for whatever the model has so far.
    messages.append({"role": "user", "content": "Please give your final answer now, without using any more tools."})
    resp = _with_retry(
        lambda: client.chat.completions.create(
            model=current_model(), max_completion_tokens=max_tokens, messages=messages
        )
    )
    return resp.choices[0].message.content or ""
