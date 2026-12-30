FROM docker.io/hyd2apse/swe-milestone__element-hq_element-web_v1.11.95_v1.11.97__milestone_seed_fba5938_1@sha256:c6bbfca1d5e11675565e19b6c15900ffe0957a9deddc947577d6410b6de1ca60
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
