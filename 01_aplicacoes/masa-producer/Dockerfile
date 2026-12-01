FROM python:3.12-slim

ARG PIP_INDEX_URL=https://pypi.org/simple

WORKDIR /app

COPY requirements.txt .
RUN --mount=type=secret,id=pip_ca,target=/run/secrets/pip-ca.crt \
    PIP_INDEX_URL="${PIP_INDEX_URL}" PIP_CERT=/run/secrets/pip-ca.crt \
    pip install --no-cache-dir -r requirements.txt

COPY . .

EXPOSE 8080

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8080"]
