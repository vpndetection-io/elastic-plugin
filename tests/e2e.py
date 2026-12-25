"""The loader and its pipeline in a real Elasticsearch, which scripts/e2e.sh starts: python3 tests/e2e.py <its URL>"""

import argparse
import json
import os
import subprocess
import sys
import threading
import time

sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..'))
sys.path.insert(0, os.path.dirname(__file__))

import vpndetection_elasticsearch as loader  # noqa: E402
from stand_in import DatabaseApi  # noqa: E402

here = os.path.join(os.path.dirname(__file__), '..')
url = sys.argv[1]
admin = loader.Elasticsearch(url, username='elastic', password='test-password')
for _ in range(120):
    try:
        version = admin.call('GET', '/')['version']['number']
        admin.call('GET', '/_cluster/health?wait_for_status=yellow&timeout=30s')
        break
    except loader.Failure:
        time.sleep(1)
api = DatabaseApi()

# Everything the loader does, it does with the privileges the README asks for and no more.
granted = admin.call(
    'POST',
    '/_security/api_key',
    {
        'name': 'loader',
        'role_descriptors': {'loader': json.load(open(os.path.join(here, 'privileges.json')))},
    },
)
encoded = granted.get('encoded') or loader.base64.b64encode(f'{granted["id"]}:{granted["api_key"]}'.encode()).decode()


def run(*args, **env):
    done = subprocess.run(
        [sys.executable, os.path.join(here, 'vpndetection_elasticsearch.py'), *args],
        capture_output=True,
        text=True,
        env={
            **os.environ,
            'VPNDETECTION_API_KEY': 'test-key',
            'VPNDETECTION_URL': f'http://127.0.0.1:{api.port}',
            'ELASTICSEARCH_URL': url,
            'ELASTICSEARCH_API_KEY': encoded,
            **env,
        },
    )
    return done.returncode, done.stdout + done.stderr


def equal(got, want, what=''):
    assert got == want, (
        f'{what}\n got  {json.dumps(got, sort_keys=True, default=str)}\n'
        f' want {json.dumps(want, sort_keys=True, default=str)}'
    )


def enriched(event):
    answer = admin.call('POST', '/_ingest/pipeline/vpndetection/_simulate', {'docs': [{'_source': event}]})['docs'][0]
    assert 'doc' in answer, json.dumps(answer)
    return answer['doc']['_source']


code, said = run()
equal(code, 0, said)
assert 'relay_ip_v1: loaded 20261223, 2 ranges' in said, said
assert '10 databases' in said, said
equal(
    enriched({'message': 'x', 'source': {'ip': '198.51.100.10', 'port': 1}, 'destination': {'ip': '10.0.0.1'}}),
    {
        'message': 'x',
        'destination': {'ip': '10.0.0.1'},
        'source': {'ip': '198.51.100.10', 'port': 1},
        'vpndetection': {
            'source': {
                'vpn': True,
                'vpn_provider': 'example_vpn',
                'vpn_confidence': 'high',
                'hosting': True,
                'hosting_provider': 'example_hosting',
            }
        },
    },
)
equal(
    enriched({'source': {'ip': '203.0.113.50'}})['vpndetection']['source'],
    {'proxy': ['residential', 'datacenter'], 'proxy_provider': ['example_proxies']},
)
equal(
    enriched({'source': {'ip': '203.0.113.60'}})['vpndetection']['source'],
    {'proxy': ['isp'], 'proxy_provider': ['example_proxies']},
)
equal(enriched({'source': {'ip': '198.51.100.66'}})['vpndetection']['source']['tor'], True)
# A relay's address is often a hosting network's as well, and both are said.
equal(
    enriched({'source': {'ip': '192.0.2.130'}})['vpndetection']['source'],
    {'relay': True, 'relay_provider': 'apple_private_relay', 'hosting': True},
)
equal(enriched({'source': {'ip': '2001:db8::7'}})['vpndetection']['source']['relay_provider'], 'example_gateway')
equal(
    enriched({'source': {'ip': '203.0.113.101'}, 'destination': {'ip': '203.0.113.200'}})['vpndetection'],
    {
        'source': {'bot': True, 'bot_provider': 'example_search', 'bot_identity': 'verified'},
        'destination': {'cdn': True, 'cdn_provider': 'example_cdn'},
    },
)
equal(
    enriched({'source': {'ip': '203.0.113.104'}})['vpndetection']['source'],
    {'bot': True, 'bot_identity': 'undeclared'},
)
# Where a public proxy's requests come out is a source's business, and where they go in a destination's.
both = enriched({'source': {'ip': '198.51.100.80'}, 'destination': {'ip': '198.51.100.81'}})['vpndetection']
equal([both['source']['proxy'], both['destination']['proxy']], [['public'], ['public']])
both = enriched({'source': {'ip': '198.51.100.81'}, 'destination': {'ip': '198.51.100.80'}})['vpndetection']
equal(['proxy' in both['source'], 'proxy' in both['destination']], [False, False])
for event in (
    {'source': {'ip': '10.0.0.1'}},
    {'source': {'ip': '8.8.8.8', 'geo': {'country_iso_code': 'US'}}},
    {'message': 'x'},
    {'source': 'x'},
):
    equal(enriched(event), event)
