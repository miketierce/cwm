"""Rebuild R89's failed transactions from individual launches rather than the moving field."""

from collections import deque

import numpy as np

from analysis.cassette_execution_report import rows
from analysis.cassette_phase_write import SLOTS, circulate, compute, evaluate, experiment, maps, prepare, synchronize, unpack
from analysis.cassette_winner import JOINT
from simulations.cassette_gap_order import RATIO
from simulations.cassette_gate import HISTORY
from simulations.cassette_phase_ring import PHASE, Ring


class AuditRing(Ring):
    """Accumulate only the code history on two selected release estimates."""

    def record(self, model, slots):
        self.model = model
        self.slots = slots
        self.history = deque(maxlen=HISTORY + 1)
        self.checked = []

    def alternatives(self, first, second, carry):
        tick = self.field.tick
        code = tuple(int(np.broadcast_to(value, self.shape)[0, self.model]) for value in (first, second, carry))
        self.history.append(code)
        actual = super().alternatives(first, second, carry)
        if tick in self.slots:
            self.checked.append(self.literal(tick, actual))
        return actual

    def literal(self, tick, actual):
        field = self.field
        point = 0, self.model
        ratio = field.ratio[self.model]
        raw = np.zeros(3, complex)
        for lag, bits in enumerate(reversed(self.history)):
            age = ratio ** (lag - 1) if lag else 1.
            for slot, bit in enumerate(bits):
                terms = field.terms[slot, bit, int(lag > 0), :, :, self.model]
                raw += terms[field.positions[tick, :, JOINT], np.arange(3)] * age * field.drive[tick - lag, slot, 0]
        projection = raw * field.axes[tick, :, JOINT]
        signal = projection + field.noise[tick]
        in_phase, early, late = signal.real
        direction = (projection[0] * self.rotation[tick]).imag + field.noise[tick, 0].imag
        delayed = late - (early * field.retain[tick, JOINT] + field.errors[tick, JOINT]) / 3
        mixed = bool(abs(in_phase) < RATIO * self.level)
        signs = mixed, (direction if mixed else delayed) > 0, (-direction if mixed else delayed) > 0
        np.testing.assert_array_equal(signs, [field_value[point] for field_value in actual])
        phases = np.angle(field.drive[tick, :, 0]) * 1e6 / (2 * np.pi * self.frequency)
        return dict(tick=tick, code=np.array(self.history[-1]) @ [4, 2, 1], history=len(self.history),
                    i_mv=in_phase, q_mv=direction, early_mv=early, late_mv=late, delayed_mv=delayed, mixed=mixed,
                    positive=signs[1], negative=signs[2], **{f'launch_{slot}_us': value for slot, value in enumerate(phases)})


def failures(base):
    bank, samples, _, _, rate, clocks, gaps = experiment()
    mapping = maps()
    for record in rows(base / 'write/traces.csv', rms_us=.25):
        if not int(record['wrong_models']):
            continue
        seed, index = int(record['seed']), int(record['index'])
        models = [position for position, sample in enumerate(samples) if sample.edge == 'down' and sample.capture == 6]
        count = 0
        for position in models:
            sample = samples[position]
            receiver = AuditRing(bank, rate, clocks, gaps, 3 + 256 * SLOTS, seed, sample.lane.cutoff)
            receiver.frequency = bank.frequency
            start = 3 + SLOTS * index
            receiver.record(position, range(start, start + SLOTS))
            state = prepare(receiver, unpack(seed % 8))
            for code in np.random.default_rng(seed).permutation(256)[:index + 1]:
                left, right = int(code >> 4), int(code & 15)
                calculation = compute(receiver, left, right)
                written = synchronize(receiver, state, final_bit=~calculation[0][-1])
                moving = circulate(receiver, written[0])
                state = moving[0]
            scores = evaluate(mapping, left, right, calculation, written, moving)
            if not scores['after_twelve'][0, position]:
                continue
            count += 1
            if len(receiver.checked) != SLOTS or (left, right) != (int(record['left']), int(record['right'])):
                raise ValueError('different R89 challenge')
            for slot, item in enumerate(receiver.checked):
                yield dict(seed=seed, index=index, model=position, edge=sample.edge, capture=sample.capture, tail=sample.tail,
                           slot=slot, requested=record['expected'], vote=int(calculation[0][-1, 0, position]),
                           destination=PHASE[written[1][-1, 0, position]], end=PHASE[moving[1][-1, 0, position]], **item)
        if count != int(record['wrong_models']):
            raise ValueError('unexplained primary failure')