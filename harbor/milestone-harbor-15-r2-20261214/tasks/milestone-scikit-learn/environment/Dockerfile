FROM sweflip-milestone-harbor-agent:scikit-learn-20261214-r2
COPY collect.sh /usr/local/bin/sweflip-collect
USER root
RUN chmod 755 /usr/local/bin/sweflip-collect && rm -f /etc/sudoers.d/fakeroot
USER fakeroot
WORKDIR /testbed
