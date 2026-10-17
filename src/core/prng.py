"""可重現的亂數：同一個種子永遠產生同一串數字（mulberry32 變體；演算法不能改，否則同一個種子會抽出不同的題）。"""
import math

_M = 0xFFFFFFFF


def _imul(a, b):
    return ((a & _M) * (b & _M)) & _M


class Rng:
    def __init__(self, seed):
        self._a = int(seed) & _M

    def next(self):
        self._a = (self._a + 0x6D2B79F5) & _M
        t = self._a
        t = _imul(t ^ (t >> 15), t | 1)
        t = (t ^ ((t + _imul(t ^ (t >> 7), t | 61)) & _M)) & _M
        return ((t ^ (t >> 14)) & _M) / 4294967296

    def int(self, n):
        return math.floor(self.next() * n)

    def pick(self, arr):
        return arr[math.floor(self.next() * len(arr))]

    def shuffle(self, arr):
        out = list(arr)
        for i in range(len(out) - 1, 0, -1):
            j = math.floor(self.next() * (i + 1))
            out[i], out[j] = out[j], out[i]
        return out


def create_rng(seed):
    return Rng(seed)
