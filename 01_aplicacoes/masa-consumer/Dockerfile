FROM ubuntu:24.04

ENV DEBIAN_FRONTEND=noninteractive

ARG PIP_INDEX_URL=https://pypi.org/simple

RUN apt-get update && apt-get install -y --no-install-recommends \
    python3 python3-pip \
    build-essential autoconf automake libtool pkg-config \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /opt/src/masa-openmp
COPY masa-openmp /opt/src/masa-openmp
RUN autoreconf -fiv && ./configure && make -j2

WORKDIR /app
COPY masa-consumer/requirements.txt /app/requirements.txt
RUN --mount=type=secret,id=pip_ca,target=/run/secrets/pip-ca.crt \
    PIP_INDEX_URL="${PIP_INDEX_URL}" PIP_CERT=/run/secrets/pip-ca.crt \
    pip3 install --break-system-packages --no-cache-dir -r /app/requirements.txt
COPY masa-consumer /app

ENV MASA_BINARY=/opt/src/masa-openmp/masa-openmp
EXPOSE 8081

CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8081"]
