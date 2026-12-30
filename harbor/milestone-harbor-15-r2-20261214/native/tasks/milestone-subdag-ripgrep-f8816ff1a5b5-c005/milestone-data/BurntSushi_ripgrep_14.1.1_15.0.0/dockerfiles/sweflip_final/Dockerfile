FROM docker.io/hyd2apse/swe-milestone__burntsushi_ripgrep_14.1.1_15.0.0__maintenance_style_1@sha256:808454ff7c70b166b33135d563beb1b859044ffc8b9289f7bf3fc03368823b7f
COPY payload /opt/sweflip
RUN ln -s /opt/sweflip /payload && python3 /opt/sweflip/bake.py
ENTRYPOINT []
CMD ["tail", "-f", "/dev/null"]
COPY contract-revision-reference /opt/sweflip-reference-r2
RUN python3 /opt/sweflip-reference-r2/repair_reference.py /opt/sweflip-reference-r2
