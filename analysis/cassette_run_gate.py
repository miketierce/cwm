"""R159-R160. Recognize two-run contexts and compile their exact greedy answers."""

from typing import NamedTuple

import numpy as np

from analysis.cassette_draft import CONTEXT
from analysis.cassette_exception import FROZEN, SIZE


WIDTH = SIZE - 1
ROWS = SIZE * (CONTEXT - 1)
WORDS = SIZE + ROWS * WIDTH
LAYOUTS = ('constant', 'invariant', 'veto', 'patched', 'dense')


def run_codes(equal):
    """Trailing run length, or zero if two changes remain inside the window."""
    if equal.ndim != 2 or equal.shape[1] < CONTEXT or equal.dtype != bool or equal[:, 0].any():
        raise ValueError('expected cold blocks of adjacent equality flags')
    blocks, frames = equal.shape
    codes = np.zeros((blocks, frames - CONTEXT + 1), np.uint8)
    previous = np.zeros(blocks, int)
    current = np.ones(blocks, int)
    for tick in range(1, frames):
        same = equal[:, tick]
        previous = np.where(same, previous, current)
        current = np.where(same, np.minimum(CONTEXT, current + 1), 1)
        if tick >= CONTEXT - 1:
            codes[:, tick - CONTEXT + 1] = np.where(previous + current >= CONTEXT, current, 0)
    return codes


def address(first, last, code):
    """Use the two endpoints and the trailing run length. -1 is not a ROM address."""
    first, last, code = np.broadcast_arrays(*(np.asarray(value, dtype=int) for value in (first, last, code)))
    if ((first < 0) | (last < 0) | (first >= SIZE) | (last >= SIZE) | (code < 0) | (code > CONTEXT)).any():
        raise ValueError('invalid endpoint or length')
    if ((code > 0) & ((code == CONTEXT) != (first == last))).any():
        raise ValueError('inconsistent endpoints and change history')
    row = (code - 1) * SIZE + last
    rank = first - (first > last)
    return np.where(code == 0, -1, np.where(code == CONTEXT, last, SIZE + row * WIDTH + rank))


def expand(keys):
    keys = np.asarray(keys, dtype=int)
    if ((keys < 0) | (keys >= WORDS)).any():
        raise ValueError('invalid address')
    row, rank = np.divmod(keys - SIZE, WIDTH)
    age, last = np.divmod(row, SIZE)
    first = rank + (rank >= last)
    pair = np.where(np.arange(CONTEXT) < CONTEXT - age[..., None] - 1, first[..., None], last[..., None])
    return np.where(keys[..., None] < SIZE, keys[..., None], pair)


def frozen_predictor():
    import torch

    from analysis.cassette_draft_target import Target

    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    target = Target(SIZE)
    with np.load(FROZEN / 'target/weights.npz', allow_pickle=False) as weights:
        target.load_state_dict({name: torch.from_numpy(value) for name, value in weights.items()})
    target.eval().requires_grad_(False)

    @torch.inference_mode()
    def predict(contexts):
        return target(torch.from_numpy(contexts))[:, -1].argmax(-1).numpy()

    return predict


def enumerate_answers(predict, batch=256, reverse=False):
    keys = np.arange(WORDS)
    if reverse:
        keys = keys[::-1]
    answers = np.empty(WORDS, np.uint8)
    for start in range(0, WORDS, batch):
        chunk = keys[start:start + batch]
        answers[chunk] = predict(expand(chunk))
    return answers


class Image(NamedTuple):
    constants: np.ndarray
    invariant: np.ndarray
    default: np.ndarray
    mask: np.ndarray
    offset: np.ndarray
    replacements: np.ndarray

    def sizes(self):
        small = self.constants.nbytes + self.default.nbytes
        veto = small + self.mask.nbytes
        return dict(constant=self.constants.nbytes, invariant=small, veto=veto,
                    patched=veto + self.offset.nbytes + self.replacements.nbytes, dense=WORDS)

    def read(self, keys, layout):
        """A rejected address or a veto without a replacement always returns -1."""
        if layout not in ('constant', 'invariant', 'veto', 'patched'):
            raise ValueError('unknown compressed layout')
        keys = np.asarray(keys, dtype=int)
        if ((keys < -1) | (keys >= WORDS)).any():
            raise ValueError('invalid address')
        answers = np.full(keys.shape, -1, int)
        constant = (keys >= 0) & (keys < SIZE)
        answers[constant] = self.constants[keys[constant]]
        if layout == 'constant':
            return answers
        pair = keys >= SIZE
        row, rank = np.divmod(keys[pair] - SIZE, WIDTH)
        if layout == 'invariant':
            values = self.invariant[row].astype(int)
            values[values == 255] = -1
        else:
            values = self.default[row].astype(int)
            bit = np.uint64(1) << rank.astype(np.uint64)
            words = self.mask[row]
            veto = (words & bit) != 0
            if layout == 'veto':
                values[veto] = -1
            else:
                lower = words[veto] & (bit[veto] - np.uint64(1))
                counts = np.unpackbits(lower[:, None].view(np.uint8), axis=1).sum(axis=1, dtype=int)
                values[veto] = self.replacements[self.offset[row[veto]] + counts]
        answers[pair] = values
        return answers


def compress(answers):
    if answers.shape != (WORDS,) or answers.dtype != np.uint8 or (answers >= SIZE).any():
        raise ValueError('expected a complete greedy byte image')
    cells = answers[SIZE:].reshape(ROWS, WIDTH)
    frequencies = np.zeros((ROWS, SIZE), np.uint8)
    np.add.at(frequencies, (np.arange(ROWS)[:, None], cells), 1)
    default = frequencies.argmax(axis=1).astype(np.uint8)
    changed = cells != default[:, None]
    mask = np.packbits(changed, axis=1, bitorder='little').view('<u8').ravel()
    offset = np.r_[0, changed.sum(axis=1).cumsum()[:-1]].astype('<u4')
    invariant = np.where(mask == 0, default, 255).astype(np.uint8)
    return Image(answers[:SIZE].copy(), invariant, default, mask, offset, cells[changed])