equal(
    enriched({'source': {'ip': 'not an address'}}),
    {'source': {'ip': 'not an address'}, 'tags': ['_vpndetection_lookup_failure']},
)

code, said = run()
equal([code, said.count('is loaded already'), len(api.downloads)], [0, 10, 10], said)
left = [name for name in admin.call('GET', '/vpndetection-*?expand_wildcards=all&allow_no_indices=true')]
equal(left, [], 'the source indices are gone, since the policies have their own copies')

# Named in logs@custom, it runs on every logs data stream, as the README says.
if tuple(map(int, version.split('.')[:2])) >= (8, 12):
    # Elasticsearch puts its own templates in place a little after it starts.
    while not admin.call('GET', '/_index_template/logs', missing={}):
        time.sleep(1)
    admin.call('PUT', '/_ingest/pipeline/logs@custom', {'processors': [{'pipeline': {'name': 'vpndetection'}}]})
    for ip in ('203.0.113.50', '198.51.100.10', '192.0.2.130'):
        admin.call(
            'POST',
            '/logs-payroll.access-default/_doc?refresh=true',
            {'@timestamp': '2026-12-23T10:00:00Z', 'source': {'ip': ip}},
        )
    for query, found in (
        ({'term': {'vpndetection.source.proxy': 'residential'}}, 1),
        ({'term': {'vpndetection.source.vpn': True}}, 1),
        ({'term': {'vpndetection.source.hosting': True}}, 2),
        # The README's own rule: hosting, and no relay.
        (
            {
                'bool': {
                    'filter': [{'term': {'vpndetection.source.hosting': True}}],
                    'must_not': [{'term': {'vpndetection.source.relay': True}}],
                }
            },
            1,
        ),
    ):
        equal(
            admin.call('POST', '/logs-payroll.access-default/_count', {'query': query})['count'],
            found,
            f'the enriched logs are not found by {query}',
        )
    # Logs that are there already, by the README's own query.
    admin.call(
        'POST',
        '/logs-payroll.access-default/_doc?refresh=true',
        {'@timestamp': '2026-12-23T10:00:00Z', 'source': {'ip': '198.51.100.66'}, 'user': {'name': 'ada'}},
    )
    readme = open(os.path.join(here, 'README.md')).read()
    query = readme.split('```text\nFROM ')[1].split('```')[0]
    equal(admin.call('POST', '/_query', {'query': f'FROM {query}'})['values'], [[1, 'ada']], query)
    admin.call('DELETE', '/_ingest/pipeline/logs@custom')

# With two databases and another field, the rest of the policies go.
code, said = run('--databases', 'vpn_ip_v1,tor_ip_v1', '--fields', 'client')
equal(code, 0, said)
assert 'removed vpndetection-hosting_ip_v1, which no pipeline uses' in said, said
kept = enriched({'client': {'ip': '198.51.100.10'}, 'source': {'ip': '198.51.100.10'}})
equal(
    [kept['vpndetection'], kept['source']],
    [
        {'client': {'vpn': True, 'vpn_provider': 'example_vpn', 'vpn_confidence': 'high'}},
        {'ip': '198.51.100.10'},
    ],
)

# A new build is swapped in under events that are being indexed, none of which goes without.
admin.call('PUT', '/logs', {'mappings': {'properties': {'client': {'properties': {'ip': {'type': 'ip'}}}}}})
sending, sent = True, 0


def index():
    global sent
    es = loader.Elasticsearch(url, username='elastic', password='test-password')
    while sending:
        es.call('POST', '/logs/_doc?pipeline=vpndetection', {'client': {'ip': '198.51.100.10'}, 'n': sent})
        sent += 1


indexing = threading.Thread(target=index)
indexing.start()
time.sleep(1)
api.updated = '2026-12-24'
api.rows['vpn_ip_v1'] = api.rows['vpn_ip_v1'].replace('example_vpn', 'next_vpn')
code, said = run('--databases', 'vpn_ip_v1,tor_ip_v1', '--fields', 'client')
time.sleep(1)
sending = False
indexing.join()
equal(code, 0, said)
admin.call('POST', '/logs/_refresh')


