
/* =========================================================
   CLARITYOS 2.0
   COMPLETE FRONTEND - FLASK + SQLITE INTEGRATION
   AUTHENTICATION DISABLED
========================================================= */


/* =========================================================
   1. GLOBAL DATA
========================================================= */

const API_BASE = "/api";

let analyses = [];
let currentAnalysis = null;
let isProcessing = false;

const skippedQuestions = new Set();


function escapeHTML(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function(character) {
        return {
            "&": "&amp;",
            "<": "&lt;",
            ">": "&gt;",
            '"': "&quot;",
            "'": "&#39;"
        }[character];
    });
}


function showMessage(message) {
    const element = document.getElementById("analysisMessage");

    if (element) {
        element.textContent = message;
    }
}


function setProcessing(value) {
    isProcessing = value;

    const analyzeButton = document.getElementById("analyzeButton");
    const sendButton = document.getElementById("sendMessage");

    if (analyzeButton) {
        analyzeButton.disabled = value;
        analyzeButton.textContent = value
            ? "Analyzing..."
            : "Analyze Requirements";
    }

    if (sendButton) {
        sendButton.disabled = value;
        sendButton.textContent = value ? "Saving..." : "Send";
    }
}


/* =========================================================
   2. FLASK API CONNECTION
========================================================= */

async function apiRequest(endpoint, options = {}) {

    const settings = {
        ...options,
        headers: {
            "Content-Type": "application/json",
            ...(options.headers || {})
        }
    };

    const response = await fetch(API_BASE + endpoint, settings);

    let result;

    try {
        result = await response.json();
    } catch (error) {
        throw new Error("The server returned an invalid response.");
    }

    if (!response.ok || !result.success) {
        throw new Error(
            result.message || "The server request failed."
        );
    }

    return result.data;
}


/* =========================================================
   3. PROJECT DATA
========================================================= */

function buildProject(project, latest, briefs) {

    const result = latest.result || {};

    return {
        id: String(project.id),
        backendId: project.id,
        name: project.name,
        description: project.description,
        createdAt: project.created_at,
        updatedAt: project.updated_at,
        requirements: result.requirements || [],
        breakdown: result.score_breakdown || [],
        penalty: result.vague_penalty || 0,
        unclearNotes: result.unclear || [],
        risks: (result.risks || []).filter(function(r) {
            return typeof r === "object";
        }),
        clarityScore: Number(result.clarity_score || 0),
        questions: [],
        briefs: briefs || []
    };
}


async function fetchProject(id) {

    const details = await apiRequest("/projects/" + id);

    if (!details.latest_analysis) {
        return null;
    }

    const project = buildProject(
        details.project,
        details.latest_analysis,
        details.briefs
    );

    project.questions = details.questions || [];

    return project;
}


function countStatus(status) {

    if (!currentAnalysis) return 0;

    return currentAnalysis.requirements.filter(function(item) {
        return item.status === status;
    }).length;
}


/* =========================================================
   4. PAGE NAVIGATION
========================================================= */

function showPage(pageId, clickedButton) {

    document.querySelectorAll(".page").forEach(function(page) {
        page.classList.remove("active-page");
    });

    document.querySelectorAll(".nav-item").forEach(function(button) {
        button.classList.remove("active");
    });

    const selectedPage = document.getElementById(pageId);

    if (!selectedPage) return;

    selectedPage.classList.add("active-page");

    const selectedButton = clickedButton ||
        document.querySelector(
            '.nav-item[data-page="' + pageId + '"]'
        );

    if (selectedButton) {
        selectedButton.classList.add("active");
    }

    const pageNames = {
        dashboard: "Overview",
        analyzer: "Requirement Analyzer",
        clarification: "AI Clarification",
        requirements: "Requirements",
        risks: "Risk Analysis",
        brief: "Project Brief",
        history: "Project History",
        settings: "Settings"
    };

    const pageName = document.getElementById("currentPageName");

    if (pageName) {
        pageName.textContent = pageNames[pageId] || "Workspace";
    }

    const sidebar = document.getElementById("sidebar");

    if (sidebar) {
        sidebar.classList.remove("sidebar-open");
    }

    if (pageId === "dashboard") updateDashboard();
    if (pageId === "requirements") renderRequirements();
    if (pageId === "risks") renderRisks();
    if (pageId === "brief") renderBrief();
    if (pageId === "history") renderHistory();
}


