# [<img src="https://s3.vpndetection.io/vpndetection-public/brand/mark.svg" alt="VPNDetection" height="28"/>](https://vpndetection.io/?utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin) VPNDetection for Elasticsearch

[![release](https://img.shields.io/github/v/release/vpndetection-io/elastic-plugin)](CHANGELOG.md)
[![license](https://img.shields.io/github/license/vpndetection-io/elastic-plugin)](LICENSE)

See in your logs which visitors came through Tor or a VPN, in [Elasticsearch](https://www.elastic.co/elasticsearch) 7.16 or later. One Python file puts [VPNDetection](https://vpndetection.io/?utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin)'s databases into your cluster, and each log line is given its answer as it's indexed, so no visitor's address is sent to anybody.

## Getting Started

Somebody signs in to your payroll app and changes the bank account one salary is paid into. The app logs that, as it always did, and in Kibana the line now says one thing more:

```json
{
  "message": "bank account changed",
  "user": { "name": "ada" },
  "source": { "ip": "109.70.100.1" },
  "vpndetection": { "source": { "tor": true } }
}
```

To get there you need [Python](https://www.python.org) 3.9 or later on a machine that reaches Elasticsearch, and nothing to install beside it.

1. Make a key in [the console](https://app.vpndetection.io/api/keys?utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin) and turn on **Download databases** in its permissions. A free key, with no card, downloads Tor IP and Relay IP. The other databases, VPN IP among them, take [a license](https://vpndetection.io/contact?purpose=licensing&utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin).
2. Make an Elasticsearch key on Kibana's **API keys** page, with these privileges, and copy its **Encoded** value:

```json
{
  "cluster": ["manage_enrich", "manage_ingest_pipelines", "monitor"],
  "indices": [
    { "names": ["vpndetection-*"], "privileges": ["all"] }
  ]
}
```

3. Download the loader and run it:

```bash
curl -fsSLO https://github.com/vpndetection-io/elastic-plugin/releases/latest/download/vpndetection_elasticsearch.py

export VPNDETECTION_API_KEY="YOUR_API_KEY"
export ELASTICSEARCH_URL="https://elasticsearch.example.com:9200"
export ELASTICSEARCH_API_KEY="YOUR_ENCODED_KEY"
python3 vpndetection_elasticsearch.py
```

It loads what your key may download, which with a free key takes under a minute:

```text
relay_ip_v1: loaded 20261223, 153,138 ranges in 10 s
tor_ip_v1: loaded 20261223, 13,796 ranges in 2 s
the ingest pipeline vpndetection looks up source.ip, destination.ip in 2 databases
```

4. Ask the new pipeline about a Tor node, in Kibana's **Dev Tools**. The answer has `"tor": true` in it:

```text
POST _ingest/pipeline/vpndetection/_simulate
{
  "docs": [{ "_source": { "source": { "ip": "109.70.100.1" } } }]
}
```

## Send your logs through it

So far the pipeline exists and nothing uses it. Where you name it depends on how your logs arrive:

- **Elastic Agent, or any other `logs-*` data stream**: in `logs@custom`, which Elasticsearch runs on all of them from 8.12 on. If you have that pipeline already, add this processor to it, since the call below replaces it. To check one integration alone, use its own, such as `logs-nginx.access@custom`.
- **Beats or Logstash**: set `pipeline` to `vpndetection` in their Elasticsearch output.
- **An index you write to yourself**: set its `index.final_pipeline` to `vpndetection`.

```text
PUT _ingest/pipeline/logs@custom
{
  "processors": [{ "pipeline": { "name": "vpndetection" } }]
}
```

## Make sure it's the visitor's address

The pipeline looks up what is in `source.ip` and `destination.ip`. Behind a load balancer or a CDN, `source.ip` is often that machine and not the person, and then the lines say nothing, or say `cdn` on every one. If your logs keep the visitor somewhere else, name that field when you run the loader, as in `--fields client` for `client.ip`. If they don't keep it at all, [have your server log it](https://docs.vpndetection.io/get-started/visitor-address?utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin) first.

Where the field is a list, as `host.ip` is, the first public address in it is looked up, and text that isn't quite one, such as `203.0.113.9:443`, is passed over. Whatever a log line already says under `vpndetection` for that field is replaced, so a sender can't write `tor` there, or leave it out.

## Leave relays out of your alerts

The pipeline stops nobody. It records what an address was, and what to do about that is up to the moment: at a changed bank account, Tor is a good reason to ask for a second factor, while on a page that shows the holiday calendar it's no reason for anything.

Read `relay` before the rest in any rule you write. People on an iPhone with iCloud Private Relay have an address that is often on a hosting network too, so an alert on `hosting` alone goes off for them. In Kibana's search bar:

```text
vpndetection.source.hosting : true and not vpndetection.source.relay : true
```

The same goes for `proxy`. A phone network's address is shared by many people as well, so treat `mobile` in there as a hint about one of them.

## Look at logs you already have

The pipeline only sees new lines. For the old ones, ask the same databases in ES|QL, where each is an enrich policy with the database's name:

```text
FROM logs-*
| ENRICH vpndetection-tor_ip_v1 ON source.ip WITH tor = confidence
| WHERE tor IS NOT NULL
| STATS events = COUNT(*) BY user.name
```

This tells you what an address is today, and a server that runs Tor now may have done something else in the spring. The older the line, the less it proves.

## Keep it current

The databases are rebuilt daily, and VPN services change servers all the time. Run the loader once a day, from cron for example:

```text
17 11 * * * . /etc/vpndetection.env && python3 /opt/vpndetection_elasticsearch.py
```

It loads only what has a new build, and Elasticsearch changes over at once, so no log line goes unchecked in between. When a load fails, the build you had stays in use, and the loader says why and exits with `1`. It does the same on the day a license has ended, when that database's flags stop coming. If it was your only license, the pipeline stays where it is and marks nothing, and every run exits with `1`. Have something watch for that, because an old build looks fine from the outside.

## Fields

`source` stands for `destination` here too, or for whatever you named in `--fields`.

| Field | What it says | Database |
| --- | --- | --- |
| `vpndetection.source.relay`, `relay_provider` | A privacy relay such as iCloud Private Relay, or a company gateway such as Zscaler, and which | Relay IP |
| `vpndetection.source.tor` | A Tor node | Tor IP |
| `vpndetection.source.vpn`, `vpn_provider`, `vpn_confidence` | A VPN, whose it is where that's known, and how sure we are: `high`, `medium` or `low` | VPN IP |
| `vpndetection.source.proxy`, `proxy_provider` | The kinds of proxy it is, of `mobile`, `residential`, `isp`, `public` and `datacenter`, and who sells it | Mobile, Residential, ISP, Public and Datacenter Proxy IP |
| `vpndetection.source.hosting`, `hosting_provider` | A server on a hosting network, and whose | Hosting IP |
| `vpndetection.source.bot`, `bot_provider`, `bot_identity` | A crawler or other bot, and who runs it. Believe the name when `bot_identity` is `verified` | Bot IP |
| `vpndetection.source.cdn`, `cdn_provider` | A CDN, which is usually your own in front of your site | CDN IP |

**A flag is only ever `true`.** A line without `vpn` means that the address isn't in VPN IP, or that you haven't loaded VPN IP, and the line looks the same either way. The loader's last line says how many databases it asks.

An `ip` that is no address at all gets the tag `_vpndetection_lookup_failure`, and the line is indexed as it came.

## Settings

| Option | Default | What it does |
| --- | --- | --- |
| `--databases` | all that your key may download | The databases to load, such as `tor_ip_v1,relay_ip_v1`. Most proxy databases come in several windows, and it takes the one of 7 days unless you name another |
| `--fields` | `source,destination` | Whose `.ip` to look up |
| `--pipeline` | `vpndetection` | What to call the ingest pipeline. If you make two, give each its own `--fields`, since the later one takes away what the first said of the same field, and run the loader for one after the other, never for both at once |

With a user in place of an Elasticsearch key, set `ELASTICSEARCH_USERNAME` and `ELASTICSEARCH_PASSWORD`. If your cluster's certificate is signed by an authority of your own, put that authority's file in `ELASTICSEARCH_CA_CERTS`.

`python3 vpndetection_elasticsearch.py remove` takes the pipeline and its policies out again. **Take it out of `logs@custom` before you do that.** Elasticsearch deletes a pipeline that another one still names, and from then on it refuses every log line that comes through there.

## What it sends, and what it takes

The loader sends your key and its own name and version (`vpndetection-elasticsearch/<version>`) to `https://api.vpndetection.io`, and downloads files. Nothing from your logs goes anywhere. [Our privacy policy](https://vpndetection.io/privacy?utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin) covers our side, and support@vpndetection.io takes questions.

On each node, the two free databases take 7 MB of disk and VPN IP takes 430 MB, and more for a while as a new build comes in. VPN IP has 13 million ranges, which took seven minutes to load on four cores.

## Development

`python3 -m unittest discover tests` runs the tests that need no Elasticsearch. `bash scripts/e2e.sh` runs the rest in Docker, on Elasticsearch 9.5, 8.19 and 7.17.

## Other Libraries

There are official VPNDetection client libraries available for many languages including PHP, Python, Go, Java, Ruby, and many popular frameworks such as Django, Rails, and Laravel. See our GitHub at https://github.com/vpndetection-io for more.

## About VPNDetection

VPN Detection API: Accurate anonymity detection identifying VPNs, residential proxies, hosting servers, Tor nodes, CDNs, relays and more.

[<picture><source media="(prefers-color-scheme: dark)" srcset="https://s3.vpndetection.io/vpndetection-public/brand/logo-dark.svg"><img src="https://s3.vpndetection.io/vpndetection-public/brand/logo.svg" alt="VPNDetection" height="40"/></picture>](https://vpndetection.io/?utm_source=readme&utm_medium=referral&utm_campaign=elastic-plugin)

## License

This project is licensed under the [MIT License](LICENSE).
