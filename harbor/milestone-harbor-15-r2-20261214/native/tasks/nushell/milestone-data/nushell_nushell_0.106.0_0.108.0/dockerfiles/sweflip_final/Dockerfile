FROM docker.io/hyd2apse/swe-milestone__nushell_nushell_0.106.0_0.108.0__milestone_g02_a647707@sha256:016a1793c794167904cc6bccbc95cfef5aa67db3e966d7fb1fa5a2af68567812
ARG HTTP_PROXY=""
ARG HTTPS_PROXY=""
RUN env ${HTTP_PROXY:+http_proxy=$HTTP_PROXY HTTP_PROXY=$HTTP_PROXY} ${HTTPS_PROXY:+https_proxy=$HTTPS_PROXY HTTPS_PROXY=$HTTPS_PROXY} sh -c 'RUSTUP_USE_CURL=1 rustup toolchain install 1.88.0 --profile minimal'
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
