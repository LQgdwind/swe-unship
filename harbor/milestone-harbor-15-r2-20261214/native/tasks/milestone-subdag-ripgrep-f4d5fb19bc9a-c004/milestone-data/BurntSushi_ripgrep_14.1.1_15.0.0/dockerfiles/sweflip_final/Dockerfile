FROM docker.io/hyd2apse/swe-milestone__burntsushi_ripgrep_14.1.1_15.0.0__milestone_seed_119407d_1_sub-02@sha256:440821f96bc7e7e92fb60eb93870b2f96a8c3f2ba7952fe23b87dab7dfcebc34
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
COPY contract-revision-reference /opt/sweflip-reference-r2
RUN python3 /opt/sweflip-reference-r2/repair_reference.py /opt/sweflip-reference-r2
