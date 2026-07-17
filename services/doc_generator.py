import os
import datetime
from docxtpl import DocxTemplate


def _build_subdoc_paragraphs(doc, text: str):
    subdoc = doc.new_subdoc()
    if text:
        for line in text.strip().split('\n'):
            line = line.strip()
            if line:
                subdoc.add_paragraph(line)
    return subdoc


def _build_subdoc_bullet_list(doc, items: list):
    subdoc = doc.new_subdoc()
    for item in items:
        item_str = str(item).strip()
        if not item_str:
            continue
        p = subdoc.add_paragraph(style='List Bullet')
        if ':' in item_str:
            prefix, rest = item_str.split(':', 1)
            p.add_run(prefix.strip() + ': ').bold = True
            p.add_run(rest.strip())
        else:
            p.add_run(item_str)
    return subdoc


def _build_discussion_subdoc(doc, discussion_items: list):
    subdoc = doc.new_subdoc()
    for idx, item in enumerate(discussion_items, start=1):
        topic = item.get("topic", f"Topic {idx}").strip()
        discussion = item.get("discussion", "").strip()

        subdoc.add_heading(f"4.{idx}  {topic}", level=2)

        for line in discussion.split('\n'):
            line = line.strip()
            if not line:
                continue
            if line.startswith(('•', '-', '*')):
                text_val = line.lstrip('•-* ').strip()
                p = subdoc.add_paragraph(style='List Bullet')
                p.add_run(text_val)
            else:
                subdoc.add_paragraph(line)
    return subdoc


def _build_scope_subdoc(doc, scope_modules: list):
    subdoc = doc.new_subdoc()
    for idx, mod in enumerate(scope_modules, start=1):
        mod_name = mod.get("module_name", f"Module {idx}").strip()
        desc = mod.get("description", "").strip()

        subdoc.add_heading(f"{idx}. {mod_name}", level=3)
        if desc:
            subdoc.add_paragraph(desc)

        features = mod.get("features", [])
        for feat in features:
            if isinstance(feat, dict):
                f_name = feat.get("feature_name", "").strip()
                f_desc = feat.get("description", "").strip()
                p = subdoc.add_paragraph(style='List Bullet')
                if f_name:
                    p.add_run(f_name + ": ").bold = True
                    p.add_run(f_desc)
                else:
                    p.add_run(f_desc)
            else:
                feat_str = str(feat).strip()
                p = subdoc.add_paragraph(style='List Bullet')
                if ':' in feat_str:
                    prefix, text = feat_str.split(':', 1)
                    p.add_run(prefix.strip() + ': ').bold = True
                    p.add_run(text.strip())
                else:
                    p.add_run(feat_str)
    return subdoc


def create_mom_doc(mom_data: dict, output_file: str):
    doc = DocxTemplate("templates/mom_template.docx")

    discussion_subdoc = _build_discussion_subdoc(doc, mom_data.get("discussion_summary", []))
    next_steps_subdoc = _build_subdoc_bullet_list(doc, mom_data.get("next_steps", []))

    context = {
        "meeting_title": mom_data.get("meeting_title", "Meeting Discussion"),
        "project_name": mom_data.get("project_name", "CRM Project"),
        "meeting_date": mom_data.get("meeting_date", "Not Specified"),
        "duration": mom_data.get("duration", "Not Specified"),
        "platform": mom_data.get("platform", "Not Specified"),
        "organizer": mom_data.get("organizer", "Not Specified"),
        "prepared_by": mom_data.get("prepared_by", "AI Generator"),

        "meeting_overview": mom_data.get("meeting_overview", ""),

        "participants": mom_data.get("participants", []),

        "agenda": mom_data.get("agenda", []),

        "discussion_summary": discussion_subdoc,

        "key_decisions": mom_data.get("key_decisions", []),

        "action_items": mom_data.get("action_items", []),

        "risks_concerns": mom_data.get("risks_concerns", []),

        "open_questions": mom_data.get("open_questions", []),

        "next_steps_text": next_steps_subdoc,

        "next_meeting": mom_data.get("next_meeting", [
            {"item": "Date", "details": "TBD"},
            {"item": "Time", "details": "TBD"},
            {"item": "Agenda", "details": "TBD"}
        ]),

        "business_analyst": mom_data.get("prepared_by", "AI Generator"),
        "approver_name": mom_data.get("client_name", "Not Specified"),
    }

    doc.render(context)
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    doc.save(output_file)
    print(f"MOM generated and saved to: {output_file}")


