"""R111. Fit and freeze a small causal target, then collect two-step greedy answers."""

import argparse
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn

from analysis.cassette_draft import BASE, CONTEXT, CORPUS, PROTOCOL, contexts, corpus
from analysis.cassette_mixer_challenge import file_hash
from analysis.cassette_return_stress import ROOT


SEED = 20270414
STEPS = 2048


class Target(nn.Module):
    def __init__(self, vocab):
        super().__init__()
        self.token = nn.Embedding(vocab, 64)
        self.position = nn.Embedding(CONTEXT, 64)
        self.layers = nn.ModuleList(nn.TransformerEncoderLayer(
            64, 4, 128, dropout=0., activation='gelu', batch_first=True, norm_first=True,
        ) for _ in range(2))
        self.head = nn.Sequential(nn.LayerNorm(64), nn.Linear(64, vocab))
        self.register_buffer('mask', torch.ones(CONTEXT, CONTEXT, dtype=torch.bool).triu(1), persistent=False)

    def forward(self, tokens):
        length = tokens.shape[1]
        hidden = self.token(tokens) + self.position.weight[:length]
        for layer in self.layers:
            hidden = layer(hidden, src_mask=self.mask[:length, :length])
        return self.head(hidden)


def train(partition, vocab):
    torch.manual_seed(SEED)
    target = Target(vocab)
    optimizer = torch.optim.AdamW(target.parameters(), lr=.003)
    windows = torch.from_numpy(partition).unfold(0, CONTEXT + 1, 1)
    for step in range(STEPS):
        batch = windows[torch.randint(len(windows), (32,))]
        scores = target(batch[:, :-1])
        loss = nn.functional.cross_entropy(scores.flatten(0, 1), batch[:, 1:].flatten())
        optimizer.zero_grad(set_to_none=True)
        loss.backward()
        optimizer.step()
        if (step + 1) % 512 == 0:
            print('step', step + 1, 'batch loss', round(loss.item(), 4), flush=True)
    return target.eval().requires_grad_(False)


def greedy(target, inputs):
    first = target(inputs)[:, -1]
    emitted = first.argmax(-1, keepdim=True)
    advanced = torch.cat((inputs[:, 1:], emitted), dim=1)
    following = target(advanced)[:, -1].argmax(-1, keepdim=True)
    return first, torch.cat((emitted, following), dim=1)


@torch.inference_mode()
def text_trace(target, partition):
    windows = contexts(partition)
    answers = np.empty((len(windows), 2), dtype=np.uint8)
    losses = []
    for offset in range(0, len(windows), 256):
        batch = torch.tensor(windows[offset:offset + 256].copy())
        first, pair = greedy(target, batch)
        answers[offset:offset + len(batch)] = pair.numpy()
        labels = torch.from_numpy(partition[offset + CONTEXT:offset + CONTEXT + len(batch)])
        if len(labels):
            losses.append(nn.functional.cross_entropy(first[:len(labels)], labels, reduction='sum').item())
    return answers, float(np.exp(sum(losses) / (len(windows) - 1)))


@torch.inference_mode()
def rollout(target, partition):
    windows = contexts(partition)
    starts = np.linspace(0, len(windows) - 1, 64, dtype=int)
    current = torch.from_numpy(windows[starts])
    answers = []
    for _ in range(64):
        _, pair = greedy(target, current)
        answers.append(pair)
        current = torch.cat((current[:, 2:], pair), dim=1)
    return starts, torch.stack(answers, dim=1).numpy().astype(np.uint8)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=BASE / 'target')
    folder = parser.parse_args().output
    if folder.exists():
        parser.error('use a fresh output directory')
    torch.set_num_threads(1)
    torch.use_deterministic_algorithms(True)
    alphabet, (training, compilation, scoring) = corpus()
    target = train(training, len(alphabet))
    weights = {name: value.numpy().copy() for name, value in target.state_dict().items()}
    middle, middle_ppl = text_trace(target, compilation)
    held, held_ppl = text_trace(target, scoring)
    starts, generated = rollout(target, scoring)
    for name, value in target.state_dict().items():
        np.testing.assert_array_equal(value.numpy(), weights[name])
    folder.mkdir(parents=True, exist_ok=False)
    np.savez_compressed(folder / 'weights.npz', **weights)
    np.savez_compressed(folder / 'answers.npz', alphabet=alphabet, compilation=middle, text=held,
                        starts=starts, rollout=generated)
    sources = [Path(__file__), CORPUS, PROTOCOL, ROOT / 'analysis/cassette_draft.py']
    manifest = dict(seed=SEED, steps=STEPS, torch=torch.__version__, numpy=np.__version__,
                    parameters=sum(value.size for value in weights.values()), context=CONTEXT,
                    compile_ppl=middle_ppl, held_ppl=held_ppl, requests=[len(middle), len(held), len(starts) * 64],
                    inputs={str(path.relative_to(ROOT)): file_hash(path) for path in sources},
                    outputs={name: file_hash(folder / name) for name in ('weights.npz', 'answers.npz')})
    (folder / 'manifest.json').write_text(json.dumps(manifest, indent=2, allow_nan=False) + '\n')
    print('parameters', manifest['parameters'], 'perplexity', middle_ppl, held_ppl, 'requests', manifest['requests'])


if __name__ == '__main__':
    main()