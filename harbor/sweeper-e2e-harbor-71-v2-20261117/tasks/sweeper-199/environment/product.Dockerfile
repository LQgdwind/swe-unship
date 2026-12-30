FROM ghcr.io/evigbyen/sweeper-199-prediction@sha256:d2d729d4ed306113ca2dbbf9be6aa35ce901d6fd22b6930bd9b9490813cc2045
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
