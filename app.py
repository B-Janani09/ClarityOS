
import os
import logging

from flask import Flask, request, jsonify
from backend import database
from backend.analyzer import analyze_requirements


# =========================================================
# CLARITYOS 2.0 - APPLICATION CONFIGURATION
# =========================================================

app = Flask(__name__, static_folder="frontend", static_url_path="")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ClarityOS")

database.initialize_database()


@app.route("/")
def index():
    return app.send_static_file("index.html")


# =========================================================
# RESPONSE HELPERS
# =========================================================

def success_response(data=None, message="Success", status=200):
    payload = data if isinstance(data, dict) else {"result": data}

    response = {
        "success": True,
        "message": message,
        "data": payload
    }

    response.update(payload)
    return jsonify(response), status


def error_response(message, status=400):
    return jsonify({
        "success": False,
        "message": message,
        "error": message
    }), status


def get_request_data():
    return request.get_json(silent=True) or {}


def get_error_message(error):
    logger.exception("ClarityOS API error")
    return "Something went wrong on the server. Please try again."


# =========================================================
# HEALTH CHECK
# =========================================================

@app.route("/api/health", methods=["GET"])
def health():
    return success_response({
        "application": "ClarityOS",
        "version": "2.0",
        "backend": "Flask",
        "database": "SQLite",
        "analyzer": "Improved requirement intelligence engine",
        "authentication": "Disabled",
        "ai_enabled": False
    }, "ClarityOS backend is running.")


# =========================================================
# ANALYSIS NORMALIZATION
# =========================================================

def normalize_analysis(analysis):
    if not isinstance(analysis, dict):
        raise ValueError("Analyzer returned an invalid result.")

    analysis = dict(analysis)

    analysis["projectType"] = (
        analysis.get("projectType")
        or analysis.get("project_type")
        or "General Project"
    )

    analysis["project_type"] = analysis["projectType"]
    analysis["confirmed"] = analysis.get("confirmed") or []
    analysis["unclear"] = analysis.get("unclear") or []
    analysis["missing"] = analysis.get("missing") or []
    analysis["requirements"] = analysis.get("requirements") or []

    analysis["clarification_questions"] = (
        analysis.get("clarification_questions")
        or analysis.get("questions")
        or []
    )

    analysis["questions"] = analysis["clarification_questions"]
    analysis["risks"] = analysis.get("risks") or []

    analysis["score"] = analysis.get(
        "score",
        analysis.get("clarity_score", 0)
    )

    analysis["clarity_score"] = analysis["score"]

    return analysis


def run_analyzer(description, answers=None):
    result = analyze_requirements(description, answers)
    return normalize_analysis(result)


# =========================================================
# INITIAL PROJECT ANALYSIS
# =========================================================

