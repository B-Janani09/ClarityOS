"""
CLARITYOS 2.0 - Rule-based requirement intelligence engine.

Each clarity category is split into small checks. A check earns points only
when there is evidence for it, either a sentence in the description or an
answer to its clarification question. No external AI model is used.
"""

import re

CLARITY_WEIGHTS = {
    "objectives": 20, "features": 25, "users": 15,
    "technology": 10, "timeline": 15, "completion": 15,
}

ACTIONS = (
    "register|sign up|log ?in|browse|search|view|order|book|schedule|track|pay|"
    "make payments?|manage|receive|add|edit|update|delete|upload|download|create|"
    "submit|approve|monitor|cancel|rate|review|send|generate|assign|reserve|"
    "borrow|return|apply|check|export|report"
)

# (key, category, points, pattern, label, question)
CHECKS = [
    ("goal", "objectives", 10,
     r"\b(want|need|aim|goal|objective|purpose|build|develop|create)\b",
     "A stated goal",
     "What is the main goal of this project?"),
    ("problem", "objectives", 10,
     r"\b(problem|currently|manual(ly)?|difficult|because|so that|in order to|reduce|improve|solve|simplify|avoid)\b",
     "The problem being solved",
     "What problem do people have today that this project will solve?"),

    ("actions", "features", 12, None,
     "At least four distinct user actions",
     "List the main things each user must be able to do."),
    ("priority", "features", 5,
     r"\b(must[- ]have|nice[- ]to[- ]have|priority|essential|core feature|mvp|first version|optional|phase)\b",
     "Feature priorities",
     "Which features must be in the first version, and which can wait?"),
    ("errors", "features", 8,
     r"\b(cancel\w*|fail\w*|error|invalid|refund\w*|reject\w*|timeout|offline|out of stock)\b",
     "Failure and exception handling",
     "What should happen when something fails or a user cancels?"),

    ("roles", "users", 8,
     r"\b(customers?|users?|students?|admins?|administrators?|teachers?|faculty|doctors?|patients?|employees?|owners?|managers?|staff|members?|vendors?|drivers?|librarians?)\b",
     "Named user roles",
     "Who will use the system?"),
    ("permissions", "users", 7,
     r"\b(permissions?|access|only|role[- ]based|(admins?|administrators?|owners?|managers?)\b[^.]*\b(manage|approve|monitor))\b",
     "What each role is allowed to do",
     "What is each type of user allowed to see and change?"),

    ("stack", "technology", 6,
     r"\b(python|java|javascript|flask|django|html|css|react|angular|node|sqlite|mysql|postgres\w*|mongodb|android|ios|web|website|mobile)\b",
     "Platform or technology",
     "Should this be a web app, a mobile app or both, and which technologies are required?"),
    ("data", "technology", 4,
     r"\b(database|data|records?|storage|store[sd]?|api|integrat\w+|gateway)\b",
     "Data storage and integrations",
     "What data must be stored, and which external services are needed?"),

    ("deadline", "timeline", 10,
     r"\b(\d+\s*(hours?|days?|weeks?|months?)|deadline|by (january|february|march|april|may|june|july|august|september|october|november|december))\b",
     "A concrete duration or deadline",
     "When must the project be finished?"),
    ("milestones", "timeline", 5,
     r"\b(milestones?|phases?|sprints?|week \d|prototype|demo|release)\b",
     "Milestones",
     "What milestones or demo dates come before the final delivery?"),

    ("acceptance", "completion", 6,
     r"\b(acceptance|success criteria|deliverables?|considered complete|done when|must pass)\b",
     "Acceptance criteria",
     "How will you decide that the project is complete?"),
    ("testing", "completion", 3, r"\b(test\w*|validation|qa)\b",
     "A testing approach",
     "How will the system be tested?"),
    ("quality", "completion", 6,
     r"\b(performance|security|secure|encrypt\w*|within \d+ ?(ms|seconds?)|seconds?|concurrent|availability|uptime|accessib\w+|backup)\b",
     "Measurable quality targets",
     "What speed, security or availability targets must it meet? Use numbers where possible."),
]

