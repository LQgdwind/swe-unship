FROM docker.io/hyd2apse/swe-milestone__navidrome_navidrome_v0.57.0_v0.58.0__milestone_004@sha256:c5a218beea136ec6f308d5e291707db796539763ec6a5706dccdc629c51efef3
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
