import unittest
from unittest import mock

from waste_sorter.__main__ import resolve_device


class DeviceTests(unittest.TestCase):
    def test_explicit_values_pass_through(self):
        for name in ('cpu', 'mps', '0'):
            self.assertEqual(resolve_device(name), name)

    def test_auto_prefers_cuda_then_mps_then_cpu(self):
        import torch
        cases = [((True, True), '0'), ((False, True), 'mps'), ((False, False), 'cpu')]
        for (cuda, mps), expected in cases:
            with self.subTest(cuda=cuda, mps=mps), \
                    mock.patch.object(torch.cuda, 'is_available', return_value=cuda), \
                    mock.patch.object(torch.backends.mps, 'is_available', return_value=mps):
                self.assertEqual(resolve_device('auto'), expected)


if __name__ == '__main__':
    unittest.main()
