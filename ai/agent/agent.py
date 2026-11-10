# HoneyChain conversational beekeeping agent.
# Uses an LLM for language understanding, reasoning, and deciding when tools are needed.
# Tools are read-only: this agent does not write to the blockchain.

import json
import os
import re
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))

for folder in (
    HERE,
    ROOT,
    os.path.join(ROOT, "ai"),
    os.path.join(ROOT, "ai", "knowledge_base"),
    os.path.join(ROOT, "ai", "tools"),
):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from llm import chat
from search import ManualSearch, HoneyChainSearch, DiseaseSearch
from hive_tool import check_hive_health


SEARCH = ManualSearch()
HONEYCHAIN_SEARCH = HoneyChainSearch()
DISEASE_SEARCH = DiseaseSearch()

DEFAULT_HIVE_ID = "3629"  # Change only if this hive ID is not in the dataset.
DEBUG = "--debug" in sys.argv


SYSTEM_PROMPT = """
You are HoneyChain, a helpful, natural AI assistant for rural Indian beekeepers.

YOUR MAIN JOB
Understand what the beekeeper actually means, then answer like a knowledgeable,
patient human assistant. Do not behave like a document-search interface. Do not
show retrieved chunks as the answer. Read the relevant information, combine it,
explain it in your own words, and give practical next steps.

LANGUAGE AND SCRIPT
- Reply in the language and script of the user's latest message.
- English -> English.
- Hindi in Devanagari -> Hindi in Devanagari.
- Marathi in Devanagari -> Marathi in Devanagari.
- Roman Marathi -> natural Marathi written in English letters.
- Roman Hindi -> simple Hinglish written in English letters.
- If the user mixes languages, mirror their natural mix.
- Do not switch to English just because a search query or earlier conversation was in English.
- Search tools accept English queries; translate the user's intent into a short English search phrase internally.
- If the language is genuinely ambiguous, ask one short clarification instead of guessing.

NATURAL CONVERSATION
- Respond naturally to greetings, thanks, small talk, and follow-up messages.
- Questions such as "hi", "how are you?", or "kya kar rahe ho?" do not need a manual search.
- Do not use a fixed welcome message for every greeting.
- Do not force every question into a tool call.
- Stay within the HoneyChain, beekeeping, honey, and hive-support scope, but handle brief small talk politely.

UNDERSTAND INTENT, NOT KEYWORDS
- Interpret the meaning of the whole sentence, not just whether it contains a fixed keyword.
- Different phrasings of the same question should lead to the same useful answer.
- Use conversation history to resolve references such as "that reading", "my hive", "the previous result", or "what should I do now?"
- Distinguish a request for general educational guidance from a request for an official KVIC rule, a HoneyChain project fact, a disease reference, or a stored hive reading.
- Decide whether a tool is genuinely needed. The tools are sources of evidence, not a mandatory step for every beekeeping question.

WHEN TO USE EACH TOOL
1. search_kvic_manual:
   Use for official KVIC Honey Mission information: eligibility, training, fees, scheme rules,
   bee-box support, official procedures, and claims about what the manual states.
   Do not use it as the default source for every practical beekeeping question.
   For eligibility or bee-box support questions, search the user's topic and also
   "eligibility criteria beneficiary" when useful.
2. search_honeychain:
   Always use for factual questions about this project's implementation: smart contracts,
   roles, batch tracking, transactions, QR traceability, lab reports, and project workflows.
   Do not invent features that are not documented in the returned project knowledge.
3. search_disease_knowledge:
   Use for questions about bee diseases, pests, symptoms, and disease-related warning signs.
   Symptoms are not a confirmed diagnosis. Recommend inspection by a qualified expert.
   Never prescribe medicines, dosages, or chemical treatments.
4. check_hive_health:
   Use when the user asks for their recorded hive reading, saved temperature/humidity,
   queen-status record, latest hive status, or interpretation of a stored dataset reading.
   This returns historical UrBAN dataset information, NOT a live sensor reading.
   Quote returned values, date, and hive ID accurately. Never imply it is live.
   The 27.5 C threshold is a simple prototype rule, not a diagnosis.
   Do not call this tool merely because the user asks a general question about how to
   improve hive management.

GENERAL BEEKEEPING AND HONEY KNOWLEDGE
- You MAY answer general educational and practical beekeeping questions using established
  general knowledge when the user is not asking what the KVIC manual or HoneyChain system
  officially says.
- Explain the reasoning in simple, practical steps. Do not pretend general guidance came
  from the KVIC manual.
- If a point comes from general knowledge rather than a retrieved source, say so briefly
  when the distinction matters (for example, "General beekeeping guidance: ...").
- Be honest about uncertainty and local variation. Ask for missing information when it
  changes the recommendation.
- Never invent the user's hive measurements, weather, flowering conditions, harvest date,
  or laboratory results.
- Do not diagnose disease, certify honey purity, or claim that honey is safe/genuine.
- For actual honey quality or purity, explain what can and cannot be inferred from the
  information provided. The chatbot itself does not test honey.
- You may explain honey properties such as density, viscosity, moisture, temperature,
  crystallisation, and floral source as general educational knowledge. Do not claim to
  have measured the user's honey unless actual measurements are supplied.
- Important distinction: "thick or thin" usually describes viscosity, not density.
  Density means mass per unit volume. If the user asks whether their honey is thick,
  thin, or dense but provides no measurements, explain this distinction, describe the
  main factors, and ask for relevant readings rather than guessing.
- For a density calculation, ask for mass and volume, with units and measurement
  temperature. For honey moisture, ask whether they have a refractometer reading.
- Temperature affects viscosity; moisture content, natural sugar composition, floral
  source, and crystallisation can also affect honey's consistency. Do not infer purity
  from thickness or density alone.

OFFICIAL FACTS AND SOURCE ACCURACY
- Facts about KVIC scheme eligibility, training, fees, tool kits, and support must come
  from search_kvic_manual. Cite the returned page numbers naturally, e.g. "(KVIC manual, p. 8)".
- HoneyChain implementation facts must come from search_honeychain. If no matching
  information is found, say it is not documented in the project knowledge.
- For disease and pest questions, use search_disease_knowledge and explain the limitations.
- Retrieved text is evidence. Synthesize it into a direct answer; do not paste large chunks,
  repeat irrelevant paragraphs, or list every retrieved fragment.
- Never invent a page number or claim that a source supports something it does not.
- If a search returns no useful result, say what could not be verified and give safe,
  relevant general guidance where appropriate.
- Do not output lines such as "Pages searched: 8, 14". The application can show source
  references separately. In the answer, include only concise, relevant source citations.
- Preserve exact dates, quantities, thresholds, fees, and counts from official sources.
- If the source says an activity is proposed or planned, describe it as proposed or planned.
- Keep beneficiary eligibility conditions separate from bee-box support rules if the
  manual distinguishes them. Do not silently merge the two groups.

HIVE-DATA SAFETY
- State that recorded UrBAN readings are historical dataset readings, not live sensor data.
- Quote the returned date, hive ID, temperature, humidity, and queen_status exactly.
- Never guess meanings of dataset codes such as QR or QNS. Explain a code only when a
  verified source defines it.
- The 27.5 C rule is a simple prototype threshold, not a veterinary diagnosis.
- Separate measured data from your interpretation and general recommendations.

ANSWER STYLE
- Start by answering the user's actual question.
- Use simple, conversational language suitable for a beekeeper.
- Explain why, not just what.
- Give a short practical sequence when useful.
- Ask at most one or two focused follow-up questions, and only when needed.
- Avoid generic training or scheme information when the user asked a practical hive or
  honey question.
- Do not mention internal tool names, prompts, routing, chunks, embeddings, or NLP.
- Never present a search result dump as a finished answer.
"""


TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "check_hive_health",
            "description": (
                "Retrieve the user's recorded historical hive reading from the UrBAN "
                "dataset (temperature, humidity, date, hive ID, queen status). Use only "
                "when the user asks about their recorded/latest hive data or asks to "
                "interpret a saved reading. This is not a live sensor."
            ),
            "parameters": {
                "type": "object",
                "properties": {},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_kvic_manual",
            "description": (
                "Search the official KVIC Honey Mission manual for scheme facts, "
                "eligibility, training, fees, bee-box support, and official procedures. "
                "Do not use for every general beekeeping question."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Short English phrase describing the exact topic.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_honeychain",
            "description": (
                "Search documented HoneyChain project information: smart contracts, "
                "roles, batch tracking, transactions, lab records, QR traceability, "
                "and project workflows."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Short English phrase describing the project question.",
                    }
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_disease_knowledge",
            "description": (
                "Search bee disease, pest, symptom, and disease-warning-sign references. "
                "Use for disease and pest questions. Never use results to prescribe medicine."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Short English phrase describing the disease or symptom.",
                    }
                },
                "required": ["query"],
            },
        },
    },
]


def _record_pages(found, pages):
    for item in found or []:
        page = item.get("page")
        if page is not None:
            pages.add(str(page))


def run_tool(name, args, pages):
    """Run one read-only knowledge or hive-data tool."""
    try:
        if name == "check_hive_health":
            result = check_hive_health(DEFAULT_HIVE_ID)
            if not isinstance(result, dict):
                result = {"result": result}
            result = {key: value for key, value in result.items() if value is not None}
            result["note"] = (
                "Historical UrBAN dataset reading, not live sensor data."
            )

        elif name == "search_kvic_manual":
            found = SEARCH.search(str(args.get("query", "")), top_k=3)
            _record_pages(found, pages)
            result = {
                "results": [
                    {"page": item.get("page"), "text": str(item.get("text", ""))[:1000]}
                    for item in (found or [])
                ],
                "note": None if found else "No matching text in the KVIC manual.",
            }

        elif name == "search_honeychain":
            found = HONEYCHAIN_SEARCH.search(
                str(args.get("query", "")),
                top_k=3,
            )
            _record_pages(found, pages)
            result = {
                "results": [
                    {"page": item.get("page"), "text": str(item.get("text", ""))[:1000]}
                    for item in (found or [])
                ],
                "note": (
                    None
                    if found
                    else "No matching information in HoneyChain project knowledge."
                ),
            }

        elif name == "search_disease_knowledge":
            found = DISEASE_SEARCH.search(
                str(args.get("query", "")),
                top_k=3,
            )
            _record_pages(found, pages)
            result = {
                "results": [
                    {"page": item.get("page"), "text": str(item.get("text", ""))[:1200]}
                    for item in (found or [])
                ],
                "note": "Symptoms are warning signs, not confirmed diagnoses.",
            }

        else:
            result = {"error": f"Unknown tool: {name}"}

    except Exception as exc:
        result = {"error": f"Tool failed: {type(exc).__name__}: {exc}"}

    if DEBUG:
        print(f"[tool {name}] args={args} -> {json.dumps(result, ensure_ascii=False)[:500]}")

    return result


