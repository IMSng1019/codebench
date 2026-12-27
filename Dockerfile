ARG CB_BASE_IMAGE=docker.io/library/python@sha256:493c6c74ffc9a9c235ac232846b1fef2820e08dcdf3ac3218b31a9ca074ff66d
FROM ${CB_BASE_IMAGE} AS proxy
COPY --chmod=0555 .cache/caddy /usr/local/bin/caddy
COPY .cache/caddy-LICENSE /usr/local/share/licenses/caddy/LICENSE
COPY deploy/Caddyfile /etc/caddy/Caddyfile
ENV XDG_DATA_HOME=/var/lib/caddy XDG_CONFIG_HOME=/tmp
RUN mkdir -p /var/lib/caddy && chown 10001:10001 /var/lib/caddy
USER 10001:10001
ENTRYPOINT ["caddy","run","--config","/etc/caddy/Caddyfile","--adapter","caddyfile"]

FROM ${CB_BASE_IMAGE} AS packages
COPY .cache/wheels /wheels
COPY deploy/linux-amd64.lock /lock
RUN python -m pip install --no-cache-dir --disable-pip-version-check --no-index --require-hashes --find-links=/wheels --prefix=/install -r /lock

FROM ${CB_BASE_IMAGE} AS web
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 CB_ENV=production CB_DATA=/var/lib/codebench
WORKDIR /app
COPY --from=packages /install/ /usr/local/
RUN mkdir -p /var/lib/codebench /var/backups/codebench && chown 10001:10001 /var/lib/codebench /var/backups/codebench && python -m pip check
COPY manage.py ./
COPY codebench/ codebench/
COPY core/ core/
COPY runs/ runs/
COPY tutor/ tutor/
COPY runner/ runner/
COPY curriculum/ curriculum/
COPY deploy/health.py deploy/health.py
COPY web/dist/ web/dist/
RUN python -c "from curriculum import validate; errors=validate(); assert not errors, errors"
RUN --mount=type=tmpfs,target=/tmp CB_ENV=development CB_DATA=/tmp/check python manage.py check
USER 10001:10001
EXPOSE 8000
CMD ["gunicorn","--no-control-socket","--bind","0.0.0.0:8000","--worker-class","gthread","--workers","2","--threads","6","--timeout","300","--graceful-timeout","260","--worker-tmp-dir","/tmp","codebench.wsgi:application"]