def create_brd_doc(brd_data: dict, output_file: str):
    """Generates Business Requirements Document (BRD) from template."""
    doc = DocxTemplate("templates/brd_template.docx")

    now = datetime.datetime.now()
    day = now.day
    suffix = 'th' if 11 <= day <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(day % 10, 'th')
    current_date = f"{day}{suffix} {now.strftime('%B %Y')}"

    proj_info = brd_data.get("project_information", {})
    project_name = proj_info.get("project_name", "CRM Project").strip()
    client_name = proj_info.get("client_name", "Not Specified").strip()
    project_sponsor = proj_info.get("project_sponsor", "Not Specified").strip()
    business_analyst = proj_info.get("business_analyst", "AI Generator").strip()
    version = proj_info.get("version", "1.0").strip()
    document_date = proj_info.get("document_date", current_date).strip()
    if document_date == "Not Specified":
        document_date = current_date

    exec_summary_subdoc = _build_subdoc_paragraphs(doc, brd_data.get("executive_summary", ""))
    biz_objectives_subdoc = _build_subdoc_bullet_list(doc, brd_data.get("business_objectives", []))
    challenges_subdoc = _build_subdoc_bullet_list(doc, brd_data.get("current_challenges", []))
    proposed_solution_subdoc = _build_subdoc_paragraphs(doc, brd_data.get("proposed_solution", ""))
    scope_subdoc = _build_scope_subdoc(doc, brd_data.get("scope_of_work", []))
    process_flow_subdoc = _build_subdoc_paragraphs(doc, brd_data.get("process_flow", ""))
    assumptions_subdoc = _build_subdoc_bullet_list(doc, brd_data.get("assumptions", []))
    acceptance_subdoc = _build_subdoc_bullet_list(doc, brd_data.get("acceptance_criteria", []))

    doc_control = brd_data.get("document_control", [])
    if not doc_control:
        doc_control = [{"version": "1.0", "date": document_date, "author": business_analyst, "changes": "Initial Draft"}]

    dist_list = brd_data.get("distribution_list", [])
    if not dist_list:
        dist_list = [{"name": "Project Stakeholders", "designation": "Key Recipients", "email": "Not Specified"}]

    scope_modules = brd_data.get("scope_of_work", [])
    comm_rows = []
    total_timeline_days = 0
    total_cost_inr = 0

    for idx, mod in enumerate(scope_modules, start=1):
        mod_name = mod.get("module_name", f"Module {idx}").strip()
        features = mod.get("features", [])

        module_timeline = 0
        module_cost = 0
        feature_rows = []

        for feat in features:
            if isinstance(feat, dict):
                f_name = feat.get("feature_name", "").strip()
                f_desc = feat.get("description", "").strip()
                f_text = f"{f_name}: {f_desc}" if f_name else f_desc

                f_days = feat.get("estimated_timeline_days", 0)
                try:
                    f_days = int(f_days)
                except (ValueError, TypeError):
                    f_days = 0

                f_cost = feat.get("estimated_cost_inr", 0)
                try:
                    f_cost = int(f_cost)
                except (ValueError, TypeError):
                    f_cost = 0
            else:
                f_text = str(feat).strip()
                f_days = 0
                f_cost = 0

            module_timeline += f_days
            module_cost += f_cost
            feature_rows.append((f_text, f_days, f_cost))

        total_timeline_days += module_timeline
        total_cost_inr += module_cost

        comm_rows.append({
            "item": f"{idx})",
            "description": mod_name,
            "timeline": str(module_timeline) if module_timeline > 0 else "",
            "cost": f"{module_cost:,}" if module_cost > 0 else ""
        })

        for f_text, f_days, f_cost in feature_rows:
            comm_rows.append({
                "item": "",
                "description": f_text,
                "timeline": str(f_days) if f_days > 0 else "",
                "cost": f"{f_cost:,}" if f_cost > 0 else ""
            })

    total_weeks = round(total_timeline_days / 5.0, 1) if total_timeline_days > 0 else 0

    amt_kickoff = f"{int(total_cost_inr * 0.3):,}" if total_cost_inr > 0 else ""
    amt_dev = f"{int(total_cost_inr * 0.5):,}" if total_cost_inr > 0 else ""
    amt_golive = f"{int(total_cost_inr * 0.2):,}" if total_cost_inr > 0 else ""
    amt_total = f"{total_cost_inr:,}" if total_cost_inr > 0 else ""

    payment_milestones = [
        {"milestone": "Kick-off", "description": "Project Initiation & Server Setup", "percentage": "30%", "amount": amt_kickoff},
        {"milestone": "Development", "description": "Core Development & Integrations", "percentage": "50%", "amount": amt_dev},
        {"milestone": "Go-Live", "description": "UAT Sign-off & Training", "percentage": "20%", "amount": amt_golive},
        {"milestone": "Grand Total", "description": "", "percentage": "100%", "amount": amt_total},
    ]

    tech_stack = brd_data.get("technology_stack", [])
    if not tech_stack:
        tech_stack = [
            {"layer": "Server Platform", "technology": "Linux"},
            {"layer": "Language", "technology": "PHP"},
            {"layer": "Database", "technology": "MySQL"},
            {"layer": "Framework", "technology": "SuiteCRM"},
        ]

    context = {
        # Cover page
        "project_name": project_name,
        "client_name": client_name,
        "prepared_by": business_analyst,
        "version": version,
        "date": document_date,

        "project_sponsor": project_sponsor,
        "business_analyst": business_analyst,
        "document_date": document_date,

        "document_control": doc_control,

        "distribution_list": dist_list,

        "executive_summary_content": exec_summary_subdoc,

        "business_objectives_content": biz_objectives_subdoc,

        "current_challenges_content": challenges_subdoc,

        "proposed_solution_content": proposed_solution_subdoc,

        "scope_of_work_content": scope_subdoc,

        "functional_requirements": brd_data.get("functional_requirements", []),

        "non_functional_requirements": brd_data.get("non_functional_requirements", []),

        "user_roles": brd_data.get("user_roles", []),

        "process_flow_content": process_flow_subdoc,

        "assumptions_content": assumptions_subdoc,

        "risks": brd_data.get("risks", []),

        "timeline": brd_data.get("timeline", []),

        "technology_stack": tech_stack,

        "acceptance_criteria_content": acceptance_subdoc,

        "comm_rows": comm_rows,

        "payment_milestones": payment_milestones,

        "approver_name": client_name,
    }

    doc.render(context)
    os.makedirs(os.path.dirname(output_file), exist_ok=True)
    doc.save(output_file)
    print(f"BRD generated and saved to: {output_file}")
