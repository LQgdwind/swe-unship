FROM ghcr.io/evigbyen/sweeper-137-prediction@sha256:1305c30ba1faf4d23ca7d9f2b9f3d5a18df0260a13c31e765c174bb8ba653a23
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