function initializeNavigation() {

    document.querySelectorAll(".nav-item").forEach(function(button) {
        button.addEventListener("click", function() {
            showPage(button.dataset.page, button);
        });
    });

    document.querySelectorAll("[data-goto]").forEach(function(button) {
        button.addEventListener("click", function() {
            showPage(button.dataset.goto);
        });
    });

    const menuToggle = document.getElementById("menuToggle");

    if (menuToggle) {
        menuToggle.addEventListener("click", function() {

            const sidebar = document.getElementById("sidebar");

            if (sidebar) {
                sidebar.classList.toggle("sidebar-open");
            }
        });
    }
}


/* =========================================================
   5. PROJECT ANALYSIS
========================================================= */

async function analyzeProject() {

    if (isProcessing) return;

    const name = document.getElementById("projectName").value.trim();

    const description = document.getElementById(
        "projectDescription"
    ).value.trim();

    if (!name) {
        return showMessage("Please enter a project name.");
    }

    if (description.length < 20) {
        return showMessage(
            "Please describe the project in at least 20 characters."
        );
    }

    setProcessing(true);

    try {

        const data = await apiRequest("/analyze", {
            method: "POST",
            body: JSON.stringify({
                project_name: name,
                description: description
            })
        });

        currentAnalysis = await fetchProject(data.project_id);

        if (!currentAnalysis) {
            throw new Error("The analysis could not be loaded.");
        }

        analyses = analyses.filter(function(project) {
            return project.backendId !== currentAnalysis.backendId;
        });

        analyses.unshift(currentAnalysis);

        skippedQuestions.clear();

        renderAll();
        startClarification();

        showMessage("Analysis saved successfully.");

        const results = document.getElementById("analysisResults");

        if (results) {
            results.scrollIntoView({ behavior: "smooth" });
        }

    } catch (error) {

        showMessage("Analysis failed: " + error.message);

    } finally {

        setProcessing(false);
    }
}


function renderAll() {

    renderAnalysisResults();
    updateDashboard();
    renderRequirements();
    renderRisks();
    renderBrief();
    renderHistory();
}


/* =========================================================
   6. ANALYSIS RESULTS
========================================================= */

function getClarityLabel(score) {

    if (score >= 80) return "Excellent clarity";
    if (score >= 60) return "Good clarity";
    if (score >= 40) return "Needs improvement";

    return "Poor clarity";
}


function renderAnalysisResults() {

    const results = document.getElementById("analysisResults");

    if (!results) return;

    if (!currentAnalysis) {
        results.classList.add("hidden");
        return;
    }

    results.classList.remove("hidden");

    const p = currentAnalysis;

    const bars = p.breakdown.map(function(b) {

        const evidence = (b.evidence || []).map(function(e) {
            return "<li>" + escapeHTML(e) + "</li>";
        }).join("");

        return `
            <div class="requirement-item">

                <h4>
                    ${escapeHTML(b.category.toUpperCase())}:
                    ${b.score}/${b.max}
                </h4>

                <div class="score-bar">
                    <i style="width:${b.score / b.max * 100}%"></i>
                </div>

                <p>${escapeHTML(b.reason)}</p>

                ${evidence
                    ? "<details><summary>Evidence</summary><ul>" +
                        evidence + "</ul></details>"
                    : ""}

            </div>
        `;

    }).join("");


    const notes = p.unclearNotes.map(function(n) {
        return "<p>" + escapeHTML(n) + "</p>";
    }).join("");


    const summary = document.getElementById("analysisSummary");

    if (summary) {

        summary.innerHTML = `
            <div class="requirement-item">

                <h4>
                    ${escapeHTML(p.name)}:
                    ${p.clarityScore}/100
                    (${getClarityLabel(p.clarityScore)})
                </h4>

                <p>
                    Confirmed: ${countStatus("confirmed")} |
                    Unclear: ${countStatus("unclear")} |
                    Missing: ${countStatus("missing")}
                </p>

                ${p.penalty
                    ? "<p>" + p.penalty +
                        " points deducted for vague wording.</p>"
                    : ""}

                ${notes}

            </div>

            ${bars}
        `;
    }

    const requirementContainer = document.getElementById(
        "analysisRequirements"
    );

    if (requirementContainer) {

        requirementContainer.innerHTML =
            p.requirements.map(createRequirementHTML).join("");
    }
}


