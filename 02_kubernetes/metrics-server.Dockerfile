FROM ubuntu:24.04

COPY metrics-server /metrics-server
USER 65534:65534
ENTRYPOINT ["/metrics-server"]