# Extra feature decisions for recognised domains. Worth 5 feature points.
DOMAINS = [
    (r"\bfood\b|\brestaurants?\b", "Food Ordering System", [
        ("guest", r"\bguest\b", "Can customers order as guests, or must they register?"),
        ("paymethods", r"\b(upi|cards?|cash on delivery|wallet|net banking|cod)\b", "Which payment methods should be supported?"),
        ("realtime", r"\breal[- ]?time|\blive\b|\bgps\b", "Should delivery tracking be real-time?"),
        ("ordercancel", r"\bcancel\w*", "Until when can an order be cancelled, and is it refunded?"),
    ]),
    (r"\bhospital\b|\bpatients?\b", "Hospital Management System", [
        ("slots", r"\b(slot|reschedul\w+)", "How are appointment slots booked and rescheduled?"),
        ("records", r"\b(medical records?|prescriptions?)\b", "Who can view or edit medical records?"),
    ]),
    (r"\blibrary\b", "Library Management System", [
        ("fines", r"\bfines?\b", "Are fines charged for late returns, and how much?"),
        ("limits", r"\b(limit|maximum)\b", "How many books can a member borrow at once?"),
    ]),
    (r"\bcollege\b|\bstudents?\b|\bcampus\b", "College Management System", [
        ("attendance", r"\battendance\b", "Is attendance tracking needed, and who records it?"),
        ("results", r"\b(marks?|grades?|results?)\b", "Should students see marks or results?"),
    ]),
]

VAGUE = ["some features", "etc", "maybe", "something", "as needed", "user friendly",
         "user-friendly", "and so on", "fast", "easy to use", "various", "all kinds"]

UNDECIDED = r"\b(not sure|not decided|don'?t know|undecided|tbd|to be decided|later|not yet|no idea)\b"

NFR_PATTERNS = {
    "Performance": r"\b(performance|within \d+ ?(ms|seconds?)|seconds?|concurrent|fast|speed)\b",
    "Security": r"\b(secur\w+|encrypt\w*|password|authenticat\w+)\b",
    "Reliability": r"\b(backup|recovery|reliab\w+)\b",
    "Availability": r"\b(availab\w+|uptime|24/7)\b",
    "Scalability": r"\b(scal(e|able|ability))\b",
    "Usability": r"\b(user[- ]friendly|usab\w+|easy to use)\b",
    "Accessibility": r"\baccessib\w+",
}


def clean_text(text):
    return re.sub(r"\s+", " ", text).strip() if isinstance(text, str) else ""


def sentences(text):
    return [s.strip() for s in re.split(r"(?<=[.!?])\s+|\n+", text) if s.strip()]


def find_evidence(pattern, parts):
    return next((s for s in parts if re.search(pattern, s, re.I)), "")


def distinct_actions(text):
    return {m.group(0).lower() for m in re.finditer(r"\b(" + ACTIONS + r")\b", text, re.I)}


def functional_requirements(parts, source):
    """Turn 'Customers can register, browse and pay' into one item per action."""
    found = []
    actor_re = re.compile(
        r"\b((?:restaurant |shop )?(?:customers?|users?|students?|admins?|administrators?|"
        r"teachers?|doctors?|patients?|employees?|owners?|managers?|staff|members?|vendors?|"
        r"drivers?|librarians?))\s+(?:can|should|must|will|may|are able to|to)\s+(.+)", re.I)

    for sentence in parts:
        # A sentence may name several actors, so split at "and <actor> can".
        for clause in re.split(r";|\bwhile\b|,?\s+and\s+(?=(?:\w+ )?\w+\s+(?:can|should|must|will)\b)", sentence):
            match = actor_re.search(clause)
            if not match:
                continue
            actor, rest = match.group(1), match.group(2).rstrip(".!?")
            pieces = re.split(r",\s*(?:and\s+)?|\s+and\s+(?=(?:" + ACTIONS + r")\b)", rest)
            for piece in pieces:
                piece = piece.strip()
                if re.match(r"(" + ACTIONS + r")\b", piece, re.I):
                    found.append((actor.capitalize(), piece, sentence, source))
    return found


