FROM docker.io/hyd2apse/swe-milestone__navidrome_navidrome_v0.57.0_v0.58.0__milestone_007@sha256:5de6c857663f0a7de85e811592bb9352a2ea13906026d2977b7fb74e3cda6858
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