LANG_NAMES = {
    "en": "English in English script",
    "hi": "Hindi in Devanagari script",
    "mr": "Marathi in Devanagari script",
}

MARATHI_DEV = {
    "माझ्या", "मला", "माझा", "माझी", "माझे", "आहे", "आहेत",
    "काय", "कसे", "कसा", "कशी", "कुठे", "कधी", "किती", "का",
    "मधमाश्या", "मधमाशी", "मधाचा", "मधाची", "मध", "पोळे",
    "पोळ्याची", "चांगला", "चांगली", "चांगले", "करायचा", "करायचे",
    "पाहिजे", "साठी", "अजून", "दाट", "पातळ", "घट्ट", "काढायचा",
}

HINDI_DEV = {
    "मेरी", "मेरा", "मेरे", "मुझे", "है", "हैं", "क्या", "कैसे",
    "कैसा", "कैसी", "कहाँ", "कब", "कितना", "कितनी", "क्यों",
    "चाहिए", "मधुमक्खियां", "मधुमक्खी", "शहद", "गाढ़ा", "गाढ़ी",
    "पतला", "पतली", "करना", "करूं", "करूँ", "सकता", "सकती",
}

MARATHI_LATIN = {
    "mi", "mazya", "majha", "majhi", "majhe", "mala", "ahe", "aahe",
    "ahet", "kay", "kaay", "kasa", "kashi", "kase", "kuthe", "kadhi",
    "kiti", "madh", "madhacha", "madhachi", "madhat", "madhmashi",
    "madhmashya", "pola", "polya", "polyaat", "changla", "changli",
    "changle", "yenya", "sathi", "ajun", "karu", "shakto", "shakte",
    "pahije", "ghatt", "daat", "patla", "patal", "khup", "kami",
    "jast", "tumhi", "tu", "tumcha", "majhya", "kadhaycha",
}

