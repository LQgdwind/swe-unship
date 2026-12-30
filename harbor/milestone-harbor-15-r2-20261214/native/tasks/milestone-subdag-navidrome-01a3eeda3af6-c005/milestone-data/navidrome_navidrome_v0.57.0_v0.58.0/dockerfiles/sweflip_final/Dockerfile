FROM docker.io/hyd2apse/swe-milestone__navidrome_navidrome_v0.57.0_v0.58.0__milestone_003_sub-04@sha256:e0dc46d376c04163cf2abb850e89ffc0ee4b55da54fd767249fefacefbe4a55b
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
