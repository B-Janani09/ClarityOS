
import os
import logging

from flask import Flask, request, jsonify
from backend import database
from backend.analyzer import analyze_requirements

app = Flask(__name__, static_folder="frontend", static_url_path="")

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("ClarityOS")

database.initialize_database()


def success_response(data=None, message="Success", status=200):
    return jsonify({
        "success": True,
        "message": message,
        "data": data if data is not None else {}
    }), status


def error_response(message, status=400):
    return jsonify({
        "success": False,
        "message": message
    }), status


def get_request_data():
    return request.get_json(silent=True) or {}


def normalize_analysis(analysis):
    if not isinstance(analysis, dict):
        raise ValueError("Invalid analyzer result.")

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
        "score", analysis.get("clarity_score", 0)
    )
    analysis["clarity_score"] = analysis["score"]

    return analysis


def run_analyzer(description, answers=None):
    return normalize_analysis(
        analyze_requirements(description, answers)
    )


@app.route("/")
def index():
    return app.send_static_file("index.html")


@app.route("/api/health")
def health():
    return success_response({
        "application": "ClarityOS",
        "version": "2.0",
        "authentication": "Disabled",
        "database": "SQLite"
    })


@app.route("/api/analyze", methods=["POST"])
def analyze_project():
    data = get_request_data()

    name = str(data.get("project_name", "Untitled Project")).strip()
    description = str(data.get("description", "")).strip()

    if len(description) < 20:
        return error_response("Description must contain at least 20 characters.")

    try:
        analysis = run_analyzer(description)
        analysis["project_name"] = name

        saved = database.save_analysis_revision(description, analysis)

        result = dict(analysis)
        result.update({
            "project_id": saved["project_id"],
            "analysis_id": saved["analysis_id"]
        })

        return success_response(result, "Analysis saved.", 201)

    except Exception:
        logger.exception("Analysis failed")
        return error_response("Analysis failed. Please try again.", 500)


@app.route("/api/projects", methods=["GET"])
def get_projects():
    try:
        return success_response({
            "projects": database.get_all_projects()
        })
    except Exception:
        logger.exception("Loading projects failed")
        return error_response("Could not load projects.", 500)


@app.route("/api/projects/<int:project_id>", methods=["GET"])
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
            "briefs": database.get_brief_history(project_id)
        }

        if latest:
            result["requirements"] = database.get_requirements(latest["id"])
            result["questions"] = database.get_questions(latest["id"])

        return success_response(result)

    except Exception:
        logger.exception("Loading project failed")
        return error_response("Could not load project.", 500)


@app.route("/api/projects/<int:project_id>/reanalyze", methods=["POST"])
def reanalyze_project(project_id):
    try:
        project = database.get_project(project_id)

        if not project:
            return error_response("Project not found.", 404)

        latest = database.get_latest_analysis(project_id)

        if not latest:
            return error_response("No analysis found.", 404)

        description = latest.get("input_text") or project.get("description", "")
        answers = database.get_answers_by_key(latest["id"])

        analysis = run_analyzer(description, answers)
        analysis["project_name"] = project.get("name", "Untitled Project")

        saved = database.save_analysis_revision(
            description, analysis, project_id=project_id
        )

        result = dict(analysis)
        result.update({
            "project_id": project_id,
            "analysis_id": saved["analysis_id"]
        })

        return success_response(result)

    except Exception:
        logger.exception("Re-analysis failed")
        return error_response("Could not re-analyze project.", 500)


@app.route("/api/answers", methods=["POST"])
def save_answer():
    data = get_request_data()

    try:
        question_id = int(data.get("question_id"))
        answer = str(data.get("answer", "")).strip()

        if not answer:
            return error_response("Please enter an answer.")

        saved = database.save_answer(question_id, answer)

        if not saved:
            return error_response("Question not found.", 404)

        return success_response({"question_id": question_id, "answer": answer})

    except (ValueError, TypeError):
        return error_response("Invalid question ID.")

    except Exception:
        logger.exception("Saving answer failed")
        return error_response("Could not save answer.", 500)


@app.route("/api/briefs", methods=["POST"])
def save_brief():
    data = get_request_data()

    try:
        project_id = int(data.get("project_id"))
        brief = str(data.get("brief", "")).strip()

        if not brief:
            return error_response("Brief cannot be empty.")

        version = database.save_brief(project_id, brief)

        return success_response({
            "project_id": project_id,
            "version": version
        })

    except (ValueError, TypeError):
        return error_response("Invalid project ID.")

    except Exception:
        logger.exception("Saving brief failed")
        return error_response("Could not save brief.", 500)


@app.route("/api/projects/<int:project_id>/briefs")
def get_briefs(project_id):
    try:
        if not database.get_project(project_id):
            return error_response("Project not found.", 404)

        return success_response({
            "briefs": database.get_brief_history(project_id)
        })

    except Exception:
        logger.exception("Getting briefs failed")
        return error_response("Could not load briefs.", 500)


@app.route("/api/projects/<int:project_id>", methods=["DELETE"])
def delete_project(project_id):
    try:
        if not database.delete_project(project_id):
            return error_response("Project not found.", 404)

        return success_response({"project_id": project_id})

    except Exception:
        logger.exception("Deleting project failed")
        return error_response("Could not delete project.", 500)


@app.errorhandler(404)
def not_found(error):
    return error_response("Endpoint not found.", 404)


@app.errorhandler(500)
def internal_error(error):
    return error_response("Internal server error.", 500)


if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=int(os.environ.get("PORT", 5000)),
        debug=False
    )
