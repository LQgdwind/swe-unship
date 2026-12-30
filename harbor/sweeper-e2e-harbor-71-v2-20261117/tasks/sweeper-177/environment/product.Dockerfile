FROM ghcr.io/evigbyen/sweeper-177-prediction@sha256:95fed228121b1002d1a1c9bc4144085b12d09c68a3ed0ee53b8e08a9a98aa6d5
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