def analyze_requirements(project_request, answers=None):
    request = clean_text(project_request)
    if len(request) < 10:
        raise ValueError("Please provide a detailed project description.")

    # Only decided answers count as evidence.
    answers = {k: clean_text(v) for k, v in (answers or {}).items() if clean_text(v)}
    decided = {k: v for k, v in answers.items() if not re.search(UNDECIDED, v, re.I)}

    parts = sentences(request)
    answer_parts = [s for v in decided.values() for s in sentences(v)]
    everything = " ".join(parts + answer_parts)

    project_type, domain_checks = "General Software Project", []
    for pattern, name, checks in DOMAINS:
        if re.search(pattern, request, re.I):
            project_type, domain_checks = name, checks
            break

    earned = {c: 0.0 for c in CLARITY_WEIGHTS}
    details = {c: {"evidence": [], "missing": []} for c in CLARITY_WEIGHTS}
    questions = []

    def record(key, category, points, ratio, label, question, evidence):
        earned[category] += points * ratio
        if ratio > 0 and evidence:
            details[category]["evidence"].append(f"{label}: {evidence}")
        if ratio < 1:
            details[category]["missing"].append(label)
        # Keep answered questions so they survive the next re-analysis.
        if ratio < 1 or key in answers:
            closed = key in decided and (ratio > 0 or key == "actions")
            questions.append({
                "key": key, "category": category, "question": question,
                "answer": answers.get(key, ""),
                "status": "answered" if closed else "pending",
                "points": points,
            })

    for key, category, points, pattern, label, question in CHECKS:
        if key == "actions":
            count = len(distinct_actions(everything))
            ratio = min(count / 4, 1)
            if key in decided and count:
                ratio = min(1, ratio + 0.25)
            evidence = f"{count} distinct action(s) found" if count else ""
        else:
            evidence = find_evidence(pattern, parts + answer_parts)
            # A free-text answer needs some substance. A deadline needs a figure.
            reply = decided.get(key, "")
            if key != "deadline" and len(reply.split()) >= 3:
                evidence = evidence or reply
            ratio = 1 if evidence else 0
        record(key, category, points, ratio, label, question, evidence)

    if domain_checks:
        share = 5 / len(domain_checks)
        for key, pattern, question in domain_checks:
            evidence = find_evidence(pattern, parts + answer_parts) or decided.get(key, "")
            record(key, "features", share, 1 if evidence else 0,
                   "Decision: " + question.rstrip("?"), question, evidence)
    else:
        # No domain pack: scale the generic feature checks up to 25.
        earned["features"] *= 25 / 20

    vague = [t for t in VAGUE if re.search(r"\b" + re.escape(t) + r"\b", request, re.I)]
    unclear = [f'Vague wording "{t}": say exactly what you mean.' for t in vague]
    if len(request.split()) < 30:
        unclear.append("The description is very short. Add users, actions and limits.")
    penalty = min(10, 2 * len(vague))

    breakdown = []
    for category, weight in CLARITY_WEIGHTS.items():
        value = min(weight, round(earned[category]))
        gaps = details[category]["missing"]
        breakdown.append({
            "category": category, "score": value, "max": weight,
            "evidence": details[category]["evidence"],
            "missing": gaps,
            "reason": "All checks have evidence." if not gaps
                      else f"{weight - value} points deducted. Missing: " + "; ".join(gaps) + ".",
        })

    score = max(0, min(100, sum(b["score"] for b in breakdown) - penalty))
    label = ("Excellent clarity" if score >= 80 else "Good clarity" if score >= 60
             else "Needs improvement" if score >= 40 else "Poor clarity")

    requirements = []

    def add(prefix, title, category, priority, status, evidence, source, acceptance):
        number = sum(r["id"].startswith(prefix) for r in requirements) + 1
        requirements.append({
            "id": f"{prefix}-{number:03d}", "title": title, "description": title,
            "category": category, "priority": priority, "status": status,
            "evidence": evidence, "source": source, "acceptance": acceptance,
        })

    items = functional_requirements(parts, "original request")
    items += functional_requirements(answer_parts, "clarification answer")
    seen = set()
    for actor, action, evidence, source in items:
        title = f"{actor} can {action}"
        if title.lower() in seen:
            continue
        seen.add(title.lower())
        is_vague = any(t in action.lower() for t in vague)
        high = re.match(r"(register|log ?in|order|pay|make payment|book|manage)", action, re.I)
        add("FR", title, "functional", "High" if high else "Medium",
            "unclear" if is_vague else "confirmed", evidence, source,
            f"Draft: a signed-in {actor.lower().rstrip('s')} can {action} and sees a clear success or error message.")

    for name, pattern in NFR_PATTERNS.items():
        evidence = find_evidence(pattern, parts + answer_parts)
        if evidence:
            measurable = bool(re.search(r"\d", evidence))
            add("NFR", f"{name}: {evidence}", name.lower(), "High" if name == "Security" else "Medium",
                "confirmed" if measurable else "unclear", evidence,
                "original request" if evidence in parts else "clarification answer",
                "Draft: verify against the stated figure." if measurable
                else "Not testable yet: add a measurable target.")

    for question in questions:
        if question["key"] in decided and question["key"] in {c[0] for c in domain_checks}:
            add("DEC", f"{question['question']} {question['answer']}", "decision", "Medium",
                "confirmed", question["answer"], "clarification answer", "Behaviour matches this decision.")
        if question["status"] == "pending":
            add("GAP", question["question"], question["category"],
                "High" if question["category"] in ("features", "objectives") else "Medium",
                "missing", "", "analyzer", "")

    risks = build_risks(everything)
    return {
        "success": True,
        "projectType": project_type, "project_type": project_type,
        "score": score, "clarity_score": score, "clarity_label": label,
        "score_breakdown": breakdown, "vague_penalty": penalty,
        "requirements": requirements,
        "confirmed": [r["title"] for r in requirements if r["status"] == "confirmed"],
        "missing": [r["title"] for r in requirements if r["status"] == "missing"],
        "unclear": unclear,
        "risks": risks,
        "questions": questions, "clarification_questions": questions,
        "analyzer": "ClarityOS rule-based engine",
    }


