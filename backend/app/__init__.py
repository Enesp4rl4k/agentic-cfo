# backend/app/__init__.py
# No log record leaving any process that imports an app module carries an exception message (app/core/log_guard.py):
# installed first, before anything can log.
from app.core.log_guard import install as _install_log_guard

_install_log_guard()

# The browser journey's API runs on a simulated date (APP_CLOCK_START, honoured only under APP_ENV test/ci and
# refused by preflight in production): installed before any app module binds `datetime`.
from app.core.clock import install_from_env as _install_clock_from_env

_install_clock_from_env()