function createRequirementHTML(requirement) {

    const status = requirement.status || "missing";

    const statusClass = "status-" + status;

    const evidence = requirement.evidence
        ? `<span class="evidence-text">
            Evidence: "${escapeHTML(requirement.evidence)}"
           </span>`
        : `<span class="evidence-text">
            No supporting phrase found in the original request.
           </span>`;

    return `
        <div class="requirement-item">

            <h4>
                ${escapeHTML(requirement.id)}
                · ${escapeHTML(requirement.title)}
            </h4>

            <p>${escapeHTML(requirement.acceptance)}</p>

            <div class="requirement-meta">

                <span class="status-tag ${statusClass}">
                    ${escapeHTML(status.toUpperCase())}
                </span>

                <span>
                    ${escapeHTML(requirement.category)}
                    · ${escapeHTML(requirement.priority)}
                    priority · ${escapeHTML(requirement.source)}
                </span>

            </div>

            ${evidence}

        </div>
    `;
}


/* =========================================================
   7. RISK ANALYSIS
========================================================= */

function renderRisks() {

    const container = document.getElementById("riskList");

    if (!container) return;

    if (!currentAnalysis) {

        container.innerHTML = `
            <div class="empty-state">
                <h3>No risk analysis available</h3>
                <p>Analyze a project to discover potential risks.</p>
            </div>
        `;

        return;
    }

    const risks = currentAnalysis.risks || [];

    if (risks.length === 0) {

        container.innerHTML = `
            <div class="empty-state">
                <h3>No detected risks</h3>
                <p>No potential risks were identified.</p>
            </div>
        `;

        return;
    }

    container.innerHTML = "";

    risks.forEach(function(risk) {

        const severityClass = risk.severity === "High"
            ? "status-missing"
            : "status-unclear";

        container.insertAdjacentHTML("beforeend", `

            <div class="risk-item">

                <h4>
                    ${escapeHTML(risk.id)}
                    · ${escapeHTML(risk.title)}
                </h4>

                <p>${escapeHTML(risk.description)}</p>

                <p>
                    <strong>Mitigation:</strong>
                    ${escapeHTML(risk.mitigation)}
                </p>

                <div class="requirement-meta">

                    <span class="status-tag ${severityClass}">
                        ${escapeHTML(risk.severity)} severity
                    </span>

                    <span>
                        ${escapeHTML(risk.category)}
                        · probability ${escapeHTML(risk.probability)}
                        × impact ${escapeHTML(risk.impact)}
                        = ${escapeHTML(risk.risk_score)}
                    </span>

                </div>

            </div>
        `);
    });
}


/* =========================================================
   8. CLARIFICATION CHAT
========================================================= */

function getNextQuestion() {

    if (!currentAnalysis) return null;

    return currentAnalysis.questions.find(function(q) {

        return q.status !== "answered" &&
            !skippedQuestions.has(q.qkey);

    }) || null;
}


function addChatMessage(message, type) {

    const chat = document.getElementById("chatMessages");

    if (!chat) return;

    const messageElement = document.createElement("div");

    messageElement.className = "chat-message " + type;
    messageElement.textContent = message;

    chat.appendChild(messageElement);

    chat.scrollTop = chat.scrollHeight;
}


function startClarification() {

    if (!currentAnalysis) return;

    const chat = document.getElementById("chatMessages");

    if (!chat) return;

    chat.innerHTML = "";

    addChatMessage(
        "Let's clarify " + currentAnalysis.name +
        ". Type \"not sure\" to skip a question.",
        "assistant"
    );

    askNextQuestion();
}


