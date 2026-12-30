FROM ghcr.io/evigbyen/sweeper-003-prediction@sha256:4b8e63b427c7c23b834c2a54fd72a13b84bf559e9cfa8a242483dea833480a25
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
