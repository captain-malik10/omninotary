"""Gunicorn configuration (used by deploy/systemd/omninotary.service)."""
import multiprocessing
import os

bind = os.environ.get("GUNICORN_BIND", "unix:/run/omninotary/gunicorn.sock")
workers = int(os.environ.get("GUNICORN_WORKERS", min(multiprocessing.cpu_count() * 2 + 1, 5)))
threads = int(os.environ.get("GUNICORN_THREADS", 2))
worker_class = "gthread"
timeout = 60
graceful_timeout = 30
keepalive = 5
max_requests = 1000          # recycle workers to bound memory growth
max_requests_jitter = 100
umask = 0o007                # socket usable by group www-data (nginx), not by others
forwarded_allow_ips = "127.0.0.1"
proxy_allow_ips = "127.0.0.1"
accesslog = "-"              # stdout → journald
errorlog = "-"
loglevel = os.environ.get("GUNICORN_LOG_LEVEL", "info")
access_log_format = '%(h)s "%(r)s" %(s)s %(b)s %(L)ss "%(a)s"'
wsgi_app = "config.wsgi:application"
