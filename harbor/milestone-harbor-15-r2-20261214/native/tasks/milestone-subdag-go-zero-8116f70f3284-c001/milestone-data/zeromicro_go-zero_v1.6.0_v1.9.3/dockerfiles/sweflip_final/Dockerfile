FROM docker.io/hyd2apse/swe-milestone__zeromicro_go-zero_v1.6.0_v1.9.3__m017@sha256:bf6e9b38c15c90dbb7d4fe694107c8f660008ecfbf79b3be4c918ab24e629e8d
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
