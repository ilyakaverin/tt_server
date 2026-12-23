# Static website template

[nginx-website.conf](nginx-website.conf) serves /var/www/tt-website on 127.0.0.1:8080. The optional `make website` target copies the site's public files, installs this configuration and checks nginx. TrustTunnel handles public TLS and proxies website requests to that loopback listener.

The upstream wizard writes endpoint TOML on the server. [Python modules](../lib/README.md) generate nftables rules from verified lists. Keep private site configuration and certificate material outside this directory.

## Caddy HTTP-01

[caddy-http01.caddy](caddy-http01.caddy) is an HTTP-only top-level import for a single VPN hostname. It does not contain a TLS site, a relay route or an L4 listener. See the [isolated check](../docs/INSTALL_CADDY.md#optional-http-01-check-on-a-disposable-host).
