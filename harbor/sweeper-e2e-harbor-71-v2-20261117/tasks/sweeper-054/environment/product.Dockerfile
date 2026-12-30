FROM ghcr.io/evigbyen/sweeper-054-prediction@sha256:de827287d09b131c91a7f71430c4b4a033c67f79f0000965e6637b96ff770e5b
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