function askNextQuestion() {

    const next = getNextQuestion();

    addChatMessage(

        next
            ? "[" + next.category + "] " + next.question
            : "No more questions for now. Review your requirements and brief.",

        "assistant"
    );
}


async function handleChatResponse() {

    const input = document.getElementById("chatInput");

    const answer = input.value.trim();

    if (!answer || isProcessing) return;

    const question = getNextQuestion();

    if (!question) {

        addChatMessage(
            "There are no open questions. Analyze or open a project first.",
            "assistant"
        );

        input.value = "";

        return;
    }

    addChatMessage(answer, "user");

    input.value = "";

    setProcessing(true);

    try {

        const before = currentAnalysis.clarityScore;

        const id = currentAnalysis.backendId;

        await apiRequest("/answers", {
            method: "POST",
            body: JSON.stringify({
                question_id: question.id,
                answer: answer
            })
        });

        await apiRequest(
            "/projects/" + id + "/reanalyze",
            {
                method: "POST",
                body: JSON.stringify({})
            }
        );

        currentAnalysis = await fetchProject(id);

        analyses = analyses.map(function(p) {
            return p.backendId === id ? currentAnalysis : p;
        });

        const still = currentAnalysis.questions.find(function(q) {

            return q.qkey === question.qkey &&
                q.status !== "answered";

        });

        if (still) {
            skippedQuestions.add(question.qkey);
        }

        addChatMessage(
            "Saved. Clarity score: " +
            before + " → " +
            currentAnalysis.clarityScore +
            (still ? " (this stays open)." : "."),
            "assistant"
        );

        renderAll();

        askNextQuestion();

    } catch (error) {

        addChatMessage(
            "I couldn't save your answer. " + error.message,
            "assistant"
        );

    } finally {

        setProcessing(false);
    }
}


/* =========================================================
   9. REQUIREMENTS REGISTRY
========================================================= */

function renderRequirements() {

    const container = document.getElementById("requirementsList");

    if (!container) return;

    if (!currentAnalysis) {

        container.innerHTML = `
            <div class="empty-state">
                <h3>No requirements available</h3>
                <p>Analyze a project to populate this section.</p>
            </div>
        `;

        return;
    }

    container.innerHTML = "";

    currentAnalysis.requirements.forEach(function(requirement) {

        container.insertAdjacentHTML(
            "beforeend",
            createRequirementHTML(requirement)
        );

    });
}


/* =========================================================
   10. PROJECT BRIEF
========================================================= */

function cleanHTML(html) {

    const doc = new DOMParser().parseFromString(
        html,
        "text/html"
    );

    doc.querySelectorAll(
        "script,iframe,object,embed,link,meta,style,form,svg"
    ).forEach(function(n) {
        n.remove();
    });

    doc.querySelectorAll("*").forEach(function(node) {

        Array.from(node.attributes).forEach(function(attribute) {

            node.removeAttribute(attribute.name);

        });

    });

    return doc.body.innerHTML;
}


