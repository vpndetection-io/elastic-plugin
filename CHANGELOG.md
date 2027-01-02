# Changelog

What each release changed for you, newest first. Each line is a commit's summary, linked to its full description and diff.

## 1.0.4 - 2027-01-02

### Fixes

- A refusal the loader has no words for, such as paused free downloads, is told in the answer's own, which say what to do. It used to print the bare code ([`33b3c2c`](https://github.com/vpndetection-io/elastic-plugin/commit/33b3c2cb9eb8553427705abdba1ed4967aae4d41))

## 1.0.3 - 2026-12-25

Download the loader again and run it once, and it makes your pipeline anew.

### Fixes

- Pass over text that only looks like an address, such as `203.0.113.9:443` or `1.2.3`: it was looked up in place of the real address after it in a list ([`de21bb7`](https://github.com/vpndetection-io/elastic-plugin/commit/de21bb78bbae32d15786279505d6311e1af0ca85))
- Mark nothing once your last license has ended. The loader said so and left the pipeline answering from the old databases ([`de21bb7`](https://github.com/vpndetection-io/elastic-plugin/commit/de21bb78bbae32d15786279505d6311e1af0ca85))
- Keep a download that matches its checksum when the checksum can't be asked for a second time ([`de21bb7`](https://github.com/vpndetection-io/elastic-plugin/commit/de21bb78bbae32d15786279505d6311e1af0ca85))
- Make the second of two databases again when both change their columns and the first one fails ([`de21bb7`](https://github.com/vpndetection-io/elastic-plugin/commit/de21bb78bbae32d15786279505d6311e1af0ca85))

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
