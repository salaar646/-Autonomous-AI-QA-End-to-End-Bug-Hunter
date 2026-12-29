FROM python:3.12-slim
WORKDIR /srv
COPY requirements.txt requirements.lock .
RUN --mount=type=secret,id=trust if [ -f /run/secrets/trust ]; then export PIP_CERT=/run/secrets/trust; fi; pip install --no-cache-dir -r requirements.txt -c requirements.lock
COPY --chown=10001:0 app app
USER 10001
CMD ["uvicorn","app.main:app","--host","0.0.0.0","--port","8100"]