function generateBrief(project) {

    function list(items, empty) {

        return "<ul>" + (
            items.length
                ? items.map(function(i) {
                    return "<li>" + escapeHTML(i) + "</li>";
                }).join("")
                : "<li>" + escapeHTML(empty) + "</li>"
        ) + "</ul>";
    }


    function reqs(test) {

        return project.requirements.filter(test).map(function(r) {

            return r.id + ": " + r.title +
                " [" + r.priority + ", " + r.status + "]";

        });
    }


    function answers(keys) {

        return project.questions.filter(function(q) {

            return q.status === "answered" &&
                keys.includes(q.qkey);

        }).map(function(q) {

            return q.question + " " + q.answer;

        });
    }


    const functional = project.requirements.filter(function(r) {
        return r.category === "functional";
    });


    const roles = Array.from(new Set(
        functional.map(function(r) {
            return r.title.split(" can ")[0];
        })
    ));


    const sections = [

        ["Overview",
            "<p>" + escapeHTML(project.description) + "</p>"
        ],

        ["Problem and objectives",
            list(answers(["goal", "problem"]),
                "See the overview. Not clarified separately.")
        ],

        ["User roles",
            list(roles, "Not yet specified.")
        ],

        ["Functional requirements",
            list(
                reqs(function(r) {
                    return r.category === "functional";
                }),
                "None identified yet."
            )
        ],

        ["Non-functional requirements",
            list(
                reqs(function(r) {
                    return r.id.startsWith("NFR");
                }),
                "None specified yet."
            )
        ],

        ["Technology, data and timeline",
            list(
                answers(["stack", "data", "deadline", "milestones"]),
                "Not clarified separately."
            )
        ],

        ["Agreed decisions",
            list(
                reqs(function(r) {
                    return r.category === "decision";
                }),
                "None yet."
            )
        ],

        ["Risks",
            list(
                project.risks.map(function(r) {
                    return r.title + " (" + r.severity +
                        "): " + r.mitigation;
                }),
                "None detected."
            )
        ],

        ["Acceptance criteria",
            list(
                functional.map(function(r) {
                    return r.id + ": " + r.acceptance;
                }),
                "Not yet defined."
            )
        ],

        ["Open questions",
            list(
                reqs(function(r) {
                    return r.status === "missing";
                }),
                "None."
            )
        ]

    ];


    return `
        <h2>
            ${escapeHTML(project.name)}:
            Software Requirements Specification
        </h2>

        <p>
            Clarity score:
            ${project.clarityScore}/100
            (rule-based completeness indicator)
        </p>

    ` + sections.map(function(section, index) {

        return "<h3>" + (index + 1) +
            ". " + section[0] + "</h3>" +
            section[1];

    }).join("");
}


function renderBrief() {

    const container = document.getElementById("briefContent");

    if (!container) return;

    if (!currentAnalysis) {

        container.innerHTML = `
            <div class="empty-state">

                <h3>Your project brief will appear here</h3>

                <p>
                    Analyze a project to generate its structured brief.
                </p>

            </div>
        `;

        return;
    }


    const saved = currentAnalysis.briefs[0];

    const html = saved &&
        saved.created_at >= currentAnalysis.updatedAt

        ? cleanHTML(saved.brief_content)

        : generateBrief(currentAnalysis);


    container.innerHTML =
        '<div contenteditable="true" id="editableBrief">' +
        html +
        "</div>";
}


async function saveBriefVersion() {

    const editor = document.getElementById("editableBrief");

    if (!editor || !currentAnalysis) {
        return alert("Analyze a project first.");
    }

    try {

        const data = await apiRequest("/briefs", {

            method: "POST",

            body: JSON.stringify({
                project_id: currentAnalysis.backendId,
                brief: editor.innerHTML
            })

        });

        const history = await apiRequest(
            "/projects/" + currentAnalysis.backendId + "/briefs"
        );

        currentAnalysis.briefs = history.briefs || [];

        alert("Saved as version " + data.version + ".");

    } catch (error) {

        alert("Could not save: " + error.message);
    }
}


async function exportBrief() {

    if (!currentAnalysis) {
        alert("Please analyze a project before exporting a brief.");
        return;
    }

    const editor = document.getElementById("editableBrief");

    const content = cleanHTML(
        editor ? editor.innerHTML : generateBrief(currentAnalysis)
    );

    const printWindow = window.open("", "_blank");

    if (!printWindow) {

        alert("Please allow pop-ups to export your brief.");

        return;
    }

    printWindow.document.write(`
        <!DOCTYPE html>
        <html>
        <head>

            <title>
                ${escapeHTML(currentAnalysis.name)} - Project Brief
            </title>

            <style>

                body {
                    font-family: Arial, sans-serif;
                    max-width: 850px;
                    margin: 40px auto;
                    padding: 20px;
                    color: #222;
                    line-height: 1.7;
                }

                h2, h3 {
                    color: #4833a3;
                }

                li {
                    margin-bottom: 8px;
                }

                @media print {
                    body {
                        margin: 20px;
                    }
                }

            </style>

        </head>

        <body>
            ${content}
        </body>

        </html>
    `);

    printWindow.document.close();

    printWindow.onload = function() {

        printWindow.focus();

        printWindow.print();

    };
}


