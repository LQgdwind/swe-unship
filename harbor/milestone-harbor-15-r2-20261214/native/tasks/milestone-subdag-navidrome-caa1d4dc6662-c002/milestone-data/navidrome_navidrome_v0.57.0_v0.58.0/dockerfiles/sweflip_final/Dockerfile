FROM docker.io/hyd2apse/swe-milestone__navidrome_navidrome_v0.57.0_v0.58.0__milestone_003_sub-02@sha256:1c35cc17b442aaca882e9d363b4e6dc67587825e824c261c09455861735786b9
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