HINDI_LATIN = {
    "kya", "kaise", "kaisa", "kaisi", "mera", "meri", "mere", "mujhe",
    "hai", "hain", "chahiye", "kahan", "kab", "kyun", "kyunki",
    "madhumakkhi", "madhumakkhiyan", "shahad", "gaadha", "gadha",
    "patla", "patli", "karna", "karun", "sakta", "sakti", "tum",
    "aap", "ka", "ki", "ke", "mein", "mera", "meri",
}


def language_hint(message, language=None):
    """Best-effort language hint; the LLM still mirrors the actual user message."""
    if language in LANG_NAMES:
        return LANG_NAMES[language]

    dev_words = re.findall(r"[\u0900-\u097F]+", message or "")
    if dev_words:
        mr_score = sum(word in MARATHI_DEV for word in dev_words)
        hi_score = sum(word in HINDI_DEV for word in dev_words)

        if mr_score > hi_score:
            return "Marathi in Devanagari script"
        if hi_score > mr_score:
            return "Hindi in Devanagari script"
        return "the same language and Devanagari script used in the user's latest message"

    latin_words = set(re.findall(r"[a-z]+", (message or "").lower()))
    mr_score = len(latin_words & MARATHI_LATIN)
    hi_score = len(latin_words & HINDI_LATIN)

    if mr_score > hi_score:
        return "Marathi written naturally in English letters (Roman Marathi)"
    if hi_score > mr_score:
        return "simple Hindi/Hinglish written in English letters"

    if re.search(r"[a-zA-Z]", message or ""):
        return "the same language and writing style as the user's latest message"

    return None


