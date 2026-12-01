FROM 01_projeto-masa-producer:latest

ARG PIP_INDEX_URL=https://pypi.org/simple
COPY kse-requirements.txt /tmp/kse-requirements.txt
RUN --mount=type=secret,id=pip_ca,target=/run/secrets/pip-ca.crt \
    PIP_INDEX_URL="${PIP_INDEX_URL}" PIP_CERT=/run/secrets/pip-ca.crt \
    pip install --no-cache-dir -r /tmp/kse-requirements.txt

WORKDIR /work
ENTRYPOINT ["python", "-u"]