def build_risks(text):
    def has(pattern):
        return bool(re.search(pattern, text, re.I))

    accounts = has(r"\b(register|log ?in|account|customers?|users?|admin\w*)\b")
    payments = has(r"\b(pay\w*|billing|transaction)\b")
    duration = re.search(r"\b(\d+)\s*(hour|day|week|month)s?\b", text, re.I)
    days = int(duration[1]) * {"hour": 1 / 24, "day": 1, "week": 7, "month": 30}[duration[2].lower()] if duration else None
    actions = len(distinct_actions(text))

    # (applies, title, category, probability, impact, why, mitigation)
    rules = [
        (accounts and not has(r"\b(password|authenticat\w+|otp|oauth|secur\w+)\b"),
         "Authentication not specified", "Security", 2, 3,
         "Users or accounts are mentioned, but not how they sign in safely.",
         "Define login method, password rules and role permissions."),
        (payments and not has(r"\b(gateway|razorpay|stripe|paypal|pci|encrypt\w*)\b"),
         "Payment handling undefined", "Security", 2, 3,
         "Payments are required but no provider or protection is named.",
         "Use a hosted payment gateway and never store card details."),
        (accounts and not has(r"\b(privacy|consent|data protection|encrypt\w*)\b"),
         "Personal data privacy", "Privacy", 2, 2,
         "User data will be stored with no privacy rule stated.",
         "Decide what is collected, who sees it and when it is deleted."),
        (days is not None and days < 30 and actions >= 5,
         "Tight timeline for the scope", "Schedule", 3, 3,
         f"{actions} distinct actions in about {round(days or 0) or 1} day(s).",
         "Cut to a minimum first version and schedule the rest."),
        (days is None, "No deadline", "Schedule", 2, 2,
         "Without a date, scope cannot be checked against time.", "Agree a delivery date."),
        (actions < 3, "Unclear scope", "Scope", 3, 3,
         "Fewer than three concrete user actions were found.", "List what each user does."),
        (has(r"\b(pay\w*|maps?|gps|sms|api|gateway|track\w*)\b"),
         "Third-party dependency", "Integration", 2, 2,
         "Features depend on outside services that can fail or change.",
         "Name each provider and plan a fallback."),
        (not has(r"\b(test\w*|qa|validation)\b"), "No testing requirement", "Quality", 2, 2,
         "No testing approach is described.", "Add test cases for the main user journeys."),
        (not has(r"\b(backup|recovery)\b"), "No backup plan", "Reliability", 1, 3,
         "Backup and recovery are not mentioned.", "Define backup frequency and restore steps."),
    ]

    risks = []
    for applies, title, category, probability, impact, why, mitigation in rules:
        if applies:
            points = probability * impact
            risks.append({
                "id": f"R-{len(risks) + 1:02d}", "title": title, "category": category,
                "probability": probability, "impact": impact, "risk_score": points,
                "severity": "High" if points >= 6 else "Medium" if points >= 3 else "Low",
                "description": why, "mitigation": mitigation, "status": "open",
            })
    return sorted(risks, key=lambda r: -r["risk_score"])


def analyze_project(project_request):
    return analyze_requirements(project_request)