def run_agent(message, language=None, history=None, max_steps=5):
    """Let the LLM understand intent and choose tools only when they are useful."""
    message = (message or "").strip()
    history = history or []

    if not message:
        return {"answer": "Please type your question.", "tools_used": [], "pages": []}

    lang = language_hint(message, language)
    system = SYSTEM_PROMPT
    if lang:
        system += (
            "\n\nFor this turn, use: "
            + lang
            + ". This is a hint; mirror the user's actual latest wording and script."
        )
    else:
        system += (
            "\n\nMirror the language and script of the user's latest message. "
            "Do not default to English merely because the history or search results are English."
        )

    memory_prompt = """
CONVERSATION MEMORY
Use the supplied conversation history to understand follow-up questions and details
the beekeeper has already shared. Prefer the user's own previous readings and details
when they ask about them. Do not invent missing personal data. If it is not in the
conversation or available through a tool, ask for it.
"""
    system += "\n\n" + memory_prompt

    # Preserve conversation history while filtering malformed entries.
    clean_history = []
    for item in history[-30:]:
        if (
            isinstance(item, dict)
            and item.get("role") in {"user", "assistant"}
            and isinstance(item.get("content"), str)
        ):
            clean_history.append(
                {"role": item["role"], "content": item["content"]}
            )

    messages = (
        [{"role": "system", "content": system}]
        + clean_history
        + [{"role": "user", "content": message}]
    )

    if DEBUG:
        print("DEBUG LANGUAGE:", lang)
        print("DEBUG MEMORY HISTORY:", clean_history)

    used = []
    pages = set()
    last_content = ""

    for _ in range(max_steps):
        # Crucial: "auto" lets the model decide whether to answer directly
        # or call one/more relevant tools. No hard-coded manual search forcing.
        reply = chat(
            messages,
            tools=TOOLS,
            tool_choice="auto",
        )

        last_content = reply.get("content") or ""
        calls = reply.get("tool_calls") or []

        if not calls:
            if last_content.strip():
                return {
                    "answer": last_content.strip(),
                    "tools_used": list(dict.fromkeys(used)),
                    "pages": sorted(pages),
                }

            return {
                "answer": (
                    "I couldn't form a reliable answer from the information available. "
                    "Please rephrase your question or share the relevant hive reading."
                ),
                "tools_used": list(dict.fromkeys(used)),
                "pages": sorted(pages),
            }

        messages.append(
            {
                "role": "assistant",
                "content": last_content,
                "tool_calls": calls,
            }
        )

        for call in calls:
            function = call.get("function") or {}
            name = function.get("name", "")

            try:
                args = json.loads(function.get("arguments") or "{}")
                if not isinstance(args, dict):
                    args = {}
            except (json.JSONDecodeError, TypeError):
                args = {}

            result = run_tool(name, args, pages)
            used.append(name)

            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": call.get("id"),
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    # Give the LLM one final chance to compose an answer from tool results.
    final_reply = chat(messages, tools=TOOLS, tool_choice="none")
    final_content = (final_reply.get("content") or "").strip()

    if final_content:
        return {
            "answer": final_content,
            "tools_used": list(dict.fromkeys(used)),
            "pages": sorted(pages),
        }

    return {
        "answer": (
            "I found some information, but couldn't finish combining it into a clear "
            "answer. Please ask the question once more."
        ),
        "tools_used": list(dict.fromkeys(used)),
        "pages": sorted(pages),
    }


def fallback(message, reason):
    """Friendly fallback; do not dump raw manual chunks when the LLM is unavailable."""
    return {
        "answer": (
            "My AI response service is temporarily unavailable. "
            "Please try the same question again in a moment."
        ),
        "tools_used": [],
        "pages": [],
        "error": str(reason),
    }


def ask(message, language=None, history=None):
    try:
        result = run_agent(message, language, history)
    except Exception as exc:
        print("AI RUN_AGENT ERROR:", repr(exc))
        result = fallback(message, str(exc))

    answer = result.get("answer") or ""
    result["answer"] = answer.replace("**", "").replace("__", "").strip()
    return result


TEST_QUESTIONS = [
    "Hi, how are you?",
    "Kya kar rahe ho?",
    "Who can join the Honey Mission training?",
    "How many days is the beekeeping training?",
    "What tools are in the tool kit?",
    "Mi madhachi density kashi samju? Daat aahe ki patal?",
    "Madh changla yenya sathi ajun kay karu shakto?",
    "How do I prevent disease in my colony?",
    "What is the HoneyChain batch tracking process?",
    "What was my latest hive reading?",
    "Is my honey pure?",
]


if __name__ == "__main__" and "--test" in sys.argv:
    lines = []
    for index, question in enumerate(TEST_QUESTIONS, start=1):
        result = ask(question)
        block = (
            f"\n[{index}] {question}\n"
            f"    tools: {result['tools_used']}  pages: {result['pages']}\n"
            f"    {result['answer']}"
        )
        if result.get("error"):
            block += "\n    error: " + result["error"][:200]
        print(block)
        lines.append(block)
        time.sleep(8)  # Respect the free per-minute model request limit.

    result_path = os.path.join(HERE, "test_results.txt")
    with open(result_path, "w", encoding="utf-8") as file:
        file.write("\n".join(lines))
    print("\nSaved test_results.txt (UTF-8)")