def count(query):
    return admin.call('POST', '/logs/_count', {'query': query})['count']


def named(name):
    return count({'term': {'vpndetection.client.vpn_provider.keyword': name}})


equal(
    [count({'match_all': {}}), named('example_vpn') + named('next_vpn')],
    [sent, sent],
    'events without their VPN',
)
assert named('example_vpn') > 0 and named('next_vpn') > 0

# The policies answer ES|QL too, for logs that are already indexed.
if int(version.split('.')[0]) >= 8:
    rows = admin.call(
        'POST',
        '/_query',
        {
            'query': 'FROM logs | ENRICH vpndetection-vpn_ip_v1 ON client.ip WITH vpn = provider, confidence'
            ' | WHERE confidence IS NOT NULL | STATS events = COUNT(*) BY vpn',
        },
    )['values']
    equal(rows, [[sent, 'next_vpn']])

# A policy made by another version of the loader, with other fields, is made again.
admin.call('DELETE', '/_ingest/pipeline/vpndetection')
admin.call('DELETE', '/_enrich/policy/vpndetection-vpn_ip_v1')
admin.call(
    'PUT',
    '/vpndetection-old',
    {'mappings': {'properties': {'range': {'type': 'ip_range'}, 'provider': {'type': 'keyword'}}}},
)
admin.call(
    'PUT',
    '/_enrich/policy/vpndetection-vpn_ip_v1',
    {'range': {'indices': 'vpndetection-old', 'match_field': 'range', 'enrich_fields': ['provider']}},
)
admin.call('POST', '/_enrich/policy/vpndetection-vpn_ip_v1/_execute')
admin.call('DELETE', '/vpndetection-old')
older = loader.pipeline({'vpn_ip_v1': '20261224', 'tor_ip_v1': '20261224'}, ['source', 'destination'])
admin.call('PUT', '/_ingest/pipeline/vpndetection', older)
code, said = run('--databases', 'vpn_ip_v1,tor_ip_v1')
equal(code, 0, said)
equal(enriched({'source': {'ip': '198.51.100.10'}})['vpndetection']['source']['vpn_provider'], 'next_vpn')

# Another version of the loader makes the pipeline again, though no build is new.
made = admin.call('GET', '/_ingest/pipeline/vpndetection')['vpndetection']
older = {**made['_meta'], 'managed_by': 'vpndetection-elasticsearch/0.9.0'}
admin.call('PUT', '/_ingest/pipeline/vpndetection', {'_meta': older, 'processors': made['processors'][-1:]})
code, said = run('--databases', 'vpn_ip_v1,tor_ip_v1')
equal([code, said.count('is loaded already')], [0, 2], said)
equal(enriched({'source': {'ip': '198.51.100.66'}})['vpndetection']['source'], {'tor': True})

# What someone else made under a name like ours stays, and so does what another run is filling.
admin.call(
    'PUT', '/vpndetection-reports', {'mappings': {'properties': {'range': {'type': 'ip_range'}, 'a': {'type': 'long'}}}}
)
theirs = {'range': {'indices': 'vpndetection-reports', 'match_field': 'range', 'enrich_fields': ['a']}}
admin.call('PUT', '/_enrich/policy/vpndetection-reports', theirs)
admin.call('PUT', '/vpndetection-vpn_ip_v1-20261224-abcdef', {})
# A second pipeline shares the policies, and takes none away that the first still names.
code, said = run('--pipeline', 'web', '--databases', 'vpn_ip_v1', '--fields', 'client')
equal(code, 0, said)
code, said = run('remove', '--pipeline', 'web')
equal(code, 0, said)
assert 'left vpndetection-tor_ip_v1, vpndetection-vpn_ip_v1, which another pipeline uses' in said, said
equal(
    sorted(entry['config']['range']['name'] for entry in admin.call('GET', '/_enrich/policy')['policies']),
    ['vpndetection-reports', 'vpndetection-tor_ip_v1', 'vpndetection-vpn_ip_v1'],
)
equal(list(admin.call('GET', '/vpndetection-*?expand_wildcards=all')), ['vpndetection-reports'])
equal(enriched({'source': {'ip': '198.51.100.66'}})['vpndetection']['source']['tor'], True)

