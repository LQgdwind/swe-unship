FROM ghcr.io/evigbyen/sweeper-185-prediction@sha256:def175b919297de3fb19b126404ddd68ab10345b0a6b4d64cef087475de6659d
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
