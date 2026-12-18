"""Train a DQN or Double DQN cache replacement policy on a ChampSim trace.

Requires PyTorch. Run `python dqn.py --help` for training options.
"""

import argparse
from collections import deque
from dataclasses import dataclass
import random

import torch
from torch import nn

from cache_simulator import ADDRESS_BITS, Cache, getIndex, getTag
from data_loader import DataLoader


@dataclass(frozen=True)
class Transition:
    observation: bytes
    action: int
    reward: float
    next_observation: bytes | None
    discount: float


class ReplayBuffer:
    def __init__(self, capacity):
        self.capacity = capacity
        self.entries = []
        self.next_index = 0

    def __len__(self):
        return len(self.entries)

    def append(self, transition):
        if len(self.entries) < self.capacity:
            self.entries.append(transition)
        else:
            self.entries[self.next_index] = transition
        self.next_index = (self.next_index + 1) % self.capacity

    def sample(self, size, rng):
        return rng.sample(self.entries, size)


class DQNAgent:
    def __init__(
        self,
        *,
        cache_size=32,
        block_size=64,
        ways=4,
        history_length=8,
        double_dqn=False,
        gamma=0.99,
        learning_rate=0.001,
        replay_capacity=20_000,
        batch_size=64,
        target_sync_interval=500,
        seed=0,
    ):
        if history_length < 0 or target_sync_interval <= 0:
            raise ValueError("History length must be non-negative and sync interval positive.")
        if not 0 < batch_size <= replay_capacity:
            raise ValueError("Batch size must be positive and fit in the replay buffer.")
        if not 0 <= gamma <= 1 or learning_rate <= 0:
            raise ValueError("Gamma must be in [0, 1] and learning rate must be positive.")

        self.cache_config = (cache_size, block_size, ways)
        cache = Cache(*self.cache_config)
        self.ways = ways
        self.history_length = history_length
        self.block_address_bits = ADDRESS_BITS - cache.offsetBits
        self.request_width = 3 + self.block_address_bits
        self.observation_size = (
            (history_length + 1) * self.request_width + ways * (1 + cache.tagBits)
        )
        self.double_dqn = double_dqn
        self.gamma = gamma
        self.batch_size = batch_size
        self.target_sync_interval = target_sync_interval
        self.rng = random.Random(seed)
        self.replay = ReplayBuffer(replay_capacity)
        self.updates = 0

        with torch.random.fork_rng(devices=[]):
            torch.manual_seed(seed)
            self.online = self._network()
            self.target = self._network()
        self.target.load_state_dict(self.online.state_dict())
        self.target.requires_grad_(False)
        self.target.eval()
        self.optimizer = torch.optim.Adam(self.online.parameters(), lr=learning_rate)

    def _network(self):
        return nn.Sequential(
            nn.Linear(self.observation_size, 128),
            nn.ReLU(),
            nn.Linear(128, 128),
            nn.ReLU(),
            nn.Linear(128, self.ways),
        )

    def _observations_tensor(self, observations):
        packed = bytearray(b"".join(observations))
        return torch.frombuffer(packed, dtype=torch.uint8).reshape(-1, self.observation_size).float()

    def choose_action(self, observation, epsilon=0.0):
        if epsilon and self.rng.random() < epsilon:
            return self.rng.randrange(self.ways)
        with torch.no_grad():
            inputs = self._observations_tensor([observation])
            return self.online(inputs).argmax(dim=1).item()

    def _next_values(self, observations):
        target_values = self.target(observations)
        if self.double_dqn:
            best_actions = self.online(observations).argmax(dim=1, keepdim=True)
            return target_values.gather(1, best_actions).squeeze(1)
        return target_values.max(dim=1).values

    def update(self, transition):
        self.replay.append(transition)
        if len(self.replay) < self.batch_size:
            return None

        batch = self.replay.sample(self.batch_size, self.rng)
        observations = self._observations_tensor(item.observation for item in batch)
        actions = torch.tensor([item.action for item in batch], dtype=torch.long)
        predicted = self.online(observations).gather(1, actions[:, None]).squeeze(1)

        with torch.no_grad():
            targets = torch.tensor([item.reward for item in batch], dtype=torch.float32)
            continuing = [
                index for index, item in enumerate(batch) if item.next_observation is not None
            ]
            if continuing:
                next_observations = self._observations_tensor(
                    batch[index].next_observation for index in continuing
                )
                discounts = torch.tensor(
                    [batch[index].discount for index in continuing], dtype=torch.float32
                )
                targets[continuing] += discounts * self._next_values(next_observations)

        loss = nn.functional.smooth_l1_loss(predicted, targets)
        self.optimizer.zero_grad()
        loss.backward()
        self.optimizer.step()
        self.updates += 1
        if self.updates % self.target_sync_interval == 0:
            self.target.load_state_dict(self.online.state_dict())
        return loss.item()