# Every database is asked about one address of a list, the first public one.
listed = enriched(
    {'source': {'ip': ['10.0.0.1', '198.51.100.10', '198.51.100.66']}, 'destination': {'ip': ['10.0.0.1']}}
)
equal(
    listed['vpndetection'],
    {'source': {'vpn': True, 'vpn_provider': 'next_vpn', 'vpn_confidence': 'high'}},
)
for address, passed_over in (
    ('172.15.0.1', False),
    ('172.31.0.1', True),
    ('100.64.0.1', True),
    ('fe80::1', True),
    ('febf::1', True),
    ('::ffff:10.0.0.1', True),
    ('172.xx.1.1', True),
    ('172.', True),
    ('unknown', True),
    ('-', True),
    ('203.0.113.9:443', True),
    ('999.1.1.1', True),
    ('1.2.3', True),
    ('198.51.100.010', True),
    ('12:30', True),
    ('cafe.be', True),
    (':1::2', True),
    ('1:2:3:4:5:6:7:8:9', True),
    ('2001:db8::ffff::1', True),
    ('', True),
):
    listed = enriched({'source': {'ip': [address, '198.51.100.10']}})
    equal(['vpndetection' in listed, 'tags' in listed], [passed_over, False], address)
# A key with a dot in it is the same field to Elasticsearch, and an ingest pipeline has to be told so.
equal(enriched({'source.ip': '198.51.100.66'})['vpndetection'], {'source': {'tor': True}})
for written in (
    {'source.ip': '198.51.100.66', 'source': {'port': 1}},
    {'source.ip': '198.51.100.66', 'source': {'ip': '10.0.0.1'}},
    {'source': [{'port': 1}, {'ip': '10.0.0.1'}, {'ip': ['198.51.100.66']}]},
):
    equal(enriched(written).get('vpndetection'), {'source': {'tor': True}}, written)
# An older answer goes, and so does one that the log's sender wrote.
equal(enriched({'source': {'ip': '10.0.0.1'}, 'vpndetection': {'source': {'tor': True}}}), {'source': {'ip': '10.0.0.1'}})
equal(
    enriched({'source': {'ip': '198.51.100.66'}, 'vpndetection': {'source': {'vpn': True}, 'client': {'vpn': True}}})[
        'vpndetection'
    ],
    {'source': {'tor': True}, 'client': {'vpn': True}},
)
# Written with dots or in a list it is the same field to Elasticsearch, and goes too. What isn't this pipeline's stays.
for written in (
    {'vpndetection.source.relay': True},
    {'vpndetection.source': {'relay': True}},
    {'vpndetection': {'source.relay': True}},
    {'vpndetection': [{'source': {'relay': True}}]},
):
    tor = {'source': {'ip': '198.51.100.66'}}
    equal(enriched({**tor, **written}), {**tor, 'vpndetection': {'source': {'tor': True}}}, written)
    equal(enriched({'message': 'x', **written}), {'message': 'x'}, written)
for others in (
    {'vpndetection': {'note': 'y', 'sourced': 1}, 'vpndetection.sourced.at': 2},
    {'vpndetection': [{'note': 'y'}, {'client': {'vpn': True}}]},
):
    equal(enriched({'message': 'x', **others}), {'message': 'x', **others})
listed = {'vpndetection': [{'note': 'y', 'source.relay': True}, {'source': {'relay': True}}]}
equal(
    enriched({'source': {'ip': '198.51.100.66'}, **listed})['vpndetection'],
    [{'note': 'y'}, {'source': {'tor': True}}],
)
# A bare value beside the answer would have Elasticsearch refuse the document.
equal(
    enriched({'source': {'ip': '198.51.100.66'}, 'vpndetection': ['x', {'note': 'y'}]})['vpndetection'],
    [{'note': 'y'}, {'source': {'tor': True}}],
)
# The place the lookups write to is the pipeline's alone.
equal(enriched({'message': 'x', 'vpndetection_lookup': {'source': {'tor': {}}}}), {'message': 'x'})

