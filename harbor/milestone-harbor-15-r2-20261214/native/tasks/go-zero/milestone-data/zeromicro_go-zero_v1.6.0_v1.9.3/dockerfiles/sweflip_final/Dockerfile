FROM docker.io/hyd2apse/swe-milestone__zeromicro_go-zero_v1.6.0_v1.9.3__m028@sha256:7a8376bfb4f975f10257987cbf3c68a6859acb2784c7453b540465fa3932e46d
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