/* =========================================================
   11. PROJECT HISTORY - SQLITE
========================================================= */

async function loadProjectsFromBackend() {

    const data = await apiRequest("/projects");

    const loaded = await Promise.all(
        (data.projects || []).map(function(p) {
            return fetchProject(p.id);
        })
    );

    analyses = loaded.filter(Boolean);

    currentAnalysis = analyses[0] || null;
}


function renderHistory() {

    const container = document.getElementById("historyList");

    if (!container) return;

    if (analyses.length === 0) {

        container.innerHTML = `
            <div class="empty-state">

                <h3>No saved projects</h3>

                <p>Your analysis history will appear here.</p>

            </div>
        `;

        return;
    }

    container.innerHTML = "";

    analyses.forEach(function(project) {

        const date = new Date(project.createdAt).toLocaleDateString();

        container.insertAdjacentHTML("beforeend", `

            <div class="project-item">

                <h4>${escapeHTML(project.name)}</h4>

                <p>
                    ${escapeHTML(project.description.substring(0, 150))}
                    ${project.description.length > 150 ? "..." : ""}
                </p>

                <div class="requirement-meta">

                    <span class="status-tag status-confirmed">
                        ${project.clarityScore}% clarity
                    </span>

                    <span>${escapeHTML(date)}</span>

                    <button class="text-button"
                        data-open-project="${escapeHTML(project.id)}">
                        Open project →
                    </button>

                    <button class="text-button"
                        data-delete-project="${escapeHTML(project.id)}">
                        Delete
                    </button>

                </div>

            </div>

        `);
    });


    container.querySelectorAll("[data-open-project]").forEach(function(button) {

        button.addEventListener("click", function() {

            openProject(button.dataset.openProject);

        });

    });


    container.querySelectorAll("[data-delete-project]").forEach(function(button) {

        button.addEventListener("click", function() {

            deleteProject(button.dataset.deleteProject);

        });

    });
}


function openProject(projectId) {

    const project = analyses.find(function(item) {

        return item.id === projectId;

    });

    if (!project) return;

    currentAnalysis = project;

    skippedQuestions.clear();

    const nameInput = document.getElementById("projectName");

    const descriptionInput = document.getElementById(
        "projectDescription"
    );

    if (nameInput) {
        nameInput.value = project.name;
    }

    if (descriptionInput) {
        descriptionInput.value = project.description;
    }

    renderAnalysisResults();
    renderRequirements();
    renderRisks();
    renderBrief();

    showPage("analyzer");

    const results = document.getElementById("analysisResults");

    if (results) {
        results.classList.remove("hidden");
    }

    startClarification();
}


async function deleteProject(projectId) {

    const confirmed = confirm(
        "Are you sure you want to permanently delete this project?"
    );

    if (!confirmed) return;

    const project = analyses.find(function(item) {

        return item.id === projectId;

    });

    if (!project) return;

    try {

        await apiRequest(
            "/projects/" + project.backendId,
            { method: "DELETE" }
        );

        analyses = analyses.filter(function(item) {

            return item.id !== projectId;

        });

        if (currentAnalysis && currentAnalysis.id === projectId) {

            currentAnalysis = analyses.length > 0
                ? analyses[0]
                : null;

        }

        renderAnalysisResults();
        renderHistory();
        updateDashboard();
        renderRequirements();
        renderRisks();
        renderBrief();

        showMessage("Project deleted from the database.");

    } catch (error) {

        alert("Unable to delete project: " + error.message);

    }
}


/* =========================================================
   12. DASHBOARD STATISTICS
========================================================= */

