"""Application factory and shared request safeguards."""

import io
import logging
import os
from threading import RLock
from datetime import timedelta
from pathlib import Path

from dotenv import load_dotenv
from flask import Flask, Request, g, render_template, request
from sqlalchemy import event
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.engine import Engine
from werkzeug.middleware.proxy_fix import ProxyFix

from .extensions import csrf, db


class MemoryUploadRequest(Request):
    def _get_file_stream(self, total_content_length, content_type, filename=None, content_length=None):
        return io.BytesIO()


class HideOAuthCallback(logging.Filter):
    def filter(self, record):
        return '/auth/google/callback' not in record.getMessage()


logging.getLogger('werkzeug').addFilter(HideOAuthCallback())


@event.listens_for(Engine, 'connect')
def enable_foreign_keys(connection, _):
    import sqlite3
    if isinstance(connection, sqlite3.Connection):
        cursor = connection.cursor()
        cursor.execute('PRAGMA foreign_keys=ON')
        cursor.close()


def create_app(test_config=None):
    """Build an app with shared extensions and independently configurable storage."""
    load_dotenv()
    app = Flask(__name__, instance_relative_config=True)
    app.request_class = MemoryUploadRequest
    app.config.from_mapping(
        SECRET_KEY=os.environ.get('SECRET_KEY'),
        GOOGLE_PICKER_API_KEY=os.environ.get('GOOGLE_PICKER_API_KEY'),
        GOOGLE_CLOUD_PROJECT_NUMBER=os.environ.get('GOOGLE_CLOUD_PROJECT_NUMBER'),
        RENDER=os.environ.get('RENDER') == 'true',
        GOOGLE_CLIENT_ID=os.environ.get('GOOGLE_CLIENT_ID'),
        GOOGLE_CLIENT_SECRET=os.environ.get('GOOGLE_CLIENT_SECRET'),
        GOOGLE_REDIRECT_URI=os.environ.get('GOOGLE_REDIRECT_URI'),
        SQLALCHEMY_DATABASE_URI=os.environ.get('DATABASE_URL', 'sqlite:///parenthub.sqlite'),
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        PREPARE_DATABASE_ON_STARTUP=os.environ.get('RENDER') == 'true',
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE='Lax',
        SESSION_COOKIE_SECURE=(os.environ.get('SESSION_COOKIE_SECURE') == '1' or os.environ.get('RENDER') == 'true'),
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
        MAX_CONTENT_LENGTH=9 * 1024 * 1024,
        MAX_FORM_MEMORY_SIZE=128 * 1024,
        MAX_FORM_PARTS=128,
    )
    if test_config:
        app.config.update(test_config)
    if app.config['RENDER']:
        app.wsgi_app = ProxyFix(app.wsgi_app, x_proto=1)
    if not app.config['SECRET_KEY']:
        raise RuntimeError('Set SECRET_KEY in your environment or local .env before starting Flask.')
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    db.init_app(app)
    csrf.init_app(app)
    from .auth import Sessions, bp as auth_bp
    from .cabinet import bp as cabinet_bp
    from .main import bp as main_bp
    from .commands import prepare_database, register_commands

    app.extensions['cabinet_sessions'] = Sessions()
    app.extensions['cabinet_write_lock'] = RLock()
    app.register_blueprint(auth_bp)
    app.register_blueprint(main_bp)
    app.register_blueprint(cabinet_bp)
    register_commands(app)

    if app.config['PREPARE_DATABASE_ON_STARTUP']:
        with app.app_context():
            prepare_database()
            # Gunicorn may preload and fork. Do not pass pooled connections to its workers.
            if db.engine.url.database not in (None, '', ':memory:'):
                db.engine.dispose()

    @app.after_request
    def security_headers(response):
        if app.config['SESSION_COOKIE_SECURE']:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        response.headers['Cache-Control'] = 'no-store'
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Referrer-Policy'] = (
            'no-referrer' if request.path == '/auth/google/callback' else 'same-origin'
        )
        picker = getattr(g, 'cabinet_picker', False)
        oauth_form = getattr(g, 'google_authorization_form', False)
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; script-src 'self'" + (" https://apis.google.com" if picker else "") +
            "; style-src 'self'; img-src 'self' https://*.googleusercontent.com; "
            "base-uri 'self'; form-action 'self'" + (" https://accounts.google.com" if oauth_form else "") +
            "; frame-ancestors 'none'; object-src 'none'" +
            ("; frame-src https://docs.google.com https://apis.google.com" if picker else "")
        )
        return response

    def http_error(error):
        return render_template('error.html', code=error.code), error.code

    for code in (400, 401, 404, 405, 413, 500):
        app.register_error_handler(code, http_error)

    @app.errorhandler(SQLAlchemyError)
    def database_error(error):
        db.session.rollback()
        app.logger.exception('Database request failed')
        return render_template('error.html', code=503), 503

    return app
