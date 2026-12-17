"""R384. Resource obligations for each nominally deployed observation rule."""

from analysis.cassette_cyclefold import DEVICE
from analysis.cassette_cyclefold_control import ADDRESS
from analysis.cassette_flight_history import BITS
from simulations.cassette_cyclefold import PERIOD
from simulations.cassette_flight import END, WAKE
from simulations.cassette_rendezvous_shape import SAMPLES


def ledger(study, record, readers, rules, thresholds, banks):
    name, length = record['plan'], record.get('length', 0)
    guide = name.startswith('beam') or name == 'coincidence'
    stored = name == 'direct'
    pilot = record.get('pilot_turns', 0)
    streams = 2 if name == 'dual' else 1
    state = 'guide' if guide else ('register' if stored else 'voltage')
    poles = 2 if name in ('dual', 'cascade') else int(name == 'leak')
    products = tests = width = 0
    if stored:
        reads, last = 0, -1
        if length:
            tests = 1
        else:
            products = 1
    elif not length:
        if guide:
            reader = readers[int(name[4:])]
            reads, last = len(reader.indices), int(reader.indices[-1])
        else:
            reads, last = 1, ADDRESS
        products = reads
    elif name in ('beam1', 'cascade'):
        last = thresholds['beam' if guide else name, length].index
        reads, tests = 1, 1
    elif name == 'coincidence':
        reads, last, tests = 2, 16, 2
    else:
        rule = rules[length, name]
        reads = len(rule.picks)
        last = int(rule.picks[-1]) if guide else ADDRESS
        if length == 32 and name in banks:
            summary = banks[name]
            products, tests, width = summary['multiplies'], summary['retained'], summary['width']
        else:
            tests = len(rule.thresholds)
            products = reads * tests
    latency = 0. if stored else (WAKE + SAMPLES[last] - END) * 1e6
    memory = (3 if length else 16) if stored else 0
    return dict(study=study, request='repeat' if length else 'level', plan=name, length=length,
                level=record['level'], scale=record['scale'], pilot_turns=pilot, fixtures=record['fixtures'],
                passed=record['passed'], pre_cue_state=state, analog_poles=poles, direct_bits=memory,
                sources=int(guide), contacts=2 * int(guide), supports=2 * int(guide),
                length_mm=DEVICE.length * 1000 if guide else 0., streams=streams, events_s=1 / PERIOD,
                continuous_sps=1 / PERIOD if stored else 0., pilot_ms=pilot * PERIOD * 1e3,
                pilot_conversions=reads if pilot else 0, live=reads, live_bytes=(reads * BITS + 7) // 8,
                full_bins=(last + 1) * streams, cue_us=latency, slack_us=(.001 - END) * 1e6 - latency,
                products=products, tests=tests, integer_width=width, primary_update=int(stored and not length),
                at_ten=1 / PERIOD if stored else 10 * reads, crossover=None if stored else 1 / PERIOD / reads)


def direct(entries, length=0):
    return dict(plan='direct', length=length, level=0, scale=0, fixtures=len(entries),
                passed=sum(row['passed'] for row in entries))


def budget(files, readers, rules, thresholds):
    banks = {row['plan']: row for row in files['integer']}
    arguments = readers, rules, thresholds, banks
    for study, key in (('R375', 'services'), ('R379', 'decisions')):
        for row in files[key]:
            yield ledger(study, row, *arguments)
    yield ledger('R375', direct(files['digital']), *arguments)
    for length in (16, 32):
        entries = [row for row in files['sign'] if row['length'] == length]
        yield ledger('R379', direct(entries, length), *arguments)
    for item in files['window_summary']:
        for name, field in (('beam2', 'bank_pass'), ('coincidence', 'passed')):
            yield ledger('R381', dict(item, length=32, plan=name, passed=item[field]), *arguments)
    for scale in (1, 5):
        controls = [row for row in files['window_control'] if row['scale'] == scale]
        leak = dict(plan='cascade', length=32, level=0, scale=scale, fixtures=len(controls),
                    passed=sum(row['passed'] for row in controls))
        yield ledger('R381', leak, *arguments)
        if scale == 1:
            yield ledger('R381', dict(leak, plan='direct', scale=0, passed=sum(row['direct'] for row in controls)),
                         *arguments)