import re
import json
import logging
from openai import OpenAI
from config import DEEPSEEK_API_KEY, DEEPSEEK_BASE_URL

logger = logging.getLogger("uvicorn.error")

client = OpenAI(
    api_key=DEEPSEEK_API_KEY,
    base_url=DEEPSEEK_BASE_URL
)

def generate_documents(
    transcript: str,
    video_metadata: dict | None = None,
    ocr_texts: list[str] | None = None,
    participant_names: list[str] | None = None
) -> tuple[dict, dict]:

    metadata_context = ""
    if video_metadata:
        metadata_context = f"""
This transcript comes from an uploaded video file (Microsoft Teams meeting recording) with the following extracted properties. You MUST use these values when filling out their respective fields in the JSON response:
- Meeting Date: {video_metadata.get('date', 'Not Specified')}
- Meeting Time: {video_metadata.get('time', 'Not Specified')}
- Duration: {video_metadata.get('duration', 'Not Specified')}
- Platform: Microsoft Teams

IMPORTANT: Set the meeting date, time, and duration in the JSON exactly as specified above (do not default to "Not Specified").
"""

    ocr_context = ""
    if ocr_texts:
        ocr_texts_str = ", ".join(f'"{text}"' for text in ocr_texts)
        ocr_context = f"""
### VIDEO OCR TEXT CONTEXT:
The following text snippets were extracted via OCR from the video frames of this meeting. They may contain text from slides, screen-shared content, or other visual text on screen. Use this context to better understand the meeting content:
[ {ocr_texts_str} ]
"""

    participant_context = ""
    if participant_names and len(participant_names) > 0:
        names_str = ", ".join(f'"{name}"' for name in participant_names)
        participant_context = f"""
### EXTRACTED PARTICIPANT NAMES:
The following participant names were automatically extracted from the Teams meeting video using OCR on the video tile name labels. These are the ACTUAL people present in the meeting:
[ {names_str} ]

CRITICAL REQUIREMENTS:
1. You MUST include ALL of these names in the "participants" array of the MOM output, even if they are not explicitly spoken or mentioned in the transcript text.
2. Determine who is the organizer/host based on context clues in the transcript (e.g., who started the meeting, who led the discussion, who was presenting). If unclear, use the first name in the list as the organizer.
3. When the transcript contains speech-to-text errors for any of these names (phonetic misspellings), correct them to match the extracted names above.
4. For each participant, try to infer their organization and designation/role from the transcript context. If not determinable, use "Not Specified".
"""
    else:
        participant_context = """
### PARTICIPANT IDENTIFICATION:
No participant names could be automatically extracted from the video. You must:
1. Try to identify participant names from the transcript itself (people introducing themselves, being addressed by name, etc.).
2. If no names can be identified, use "Not Specified" for the organizer and leave the participants array empty.
3. Do NOT invent or assume any names that are not present in the transcript.
"""

    prompt = f'''
You are an expert Business Analyst. Your task is to extract highly accurate, grounded, and professionally worded information for both a Minutes of Meeting (MOM) document and a Business Requirements Document (BRD) based on the provided meeting transcript.
{metadata_context}
{ocr_context}
{participant_context}

### OBJECTIVE:
Analyze the meeting transcript, correct speech-to-text noise or errors, structure the key discussion points, action items, decisions, objectives, and scope of work modules, and return the data as a single JSON object.

### CRITICAL INSTRUCTIONS FOR PROFESSIONAL BA QUALITY & GROUNDING:
1. **Zero Hallucinations:** You must NOT assume, extrapolate, or invent any modules, features, user interfaces, integrations, or system behaviors that were not explicitly discussed in the meeting transcript. Everything you write must be directly traceable to the transcript.
2. **Professional Translation of Requirements:** Translate the informal, sometimes disjointed or broken language of the meeting transcript into formal, professional Business Analyst terminology:
   - For example: instead of "we need a button to look up patients and see their history", write a feature named "Patient Profiling" with description "Digital database enabling onboarding and a 360-degree view of patient history."
   - Every feature under a module in `scope_of_work` must be returned as a JSON object containing `feature_name`, `description`, `estimated_timeline_days`, and `estimated_cost_inr`.
   - Based on the feature's technical and implementation complexity, estimate a realistic development timeline in days (integer, e.g., 2 to 10 days) and cost in INR (integer, e.g., 10,000 to 50,000 INR), assuming a standard rate of around 5,000 INR per developer-day. Timelines and costs should be non-zero and realistic. If the transcript discusses specific costs/timelines, use them.
3. **Context-Aware Noise Correction:** Automate speech-to-text noise correction based on context:
   - **"District":** In CRM/ticketing contexts, "district" is a speech-to-text error for **"ticket"**. Always use "ticket".
   - **"Chart":** In data visualization/reporting contexts, "chart" refers to a database visual chart, NOT a chatbot. Do NOT hallucinate a "chatbot module".
   - **Phonetic Name Corrections:** Cross-reference any name-like words in the transcript with the EXTRACTED PARTICIPANT NAMES list above. If a transcript word sounds phonetically similar to one of the extracted names, correct it to the extracted name. Do not hardcode any name corrections — only use the names that were actually extracted from the video.
   - Identify other phonetic anomalies and map them to their correct business terms (e.g., "Al Futtaim", "Emarsys", "SuiteCRM", "SAP C4C").
4. **Reasoning Step:** Complete the `"reasoning_and_analysis"` block first in the JSON to document your understanding of the meeting context, terms corrected, and a verification check against hallucinations.

### JSON SCHEMA:
Return a JSON object matching this EXACT structure:
{{
  "reasoning_and_analysis": {{
    "meeting_meta_summary": "High-level summary of the meeting context, participants, system being discussed, and key goals.",
    "speech_to_text_corrections": [
      {{
        "original_noise": "The noisy transcript word/phrase",
        "corrected_term": "The corrected business term",
        "reason": "Contextual reason for the correction"
      }}
    ],
    "grounding_check": "Explicit statement confirming that no hypothetical, non-discussed modules or external systems were added."
  }},

  "mom": {{
    "meeting_title": "Descriptive title for the meeting (e.g. 'CRM Implementation Kickoff Meeting')",
    "project_name": "Name of the project (infer from context)",
    "client_name": "Name of the client (default to 'Not Specified' if not discussed)",
    "meeting_date": "Date of the meeting (default to 'Not Specified' if not discussed)",
    "duration": "Duration of the meeting (default to 'Not Specified' if not discussed)",
    "platform": "Meeting platform (default to 'Not Specified' if not discussed)",
    "organizer": "Name/Role of the organizer (default to 'Not Specified' if not discussed)",
    "prepared_by": "Default to 'AI Generator'",
    "meeting_overview": "A professional paragraph summarizing the purpose and context of the meeting.",
    "participants": [
      {{
        "name": "Participant name (default to 'Not Specified')",
        "organization": "Their organization name",
        "designation": "Their designation/role"
      }}
    ],
    "agenda": [
      {{
        "index": 1,
        "item": "Agenda item description"
      }}
    ],
    "discussion_summary": [
      {{
        "topic": "Brief topic name (e.g. 'Current CRM & Marketing Setup')",
        "discussion": "Detailed description of what was discussed, including opinions, proposals, or status updates. Use newlines to separate multiple points."
      }}
    ],
    "key_decisions": [
      {{
        "index": 1,
        "decision": "Decision description"
      }}
    ],
    "action_items": [
      {{
        "index": 1,
        "action_item": "Specific action item description",
        "owner": "Assignee/Owner (default to 'Not Specified')",
        "due_date": "Due date or 'TBD'",
        "status": "Pending"
      }}
    ],
    "risks_concerns": [
      {{
        "index": 1,
        "risk": "Risk description",
        "impact": "Impact level (High/Medium/Low)",
        "mitigation": "Mitigation strategy"
      }}
    ],
    "open_questions": [
      {{
        "index": 1,
        "question": "Open question from the meeting",
        "owner": "Who needs to answer (default to 'TBD')"
      }}
    ],
    "next_steps": [
      "Next step description"
    ],
    "next_meeting": [
      {{
        "item": "Date",
        "details": "Next meeting date or 'TBD'"
      }},
      {{
        "item": "Time",
        "details": "Next meeting time or 'TBD'"
      }},
      {{
        "item": "Agenda",
        "details": "Brief agenda for next meeting"
      }}
    ]
  }},

  "brd": {{
    "project_information": {{
      "project_name": "Name of the project",
      "client_name": "Name of the client",
      "project_sponsor": "Name of the project sponsor (default to 'Not Specified')",
      "business_analyst": "AI Generator",
      "version": "1.0",
      "document_date": "Meeting date or current date"
    }},
    "executive_summary": "A professional paragraph summarizing the entire project scope, objectives, and expected outcomes.",
    "business_objectives": [
      "Format as 'Goal Name: description' (e.g., 'Centralize Patient Profiling: to include detailed medical history...')"
    ],
    "current_challenges": [
      "Description of a current challenge or pain point discussed in the meeting"
    ],
    "proposed_solution": "A professional paragraph describing the proposed solution approach.",
    "scope_of_work": [
      {{
        "module_name": "Name of the module (e.g. 'Patient & Doctor Management')",
        "description": "A high-level summary of the module's scope",
        "features": [
          {{
            "feature_name": "Name of the feature",
            "description": "Professional description of how the feature works",
            "estimated_timeline_days": 4,
            "estimated_cost_inr": 20000
          }}
        ]
      }}
    ],
    "functional_requirements": [
      {{
        "req_id": "FR-001",
        "module": "Module name this requirement belongs to",
        "description": "Detailed functional requirement description",
        "priority": "High/Medium/Low"
      }}
    ],
    "non_functional_requirements": [
      {{
        "category": "Performance/Security/Scalability/Usability/etc.",
        "requirement": "Detailed non-functional requirement description"
      }}
    ],
    "user_roles": [
      {{
        "role": "Role name (e.g. Admin, Doctor, Patient)",
        "responsibilities": "What this role can do in the system"
      }}
    ],
    "process_flow": "A professional paragraph describing the high-level process flow of the system.",
    "assumptions": [
      "Assumption description"
    ],
    "risks": [
      {{
        "risk": "Risk description",
        "impact": "Impact level (High/Medium/Low)",
        "mitigation": "Mitigation strategy"
      }}
    ],
    "timeline": [
      {{
        "phase": "Phase name (e.g. 'Discovery & Planning')",
        "start_date": "Estimated start date or 'TBD'",
        "end_date": "Estimated end date or 'TBD'",
        "duration": "Duration (e.g. '2 weeks')"
      }}
    ],
    "technology_stack": [
      {{
        "layer": "Layer name (e.g. Server, Language, Database, Framework, Frontend)",
        "technology": "Technology name (e.g. Linux, PHP, MySQL, SuiteCRM)"
      }}
    ],
    "acceptance_criteria": [
      "Acceptance criterion description"
    ],
    "document_control": [
      {{
        "version": "1.0",
        "date": "Document date",
        "author": "AI Generator",
        "changes": "Initial Draft from meeting transcript"
      }}
    ],
    "distribution_list": [
      {{
        "name": "Stakeholder name (default to 'Project Stakeholders')",
        "designation": "Their designation",
        "email": "Email address (default to 'Not Specified')"
      }}
    ],
    "out_of_scope": [
      "Out of scope item description"
    ]
  }}
}}

Transcript:
{transcript}
'''

    logger.info("Calling DeepSeek API in JSON mode...")
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"}
    )

    raw_content = response.choices[0].message.content
    content = raw_content.strip() if raw_content else ""
    try:
        data = json.loads(content)
        mom_data = data.get("mom", {})
        brd_data = data.get("brd", {})
        
        reasoning = data.get("reasoning_and_analysis", {})
        logger.info(f"LLM Context Analysis: {reasoning.get('meeting_meta_summary')}")
        logger.info(f"LLM Grounding Check: {reasoning.get('grounding_check')}")
        for correction in reasoning.get("speech_to_text_corrections", []):
            logger.info(f"Correction: {correction.get('original_noise')} -> {correction.get('corrected_term')} ({correction.get('reason')})")
            
        return mom_data, brd_data
    except json.JSONDecodeError as e:
        logger.error(f"Failed to parse JSON response from DeepSeek: {e}. Raw content: {content}")
        return _fallback_mom(), _fallback_brd()


