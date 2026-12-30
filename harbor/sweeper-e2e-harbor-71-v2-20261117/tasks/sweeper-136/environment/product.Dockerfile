FROM ghcr.io/evigbyen/sweeper-136-prediction@sha256:377aa5dec8692257db4d400addc2d54cb37429a214daad10579ccd1e28a75088
COPY original-checkout.tar.gz /tmp/original-checkout.tar.gz
RUN mkdir -p /sweflip-original && tar -xzf /tmp/original-checkout.tar.gz -C /sweflip-original && rm /tmp/original-checkout.tar.gz
COPY product-start.sh /sweflip-product-start.sh
ENTRYPOINT ["bash", "/sweflip-product-start.sh"]