@app.route("/api/analyze", methods=["POST"])
def analyze_project():
    data = get_request_data()

    project_name = str(
        data.get("project_name")
        or data.get("projectName")
        or "Untitled Project"
    ).strip()

    description = str(
        data.get("description")
        or data.get("request")
        or data.get("project_description")
        or ""
    ).strip()

    if len(description) < 20:
        return error_response(
            "Please provide at least 20 characters in the project description."
        )

    try:
        analysis = run_analyzer(description)
        analysis["project_name"] = project_name

        saved = database.save_analysis_revision(
            description,
            analysis
        )

        response_data = dict(analysis)

        response_data.update({
            "project_id": saved["project_id"],
            "analysis_id": saved["analysis_id"],
            "project_name": project_name,
            "analysis": analysis
        })

        return success_response(
            response_data,
            "Project analyzed and saved successfully.",
            201
        )

    except Exception as error:
        logger.exception("Project analysis failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# RE-ANALYZE EXISTING PROJECT
# =========================================================

@app.route(
    "/api/projects/<int:project_id>/reanalyze",
    methods=["POST"]
)
def reanalyze_project(project_id):
    try:
        project = database.get_project(project_id)

        if not project:
            return error_response("Project not found.", 404)

        latest = database.get_latest_analysis(project_id)

        if not latest:
            return error_response(
                "No previous analysis found.",
                404
            )

        description = (
            latest.get("input_text")
            or project.get("description")
            or ""
        )

        answers = database.get_answers_by_key(latest["id"])

        analysis = run_analyzer(description, answers)

        analysis["project_name"] = project.get(
            "name",
            "Untitled Project"
        )

        saved = database.save_analysis_revision(
            description,
            analysis,
            project_id=project_id
        )

        response_data = dict(analysis)

        response_data.update({
            "project_id": project_id,
            "analysis_id": saved["analysis_id"],
            "analysis": analysis
        })

        return success_response(
            response_data,
            "Project re-analyzed successfully."
        )

    except Exception as error:
        logger.exception("Project re-analysis failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# GET CLARIFICATION QUESTIONS
# =========================================================

@app.route(
    "/api/projects/<int:project_id>/clarifications",
    methods=["GET"]
)
def get_clarifications(project_id):
    try:
        project = database.get_project(project_id)

        if not project:
            return error_response("Project not found.", 404)

        latest = database.get_latest_analysis(project_id)

        if not latest:
            return error_response(
                "Analyze the project before requesting clarifications.",
                404
            )

        questions = database.get_questions(latest["id"])

        return success_response({
            "project_id": project_id,
            "analysis_id": latest["id"],
            "questions": questions,
            "total_questions": len(questions)
        }, "Clarification questions retrieved.")

    except Exception as error:
        logger.exception("Getting clarifications failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# SAVE CLARIFICATION ANSWER
# =========================================================

@app.route("/api/answers", methods=["POST"])
def save_clarification_answer():
    data = get_request_data()

    question_id = data.get("question_id")
    answer_text = str(data.get("answer", "")).strip()

    if not question_id:
        return error_response("Question ID is required.")

    if not answer_text:
        return error_response("Please provide an answer.")

    try:
        question_id = int(question_id)

        saved = database.save_answer(
            question_id,
            answer_text
        )

        if not saved:
            return error_response(
                "Clarification question not found.",
                404
            )

        return success_response({
            "question_id": question_id,
            "answer": answer_text,
            "status": "saved"
        }, "Clarification answer saved.")

    except (ValueError, TypeError):
        return error_response("Invalid question ID.")

    except Exception as error:
        logger.exception("Saving answer failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# GET ALL PROJECTS
# =========================================================

@app.route("/api/projects", methods=["GET"])
def get_projects():
    try:
        projects = database.get_all_projects()

        return success_response(
            {"projects": projects},
            "Projects retrieved successfully."
        )

    except Exception as error:
        logger.exception("Getting projects failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# SINGLE PROJECT DETAILS
# =========================================================

@app.route(
    "/api/projects/<int:project_id>",
    methods=["GET"]
)
def get_project_details(project_id):
    try:
        project = database.get_project(project_id)

        if not project:
            return error_response("Project not found.", 404)

        latest = database.get_latest_analysis(project_id)

        result = {
            "project": project,
            "latest_analysis": latest,
            "requirements": [],
            "questions": [],
            "briefs": []
        }

        if latest:
            result["requirements"] = database.get_requirements(
                latest["id"]
            )

            result["questions"] = database.get_questions(
                latest["id"]
            )

        result["briefs"] = database.get_brief_history(project_id)

        return success_response(
            result,
            "Project details retrieved."
        )

    except Exception as error:
        logger.exception("Getting project details failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# SAVE PROJECT BRIEF
# =========================================================

@app.route("/api/briefs", methods=["POST"])
def save_project_brief():
    data = get_request_data()

    project_id = data.get("project_id")
    brief_content = str(data.get("brief", "")).strip()

    if not project_id:
        return error_response("Project ID is required.")

    if not brief_content:
        return error_response("Brief content is required.")

    try:
        project_id = int(project_id)

        version = database.save_brief(
            project_id,
            brief_content
        )

        return success_response({
            "project_id": project_id,
            "version": version
        }, "Project brief saved.")

    except (ValueError, TypeError) as error:
        return error_response(str(error))

    except Exception as error:
        logger.exception("Saving brief failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# GET PROJECT BRIEF HISTORY
# =========================================================

@app.route(
    "/api/projects/<int:project_id>/briefs",
    methods=["GET"]
)
def get_project_briefs(project_id):
    try:
        project = database.get_project(project_id)

        if not project:
            return error_response("Project not found.", 404)

        briefs = database.get_brief_history(project_id)

        return success_response(
            {"briefs": briefs},
            "Project brief history retrieved."
        )

    except Exception as error:
        logger.exception("Getting brief history failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# DELETE PROJECT
# =========================================================

@app.route(
    "/api/projects/<int:project_id>",
    methods=["DELETE"]
)
def delete_project(project_id):
    try:
        deleted = database.delete_project(project_id)

        if not deleted:
            return error_response("Project not found.", 404)

        return success_response({
            "project_id": project_id
        }, "Project deleted successfully.")

    except Exception as error:
        logger.exception("Deleting project failed")
        return error_response(get_error_message(error), 500)


# =========================================================
# ERROR HANDLERS
# =========================================================

@app.errorhandler(404)
def not_found(error):
    return error_response("API endpoint not found.", 404)


@app.errorhandler(500)
def internal_error(error):
    logger.exception("Internal server error.")

    return error_response(
        "An internal server error occurred.",
        500
    )


# =========================================================
# RUN SERVER
# =========================================================

if __name__ == "__main__":
    app.run(
        host="127.0.0.1",
        port=5000,
        debug=os.environ.get("CLARITYOS_DEBUG") == "1"
    )
