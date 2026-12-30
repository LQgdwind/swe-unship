FROM docker.io/hyd2apse/swe-milestone__scikit-learn_scikit-learn_1.5.2_1.6.0__m17@sha256:2807dc2d64f9aecd4af059f7e5948b791bedef2c22e4e038227745694e6a12b2
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