# What goes wrong says so, and leaves what works alone: a download cut short, and one that is to take another's place.
api.updated = '2026-12-25'
api.truncated.add('vpn_ip_v1')
api.rows['vpn_ip_extended_v1'] = api.rows['vpn_ip_v1'].replace('next_vpn', 'later_vpn')
api.broken.add('vpn_ip_extended_v1')
code, said = run('--databases', 'vpn_ip_extended_v1,tor_ip_v1')
equal(code, 1, said)
assert 'vpn_ip_extended_v1: the download does not match its checksum' in said, said
assert 'tor_ip_v1: loaded 20261225' in said, said
equal(enriched({'source': {'ip': '198.51.100.10'}})['vpndetection']['source']['vpn_provider'], 'next_vpn')
code, said = run('--databases', 'vpn_ip_v1,tor_ip_v1')
equal(code, 1, said)
assert 'vpn_ip_v1: the download broke off' in said, said
equal(enriched({'source': {'ip': '198.51.100.10'}})['vpndetection']['source']['vpn_provider'], 'next_vpn')
api.truncated.clear()
code, said = run('--fields', 'source.nat')
equal([code, 'it takes a field that has an ip' in said], [1, True], said)
code, said = run('--databases', 'vpn_ip_v1,mobproxy_ip_7d_v1')
equal(code, 1, said)
assert 'mobproxy_ip_7d_v1: your organization has no license for it' in said, said
assert 'vpn_ip_v1: loaded 20261225' in said, said
code, said = run(VPNDETECTION_API_KEY='wrong')
equal([code, 'does not accept the key' in said], [1, True], said)
code, said = run(ELASTICSEARCH_API_KEY='d3Jvbmc6d3Jvbmc=')
equal([code, 'The README lists the privileges it needs' in said], [1, True], said)
admin.call('PUT', '/_ingest/pipeline/theirs', {'processors': [{'set': {'field': 'x', 'value': 1}}]})
code, said = run('--pipeline', 'theirs')
equal([code, 'that this did not make' in said], [1, True], said)

# A license that ended is said once, by a run that fails, and its flags go.
api.updated = '2026-12-26'
del api.rows['vpn_ip_v1'], api.rows['vpn_ip_extended_v1']
code, said = run()
equal([code, 'vpn_ip_v1: your organization has no license for it any more' in said], [1, True], said)
assert '9 databases' in said, said
equal('vpn' in enriched({'source': {'ip': '198.51.100.10'}})['vpndetection']['source'], False)
code, said = run()
equal(code, 0, said)

# A download that is what its checksum says is kept, though the checksum can't be asked for twice.
api.updated = '2026-12-27'
api.sums.clear()
api.once.add('tor_ip_v1')
code, said = run()
equal([code, 'tor_ip_v1: loaded 20261227' in said], [0, True], said)
api.once.clear()

# Two databases take other columns at once, and the first is not made again: the second one is, all the same.
both = ['cdn_ip_v1', 'hosting_ip_v1']
code, said = run('--databases', ','.join(both))
equal(code, 0, said)
admin.call('PUT', '/_ingest/pipeline/vpndetection', {**loader.pipeline({}, ['source']), '_meta': {}})
for database in both:
    policy = f'vpndetection-{database}'
    column = {'range': {'type': 'ip_range'}, 'provider': {'type': 'keyword'}}
    admin.call('PUT', '/vpndetection-old', {'mappings': {'properties': column}})
    admin.call('DELETE', f'/_enrich/policy/{policy}')
    config = {'indices': 'vpndetection-old', 'match_field': 'range', 'enrich_fields': ['provider']}
    admin.call('PUT', f'/_enrich/policy/{policy}', {'range': config})
    admin.call('POST', f'/_enrich/policy/{policy}/_execute')
    admin.call('DELETE', '/vpndetection-old')
admin.call('PUT', '/_ingest/pipeline/vpndetection', loader.pipeline(dict.fromkeys(both, '20261226'), ['source']))
execute = loader.execute


def broken(es, database, *rest):
    if database == both[0]:
        raise loader.Failure('its policy did not run')
    execute(es, database, *rest)


loader.execute = broken
asked = argparse.Namespace(databases=both, fields=['source'], pipeline='vpndetection')
equal(loader.update(admin, loader.Databases('test-key', f'http://127.0.0.1:{api.port}'), asked), True)
loader.execute = execute
equal(enriched({'source': {'ip': '198.51.100.10'}})['vpndetection']['source']['hosting_provider'], 'example_hosting')

# The last license ends, and nothing old is answered: the pipeline stays, for one that names it, and looks nothing up.
code, said = run()
equal(code, 0, said)
licensed = len(api.rows)
api.rows.clear()
code, said = run()
equal([code, said.count('has no license for it any more'), 'looks nothing up' in said], [1, licensed, True], said)
event = {'source': {'ip': '198.51.100.10'}}
equal([enriched({**event, 'vpndetection': {'source': {'tor': True}}}), loader.policies(admin)], [event, {}])
code, said = run()
equal([code, 'any more' in said, 'looks nothing up' in said], [1, False, True], said)

code, said = run('remove')
equal(code, 0, said)
equal([admin.call('GET', '/_ingest/pipeline/vpndetection', missing={}), loader.policies(admin)], [{}, {}])
print(
    f'ok: Elasticsearch {version} loads the databases, says what is behind each address, '
    f'and swaps a new build in under {sent} events'
)
