"""
PayTrack Main Application Entry Point
Initializes Flask app, registers blueprints, database teardown, and handles errors.
"""

from flask import Flask, jsonify, send_from_directory
from config import Config
from database.connection import init_db
from routes.auth import auth_bp
from routes.users import users_bp
from routes.payments import payments_bp
from routes.transactions import transactions_bp


def create_app(config_class=Config):
    """Application factory for creating and configuring the Flask app."""
    app = Flask(__name__, static_folder="frontend", static_url_path="")
    app.config.from_object(config_class)

    # 1. Initialize database connection lifecycle & teardown
    init_db(app)

    # 2. Register API blueprints
    app.register_blueprint(auth_bp)
    app.register_blueprint(users_bp)
    app.register_blueprint(payments_bp)
    app.register_blueprint(transactions_bp)

    # 3. Health check endpoint
    @app.route("/api/health", methods=["GET"])
    def health_check():
        return jsonify({
            "status": "healthy",
            "service": "PayTrack API"
        }), 200

    # 4. Serve frontend static files
    @app.route("/", methods=["GET"])
    def serve_index():
        return send_from_directory(app.static_folder, "index.html")

    @app.route("/register", methods=["GET"])
    def serve_register():
        return send_from_directory(app.static_folder, "register.html")

    @app.route("/login", methods=["GET"])
    def serve_login():
        return send_from_directory(app.static_folder, "login.html")

    @app.route("/dashboard", methods=["GET"])
    def serve_dashboard():
        return send_from_directory(app.static_folder, "dashboard.html")

    @app.route("/send_money", methods=["GET"])
    def serve_send_money():
        return send_from_directory(app.static_folder, "send_money.html")

    @app.route("/transactions", methods=["GET"])
    def serve_transactions():
        return send_from_directory(app.static_folder, "transactions.html")

    # 5. Centralized JSON error handlers (avoid HTML error pages for API clients)
    @app.errorhandler(400)
    def bad_request(e):
        return jsonify({"success": False, "error": "Bad request"}), 400

    @app.errorhandler(404)
    def not_found(e):
        return jsonify({"success": False, "error": "Endpoint not found"}), 404

    @app.errorhandler(405)
    def method_not_allowed(e):
        return jsonify({"success": False, "error": "Method not allowed"}), 405

    @app.errorhandler(Exception)
    def handle_exception(e):
        err_msg = str(e)
        if hasattr(e, "description") and e.description:
            err_msg = e.description
        status_code = getattr(e, "code", 500)
        return jsonify({"success": False, "error": err_msg}), status_code

    return app


app = create_app()

if __name__ == "__main__":
    app.run(host="0.0.0.0", port=Config.PORT, debug=Config.DEBUG)