function updateDashboard() {

    const totalAnalyses = document.getElementById("totalAnalyses");
    const totalRequirements = document.getElementById("totalRequirements");
    const totalQuestions = document.getElementById("totalQuestions");
    const averageClarity = document.getElementById("averageClarity");

    let requirementCount = 0;
    let questionCount = 0;
    let scoreTotal = 0;

    let confirmed = 0;
    let unclear = 0;
    let missing = 0;


    analyses.forEach(function(project) {

        const requirements = project.requirements || [];

        requirementCount += requirements.filter(function(r) {
            return r.status !== "missing";
        }).length;

        questionCount += project.questions.filter(function(q) {
            return q.status !== "answered";
        }).length;

        scoreTotal += Number(project.clarityScore || 0);


        requirements.forEach(function(requirement) {

            if (requirement.status === "confirmed") {
                confirmed++;
            } else if (requirement.status === "unclear") {
                unclear++;
            } else {
                missing++;
            }

        });

    });


    const average = analyses.length > 0
        ? Math.round(scoreTotal / analyses.length)
        : 0;


    if (totalAnalyses) totalAnalyses.textContent = analyses.length;

    if (totalRequirements) {
        totalRequirements.textContent = requirementCount;
    }

    if (totalQuestions) {
        totalQuestions.textContent = questionCount;
    }

    if (averageClarity) {
        averageClarity.textContent = average + "%";
    }


    const confirmedCount = document.getElementById("confirmedCount");
    const unclearCount = document.getElementById("unclearCount");
    const missingCount = document.getElementById("missingCount");
    const donutTotal = document.getElementById("donutTotal");


    if (confirmedCount) confirmedCount.textContent = confirmed;
    if (unclearCount) unclearCount.textContent = unclear;
    if (missingCount) missingCount.textContent = missing;

    if (donutTotal) {
        donutTotal.textContent = confirmed + unclear + missing;
    }


    updateDonutChart(confirmed, unclear, missing);

    updateActivityChart();

    renderRecentProjects();
}


function updateDonutChart(confirmed, unclear, missing) {

    const total = confirmed + unclear + missing;

    const chart = document.getElementById("donutChart");

    if (!chart) return;

    if (total === 0) {

        chart.style.background =
            "conic-gradient(#26344b 0deg 360deg)";

        return;
    }

    const firstEnd = confirmed / total * 360;

    const secondEnd = firstEnd + unclear / total * 360;

    chart.style.background = `
        conic-gradient(
            var(--green) 0deg ${firstEnd}deg,
            var(--orange) ${firstEnd}deg ${secondEnd}deg,
            var(--red) ${secondEnd}deg 360deg
        )
    `;
}


function updateActivityChart() {

    const line = document.getElementById("chartLine");

    const fill = document.getElementById("chartAreaFill");

    if (!line || !fill) return;

    const now = new Date();

    const dailyCounts = [];


    for (let i = 6; i >= 0; i--) {

        const date = new Date(now);

        date.setDate(now.getDate() - i);

        let count = 0;

        analyses.forEach(function(project) {

            const created = new Date(project.createdAt);

            if (created.toDateString() === date.toDateString()) {
                count++;
            }

        });

        dailyCounts.push(count);

    }


    const maxCount = Math.max.apply(
        null,
        dailyCounts.concat([1])
    );


    const points = dailyCounts.map(function(count, index) {

        return {
            x: index * 100,
            y: 190 - (count / maxCount) * 155
        };

    });


    const path = points.map(function(point, index) {

        return (index === 0 ? "M" : "L") +
            point.x + " " + point.y;

    }).join(" ");


    const labels = document.getElementById("chartLabels");

    if (labels) {

        labels.innerHTML = dailyCounts.map(function(count, index) {

            const day = new Date(now);

            day.setDate(now.getDate() - (6 - index));

            return "<span>" +
                day.toLocaleDateString("en", {
                    weekday: "short"
                }) +
                " (" + count + ")</span>";

        }).join("");

    }


    line.setAttribute("d", path);

    fill.setAttribute(
        "d",
        path + " L600 220 L0 220 Z"
    );

}


