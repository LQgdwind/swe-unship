FROM ghcr.io/evigbyen/sweeper-013-prediction@sha256:75ac70e792602a677cb091879102a71385edf79e0437ce5621428d49356c0ddd
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
