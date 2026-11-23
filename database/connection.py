"""
PayTrack Database Connection Manager
Manages MySQL connections using mysql-connector-python and integrates
cleanly with Flask request lifecycle (flask.g) and teardown handlers.
"""

import mysql.connector
from mysql.connector import Error
from flask import g, current_app
from config import Config


def create_connection(database_name=None):
    """
    Creates a new physical connection to the MySQL database.
    Explicitly disables autocommit so every transaction is strictly controlled.
    """
    db_name = database_name or Config.DB_NAME
    try:
        connection = mysql.connector.connect(
            host=Config.DB_HOST,
            port=Config.DB_PORT,
            user=Config.DB_USER,
            password=Config.DB_PASSWORD,
            database=db_name,
            charset="utf8mb4",
            collation="utf8mb4_unicode_ci",
            autocommit=False  # Crucial for ACID transactions!
        )
        return connection
    except Error as e:
        # Re-raise with clean context rather than leaking internals
        raise RuntimeError(f"Database connection error: {e}")


def get_db():
    """
    Retrieves the MySQL connection for the current Flask request context.
    If no connection exists in flask.g, it initializes one.
    """
    if "db_conn" not in g:
        g.db_conn = create_connection()
    return g.db_conn


def close_db(error=None):
    """
    Closes the database connection at the end of the Flask request lifecycle.
    Registered with Flask's @app.teardown_appcontext.
    If an unhandled exception occurred during the request, rolls back uncommitted changes.
    """
    conn = g.pop("db_conn", None)
    if conn is not None:
        try:
            if error is not None:
                # An unhandled error occurred in route/service, rollback to be safe
                conn.rollback()
        except Exception:
            pass
        finally:
            try:
                conn.close()
            except Exception:
                pass


def init_db(app):
    """Registers connection teardown with the Flask app."""
    app.teardown_appcontext(close_db)
