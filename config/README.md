# Configuration

- `retention.json` sets extra snapshot count, total archive count and minimum ages for certificate rollback and abandoned staging directories. All four values must be positive integers. Invalid settings skip cleanup with a warning. See [local retention](../README.md#local-retention).
- `sources.json` lists the ipverse IPv4 and IPv6 feeds and the XTLS IN-RU archive and checksum. [fetch-lists.sh](../scripts/fetch-lists.sh) reads these URLs on each refresh. The checksum travels with the XTLS feed, so it cannot establish publisher identity independently.
- `trusttunnel.sha256` pins the upstream installation script and the Linux x86_64 endpoint archive. Review both digests together with the version and commit in [install-endpoint.sh](../scripts/install-endpoint.sh) before changing any pin.

The installer generates /etc/tt-server/firewall.json on the server. It records the interface, addresses and port. The optional `max_list_age_hours` setting defaults to 72. Keep live configuration, downloaded lists, keys and credentials outside the checkout. See the [list admission policy](../docs/SECURITY.md).
