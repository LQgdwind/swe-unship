FROM ghcr.io/evigbyen/evaluation-codex@sha256:bf80bf95f2f45885fefebe1e7bad3f99e41bee1f7e78eba1723af6666e08588c
COPY . /opt/sweflip/
ENV PYTHONPATH=/opt/sweflip/work/new-bench-runtime/controller:/opt/sweflip
ENV SWEFLIP_PIPELINE_STORE=/opt/sweflip/pipeline-blobs
WORKDIR /opt/sweflip