def _observation(agent, cache, request, history, blocks):
    # One-hot request type, then the block address in binary. Zero slots pad early history.
    observation = bytearray((agent.history_length - len(history)) * agent.request_width)
    for access_type, address in (*history, request):
        observation.extend(access_type == kind for kind in range(3))
        block_address = address >> cache.offsetBits
        observation.extend(
            (block_address >> bit) & 1 for bit in reversed(range(agent.block_address_bits))
        )
    for block in blocks:
        observation.append(block.valid)
        observation.extend((block.tag >> bit) & 1 for bit in reversed(range(cache.tagBits)))
    return bytes(observation)


@dataclass(frozen=True)
class EpisodeResult:
    instruction_cache: Cache
    data_cache: Cache
    replacements: int
    updates: int


def run_episode(accesses, agent, *, train=True, epsilon=0.1):
    """Replay accesses from empty caches, optionally learning at each replacement."""
    if not 0 <= epsilon <= 1:
        raise ValueError("Epsilon must be in [0, 1].")

    instruction_cache = Cache(*agent.cache_config)
    data_cache = Cache(*agent.cache_config)
    history = deque(maxlen=agent.history_length)
    initial_updates = agent.updates
    replacements = 0
    previous_observation = None
    previous_action = 0
    accumulated_reward = 0.0
    discount = 1.0

    for request in accesses:
        access_type, address = request
        cache = instruction_cache if access_type == 2 else data_cache
        cache.accessCnt += 1
        blocks = cache.sets[getIndex(address, cache)].blocks
        tag = getTag(address, cache)
        block = next((block for block in blocks if block.valid and block.tag == tag), None)
        reward = 0
        if block is None:
            cache.missCnt += 1
            reward = -1
            block = next((block for block in blocks if not block.valid), None)
            if block is None:
                observation = _observation(agent, cache, request, history, blocks)
                if train and previous_observation is not None:
                    agent.update(Transition(
                        previous_observation, previous_action, accumulated_reward, observation, discount,
                    ))
                action = agent.choose_action(observation, epsilon if train else 0.0)
                block = blocks[action]
                replacements += 1
                if train:
                    previous_observation, previous_action = observation, action
                    accumulated_reward, discount = 0.0, 1.0
            block.valid = 1
            block.tag = tag
            block.insertTime = cache.accessCnt
        block.lastUsed = cache.accessCnt

        if previous_observation is not None:
            # Attribute this request to its decision interval, including the first miss.
            accumulated_reward += discount * reward
            discount *= agent.gamma
        history.append(request)

    if previous_observation is not None:
        agent.update(Transition(previous_observation, previous_action, accumulated_reward, None, 0.0))
    return EpisodeResult(instruction_cache, data_cache, replacements, agent.updates - initial_updates)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", help="ChampSim .champsimtrace.xz file used for training")
    parser.add_argument("--double-dqn", action="store_true", help="use Double DQN targets")
    parser.add_argument(
        "--max-instructions", type=int, default=10_000,
        help="trace records per episode (default: 10000)",
    )
    parser.add_argument(
        "--episodes", type=int, default=1, help="passes through the training trace (default: 1)"
    )
    parser.add_argument("--cache-size", type=int, default=32, help="KiB per cache (default: 32)")
    parser.add_argument("--block-size", type=int, default=64, help="bytes per block (default: 64)")
    parser.add_argument("--ways", type=int, default=4)
    parser.add_argument("--history-length", type=int, default=8)
    parser.add_argument("--epsilon", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=0)
    args = parser.parse_args()
    if args.episodes < 1:
        parser.error("--episodes must be positive")

    try:
        agent = DQNAgent(
            cache_size=args.cache_size,
            block_size=args.block_size,
            ways=args.ways,
            history_length=args.history_length,
            double_dqn=args.double_dqn,
            seed=args.seed,
        )
        trace = DataLoader(args.trace, max_instructions=args.max_instructions)
        policy = "Double DQN" if args.double_dqn else "DQN"
        for episode in range(1, args.episodes + 1):
            result = run_episode(trace, agent, epsilon=args.epsilon)
            print(
                f"{policy} episode {episode} | I-cache miss rate {result.instruction_cache.missRate:.2%} | "
                f"D-cache miss rate {result.data_cache.missRate:.2%} | "
                f"{result.replacements:,} replacements | {result.updates:,} updates"
            )
    except (OSError, ValueError) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()