function renderRecentProjects() {

    const container = document.getElementById("recentProjects");

    if (!container) return;

    if (analyses.length === 0) {

        container.innerHTML = `
            <div class="empty-state">

                <span>▤</span>

                <h3>No projects analyzed yet</h3>

                <p>Start by entering your first project request.</p>

                <button class="secondary-button" data-goto="analyzer">
                    Start analysis
                </button>

            </div>
        `;

        const button = container.querySelector("[data-goto]");

        if (button) {

            button.addEventListener("click", function() {

                showPage("analyzer");

            });

        }

        return;
    }


    container.innerHTML = "";

    analyses.slice(0, 4).forEach(function(project) {

        container.insertAdjacentHTML("beforeend", `

            <div class="project-item">

                <h4>${escapeHTML(project.name)}</h4>

                <p>
                    ${escapeHTML(project.description.substring(0, 120))}
                </p>

                <div class="requirement-meta">

                    <span class="status-tag status-confirmed">
                        ${project.clarityScore}% clarity
                    </span>

                    <button class="text-button"
                        data-open-recent="${escapeHTML(project.id)}">
                        View analysis →
                    </button>

                </div>

            </div>

        `);

    });


    container.querySelectorAll("[data-open-recent]").forEach(function(button) {

        button.addEventListener("click", function() {

            openProject(button.dataset.openRecent);

        });

    });

}


/* =========================================================
   13. THEME SWITCHER
========================================================= */

function initializeTheme() {

    const button = document.getElementById("themeToggle");

    if (!button) return;

    const savedTheme = localStorage.getItem("clarityos_theme");

    if (savedTheme === "light") {

        document.body.classList.add("light-theme");

        button.textContent = "☾";

    }


    button.addEventListener("click", function() {

        document.body.classList.toggle("light-theme");

        const isLight =
            document.body.classList.contains("light-theme");


        localStorage.setItem(
            "clarityos_theme",
            isLight ? "light" : "dark"
        );

        button.textContent = isLight ? "☾" : "☼";

    });

}


/* =========================================================
   14. NOTIFICATIONS
========================================================= */

function initializeNotifications() {

    const button = document.getElementById("notificationButton");

    if (!button) return;

    button.addEventListener("click", function() {

        const openCount = analyses.reduce(function(total, project) {

            return total + project.questions.filter(function(q) {

                return q.status !== "answered";

            }).length;

        }, 0);


        alert(

            openCount > 0

                ? "You have " + openCount +
                    " questions awaiting clarification."

                : "You're all caught up. No open clarification items."

        );

    });

}


/* =========================================================
   15. EVENT LISTENERS
========================================================= */

function initializeEvents() {

    const analyzeButton = document.getElementById("analyzeButton");

    const sendButton = document.getElementById("sendMessage");

    const chatInput = document.getElementById("chatInput");

    const downloadButton = document.getElementById("downloadBrief");

    const saveButton = document.getElementById("saveBrief");


    if (analyzeButton) {

        analyzeButton.addEventListener("click", analyzeProject);

    }


    if (sendButton) {

        sendButton.addEventListener("click", handleChatResponse);

    }


    if (chatInput) {

        chatInput.addEventListener("keydown", function(event) {

            if (event.key === "Enter") {

                event.preventDefault();

                handleChatResponse();

            }

        });

    }


    if (downloadButton) {

        downloadButton.addEventListener("click", exportBrief);

    }


    if (saveButton) {

        saveButton.addEventListener("click", saveBriefVersion);

    }

}


/* =========================================================
   16. APPLICATION INITIALIZATION
   NO LOGIN / NO SESSION / NO AUTHENTICATION
========================================================= */

async function initializeApplication() {

    initializeNavigation();

    initializeTheme();

    initializeNotifications();

    initializeEvents();


    // Hide the old login interface if it exists.

    const authScreen = document.getElementById("authScreen");

    if (authScreen) {

        authScreen.classList.add("hidden");

    }


    try {

        // Connect directly to Flask backend.

        await loadProjectsFromBackend();

        renderAll();


        const results = document.getElementById("analysisResults");

        if (results) {

            results.classList.add("hidden");

        }


        if (currentAnalysis) {

            startClarification();

        }


        showMessage("ClarityOS connected successfully.");

    } catch (error) {

        showMessage(
            "Could not connect to Flask backend: " + error.message
        );

        console.error("Backend connection error:", error);

    }

}


/* =========================================================
   17. START APPLICATION
========================================================= */

document.addEventListener(
    "DOMContentLoaded",
    initializeApplication
);
