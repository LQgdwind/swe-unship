FROM sweflip-milestone-harbor-agent:milestone-subdag-ripgrep-f8816ff1a5b5-c005-20261214-r2
COPY collect.sh /usr/local/bin/sweflip-collect
USER root
RUN chmod 755 /usr/local/bin/sweflip-collect && rm -f /etc/sudoers.d/fakeroot
USER fakeroot
WORKDIR /testbed