def _fallback_mom() -> dict:
    """Return a minimal fallback MOM structure if LLM parsing fails."""
    return {
        "meeting_title": "Meeting Discussion",
        "project_name": "CRM Project",
        "client_name": "Not Specified",
        "meeting_date": "Not Specified",
        "duration": "Not Specified",
        "platform": "Not Specified",
        "organizer": "Not Specified",
        "prepared_by": "AI Generator (Fallback)",
        "meeting_overview": "Transcript parsing failed. Raw response details could not be parsed.",
        "participants": [],
        "agenda": [],
        "discussion_summary": [],
        "key_decisions": [],
        "action_items": [],
        "risks_concerns": [],
        "open_questions": [],
        "next_steps": [],
        "next_meeting": [
            {"item": "Date", "details": "TBD"},
            {"item": "Time", "details": "TBD"},
            {"item": "Agenda", "details": "TBD"}
        ]
    }


def _fallback_brd() -> dict:
    """Return a minimal fallback BRD structure if LLM parsing fails."""
    return {
        "project_information": {
            "project_name": "CRM Project",
            "client_name": "Not Specified",
            "project_sponsor": "Not Specified",
            "business_analyst": "AI Generator",
            "version": "1.0",
            "document_date": "Not Specified"
        },
        "executive_summary": "Transcript parsing failed.",
        "business_objectives": [],
        "current_challenges": [],
        "proposed_solution": "",
        "scope_of_work": [],
        "functional_requirements": [],
        "non_functional_requirements": [],
        "user_roles": [],
        "process_flow": "",
        "assumptions": [],
        "risks": [],
        "timeline": [],
        "technology_stack": [],
        "acceptance_criteria": [],
        "document_control": [],
        "distribution_list": [],
        "out_of_scope": []
    }
