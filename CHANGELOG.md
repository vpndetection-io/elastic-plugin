# Changelog

What each release changed for you, newest first. Each line is a commit's summary, linked to its full description and diff.

## 1.0.2 - 2026-12-24

Download the loader again and run it once, and it makes your pipeline anew with both of these.

### Fixes

- Look an address up wherever a log line writes it: in a `source.ip` key beside a `source` map, or in a list of maps ([`7ad86f7`](https://github.com/vpndetection-io/elastic-plugin/commit/7ad86f784d604f86ba2e5913c8eb94e09436c405))
- Keep an event whose list under `vpndetection` holds a bare value, which Elasticsearch refused once the answer was added ([`cb4b89a`](https://github.com/vpndetection-io/elastic-plugin/commit/cb4b89ab5f9d518e8a8f5a5c163ee64888998da7))

## 1.0.1 - 2026-12-24

Download the loader again and run it once, and it makes your pipeline anew with both of these.

### Fixes

- Replace what a log line already says under `vpndetection` however its keys are written, with dots or in a list as well ([`4f3b4c8`](https://github.com/vpndetection-io/elastic-plugin/commit/4f3b4c87d5fb17c1c4e2f15b61233f6da83dcb5f))
- Keep what a list under `vpndetection` holds that isn't the pipeline's, and add the answer to it ([`1a221fe`](https://github.com/vpndetection-io/elastic-plugin/commit/1a221fe6cb771ca732991f4db7fd358349aaa0d6))

## 1.0.0 - 2026-12-24

### Features

- Mark each log line in Elasticsearch whose address is Tor, a VPN, a proxy, a relay and more, from VPNDetection's databases ([`2ff4b3f`](https://github.com/vpndetection-io/elastic-plugin/commit/2ff4b3f49261d8d9101b00f86224ec543b078980))
