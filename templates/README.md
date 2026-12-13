# Static website template

[nginx-website.conf](nginx-website.conf) serves /var/www/tt-website on 127.0.0.1:8080. The optional `make website` target copies the site's public files, installs this configuration and checks nginx. TrustTunnel handles public TLS and proxies website requests to that loopback listener.

The upstream wizard writes endpoint TOML on the server. [Python modules](../lib/README.md) generate nftables rules from verified lists. Keep private site configuration and certificate material outside this directory.
