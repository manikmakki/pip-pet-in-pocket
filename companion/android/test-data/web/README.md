# Public web transport fixture

The certificate and private key in this directory are **public test data**,
generated solely for the local HTTP/TLS regression server. They authenticate no
real account or service. The certificate names match the fixed provider and
page aliases used by the fixture.

Production requests use Android system trust. The debug fixture path is armed
only by a one-shot plan written into Pip's private cache by the ADB test runner.
Its certificate hash and loopback ports are fixed in the debug helper; the
helper never installs a CA or changes system trust or DNS. Production public-IP
checks and original-hostname TLS checks still run before the fixture socket is
mapped to the local test server. No Activity intent can install a route, choose
a certificate or supply a destination or query.
