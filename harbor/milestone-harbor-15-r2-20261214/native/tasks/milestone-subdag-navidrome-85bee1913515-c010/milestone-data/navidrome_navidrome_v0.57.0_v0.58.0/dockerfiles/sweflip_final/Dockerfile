FROM docker.io/hyd2apse/swe-milestone__navidrome_navidrome_v0.57.0_v0.58.0__milestone_003_sub-03@sha256:639a644420bcb47a4dd983bcf7479bcabf1c3a73d54086b1d67ee6bea4a7179c
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
