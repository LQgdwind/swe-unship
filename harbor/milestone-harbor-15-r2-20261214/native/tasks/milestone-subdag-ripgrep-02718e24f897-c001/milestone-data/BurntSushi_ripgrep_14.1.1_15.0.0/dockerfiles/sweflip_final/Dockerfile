FROM docker.io/hyd2apse/swe-milestone__burntsushi_ripgrep_14.1.1_15.0.0__milestone_seed_b610d1c_1@sha256:af5d30023cfcd5f4f51b8488102aa6aaa73497303d4a9983e61f25bcce0908bb
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
COPY contract-revision-reference /opt/sweflip-reference-r2
RUN python3 /opt/sweflip-reference-r2/repair_reference.py /opt/sweflip-reference-r2
