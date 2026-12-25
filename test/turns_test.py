"""Run: python3 -m unittest discover -s test -p '*_test.py' (needs numpy only)"""

import sys
import unittest
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "engine"))
from turns import CHECK_FRAMES, FRAME, KEPT_PAUSE_FRAMES, ONSET_FRAMES, TurnGate  # noqa: E402

TALK, SILENCE = np.full(FRAME, 0.1, dtype=np.float32), np.zeros(FRAME, dtype=np.float32)


def gate(finished, wait=3.5):
    return TurnGate(lambda chunk: float(chunk.any()), lambda audio: finished, wait)


def feed(turn, chunk, count, **voice):
    return sum(len(turn.step(chunk, **voice)) for _ in range(count))


class TurnGateTest(unittest.TestCase):
    def test_finished_sentence_ends_the_turn_early(self):
        turn = gate(finished=0.99)
        feed(turn, TALK, 10)
        feed(turn, SILENCE, CHECK_FRAMES)
        self.assertFalse(turn.open)
        self.assertEqual(feed(turn, SILENCE, 5), 5)

    def test_long_pause_in_unfinished_sentence_is_hidden(self):
        turn = gate(finished=0.1)
        feed(turn, TALK, 10)
        self.assertEqual(feed(turn, SILENCE, 30), KEPT_PAUSE_FRAMES)
        self.assertTrue(turn.open)

    def test_going_on_gives_back_the_audio_just_before(self):
        turn = gate(finished=0.1)
        feed(turn, TALK, 10)
        feed(turn, SILENCE, 30)
        self.assertEqual(len(turn.step(TALK)), ONSET_FRAMES + 1)

    def test_wait_limit_ends_the_turn(self):
        turn = gate(finished=0.1, wait=1.0)
        feed(turn, TALK, 10)
        feed(turn, SILENCE, 13)
        self.assertFalse(turn.open)

    def test_quiet_voice_counts_as_talking(self):
        turn = gate(finished=0.1)
        self.assertEqual(feed(turn, TALK * 0.05, 10), 10)
        self.assertTrue(turn.talking)

    def test_leftover_echo_is_not_the_user(self):
        turn = gate(finished=0.1)
        turn.step(TALK * 0.05, voice_playing=True)
        self.assertFalse(turn.talking)

    def test_nothing_is_hidden_while_the_voice_talks(self):
        turn = gate(finished=0.1)
        feed(turn, TALK, 10)
        self.assertEqual(feed(turn, SILENCE, 20, voice_playing=True), 20)


if __name__ == "__main__":
    unittest.main()
